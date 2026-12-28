"""Checks on built gun clips. Run: JKA_MODELS=<models folder> python test_gunpose.py"""
import glob
import os
import re
import tempfile
import unittest

import numpy as np

import gunpose as gp
import ingame
import jkaskel as js

MODELS = os.environ["JKA_MODELS"]
STOCK = js.stock_dir(MODELS)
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
            first, count = self.new_cfg[s["name"]][:2]
            names = ["rradius", "rhand", "lradius", "lhand"]
            pts = np.array([[self.new.joint(w, n) for n in names] for w in map(self.new.world, range(first, first + count))])
            step = np.linalg.norm(np.diff(pts, axis=0, append=pts[:1] if s.get("loops") else pts[-1:]), axis=2)
            self.assertLess(step.max(), s.get("max_step", 1.5), s["name"])

    def test_aim_is_straight_on_any_legs(self):
        """The game plays these over many leg clips; the gun must still point where the player aims."""
        for name in ("BOTH_MINIGUN_READY", "BOTH_AMBAN_AIM_READY", "BOTH_AMBAN_CROUCH_AIM_READY", "BOTH_PISTOL_READY"):
            torso = self.new.world(self.new_cfg[name][0])
            for legs in ("BOTH_STAND1", "BOTH_STAND3", "BOTH_WALK1", "BOTH_RUN2", "BOTH_CROUCH1IDLE", "BOTH_CROUCH1WALK"):
                first, count = self.new_cfg[legs][:2]
                for f in range(first, first + count, 4):
                    fwd = -self.b.char.tag("*r_hand", ingame.combine(self.new, torso, self.new.world(f)))[:3, 1]
                    off = np.degrees(np.arccos(fwd[0]))
                    self.assertLess(off, 7.5, (name, legs, f))   # stock rifle: 7.3 at a run

    def test_all_wanted_clips_are_ours(self):
        want = {n for n in self.new_cfg if re.match("BOTH_(MINIGUN|AMBAN|PISTOL)_", n) and "STRAFE" not in n}
        self.assertEqual({n for n in want if self.new_cfg[n][0] < self.sk.nframes}, set())


if __name__ == "__main__":
    unittest.main()
