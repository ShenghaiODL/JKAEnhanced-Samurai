"""Gun-pose builder: puts both hands on a gun over a stock clip.

Legs and hips are taken from the stock clip untouched. The gun is carried by
the body, both hands are locked to grip points on it, and the arms are solved
to reach. New frames are added after the stock ones, which are never changed.

  python gunpose.py preview <pose.json> --models <models folder> --out <png>
  python gunpose.py merge <pose.json...> --models <models folder>
         --stock <folder with stock .gla + stand-in cfg> --out <new folder>

Directions in a pose file:
  body:  x forward, y left, z up
  gun:   x left, y back (the muzzle is at -y), z up, the gun file's own space
"""
import argparse
import json
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jkaskel as js  # noqa: E402
from jkaskel import axis_rot, clean_rot, glamerge, inv, rigid, unit  # noqa: E402

FINGERS = ("d1", "d2", "d4")          # thumb, index, other three
FOREARM_TWIST = 0.375                 # share of wrist twist the forearm takes in stock clips
SHOULDER_TWIST = 0.45                 # share the upper arm takes, then its helper bone takes 45% of the rest
REACH_LIMIT = 0.985                   # keep a slight bend, a locked elbow pops
ELBOW_REF = ("BOTH_ATTACK3", 0)       # stock frame with both elbows well bent


def frame_axes(d, n):
    """Axes from a direction and a rough second direction."""
    d = unit(d)
    n = unit(n - d * (n @ d))
    return np.stack([d, n, np.cross(d, n)], 1)


def turn(angles):
    """Pitch (nose down +), yaw (left +), roll (right side down +), body axes."""
    p, y, r = angles
    return axis_rot((0, 0, 1), y) @ axis_rot((0, 1, 0), p) @ axis_rot((1, 0, 0), r)


def swing_between(a, b):
    """Shortest turn from direction a to direction b."""
    v = np.cross(a, b)
    n = np.linalg.norm(v)
    return np.eye(3) if n < 1e-6 else axis_rot(v, np.degrees(np.arctan2(n, a @ b)))


def twist_about(r, axis):
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return np.degrees(2 * np.arctan2(v @ axis, 1 + np.trace(r)))


def smooth(track, width, lag, loop):
    """Blur a per-frame track, optionally delayed, so a heavy gun moves late and little."""
    n = len(track)
    if width <= 0 and lag == 0:
        return track
    out = np.zeros_like(track)
    w = max(width, 0.35)
    reach = int(np.ceil(3 * w + abs(lag)))
    for i in range(n):
        ks = np.arange(-reach, reach + 1)
        wt = np.exp(-0.5 * ((ks + lag) / w) ** 2)
        idx = (i + ks) % n if loop else np.clip(i + ks, 0, n - 1)
        out[i] = np.tensordot(wt / wt.sum(), track[idx], 1)
    return out


def key_value(keys, name, frame, size=3):
    """Eased value between keyframes. No key means zero."""
    pts = [(k["frame"], np.array(k[name], float)) for k in keys if name in k]
    if not pts:
        return np.zeros(size)
    if frame <= pts[0][0]:
        return pts[0][1]
    for (fa, a), (fb, b) in zip(pts, pts[1:]):
        if frame <= fb:
            t = (frame - fa) / (fb - fa)
            return a + (b - a) * (t * t * (3 - 2 * t))
    return pts[-1][1]


class Hand:
    """One arm of the skeleton, with its hand described by grip point, fingers and palm."""

    def __init__(self, sk, side, ref_world):
        self.sk, self.s = sk, side
        ix = sk.index
        rest = lambda n: sk.rest_pos[ix[side + n]][:3]
        self.i = {n: ix[side + n] for n in ("humerus", "humerusX", "radius", "radiusX", "hand", "hang_tag_bone")}
        self.fing = {d: (ix[f"{side}_{d}_j1"], ix[f"{side}_{d}_j2"]) for d in FINGERS}
        self.shoulder, self.elbow, self.wrist = rest("humerus"), rest("radius"), rest("hand")
        self.len = (np.linalg.norm(self.elbow - self.shoulder), np.linalg.norm(self.wrist - self.elbow))
        j = lambda f, k: sk.rest_pos[self.fing[f][k]][:3]
        # Rest hand: fingers run from the wrist to the knuckles, palm faces the body.
        knuckles = (j("d2", 0) + j("d4", 0)) / 2
        across = unit(j("d4", 0) - j("d2", 0))          # index towards little finger
        fingers = unit(knuckles - self.wrist)
        fingers = unit(fingers - across * (fingers @ across))
        palm = np.cross(fingers, across)
        if palm @ np.array([-np.sign(self.wrist[0]), 0, 0]) < 0:
            palm = -palm
        self.across, self.palm, self.fingers = across, palm, fingers
        self.knuckles = knuckles
        self.rest_axes = np.stack([fingers, palm, np.cross(fingers, palm)], 1)
        # How the arm bones sit when the elbow bends (the stock elbow is a pure hinge).
        s, e, w = (sk.joint(ref_world, side + n) for n in ("humerus", "radius", "hand"))
        n = np.cross(e - s, w - e)
        self.upper_fix = frame_axes(e - s, n).T @ clean_rot(ref_world[self.i["humerus"]][:3, :3])
        self.fore_fix = frame_axes(w - e, n).T @ clean_rot(ref_world[self.i["radius"]][:3, :3])

    def grip_point(self, depth):
        """Rest-pose point that sits on the handle: just in front of the palm, near the knuckles."""
        return self.wrist + (self.knuckles - self.wrist) * 0.85 + self.palm * depth

    def place(self, world, gun, spec, offset=np.zeros(3)):
        """Solve this arm. Returns how far the hand misses its grip (0 = on it)."""
        rot = gun[:3, :3] @ frame_axes(np.array(spec["fingers"], float), np.array(spec["palm"], float)) @ self.rest_axes.T
        target = (gun @ np.append(np.array(spec["point"], float) + offset, 1))[:3]
        hand = rigid(rot, target - rot @ self.grip_point(spec.get("depth", 0.9)))
        s = (world[self.i["humerus"]] @ np.append(self.shoulder, 1))[:3]
        w = hand[:3, :3] @ self.wrist + hand[:3, 3]
        a, b = self.len
        span = np.linalg.norm(w - s)
        far = (a + b) * REACH_LIMIT
        miss = 0.0
        if span > far:
            pulled = s + (w - s) * far / span
            miss = span - far
            hand[:3, 3] += pulled - w
            w, span = pulled, far
        d = (w - s) / span
        out = np.array(spec["elbow"], float)
        out = unit(out - d * (out @ d))
        along = (a * a - b * b + span * span) / (2 * span)
        e = s + d * along + out * np.sqrt(max(a * a - along * along, 0))
        n = np.cross(e - s, w - e)
        upper = frame_axes(e - s, n) @ self.upper_fix
        fore = frame_axes(w - e, n) @ self.fore_fix
        i = self.i
        chest = clean_rot(world[self.sk.index["thoracic"]][:3, :3])
        bone = unit(self.elbow - self.shoulder)
        swing = chest @ swing_between(bone, chest.T @ unit(e - s))
        full = twist_about(swing.T @ upper, bone)
        part = full * SHOULDER_TWIST
        hum = swing @ axis_rot(bone, part)
        world[i["humerus"]] = rigid(hum, s - hum @ self.shoulder)
        mid = self.sk.rest_pos[i["humerusX"]][:3]
        t = axis_rot(bone, (full - part) * SHOULDER_TWIST)
        world[i["humerusX"]] = world[i["humerus"]] @ rigid(t, mid - t @ mid)
        world[i["radius"]] = rigid(fore, e - fore @ self.elbow)
        axis = unit(self.wrist - self.elbow)
        tw = twist_about(fore.T @ hand[:3, :3], axis)
        mid = self.sk.rest_pos[i["radiusX"]][:3]
        t = axis_rot(axis, tw * FOREARM_TWIST)
        world[i["radiusX"]] = world[i["radius"]] @ rigid(t, mid - t @ mid)
        world[i["hand"]] = hand
        self.curl(world, hand, spec)
        self.wrist_bend = np.degrees(np.arccos(np.clip(unit(fore @ axis) @ unit(hand[:3, :3] @ self.fingers), -1, 1)))
        return miss

    def curl(self, world, hand, spec):
        """Bend the fingers. Values are degrees for the knuckle and the middle joint."""
        axis = np.cross(self.fingers, self.palm)
        for f in FINGERS:
            k, m = spec.get({"d1": "thumb", "d2": "index", "d4": "grip"}[f], (0, 0))
            parent = hand
            for bone, deg in zip(self.fing[f], (k, m)):
                p = self.sk.rest_pos[bone][:3]
                # The thumb closes across the palm, the fingers close into it.
                r = axis_rot(self.fingers if f == "d1" else axis, deg)
                if f == "d1" and np.cross(self.fingers, -self.across) @ self.palm < 0:
                    r = r.T
                parent = parent @ rigid(r, p - r @ p)
                world[bone] = parent


class Builder:
    def __init__(self, sk, cfg, models):
        self.sk, self.cfg, self.models = sk, cfg, models
        ref = sk.world(cfg[ELBOW_REF[0]][0] + ELBOW_REF[1])
        self.right, self.left = Hand(sk, "r", ref), Hand(sk, "l", ref)
        ident = np.tile(np.eye(4), (sk.nbones, 1, 1))
        self.char = js.Model(os.path.join(models, "players/stormtrooper/model.glm"))
        self.rest_tag = self.char.tag("*r_hand", ident)
        tag_bone = self.char.parts["*r_hand"]["bone"][0, 0]
        assert sk.names[tag_bone] == "rhang_tag_bone"
        self.cached = (None, None)

    def build(self, spec):
        """Returns world matrices per frame, the gun's matrix per frame, and a report."""
        sk = self.sk
        first, count = self.cfg[spec["base"]][:2]
        if "frames" in spec:                      # part of the base clip
            first, count = first + spec["frames"][0], spec["frames"][1]
        loop = spec.get("loops", False)
        hold = spec.get("length")                 # stretch one still frame
        src = [first] * hold if hold else list(range(first, first + count))
        if self.cached[0] != src:                 # reading the clip is the slow part
            self.cached = (src, np.stack([sk.world(f) for f in src]))
        worlds = self.cached[1].copy()
        for w in worlds:
            self.bend_torso(w, spec.get("torso", {}), spec.get("steady_head", 0.0))
        c = spec["carry"]
        body = np.stack([(1 - c["height"]) * sk.joint(w, "pelvis") + c["height"] * sk.joint(w, "thoracic") for w in worlds])
        mean = self.body_mean = body.mean(0)
        self.shoulder_mean = {n: np.mean([sk.joint(w, n[0] + "humerus") for w in worlds], axis=0) for n in ("right", "left")}
        eased = smooth(body, c.get("soft", 0), c.get("lag", 0), loop)
        # Side to side and fore/aft motion follows the body, up and down is scaled by "bob".
        follow = np.array([c.get("follow", 1.0)] * 2 + [c.get("bob", 1.0)])
        pos = mean + (eased - mean) * follow
        chest = sk.index["thoracic"]
        rots = np.stack([w[chest][:3, :3] @ js.ENGINE_ROOT[:3, :3].T for w in worlds])
        mid = clean_rot(rots.mean(0))
        sway = np.stack([rotvec(mid.T @ clean_rot(r)) for r in rots])
        sway = smooth(sway, c.get("soft", 0), c.get("lag", 0), loop) * c.get("sway", 0)
        guns, report = [], dict(right_miss=0.0, left_miss=0.0, right_wrist=0.0, left_wrist=0.0)
        keys = spec.get("keys", [])
        aim = turn(c["turn"]) @ GUN_TO_BODY
        for k, w in enumerate(worlds):
            extra = turn(key_value(keys, "turn", k))
            rot = rot_from_vec(sway[k]) @ extra @ aim
            gun = rigid(rot, pos[k] + np.array(c["at"], float) + key_value(keys, "move", k))
            report["right_miss"] = max(report["right_miss"], self.right.place(w, gun, spec["right"]))
            report["left_miss"] = max(report["left_miss"], self.left.place(w, gun, spec["left"], key_value(keys, "left", k)))
            report["right_wrist"] = max(report["right_wrist"], self.right.wrist_bend)
            report["left_wrist"] = max(report["left_wrist"], self.left.wrist_bend)
            w[self.right.i["hang_tag_bone"]] = gun @ inv(self.rest_tag)
            w[self.left.i["hang_tag_bone"]] = w[self.left.i["hand"]]
            guns.append(gun)
        return worlds, np.stack(guns), src, report

    def bend_torso(self, w, bends, steady):
        """Extra lean on the spine, carried up to everything above it."""
        sk = self.sk
        head0 = w[sk.index["cranium"]][:3, :3].copy()
        loc = {i: np.linalg.inv(w[sk.parent[i]]) @ w[i] for i in range(1, sk.nbones)}
        for i in sk.order[1:]:
            w[i] = w[sk.parent[i]] @ loc[i]
            name = sk.names[i]
            if name in bends:
                p = (w[i] @ sk.rest_pos[i])[:3]
                r = turn(bends[name])
                w[i] = rigid(r, p - r @ p) @ w[i]
            elif name == "cranium" and steady:    # keep looking where the clip looked
                p = (w[i] @ sk.rest_pos[i])[:3]
                r = rot_from_vec(rotvec(clean_rot(head0 @ w[i][:3, :3].T)) * steady)
                w[i] = rigid(r, p - r @ p) @ w[i]


# Gun file axes (x left, y back, z up) written in body axes (x forward, y left, z up).
GUN_TO_BODY = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float)


def rotvec(r):
    a = np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return v / 2 if a < 1e-6 else v * a / (2 * np.sin(a))


def rot_from_vec(v):
    a = np.linalg.norm(v)
    return np.eye(3) if a < 1e-9 else axis_rot(v, np.degrees(a))


def encode(sk, src, worlds, pool, seen):
    """Frame rows for the GLA. Bones that did not change reuse the stock data as is."""
    rows = bytearray()
    for frame, w in zip(src, worlds):
        old_idx, old_loc = sk.pool_index(frame), sk.locals(frame)
        row = [0] * sk.nbones
        built = np.zeros_like(w)                  # the pose as stored, so errors don't add up
        for i in sk.order:
            up = js.ENGINE_ROOT if sk.parent[i] < 0 else built[sk.parent[i]]
            if np.abs(up @ old_loc[i] - w[i]).max() < 2e-3:
                idx = int(old_idx[i])
                built[i] = up @ old_loc[i]
            else:
                m = np.linalg.inv(up) @ w[i]
                q = glamerge.mat12_to_quat(tuple(np.hstack([clean_rot(m[:3, :3]), m[:3, 3:]]).ravel()))
                raw = glamerge.compress_bone_14(*q, *m[:3, 3])
                if raw not in seen:
                    seen[raw] = len(pool)
                    pool.append(raw)
                idx = (sk.ofs_end - sk.ofs_pool) // 14 + seen[raw]
                built[i] = up @ decode(raw)
            row[i] = idx
        for idx in row:                           # the file wants bone order, not parent order
            rows += struct.pack("<I", idx)[:3]
    return bytes(rows)


def decode(raw):
    p = np.frombuffer(raw, "<u2").astype(float)
    w, x, y, z = p[:4] / 16383.0 - 2.0
    m = np.eye(4)
    m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                 [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                 [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]
    m[:3, 3] = p[4:] / 64.0 - 512.0
    return m


def merge(builder, specs, stock_dir, out_dir):
    """Write a new GLA (stock + new frames) and point the cfg lines at them."""
    sk = builder.sk
    if os.path.abspath(out_dir) == os.path.abspath(stock_dir):
        raise SystemExit("write to a new folder, not over the stock one")
    if sk.nframes != js.STOCK_FRAMES:
        raise SystemExit("start from Raven's _humanoid.gla, this one already has clips added")
    pool, seen, rows, lines, at = [], {}, b"", {}, sk.nframes
    for spec in specs:
        worlds, _, src, rep = builder.build(spec)
        if rep["right_miss"] or rep["left_miss"]:
            raise SystemExit(f"{spec['name']}: a hand can't reach its grip {rep}")
        rows += encode(sk, src, worlds, pool, seen)
        lines[spec["name"]] = (at, len(src), spec["loop"], spec["fps"])
        for name, (f, n, loop, fps) in spec.get("also", {}).items():
            lines[name] = (at + f, n, loop, fps)
        at += len(src)
    raw = glamerge._RawGla.__new__(glamerge._RawGla)   # skips the slow full parse
    raw.data, raw.h = sk.data, glamerge._header(sk.data)
    raw.npool = (sk.ofs_end - sk.ofs_pool) // 14
    data = glamerge.assemble_append(raw, rows, pool, at)
    cfg_in = js.read_bytes(os.path.join(stock_dir, "animation.cfg")).decode("latin-1")
    cfg = cfg_in
    for name, vals in lines.items():
        cfg, n = re.subn(rf"(?m)^{name}[ \t].*?(?=\r?$)", "%s\t%d\t%d\t%d\t%g" % (name, *vals), cfg)
        if n != 1:
            raise SystemExit(f"{name}: expected one line in animation.cfg, found {n}")
    if len(cfg) >= 79999:
        raise SystemExit("animation.cfg is over the engine's limit")
    os.makedirs(out_dir, exist_ok=True)
    js.write_bytes(os.path.join(out_dir, os.path.basename(sk.path)), data)
    js.write_bytes(os.path.join(out_dir, "animation.cfg"), cfg.encode("latin-1"))
    return lines


def gun_mesh(model, gun):
    return [((p["pos"] @ gun.T)[:, :3], p["tris"], (95, 105, 125)) for n, p in model.parts.items() if n[0] != "*"]


def body_mesh(model, w):
    out = []
    for n, p in model.parts.items():
        if n[0] == "*" or n.endswith("_off"):
            continue
        rgb = (215, 215, 210)
        if n.startswith("l_hand") or "_hd_l" in n:
            rgb = (110, 165, 235)
        elif n.startswith("r_hand") or "_hd_r" in n:
            rgb = (235, 160, 95)
        elif "suit" in n:
            rgb = (85, 85, 92)
        out.append((model.skin(n, w), p["tris"], rgb))
    return out


def load(path):
    return json.loads(js.read_bytes(path).decode("utf-8"))


def dump(spec):
    """Pose file text, with short lists kept on one line."""
    text = json.dumps(spec, indent=2)
    return re.sub(r"\[[^\[\]{}]*\]", lambda m: "[" + ", ".join(m[0][1:-1].split()).replace(",,", ",") + "]", text) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", choices=("preview", "merge"))
    ap.add_argument("poses", nargs="+")
    ap.add_argument("--models", required=True)
    ap.add_argument("--stock")
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", type=int, default=4)
    ap.add_argument("--legs", help="show it the way the game does, over this leg clip")
    ap.add_argument("--close", action="store_true", help="zoom in on the hands")
    a = ap.parse_args()
    stock = a.stock or js.stock_dir(a.models)
    sk = js.Skeleton(os.path.join(stock, "_humanoid.gla"))
    b = Builder(sk, js.read_cfg(os.path.join(stock, "animation.cfg")), a.models)
    specs = [load(p) for p in a.poses]
    if a.job == "merge":
        for name, v in merge(b, specs, stock, a.out).items():
            print(name, *v)
        return
    import ingame
    import preview as pv
    rows, labels = [], []
    for spec in specs:
        worlds, guns, _, rep = b.build(spec)
        gun = js.Model(os.path.join(a.models, spec["gun"]))
        print(spec["name"], {k: round(float(v), 2) for k, v in rep.items()})
        for k in np.linspace(0, len(worlds), a.frames, endpoint=False).astype(int):
            w, g = worlds[k], guns[k]
            if a.legs:
                first, count = b.cfg[a.legs][:2]
                w = ingame.combine(sk, w, sk.world(first + k % count))
                g = b.char.tag("*r_hand", w)
            m = body_mesh(b.char, w) + gun_mesh(gun, g)
            view = dict(centre=g[:3, 3] + [4, 3, 3], height=30) if a.close else dict(centre=(8, 0, 4), height=70)
            rows.append([pv.draw(m, y, pitch=20 if a.close else 8, **view) for y in (20, -90, 90, 180)])
            on = f" over {a.legs}" if a.legs else ""
            labels.append(f"{spec['name']} frame {k}{on}: front, right, left, back")
    pv.sheet(rows, labels).save(a.out)


if __name__ == "__main__":
    main()
