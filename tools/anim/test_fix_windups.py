"""Checks a repaired _humanoid against the one it was made from.

  python test_fix_windups.py <folder before> <folder after>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jkaskel as js  # noqa: E402
from fix_windups import CLIPS, GRIP, SIDE, SPEEDS, below, fold  # noqa: E402
from gunpose import Hand  # noqa: E402

old, new = (js.Skeleton(os.path.join(d, "_humanoid.gla")) for d in sys.argv[1:3])
co, cn = (js.read_cfg(os.path.join(d, "animation.cfg")) for d in sys.argv[1:3])
bad = 0


def check(what, ok, val=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what, val)


def turn(a, b):
    r = js.clean_rot(a[:3, :3]).T @ js.clean_rot(b[:3, :3])
    return np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1)))


i = old.index
off = lambda s, a, b, n: np.linalg.norm(s.joint(a, n) - s.joint(b, n))
check("old frames read the same", all(np.array_equal(old._pool[old.pool_index(f)], new._pool[new.pool_index(f)])
                                      for f in range(old.nframes)))
check("only the repaired cfg lines changed", {k for k in cn if cn[k] != co.get(k)} == set(CLIPS) | set(SPEEDS) and cn.keys() == co.keys())
for name, (was, now) in SPEEDS.items():
    check(f"{name} plays at {now} fps", co[name][3] == was and cn[name] == co[name][:3] + (now,))
arm = {s: [i[s + "humerus"]] + below(old, i[s + "humerus"]) for s in "lr"}
for name in CLIPS:
    f0, f1, n = co[name][0], cn[name][0], co[name][1]
    check(name + " length and speed", co[name][1:] == cn[name][1:])
    O, N = [old.world(f0 + k) for k in range(n)], [new.world(f1 + k) for k in range(n)]
    sides = SIDE[name] + ("l" if name == GRIP else "")
    free = {i[SIDE[name] + "humerus"], i[SIDE[name] + "humerusX"]} | (set(arm["l"]) | {i["lclavical"]} if name == GRIP else set())
    same = [b for b in range(old.nbones) if b not in free]
    d = max(np.linalg.norm(((a[b] - c[b]) @ old.rest_pos[b])[:3]) for a, c in zip(O, N) for b in same)
    check("  everything else stays put", d < 0.25, "%.3f units" % d)     # the repaired arm: file rounding
    rest = [b for b in same if b not in arm[SIDE[name]] or b == i["rhand"]]
    d = max(np.linalg.norm(((a[b] - c[b]) @ old.rest_pos[b])[:3]) for a, c in zip(O, N) for b in rest)
    check("  blade hand and body stay put", d < 0.15, "%.3f units" % d)
    a = max(turn(a[i["rhand"]], c[i["rhand"]]) for a, c in zip(O, N))
    check("  blade hand turn", a < 0.1, "%.3f deg" % a)
    for s in sides:
        v = max(abs(fold(new, w, s)) for w in N)
        check(f"  {s} elbow folds the right way", v < 90, "worst %.0f deg" % v)
        st = max(turn(np.linalg.inv(a[i["thoracic"]]) @ a[i[s + "humerus"]], np.linalg.inv(b[i["thoracic"]]) @ b[i[s + "humerus"]]) for a, b in zip(N, N[1:]))
        was = max(turn(np.linalg.inv(a[i["thoracic"]]) @ a[i[s + "humerus"]], np.linalg.inv(b[i["thoracic"]]) @ b[i[s + "humerus"]]) for a, b in zip(O, O[1:]))
        check(f"  {s} upper arm no jumpier than stock", st < was + 1, "biggest step %.0f deg, stock %.0f" % (st, was))
    A = next(k for k in cn if k.startswith("BOTH_A3_" + name[-2:] + "_"))
    e = new.world(cn[A][0])
    for s in sides:
        j = turn(np.linalg.inv(N[-1][i["thoracic"]]) @ N[-1][i[s + "humerus"]], np.linalg.inv(e[i["thoracic"]]) @ e[i[s + "humerus"]])
        check(f"  {s} upper arm meets {A}", j < 80,   # 61 still mixes smoothly, 5 degrees per 4 ms
              "%.0f deg" % j)
    if name == GRIP:
        # the palm (just inside the knuckles) against the handle, in the right hand's space
        def palm(s, w):
            p = (w[i["lhand"]] @ np.append(grip, 1))[:3]
            return (np.linalg.inv(w[i["rhand"]]) @ np.append(p, 1))[:3]
        grip = Hand(new, "l", e).grip_point(0.9)
        a, b = palm(new, N[0]), palm(new, e)
        far = lambda w, s: (lambda p, t: np.linalg.norm(p - (a + (b - a) * t)))(palm(s, w), np.clip((palm(s, w) - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1))
        g, was = [far(w, new) for w in N], [far(w, old) for w in O]
        check("  left palm stays near its grip", max(g) < 8 and sum(x > 2 for x in g) <= 9,
              " ".join("%.0f" % x for x in g) + " | stock " + " ".join("%.0f" % x for x in was))
        q = max(turn(np.eye(4), np.linalg.inv(x[i["thoracic"]]) @ x[i["lclavical"]]) for x in N)
        check("  shoulder inside the stock range", q < 39, "%.0f deg" % q)
        st = max(off(new, a, b, "lradius") for a, b in zip(N, N[1:]))
        check("  left elbow moves smoothly", st < 12, "biggest step %.1f units" % st)
print("FAILED" if bad else "all good", bad)
sys.exit(bool(bad))
