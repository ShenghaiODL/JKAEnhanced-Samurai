"""Repair five stock red (Strong) wind-ups and even out three red swing speeds.

  python fix_windups.py <folder with the _humanoid files> <new output folder>

One upper arm is half a turn round in them (right arm in BOTH_S3_S1_TL, _L and _BL,
left arm in _R and _BR), so it flips when the clip starts and again when the strike
starts. This turns it back.
The shoulder, elbow, forearm, hand and blade stay exactly where they were.
In BOTH_S3_S1_TL the left hand also stays with the hilt. At the widest point the arm is
too short to hold it, so there the shoulder leans in and the hand trails a little.

SPEEDS: the strikes from the right and the top right were a third faster than the other
red ones. Only their frames per second change.

Start from the file with our gun clips in it, before any repair. New frames go at the end and
animation.cfg points at them, so no existing frame changes.
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jkaskel as js  # noqa: E402
from gunpose import Hand, encode, rot_from_vec, rotvec, smooth  # noqa: E402
from jkaskel import axis_rot, clean_rot, glamerge, rigid, unit  # noqa: E402

CLIPS = {"BOTH_S3_S1_TL": (12689, 23), "BOTH_S3_S1__L": (12772, 26), "BOTH_S3_S1_BL": (12649, 22),
         "BOTH_S3_S1__R": (12798, 23), "BOTH_S3_S1_BR": (12671, 18)}
SIDE = {"BOTH_S3_S1_TL": "r", "BOTH_S3_S1__L": "r", "BOTH_S3_S1_BL": "r", "BOTH_S3_S1__R": "l", "BOTH_S3_S1_BR": "l"}
SPEEDS = {"BOTH_A3__R__L": (30, 23), "BOTH_A3_TR_BL": (30, 24), "BOTH_T3_BL_TR": (30, 25)}   # stock fps, ours
SHOULDER_MAX = 18.0         # extra collarbone turn, degrees (keeps it inside what stock saber clips use)
GRIP = "BOTH_S3_S1_TL"      # the one that lets go of the hilt
# Which way the elbow normally folds, and how much of that the helper bone takes.
# Fitted to about 1400 poses of healthy clips, 0.2 degrees off.
FOLD = {"r": 178.0, "l": 12.0}
HELPER = {"r": (0.4467, -1.0), "l": (0.4460, 7.9)}


def upper_axis(sk, side):
    h, r = (sk.rest_pos[sk.index[side + n]][:3] for n in ("humerus", "radius"))
    return unit(r - h)


def fold(sk, w, side):
    """Where the forearm bends to, seen from the upper arm's skin. 0 = normal, 180 = backwards."""
    i = sk.index
    e, h = sk.joint(w, side + "radius"), sk.joint(w, side + "hand")
    d = clean_rot(w[i[side + "humerus"]][:3, :3]).T @ unit(h - e)
    ax = upper_axis(sk, side)
    a = unit(np.cross(ax, [0, 0, 1]))
    ang = np.degrees(np.arctan2(d @ np.cross(ax, a), d @ a)) - FOLD[side]
    return (ang + 180) % 360 - 180


def spin(sk, side, deg):
    p = sk.rest_pos[sk.index[side + "humerus"]][:3]
    r = axis_rot(upper_axis(sk, side), deg)
    return rigid(r, p - r @ p)


def untwist(sk, w, side):
    """Half a turn on the upper arm; the helper bone follows the stock rule."""
    i, w = sk.index, w.copy()
    w[i[side + "humerus"]] = w[i[side + "humerus"]] @ spin(sk, side, 180)
    a, b = HELPER[side]
    w[i[side + "humerusX"]] = w[i[side + "humerus"]] @ spin(sk, side, a * fold(sk, w, side) + b)
    return w


def between(a, b, t):
    """Part way from placement a to b."""
    ra, rb = clean_rot(a[:3, :3]), clean_rot(b[:3, :3])
    return rigid(ra @ rot_from_vec(rotvec(ra.T @ rb) * t), a[:3, 3] * (1 - t) + b[:3, 3] * t)


def below(sk, bone):
    out = []
    for i in sk.order:
        if sk.parent[i] == bone or sk.parent[i] in out:
            out.append(i)
    return out


def lean_in(sk, w, target):
    """Turn the left collarbone towards the target, only as far as the arm needs."""
    i = sk.index
    c, s = sk.joint(w, "lclavical"), sk.joint(w, "lhumerus")
    reach = 0.96 * sum(np.linalg.norm(sk.rest_pos[i[a]][:3] - sk.rest_pos[i[b]][:3])
                       for a, b in (("lradius", "lhumerus"), ("lhand", "lradius")))
    axis = np.cross(s - c, target - c)
    best = 0.0
    for deg in np.arange(0, SHOULDER_MAX + 0.1, 0.5):
        best = deg
        if np.linalg.norm(c + axis_rot(axis, deg) @ (s - c) - target) <= reach:
            break
    return axis, best


def hold_hilt(sk, worlds, strike):
    """Left hand on the hilt all the way, from how it holds at the start to how the strike holds."""
    i = sk.index
    lh, rh = i["lhand"], i["rhand"]
    fingers = below(sk, lh)
    ends = [worlds[0], strike]
    local = lambda w, b: np.linalg.inv(w[sk.parent[b]]) @ w[b]
    # measured between the joints: a bone's own matrix turns round the model's middle
    at = lambda w: rigid(None, -sk.rest_pos[rh][:3]) @ np.linalg.inv(w[rh]) @ w[lh] @ rigid(None, sk.rest_pos[lh][:3])
    hold = [at(w) for w in ends]

    def elbow_out(w):
        s, e, h = (sk.joint(w, "l" + n) for n in ("humerus", "radius", "hand"))
        d = unit(h - s)
        return unit((e - s) - d * ((e - s) @ d))
    chest = lambda w: clean_rot(w[i["thoracic"]][:3, :3])
    outs = [chest(w).T @ elbow_out(w) for w in ends]

    arm = Hand(sk, "l", strike)
    n, done, miss = len(worlds), [], 0.0
    ease = lambda k: (lambda t: t * t * (3 - 2 * t))(k / (n - 1))
    hands = [w[rh] @ rigid(None, sk.rest_pos[rh][:3]) @ between(*hold, ease(k)) @ rigid(None, -sk.rest_pos[lh][:3])
             for k, w in enumerate(worlds)]
    lean = [lean_in(sk, w, (h @ sk.rest_pos[lh])[:3]) for w, h in zip(worlds, hands)]
    amount = smooth(np.array([[a] for _, a in lean]), 1.2, 0, False)[:, 0]
    for k, w in enumerate(worlds):
        t = ease(k)
        w = w.copy()
        moved = below(sk, i["lhumerus"])
        old = {b: local(w, b) for b in moved}
        c, r = sk.joint(w, "lclavical"), axis_rot(lean[k][0], amount[k])
        for b in [i["lclavical"], i["lhumerus"]] + moved:    # in case the collarbone carries them or not
            w[b] = rigid(r, c - r @ c) @ w[b]
        hand = hands[k]
        hand[:3, :3] = clean_rot(hand[:3, :3])
        spec = dict(fingers=arm.fingers, palm=arm.palm, point=arm.grip_point(0.9), depth=0.9,
                    elbow=chest(w) @ (outs[0] * (1 - t) + outs[1] * t))
        miss = max(miss, arm.place(w, hand, spec))
        hand = w[lh]
        for b in moved:                    # tags and fingers ride along
            if b in fingers:
                w[b] = w[sk.parent[b]] @ between(local(ends[0], b), local(ends[1], b), t)
            elif b not in arm.i.values():
                w[b] = w[sk.parent[b]] @ old[b]
        a, c = HELPER["l"]
        w[i["lhumerusX"]] = w[i["lhumerus"]] @ spin(sk, "l", a * fold(sk, w, "l") + c)
        done.append(w)
    return done, miss


def repaired(sk, cfg, name):
    first, count = CLIPS[name]
    worlds = [untwist(sk, sk.world(f), SIDE[name]) for f in range(first, first + count)]
    miss = 0.0
    if name == GRIP:
        worlds, miss = hold_hilt(sk, worlds, sk.world(cfg["BOTH_A3_TL_BR"][0]))
    return worlds, miss


def build(src, dst):
    if os.path.abspath(src) == os.path.abspath(dst):
        raise SystemExit("write to a new folder")
    sk = js.Skeleton(os.path.join(src, "_humanoid.gla"))
    cfg = js.read_cfg(os.path.join(src, "animation.cfg"))
    text = js.read_bytes(os.path.join(src, "animation.cfg")).decode("latin-1")
    pool, seen, rows, at = [], {}, b"", sk.nframes
    for name, stock in CLIPS.items():
        if cfg[name][:2] != stock:
            raise SystemExit(f"{name} doesn't point at the stock frames, already repaired?")
        worlds, miss = repaired(sk, cfg, name)
        if miss:
            print(f"{name}: at its widest the left hand is {miss:.1f} units short of its grip")
        rows += encode(sk, range(stock[0], sum(stock)), worlds, pool, seen)
        text, n = re.subn(rf"(?m)^({name}[ \t]+){stock[0]}(?=[ \t])", rf"\g<1>{at}", text)
        if n != 1:
            raise SystemExit(f"{name}: expected one line, found {n}")
        at += len(worlds)
    for name, (stock, fps) in SPEEDS.items():
        text, n = re.subn(rf"(?m)^({name}[ \t]+\d+[ \t]+\d+[ \t]+-?\d+[ \t]+){stock}(?=[ \t]*\r?$)", rf"\g<1>{fps}", text)
        if n != 1:
            raise SystemExit(f"{name}: expected one line at {stock} fps, found {n}")
    raw = glamerge._RawGla.__new__(glamerge._RawGla)
    raw.data, raw.h = sk.data, glamerge._header(sk.data)
    raw.npool = (sk.ofs_end - sk.ofs_pool) // 14
    os.makedirs(dst, exist_ok=True)
    js.write_bytes(os.path.join(dst, "_humanoid.gla"), glamerge.assemble_append(raw, rows, pool, at))
    js.write_bytes(os.path.join(dst, "animation.cfg"), text.encode("latin-1"))
    print("frames", sk.nframes, "->", at)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
