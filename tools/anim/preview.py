"""Small software renderer for clip previews (no GPU, no game needed)."""
import numpy as np
from PIL import Image, ImageDraw

LIGHT = np.array([0.45, 0.35, 0.82])


def camera(yaw, pitch=8.0):
    """Rows: screen right, screen up, towards the viewer. Yaw 0 looks at the front."""
    y, p = np.radians(yaw), np.radians(pitch)
    view = np.array([np.cos(y) * np.cos(p), np.sin(y) * np.cos(p), np.sin(p)])
    right = np.array([-np.sin(y), np.cos(y), 0])
    return np.stack([right, np.cross(view, right), view])


def draw(meshes, yaw, size=(420, 560), centre=(0, 0, 34), height=76, pitch=8.0, marks=()):
    """meshes: list of (verts, tris, rgb). marks: list of (point, rgb)."""
    w, h = size
    cam, scale = camera(yaw, pitch), h / height
    img = np.full((h, w, 3), 38.0)
    img[:, :, 2] = 46
    zbuf = np.full((h, w), -1e9)
    light = cam.T @ LIGHT / np.linalg.norm(LIGHT)
    for verts, tris, rgb in meshes:
        v = (verts - centre) @ cam.T
        sx, sy = w / 2 + v[:, 0] * scale, h / 2 - v[:, 1] * scale
        n = np.cross(verts[tris[:, 1]] - verts[tris[:, 0]], verts[tris[:, 2]] - verts[tris[:, 0]])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        shade = 0.35 + 0.65 * np.abs(n @ light)
        for t, sh in zip(tris, shade):
            x, y, z = sx[t], sy[t], v[t, 2]
            x0, x1 = max(int(x.min()), 0), min(int(x.max()) + 1, w - 1)
            y0, y1 = max(int(y.min()), 0), min(int(y.max()) + 1, h - 1)
            if x0 > x1 or y0 > y1:
                continue
            d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(d) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / d
            b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / d
            c = 1 - a - b
            depth = a * z[0] + b * z[1] + c * z[2]
            zb = zbuf[y0:y1 + 1, x0:x1 + 1]
            hit = (a >= -.001) & (b >= -.001) & (c >= -.001) & (depth > zb)
            zb[hit] = depth[hit]
            img[y0:y1 + 1, x0:x1 + 1][hit] = np.asarray(rgb) * sh
    out = Image.fromarray(img.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(out)
    for p, rgb in marks:
        q = cam @ (np.asarray(p) - centre)
        x, y = w / 2 + q[0] * scale, h / 2 - q[1] * scale
        d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=rgb, width=2)
    return out


def sheet(rows, labels=()):
    """Grid of pictures, one list per row."""
    w, h = rows[0][0].size
    out = Image.new("RGB", (w * max(len(r) for r in rows), h * len(rows)))
    d = ImageDraw.Draw(out)
    for j, r in enumerate(rows):
        for i, im in enumerate(r):
            out.paste(im, (i * w, j * h))
        if j < len(labels):
            d.text((8, j * h + 6), labels[j], fill=(255, 255, 255))
    return out
