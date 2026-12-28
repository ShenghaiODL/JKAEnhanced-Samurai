"""Skeleton maths for making new clips on the stock _humanoid.

World matrix of a bone = parent's world matrix @ its local matrix. It moves the
model's rest-pose vertices straight into place, so a joint sits at
world @ rest position. The renderer does the same (G2_TransformBone).

Uses animkit from the jka_anim_tools add-on (Jrbesse, MIT) to read models and
to encode and append frames.
"""
import os
import re
import struct
import sys

import numpy as np

def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


STOCK_FRAMES = 21376    # Raven's _humanoid.gla


def stock_dir(models):
    """Folder with Raven's own .gla and the stand-in cfg. Mod Assets holds the merged file."""
    drive = os.path.dirname(os.path.dirname(os.path.abspath(models)))
    for p in (os.environ.get("JKA_STOCK", ""), os.path.join(drive, "Actively Working Files", "Animation", "stock _humanoid"),
              os.path.join(models, "players", "_humanoid")):
        gla = os.path.join(p, "_humanoid.gla")
        if p and os.path.isfile(gla):
            with open(gla, "rb") as f:
                if struct.unpack_from("<i", f.read(100), 76)[0] == STOCK_FRAMES:
                    return p
    raise SystemExit("no stock _humanoid.gla found, set JKA_STOCK to its folder")


def _find_animkit():
    tried = [os.environ.get("JKA_ANIMKIT", "")]
    base = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    if os.path.isdir(base):
        for ver in sorted(os.listdir(base), reverse=True):
            tried.append(os.path.join(base, ver, "scripts", "addons", "jka_anim_tools", "lib"))
    for p in tried:
        if p and os.path.isdir(os.path.join(p, "animkit")):
            if p not in sys.path:
                sys.path.insert(0, p)
            return
    raise SystemExit("animkit not found: install the jka_anim_tools add-on or set JKA_ANIMKIT")


_find_animkit()
from animkit import glamerge  # noqa: E402
from animkit.glm import parse_glm, vert_bone_ref, vert_weights  # noqa: E402

# Turns GLA space into engine space (x forward, y left, z up).
ENGINE_ROOT = np.array([[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)
# Tag triangle layout (iG2_TRISIDE_* in mdx_format.h, MDX_TAG_ORIGIN in the renderer).
TRI_LONG, TRI_SHORT, TRI_ORIGIN = 0, 2, 2


def rigid(rot=None, pos=(0, 0, 0)):
    m = np.eye(4)
    if rot is not None:
        m[:3, :3] = rot
    m[:3, 3] = pos
    return m


def inv(m):
    """Inverse of a rotation + move matrix."""
    r = m[..., :3, :3].swapaxes(-1, -2)
    out = np.zeros_like(m)
    out[..., :3, :3] = r
    out[..., :3, 3] = -(r @ m[..., :3, 3:4])[..., 0]
    out[..., 3, 3] = 1
    return out


def unit(v):
    return v / np.linalg.norm(v)


def axis_rot(axis, deg):
    x, y, z = unit(np.asarray(axis, float))
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) * c + s * k + (1 - c) * np.outer([x, y, z], [x, y, z])


def clean_rot(r):
    """Nearest true rotation (removes rounding from the stored quats)."""
    u, _, vt = np.linalg.svd(r)
    return u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt


class Skeleton:
    def __init__(self, gla_path):
        self.path = gla_path
        d = self.data = read_bytes(gla_path)
        h = glamerge._header(d)
        self.nframes, self.nbones = h["num_frames"], h["num_bones"]
        self.ofs_frames, self.ofs_pool, self.ofs_end = h["ofs_frames"], h["ofs_pool"], h["ofs_end"]
        self.names, self.parent, rest = [], [], []
        for i in range(self.nbones):
            o = 100 + struct.unpack_from("<i", d, 100 + i * 4)[0]
            rec = struct.unpack_from("<64sIi12f", d, o)
            self.names.append(rec[0].split(b"\0")[0].decode())
            self.parent.append(rec[2])
            rest.append(rec[3:15])
        self.index = {n: i for i, n in enumerate(self.names)}
        self.rest = np.array(rest).reshape(-1, 3, 4)
        self.rest_pos = np.concatenate([self.rest[:, :, 3], np.ones((self.nbones, 1))], 1)
        self.order, done = [], set()
        while len(done) < self.nbones:   # parents first (face comes after its children)
            for i, p in enumerate(self.parent):
                if i not in done and (p < 0 or p in done):
                    self.order.append(i)
                    done.add(i)
        self._idx = np.frombuffer(d, np.uint8, self.nframes * self.nbones * 3,
                                  self.ofs_frames).reshape(self.nframes, self.nbones, 3)
        self._pool = np.frombuffer(d, "<u2", (self.ofs_end - self.ofs_pool) // 2,
                                   self.ofs_pool).reshape(-1, 7)

    def pool_index(self, frame):
        i = self._idx[frame].astype(np.int64)
        return i[:, 0] | i[:, 1] << 8 | i[:, 2] << 16

    def locals(self, frame):
        p = self._pool[self.pool_index(frame)].astype(float)
        w, x, y, z = (p[:, :4] / 16383.0 - 2.0).T
        m = np.zeros((self.nbones, 4, 4))
        m[:, 0, :3] = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], 1)
        m[:, 1, :3] = np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], 1)
        m[:, 2, :3] = np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], 1)
        m[:, :3, 3] = p[:, 4:] / 64.0 - 512.0
        m[:, 3, 3] = 1
        return m

    def walk(self, loc):
        w = np.zeros_like(loc)
        for i in self.order:
            w[i] = (ENGINE_ROOT if self.parent[i] < 0 else w[self.parent[i]]) @ loc[i]
        return w

    def world(self, frame):
        return self.walk(self.locals(frame))

    def joint(self, world, name):
        i = self.index[name]
        return (world[i] @ self.rest_pos[i])[:3]


class Model:
    """A character or gun mesh, one detail level."""

    def __init__(self, path):
        # parse_glm keeps the last level it read, so cut the count to the first one
        d = bytearray(read_bytes(path))
        struct.pack_into("<i", d, 8 + 128 + 8, 1)
        g = parse_glm(bytes(d))
        self.anim_name = g.anim_name
        self.parts = {}
        for s in g.surfaces.values():
            if not s.verts:
                continue
            pos = np.array([v[1] + (1.0,) for v in s.verts])
            bone = np.zeros((len(s.verts), 4), int)
            wt = np.zeros((len(s.verts), 4))
            for i, v in enumerate(s.verts):
                for k, w in enumerate(vert_weights(v[2], v[3])):
                    bone[i, k] = s.bone_refs[vert_bone_ref(v[2], k)]
                    wt[i, k] = w
            self.parts[s.name] = dict(pos=pos, bone=bone, wt=wt, tris=np.array(s.tris, int),
                                      uv=np.array([v[4] for v in s.verts]), shader=s.shader)

    def skin(self, name, world):
        p = self.parts[name]
        return np.einsum("vk,vkij,vj->vi", p["wt"], world[p["bone"]], p["pos"])[:, :3]

    def tag(self, name, world):
        """Attach point as the engine builds it (G2_ProcessSurfaceBolt)."""
        v = self.skin(name, world)
        side = [v[1] - v[0], v[2] - v[1], v[0] - v[2]]
        a1 = unit(side[TRI_SHORT])
        a0 = unit(side[TRI_LONG])
        a2 = unit(np.cross(side[TRI_LONG], side[TRI_SHORT]))
        a0 = unit(a0 - np.dot(a0, a1) * a1)
        return rigid(np.stack([a1, a0, -a2], 1), v[TRI_ORIGIN])


def read_cfg(path):
    """animation.cfg as {name: (first, count, loop, fps)}."""
    out = {}
    for line in read_bytes(path).decode("latin-1").splitlines():
        m = re.match(r"\s*([A-Z]\w+)\s+(\d+)\s+(\d+)\s+(-?\d+)\s+(-?[\d.]+)", line)
        if m:
            out[m[1]] = (int(m[2]), int(m[3]), int(m[4]), float(m[5]))
    return out
