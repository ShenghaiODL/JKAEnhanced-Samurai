"""Add stand-in lines for the gun clips the stock _humanoid doesn't have.

  python standins.py <folder with stock _humanoid files> <output folder>

Each name points at stock frames. Lines for clips we make later replace these.
Only text files are written; the .gla is never touched.
"""
import os
import re
import struct
import sys

# clip: stock clip
STANDINS = {
    "BOTH_PISTOL_ATTACK": "BOTH_ATTACK2",
    "BOTH_PISTOL_READY": "TORSO_WEAPONREADY2",
    "BOTH_PISTOL_IDLE": "TORSO_WEAPONIDLE2",
    "BOTH_PISTOL_IDLE2": "TORSO_WEAPONIDLE2",
    "BOTH_MINIGUN_ATTACK": "BOTH_ATTACK3",
    "BOTH_MINIGUN_READY": "TORSO_WEAPONREADY3",
    "BOTH_MINIGUN_IDLE": "TORSO_WEAPONIDLE3",
    "BOTH_MINIGUN_WALK1": "BOTH_WALK1",
    "BOTH_MINIGUN_WALKBACK1": "BOTH_WALKBACK1",
    "BOTH_AMBAN_AIM_ATTACK": "BOTH_ATTACK4",
    "BOTH_AMBAN_AIM_READY": "TORSO_WEAPONREADY4",
    "BOTH_AMBAN_READY": "TORSO_WEAPONREADY3",
    "BOTH_AMBAN_IDLE": "TORSO_WEAPONIDLE3",
    "BOTH_AMBAN_RELOAD": "TORSO_WEAPONREADY3",
    "BOTH_AMBAN_CROUCH_AIM_ATTACK": "BOTH_ATTACK4",
    "BOTH_AMBAN_CROUCH_AIM_READY": "TORSO_WEAPONREADY4",
    "BOTH_AMBAN_CROUCH_IDLE": "TORSO_WEAPONREADY3",
    "BOTH_AMBAN_CROUCH_RELOAD": "TORSO_WEAPONREADY3",
    "BOTH_MELEE5": "BOTH_MELEE1",
    # no code plays these three yet, listed so nothing is missing
    "BOTH_MINIGUN_WALK1_STRAFE_L": "BOTH_WALK1",
    "BOTH_MINIGUN_WALK1_STRAFE_R": "BOTH_WALK1",
    "BOTH_P1_S1_BK": "BOTH_P1_S1_T_",
}
MARK = "// JKEnhanced: stand-ins on stock frames (tools/anim/standins.py)"


def read(path):
    with open(path, encoding="latin1", newline="") as f:
        return f.read()


def clips(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\w+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", line)
        if m:
            out[m[1]] = tuple(int(v) for v in m.groups()[1:])
    return out


def build(src, dst):
    cfg = read(os.path.join(src, "animation.cfg"))
    ev = read(os.path.join(src, "animevents.cfg"))
    if MARK in cfg or MARK in ev:
        sys.exit("already has the stand-ins; start from the stock files")
    have = clips(cfg)
    clash = [n for n in STANDINS if n in have]
    if clash:
        sys.exit("already in animation.cfg: %s" % clash)

    if not cfg.endswith("\n"):
        cfg += "\r\n"
    cfg += MARK + "\r\n"
    for name, stock in STANDINS.items():
        start, num, loop, fps = have[stock]
        cfg += "%s\t%d\t%d\t%d\t%d\r\n" % (name, start, num, loop, fps)

    # give them the footsteps and swing sounds of the clip they borrow
    out, seen = [], set()
    for line in ev.splitlines(keepends=True):
        out.append(line)
        m = re.match(r"(\s*)(\w+)(\s+AEV_.*)", line, re.S)
        if m:
            for name, stock in STANDINS.items():
                if m[2] == stock:
                    out.append(m[1] + name + m[3])
                    seen.add(name)
    os.makedirs(dst, exist_ok=True)
    for f, t in (("animation.cfg", cfg), ("animevents.cfg", "".join(out))):
        with open(os.path.join(dst, f), "w", encoding="latin1", newline="") as h:
            h.write(t)

    with open(os.path.join(src, "_humanoid.gla"), "rb") as f:
        frames = struct.unpack_from("<i", f.read(100), 76)[0]
    now = clips(read(os.path.join(dst, "animation.cfg")))
    assert all(now[n] == v for n, v in have.items()), "a stock line changed"
    assert all(now[n][0] + abs(now[n][1]) <= frames for n in STANDINS), "past the last frame"
    assert len(cfg) < 79999, "too long for G_ParseAnimationFile"
    print("added %d clips; events copied for %s" % (len(STANDINS), sorted(seen)))


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
