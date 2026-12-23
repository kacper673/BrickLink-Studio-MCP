"""Buildability check: does every part hold on to the model, and does anything collide?

    python check.py model.ldr [--all]          (.ldr, .mpd and .io files)

or from a build script:  from check import check, report;  report(check(model))

Connections and collisions come from the MCP server (the same as check_connections and check_collisions), which tests
the real part shapes. On top of that this lists

  open steps    11477, 15068, 50950 ... are stepped underneath: the thick half needs one plate more under it
  one stud      parts larger than 1x1 held by a single stud (they rotate)
  colours       parts that do not exist in their colour (the same as check_colors); does not change the result

Hinges, clips, bars, balls, pins, axles and wheels count as linked when they meet; look at those joints yourself.
"""
import sys
from collections import Counter
from pathlib import Path

import numpy as np

import lego
from lego import server


class _Flat:
    """A lego.Model with the two things the server's checks need from a model."""
    custom = {}

    def __init__(self, model):
        self.items = [(c, np.asarray(p, dtype=float), M, part + ".dat", n)
                      for n, (c, p, M, part) in enumerate(model.parts, 1)]

    def flat(self, sub=None):
        return iter(self.items)


def _raised_undersides(geo, ref, cache={}):
    """Points, one per stud, on the raised part of a curved slope's stepped underside."""
    key = id(geo), server.norm_ref(ref)
    if key not in cache:
        text = (geo._text(key[1]) or "").split("\n", 1)[0].lower()
        out = []
        if "slope" in text and "curved" in text:
            t = geo.tris(ref, True)[0].astype(float)
            flat = t[np.ptp(t[:, :, 1], axis=1) < 0.3]
            lo, hi = geo.bounds(ref, False)
            for y in np.arange(hi[1] - 8, lo[1] + 3, -8):
                pts = flat[np.abs(flat[:, :, 1].mean(axis=1) - y) < 0.6].reshape(-1, 3)
                if len(pts) and np.ptp(pts[:, [0, 2]], axis=0).min() > 11:
                    a, b = pts.min(axis=0), pts.max(axis=0)
                    grid = [np.linspace(a[k], b[k], 2 * max(1, round((b[k] - a[k]) / 20)) + 1)[1::2] for k in (0, 2)]
                    out.append([np.array([x, y, z]) for x in grid[0] for z in grid[1]])
        cache[key] = out[0] if out else []  # the first step decides; higher ones follow it
    return cache[key]


def _studs_in(geo, con, i, j, cache):
    """How many studs of part i does part j hold?"""
    _, pos, rot, ref, _ = con.parts[i]
    _, jpos, jrot, jref, _ = con.parts[j]
    studs, inv = geo.connectors(ref)[0], np.linalg.pinv(jrot)
    base, axis = studs[:, 0] @ rot.T + pos, studs[:, 1] @ rot.T
    tip = base + 2 * axis
    near = ((tip > con.lo[j]) & (tip < con.hi[j])).all(axis=1)
    local = np.stack([(base - jpos) @ inv.T, axis @ inv.T], axis=1)[near]
    return sum(bool(server.stud_contacts(geo.tris(jref)[0], s[None], cache.setdefault(jref, {}))[0]) for s in local)


def check(model, tol=server.COLLISION_TOLERANCE):
    """model: a lego.Model or a path.  Returns a dict of findings; part indices follow build order."""
    m = _Flat(model) if isinstance(model, lego.Model) else server.Model.load(str(model))
    geo = server.geo_for(m)
    con = server.Connections(m)
    parts = con.parts
    groups = con.groups()
    hits = server.collisions(geo, [p[1:4] for p in parts], tol)

    grip, cache = [0] * len(parts), {}
    for i, j in con.stud_links:
        n = _studs_in(geo, con, i, j, cache)
        grip[i] += n
        grip[j] += n
    jointed = {i for pair in con.joint_links for i in pair}
    weak = []
    for i, (_, _, _, ref, _) in enumerate(parts):
        lo, hi = geo.bounds(ref, False) or geo.bounds(ref)
        if grip[i] == 1 and i not in jointed and np.ptp(np.array([lo, hi]), axis=0)[[0, 2]].max() > 21:
            weak.append(i)

    steps = []
    for i, (_, pos, rot, ref, _) in enumerate(parts):
        below = [rot @ (c + [0, 2, 0]) + pos for c in _raised_undersides(geo, ref)]
        if below and not any(((con.lo[j] < p) & (con.hi[j] > p)).all() for p in below for j in con._near(p - 1, p + 1, i)):
            steps.append(i)
    return {
        "items": parts, "lo": con.lo, "hi": con.hi, "parts": len(parts),
        "connections": len(con.stud_links), "joints": con.joint_links,
        "floating": groups[1:], "stud_clashes": con.blocked,
        "overlaps": [(i, j, round(float(d), 1)) for i, j, d, _ in sorted(hits, key=lambda h: -h[2])],
        "colors": server.color_problems(Counter((server.norm_ref(p[3]), int(p[0])) for p in parts))[0],
        "one_stud": weak, "open_steps": steps, "missing": sorted(server.missing_geometry(m)),
    }


def ok(r):
    return not (r["floating"] or r["stud_clashes"] or r["overlaps"] or r["missing"])


def report(r, limit=12):
    def tag(i):
        c = (r["lo"][i] + r["hi"][i]) / 2
        color, _, _, ref, _ = r["items"][i]
        return f"#{i} {ref[:-4]} col {color} at x{c[0]/20:+.1f} Y{-c[1]/8:.0f}pl z{c[2]/20:+.1f}"

    print(f"{r['parts']} parts, {r['connections']} stud connections, {len(r['joints'])} assumed joints")
    if r["missing"]:
        print("NOT IN LIBRARY:", ", ".join(r["missing"]))
    print(f"floating groups: {len(r['floating'])}")
    for g in r["floating"][:limit]:
        print("   ", len(g), "part(s):", "; ".join(tag(i) for i in g[:4]), "..." if len(g) > 4 else "")
    for key, title in (("stud_clashes", "stud clashes"), ("overlaps", "overlaps")):
        print(f"{title}: {len(r[key])}")
        for p in r[key][:limit]:
            print("    " + "  x  ".join(tag(i) for i in p[:2]) + (f"  {p[2]} LDU" if len(p) > 2 else ""))
    for key, title in (("open_steps", "open steps (curved slope whose thick half has a gap under it)"),
                       ("one_stud", "held by one stud")):
        print(f"{title}: {len(r[key])}")
        for i in r[key][:limit]:
            print("   ", tag(i))
    print(f"not made in this colour: {len(r['colors'])}")
    for c in r["colors"][:limit]:
        near = ", ".join(f"{n['name']} ({n['color']})" for n in c["closest_colors"])
        print(f"    {c['quantity']}x {c['part'][:-4]} in {c['color_name']}" + (f"; closest: {near}" if near else ""))
    print("RESULT:", "buildable as far as this check can see" if ok(r) else "NEEDS FIXING")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--all"]
    if len(args) != 1 or not Path(args[0]).exists():
        sys.exit(__doc__)
    res = check(args[0])
    report(res, 10 ** 6 if "--all" in sys.argv else 12)
    sys.exit(0 if ok(res) else 1)
