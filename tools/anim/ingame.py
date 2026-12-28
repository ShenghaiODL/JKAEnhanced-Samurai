"""What the game shows when an upper-body clip plays over a different leg clip.

Close to CG_G2ClientSpineAngles: hips and legs come from the leg clip, the rest
from the torso clip. The Motion bone hangs off the hips but follows the torso clip,
so it shows how far the hips turned the body away; the spine turns that back.
"""
import numpy as np

import jkaskel as js
from jkaskel import axis_rot, rigid

# share of yaw + roll, share of pitch
SPINE = {"lower_lumbar": (0.45, 0.40), "upper_lumbar": (0.35, 0.40), "thoracic": (0.20, 0.20)}
LEG_BONES = ("model_root", "pelvis", "lfemurYZ", "lfemurX", "ltibia", "ltalus", "rfemurYZ",
             "rfemurX", "rtibia", "rtalus", "ltail", "rtail")


def facing(motion):
    """Yaw, pitch (nose down +) and roll (right side down +) of the Motion bone."""
    r = js.clean_rot(motion[:3, :3] @ js.ENGINE_ROOT[:3, :3].T)
    return (np.degrees(np.arctan2(r[1, 0], r[0, 0])), -np.degrees(np.arcsin(np.clip(r[2, 0], -1, 1))),
            np.degrees(np.arctan2(r[2, 1], r[2, 2])))


def combine(sk, torso, legs, same_clip=False):
    """torso, legs: world matrices. Returns the world matrices the player sees."""
    loc = np.tile(np.eye(4), (sk.nbones, 1, 1))
    for i in range(sk.nbones):
        src = legs if sk.names[i] in LEG_BONES else torso
        loc[i] = np.linalg.inv(js.ENGINE_ROOT if sk.parent[i] < 0 else src[sk.parent[i]]) @ src[i]
    m = sk.index["Motion"]
    now = legs[sk.index["pelvis"]] @ loc[m]
    yaw, pitch, roll = (0, 0, 0) if same_clip else facing(now)
    w = np.zeros_like(loc)
    for i in sk.order:
        w[i] = (js.ENGINE_ROOT if sk.parent[i] < 0 else w[sk.parent[i]]) @ loc[i]
        if sk.names[i] in SPINE:
            s, sp = SPINE[sk.names[i]]
            p = (w[i] @ sk.rest_pos[i])[:3]
            r = axis_rot((0, 0, 1), -yaw * s) @ axis_rot((0, 1, 0), -pitch * sp) @ axis_rot((1, 0, 0), -roll * s)
            w[i] = rigid(r, p - r @ p) @ w[i]
    return w
