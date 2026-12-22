"""Contact sheets of a model, plus a part-shape profiler.

  python viz.py render model.io out.png [az,el ...]      -> contact sheet of views (.io, .ldr or .mpd)
  python viz.py profile 15068 11477 ...                  -> bounds + top-height maps
"""
import sys

import numpy as np

from find_server import server

GEO = server._lib_geo


def render_sheet(model, out, views, W=620, H=720, cols=None):
    """Views (azimuth, elevation) of a .io, .ldr or .mpd file in one picture, drawn by the MCP server's renderer."""
    m = server.Model.load(str(model))
    for ref, n in server.missing_geometry(m).items():
        print(f"!! no geometry for {n} x {ref}")
    server.render_views(m, views, W, H, columns=cols or min(len(views), 4)).save(out)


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
