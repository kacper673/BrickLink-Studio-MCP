"""Depth-buffered renderer with part outlines, plus a part-shape profiler.

  python viz.py render model.ldr out.png [az,el ...]     -> contact sheet of views
  python viz.py profile 15068 11477 ...                  -> bounds + top-height maps
"""
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # repo root, where server.py lives
import server  # noqa: E402

GEO = server._lib_geo


def read_ldr(path):
    """Placements of an .ldr, .mpd or .io file with submodels expanded."""
    return [(c, np.asarray(p, dtype=float), np.asarray(r, dtype=float), ref)
            for c, p, r, ref, _ in server.Model.load(str(path)).flat()]


def gather(placements, studs=True):
    vs, cs, ids = [], [], []
    for pid, (color, pos, rot, ref) in enumerate(placements):
        v, c = GEO.tris(ref, studs)
        if not len(v):
            print("!! no geometry for", ref)
            continue
        vs.append(v @ rot.T.astype(np.float32) + pos.astype(np.float32))
        cs.append(np.where(c == 16, color, c))
        ids.append(np.full(len(v), pid))
    return np.concatenate(vs), np.concatenate(cs), np.concatenate(ids)


def raster(P, depth, W, H):
    """P: (N,3,2) pixel coords, depth: (N,3). Returns zbuf, tri-index buffer."""
    zbuf = np.full(W * H, np.inf, dtype=np.float32)
    tbuf = np.full(W * H, -1, dtype=np.int64)
    lo = np.floor(P.min(axis=1)).astype(np.int64)
    hi = np.ceil(P.max(axis=1)).astype(np.int64)
    size = (hi - lo).max(axis=1)
    idx_all = np.arange(len(P))
    P = P.astype(np.float32)
    depth = depth.astype(np.float32)
    remaining = np.ones(len(P), dtype=bool)
    for K2 in (2, 3, 4, 6, 8, 12, 16, 24, 32, 64, 128, 256, 1024):
        if not remaining.any():
            break
        sel = remaining & (size <= K2)
        remaining &= ~sel
        ids = idx_all[sel]
        if not len(ids):
            continue
        gy, gx = np.meshgrid(np.arange(K2), np.arange(K2), indexing="ij")
        gx = (gx.ravel()[None, :] + 0.5).astype(np.float32)
        gy = (gy.ravel()[None, :] + 0.5).astype(np.float32)
        chunk = max(1, 1_000_000 // (K2 * K2))
        for s in range(0, len(ids), chunk):
            ii = ids[s:s + chunk]
            p = P[ii]
            x0 = lo[ii, 0][:, None].astype(np.float32)
            y0 = lo[ii, 1][:, None].astype(np.float32)
            px = x0 + gx
            py = y0 + gy
            ax, ay = p[:, 0, 0][:, None], p[:, 0, 1][:, None]
            bx, by = p[:, 1, 0][:, None], p[:, 1, 1][:, None]
            cx, cy = p[:, 2, 0][:, None], p[:, 2, 1][:, None]
            area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            ok = np.abs(area) > 1e-9
            area = np.where(ok, area, 1)
            w0 = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area
            w1 = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area
            w2 = 1 - w0 - w1
            inside = ok & (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            ix = (px - 0.5).astype(np.int64)
            iy = (py - 0.5).astype(np.int64)
            inside &= (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
            d = depth[ii]
            z = w0 * d[:, 0][:, None] + w1 * d[:, 1][:, None] + w2 * d[:, 2][:, None]
            pix = (iy * W + ix)[inside]
            zz = z[inside].astype(np.float32)
            tt = np.broadcast_to(ii[:, None], inside.shape)[inside]
            order = np.lexsort((zz, pix))
            pix, zz, tt = pix[order], zz[order], tt[order]
            first = np.ones(len(pix), dtype=bool)
            first[1:] = pix[1:] != pix[:-1]
            pix, zz, tt = pix[first], zz[first], tt[first]
            better = zz < zbuf[pix]
            zbuf[pix[better]] = zz[better]
            tbuf[pix[better]] = tt[better]
    return zbuf.reshape(H, W), tbuf.reshape(H, W)


def render_view(V, C, PID, az, el, W, H, ss=1, bounds=None):
    W2, H2 = W * ss, H * ss
    a, e = math.radians(az), math.radians(el)
    fwd = np.array([-math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    right = np.array([math.cos(a), 0.0, math.sin(a)])
    up = np.cross(right, fwd)
    M = np.stack([right, -up, fwd]).astype(np.float32)
    S = V @ M.T
    xy = S[:, :, :2].reshape(-1, 2)
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    scale = min(W2 * 0.94 / (hi[0] - lo[0]), H2 * 0.94 / (hi[1] - lo[1]))
    off = np.array([W2, H2]) / 2 - (lo + hi) / 2 * scale
    # split large triangles so every one fits a small sample grid
    Q = np.concatenate([S[:, :, :2] * scale + off, S[:, :, 2:3]], axis=2)
    src = np.arange(len(Q))
    for _ in range(10):
        ext = (Q[:, :, :2].max(axis=1) - Q[:, :, :2].min(axis=1)).max(axis=1)
        big = ext > 14
        if not big.any():
            break
        Bq = Q[big]
        m01, m12, m20 = (Bq[:, 0] + Bq[:, 1]) / 2, (Bq[:, 1] + Bq[:, 2]) / 2, (Bq[:, 2] + Bq[:, 0]) / 2
        kids = np.concatenate([np.stack([Bq[:, 0], m01, m20], 1), np.stack([m01, Bq[:, 1], m12], 1),
                               np.stack([m20, m12, Bq[:, 2]], 1), np.stack([m01, m12, m20], 1)])
        Q = np.concatenate([Q[~big], kids])
        src = np.concatenate([src[~big], np.tile(src[big], 4)])
    zbuf, tbuf = raster(Q[:, :, :2], Q[:, :, 2], W2, H2)
    tbuf = np.where(tbuf >= 0, src[np.maximum(tbuf, 0)], -1)
    n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    ln = np.linalg.norm(n, axis=1)
    n = n / np.maximum(ln, 1e-9)[:, None]
    n = np.where(((n @ fwd) > 0)[:, None], -n, n)
    light = np.array([0.45, -0.75, -0.5])
    light /= np.linalg.norm(light)
    shade = 0.50 + 0.38 * np.clip(n @ light, 0, 1) + 0.22 * np.clip(-(n @ fwd), 0, 1)
    img = np.full((H2, W2, 3), 243, dtype=np.float32)
    hit = tbuf >= 0
    t = tbuf[hit]
    cols = {int(c): server.color_rgba(int(c))[:3] for c in np.unique(C)}
    rgb = np.array([cols[int(c)] for c in C[t]], dtype=np.float32) * shade[t][:, None]
    img[hit] = rgb
    # outlines: part boundaries, creases, depth jumps
    pid = np.where(hit, PID[np.maximum(tbuf, 0)], -1)
    nb = np.zeros((H2, W2, 3), dtype=np.float32)
    nb[hit] = n[t]
    edge = np.zeros((H2, W2), dtype=bool)
    for dy, dx in ((0, 1), (1, 0)):
        a_ = (slice(0, H2 - dy), slice(0, W2 - dx))
        b_ = (slice(dy, H2), slice(dx, W2))
        diff = pid[a_] != pid[b_]
        crease = (np.sum(nb[a_] * nb[b_], axis=2) < 0.55) & hit[a_] & hit[b_]
        zf = np.where(hit, zbuf, 0)
        zj = (np.abs(zf[a_] - zf[b_]) > 6) & hit[a_] & hit[b_]
        edge[a_] |= diff | crease | zj
    dark = img.max(axis=2) < 60  # black parts get light outlines, otherwise they are one blob
    img[edge & ~dark] *= 0.22
    img[edge & dark] = img[edge & dark] * 0.5 + 75
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
    return im


def render_sheet(ldr, out, views, W=620, H=720, cols=None, studs=True):
    V, C, PID = gather(read_ldr(ldr), studs)
    cols = cols or min(len(views), 4)
    rows = (len(views) + cols - 1) // cols
    sheet = Image.new("RGB", (W * cols, H * rows), (243, 243, 243))
    with ThreadPoolExecutor(4) as pool:  # numpy releases the GIL in the heavy parts
        ims = list(pool.map(lambda v: render_view(V, C, PID, *v, W, H), views))
    for k, im in enumerate(ims):
        sheet.paste(im, ((k % cols) * W, (k // cols) * H))
    sheet.save(out)


def profile(part):
    part = part if part.endswith(".dat") else part + ".dat"
    v, _ = GEO.tris(part, False)
    if not len(v):
        print(part, "NOT FOUND")
        return
    vs, _ = GEO.tris(part, True)
    pts = v.reshape(-1, 3)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    desc = server._parts_by_ldraw.get(server.norm_ref(part), {}).get("description", "") if hasattr(server, "_parts_by_ldraw") else ""
    try:
        desc = server.get_part_info(part)["description"]
    except Exception:
        pass
    print(f"== {part}  {desc}")
    print(f"   body x[{lo[0]:g},{hi[0]:g}] y[{lo[1]:g},{hi[1]:g}] z[{lo[2]:g},{hi[2]:g}]")
    sp = vs.reshape(-1, 3)
    print(f"   with studs y[{sp[:,1].min():g},{sp[:,1].max():g}] x[{sp[:,0].min():g},{sp[:,0].max():g}] z[{sp[:,2].min():g},{sp[:,2].max():g}]")
    xs = np.arange(lo[0] + 5, hi[0], 10)
    zs = np.arange(lo[2] + 5, hi[2], 10)
    a, b, c = v[:, 0], v[:, 1], v[:, 2]
    print("   top height above part bottom (rows: z from min to max, cols: x from min to max); '.'=empty")
    for z in zs:
        row = []
        for x in xs:
            d = (b[:, 0] - a[:, 0]) * (c[:, 2] - a[:, 2]) - (b[:, 2] - a[:, 2]) * (c[:, 0] - a[:, 0])
            ok = np.abs(d) > 1e-9
            dd = np.where(ok, d, 1)
            w0 = ((b[:, 0] - x) * (c[:, 2] - z) - (b[:, 2] - z) * (c[:, 0] - x)) / dd
            w1 = ((c[:, 0] - x) * (a[:, 2] - z) - (c[:, 2] - z) * (a[:, 0] - x)) / dd
            w2 = 1 - w0 - w1
            ins = ok & (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if ins.any():
                y = w0[ins] * a[ins, 1] + w1[ins] * b[ins, 1] + w2[ins] * c[ins, 1]
                row.append(f"{hi[1] - y.min():3.0f}")
            else:
                row.append("  .")
        print(f"   z={z:5g} |" + " ".join(row))


if __name__ == "__main__":
    if sys.argv[1] == "profile":
        for p in sys.argv[2:]:
            profile(p)
    else:
        views = [tuple(float(x) for x in a.split(",")) for a in sys.argv[4:]] or [(0, 8), (32, 15), (90, 8), (150, 15)]
        render_sheet(sys.argv[2], sys.argv[3], views)
