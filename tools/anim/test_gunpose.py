"""Checks on built gun clips. Run: JKA_MODELS=<models folder> python test_gunpose.py"""
import glob
import os
import tempfile
import unittest

import numpy as np

import gunpose as gp
import jkaskel as js

MODELS = os.environ["JKA_MODELS"]
STOCK = os.environ.get("JKA_STOCK", os.path.join(MODELS, "players/_humanoid"))
POSES = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poses", "*.json")))
LEGS = ["model_root", "pelvis", "Motion", "lfemurYZ", "lfemurX", "ltibia", "ltalus", "rfemurYZ", "rfemurX",
        "rtibia", "rtalus", "ltail", "rtail"]


class GunPose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = cls.tmp.name
        cls.sk = js.Skeleton(os.path.join(STOCK, "_humanoid.gla"))
        cls.cfg = js.read_cfg(os.path.join(STOCK, "animation.cfg"))
        cls.b = gp.Builder(cls.sk, cls.cfg, MODELS)
        cls.specs = [gp.load(p) for p in POSES]
        cls.lines = gp.merge(cls.b, cls.specs, STOCK, cls.out)
        cls.new = js.Skeleton(os.path.join(cls.out, "_humanoid.gla"))
        cls.new_cfg = js.read_cfg(os.path.join(cls.out, "animation.cfg"))

    @classmethod
    def tearDownClass(cls):
        cls.new = None
        cls.tmp.cleanup()

    def test_stock_frames_unchanged(self):
        a, b = self.sk, self.new
        n = a.nframes * a.nbones * 3
        self.assertEqual(a.data[a.ofs_frames:a.ofs_frames + n], b.data[b.ofs_frames:b.ofs_frames + n])
        size = a.ofs_end - a.ofs_pool
        self.assertEqual(a.data[a.ofs_pool:a.ofs_end], b.data[b.ofs_pool:b.ofs_pool + size])
        self.assertEqual(a.data[100:a.ofs_frames], b.data[100:b.ofs_frames])

    def test_only_our_cfg_lines_changed(self):
        read = lambda d: js.read_bytes(os.path.join(d, "animation.cfg")).split(b"\n")
        old, new = read(STOCK), read(self.out)
        self.assertEqual(len(old), len(new))
        changed = {n.split()[0].decode() for o, n in zip(old, new) if o != n}
        self.assertEqual(changed, set(self.lines))

    def test_every_clip_in_range(self):
        for name, (first, count, _, _) in self.new_cfg.items():
            self.assertLessEqual(first + count, self.new.nframes, name)

    def test_legs_are_stock(self):
        for s in self.specs:
            first = self.new_cfg[s["name"]][0]
            src = self.b.build(s)[2]
            for k, f in enumerate(src):
                old, new = self.sk.pool_index(f), self.new.pool_index(first + k)
                for bone in LEGS:
                    i = self.sk.index[bone]
                    self.assertEqual(old[i], new[i], (s["name"], k, bone))

    def test_hands_on_grips_and_gun_in_place(self):
        """Read back from the finished file, the way the game will see it."""
        for s in self.specs:
            first = self.new_cfg[s["name"]][0]
            _, guns, _, _ = self.b.build(s)
            for k, want in enumerate(guns):
                w = self.new.world(first + k)
                gun = self.b.char.tag("*r_hand", w)
                self.assertLess(np.abs(gun - want).max(), 0.1, (s["name"], k, "gun"))
                for side, hand in (("right", self.b.right), ("left", self.b.left)):
                    m = s[side]
                    grip = (w[hand.i["hand"]] @ np.append(hand.grip_point(m.get("depth", 0.9)), 1))[:3]
                    point = np.array(m["point"]) + (gp.key_value(s.get("keys", []), "left", k) if side == "left" else 0)
                    goal = (gun @ np.append(point, 1))[:3]
                    self.assertLess(np.linalg.norm(grip - goal), 0.15, (s["name"], k, side))

    def test_no_pops(self):
        """No joint jumps between frames much more than the stock clip's own joints do."""
        for s in self.specs:
            if s.get("length"):
                continue
            first, count = self.new_cfg[s["name"]][:2]
            names = ["rradius", "rhand", "lradius", "lhand"]
            pts = np.array([[self.new.joint(w, n) for n in names] for w in map(self.new.world, range(first, first + count))])
            step = np.linalg.norm(np.diff(pts, axis=0, append=pts[:1] if s.get("loops") else pts[-1:]), axis=2)
            self.assertLess(step.max(), s.get("max_step", 1.5), s["name"])


if __name__ == "__main__":
    unittest.main()
