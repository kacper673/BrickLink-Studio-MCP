"""Depth-buffered renderer with part outlines. Pure numpy; knows nothing about LDraw files or Studio.

Coordinates are LDraw's: x right, y DOWN, z towards the back when looking at the front.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

BACKGROUND = 243.0
LIGHT = np.array([0.45, -0.75, -0.5]) / np.linalg.norm([0.45, -0.75, -0.5])


def _rasterize(xy: np.ndarray, z: np.ndarray, zbuf: np.ndarray) -> np.ndarray:
    """Draw triangles (n, 3, 2) with depths (n, 3) into zbuf (h, w), which is updated.

    Returns the index of the triangle visible in each pixel, -1 where nothing was drawn. Every triangle is
    split into the pixel rows it covers and every row into pixels, so no work is spent outside the triangles.
    """
    h, w = zbuf.shape
    zflat = zbuf.ravel()  # a view: writes go to zbuf
    owner = np.full(h * w, -1, dtype=np.int64)
    ab, ac = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    area = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    y0 = np.maximum(np.ceil(xy[:, :, 1].min(axis=1) - 0.5), 0)
    y1 = np.minimum(np.floor(xy[:, :, 1].max(axis=1) - 0.5), h - 1)
    ids = np.nonzero((np.abs(area) > 1e-9) & (y1 >= y0))[0]
    ids = ids[np.argsort(z[ids].min(axis=1), kind="stable")]  # near ones first, so that most pixels fail early
    if not len(ids):
        return owner.reshape(h, w)
    xy, z, area, ab, ac = xy[ids], z[ids], area[ids], ab[ids], ac[ids]
    # depth is linear on the screen: z = z_a + gx * (x - x_a) + gy * (y - y_a)
    zb, zc = z[:, 1] - z[:, 0], z[:, 2] - z[:, 0]
    gx = (zb * ac[:, 1] - zc * ab[:, 1]) / area
    gy = (zc * ab[:, 0] - zb * ac[:, 0]) / area
    zmin, zmax = z.min(axis=1), z.max(axis=1)

    rows = (y1[ids] - y0[ids] + 1).astype(np.int64)
    tri = np.repeat(np.arange(len(ids)), rows)
    row = y0[ids][tri] + np.arange(len(tri)) - np.repeat(np.cumsum(rows) - rows, rows)
    yc = row + 0.5
    left, right = np.full(len(tri), np.inf), np.full(len(tri), -np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = xy[tri, i], xy[tri, j]
        dy = b[:, 1] - a[:, 1]
        crosses = (np.minimum(a[:, 1], b[:, 1]) <= yc) & (np.maximum(a[:, 1], b[:, 1]) >= yc) & (dy != 0)
        x = a[:, 0] + (yc - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(crosses, dy, 1)
        left = np.where(crosses, np.minimum(left, x), left)
        right = np.where(crosses, np.maximum(right, x), right)
    # the margin closes hairline gaps between neighbouring triangles
    x0, x1 = np.maximum(np.ceil(left - 0.5 - 1e-3), 0), np.minimum(np.floor(right - 0.5 + 1e-3), w - 1)
    keep = x1 >= x0
    tri, row, x0 = tri[keep], row[keep].astype(np.int64), x0[keep].astype(np.int64)
    width = x1[keep].astype(np.int64) - x0 + 1
    ends = np.cumsum(width)
    start = 0
    while start < len(tri):
        stop = max(start + 1, int(np.searchsorted(ends, (ends[start - 1] if start else 0) + 500_000)))
        n = width[start:stop]
        k = np.repeat(np.arange(start, stop), n)
        col = x0[k] + np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)
        t = tri[k]
        depth = z[t, 0] + gx[t] * (col + 0.5 - xy[t, 0, 0]) + gy[t] * (row[k] + 0.5 - xy[t, 0, 1])
        depth = np.clip(depth, zmin[t], zmax[t]).astype(zflat.dtype)
        pixel = row[k] * w + col
        near = depth < zflat[pixel]
        pixel, depth, t = pixel[near], depth[near], t[near]
        np.minimum.at(zflat, pixel, depth)
        visible = depth == zflat[pixel]
        owner[pixel[visible]] = ids[t[visible]]
        start = stop
    return owner.reshape(h, w)


def _paint(owner: np.ndarray, zbuf: np.ndarray, normals: np.ndarray, colors: np.ndarray, part: np.ndarray,
           scale: float) -> np.ndarray:
    """Colours of the drawn pixels (h, w, 3), with outlines at part boundaries, creases and depth jumps."""
    hit = owner >= 0
    img = np.full((*owner.shape, 3), BACKGROUND, dtype=np.float32)
    img[hit] = colors[owner[hit]]
    ids = np.where(hit, part[np.maximum(owner, 0)], -1)
    n = np.zeros((*owner.shape, 3), dtype=np.float32)
    n[hit] = normals[owner[hit]]
    z = np.where(hit, zbuf, 0)
    detail = scale > 0.7  # pixels per LDU; below this, outlines inside a part would turn it black
    edge = np.zeros(owner.shape, dtype=bool)
    for a, b in ((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1], np.s_[1:])):
        both = hit[a] & hit[b]
        line = ids[a] != ids[b]
        if detail:
            crease = (n[a] * n[b]).sum(axis=2) < 0.55
            jump = np.abs(z[a] - z[b]) > 6
            line = line | (both & (crease | jump))
        edge[a] |= line
    # dark outlines, except on dark parts, where they would not show
    dark = img.max(axis=2) < 70
    img[edge & ~dark] *= 0.22 if detail else 0.45
    img[edge & dark] = img[edge & dark] * 0.5 + 55
    return img


def draw(tris: np.ndarray, colors: np.ndarray, alpha: np.ndarray, part: np.ndarray, azimuth: float, elevation: float,
         width: int, height: int, supersample: int = 2) -> Image.Image:
    """Picture of triangles (n, 3, 3) with RGB colours (n, 3) and alpha (n,), 0-255, fitted to the frame.

    'part' (n,) numbers the parts for the outlines. azimuth turns the camera around the vertical axis (0 = front,
    looking along +z; 90 = from the +x side); elevation is degrees above the horizon.
    """
    w, h = width * supersample, height * supersample
    img = np.full((h, w, 3), BACKGROUND, dtype=np.float32)
    if len(tris):
        az, el = math.radians(azimuth), math.radians(elevation)
        forward = np.array([-math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])
        right = np.array([math.cos(az), 0.0, math.sin(az)])
        down = np.cross(forward, right)
        view = tris @ np.stack([right, down, forward]).T.astype(np.float32)
        lo, hi = view[:, :, :2].min(axis=(0, 1)), view[:, :, :2].max(axis=(0, 1))
        span = np.maximum(hi - lo, 1e-3)
        scale = min(w * 0.94 / span[0], h * 0.94 / span[1])
        xy = (view[:, :, :2] - (lo + hi) / 2) * np.float32(scale) + np.array([w, h], dtype=np.float32) / 2
        # triangles that miss every pixel centre are most of a detailed model: drop them right away
        keep = (np.ceil(xy.min(axis=1) - 0.501) <= np.floor(xy.max(axis=1) - 0.499)).all(axis=1)
        tris, colors, alpha, part, view, xy = (a[keep] for a in (tris, colors, alpha, part, view, xy))
        xy = xy.astype(np.float64)
        normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]).astype(np.float64)
        normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-9)[:, None]
        normal[normal @ forward > 0] *= -1  # LDraw parts do not all have a reliable winding: light both sides
        shade = 0.50 + 0.38 * np.clip(normal @ LIGHT, 0, 1) + 0.22 * np.clip(-(normal @ forward), 0, 1)
        colors = np.minimum(colors * shade[:, None], 255)

        def layer(chosen: np.ndarray, zbuf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            owner = _rasterize(xy[chosen], view[chosen, :, 2], zbuf)
            owner = np.where(owner >= 0, chosen[np.maximum(owner, 0)] if len(chosen) else -1, -1)
            return owner, _paint(owner, zbuf, normal, colors, part, scale)

        zbuf = np.full((h, w), np.inf)
        _, img = layer(np.nonzero(alpha >= 255)[0], zbuf)
        clear = np.nonzero(alpha < 255)[0]
        if len(clear):  # only the nearest transparent surface tints what is behind it
            owner, front = layer(clear, zbuf)
            hit = owner >= 0
            a = (alpha[owner[hit]] / 255.0)[:, None]
            img[hit] = img[hit] * (1 - a) + front[hit] * a
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    return out.resize((width, height), Image.BOX) if supersample > 1 else out
