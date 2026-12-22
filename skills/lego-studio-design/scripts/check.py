"""Buildability check: does every part actually hold on to the model, and does anything collide?

    python check.py model.ldr [--all]          (.ldr, .mpd and .io files)

or from a build script:  from check import check, report;  report(check(model))

What it reports
  floating      groups of parts that are not attached to the main body by a stud or a joint
  stud clashes  a stud pushed into a plate, brick or tile that is not seated on it
  overlaps      two box-shaped bodies in the same space (oriented boxes, so tilted modules are fine)
  off grid      studs touching a part's underside but not lined up with its sockets
  open steps    11477, 15068, 50950 ... are stepped underneath: the thick half needs one plate more under it
  one stud      parts larger than 1x1 held by a single stud (they rotate)
  maybe         overlaps involving slopes, arches, wedges...: their boxes are bigger than the part, look at them

How a connection is recognised: a stud's base lies in the plane of another part's underside, points into it,
is on that part's 10 LDU sub-grid and inside the outline of the underside.  Hinges, clips, bars, balls, pins,
axles and wheels are linked when their boxes touch; that is an assumption, so look at those joints yourself.
"""
import re
import sys
from pathlib import Path

import numpy as np

import lego
from lego import CORNERS, GEO, server

# exposed studs only; the tubes under bricks (stud3, stud4, stud12 ...) and duplo studs are left out
_STUD = re.compile(r"^(?:.*/)?stu(?:d|d2|d2a|da|d6|d6a|d9|d10|d13|d15|d17|d17a|d19[a-d]|d26|del|dp01|dx|2|22|22a|2a|210|215)"
                   r"(?:-logo\d*)?\.dat$")
_JOINT = re.compile(r"hinge|\bclip|\bbar\b|\bball\b|socket|technic|\bpin\b|axle|wheel|tyre|turntable|handle|"
                    r"minifig|joint|\btap\b|lever|antenna", re.I)
_BOX = re.compile(r"^[~=_]*\s*(plate|tile|brick|bracket)\s+\d", re.I)
_NOT_BOX = re.compile(r"round|corner|curved|wing|wedge|arch|slope|cut|facet|dome|macaroni|rounded|"
                      r"without|angled|heart|petal|tooth|triangular|diagonal|hole|w/ bow", re.I)
_CORNER_PLATES = {"2420"}
_BRACKETS = {"99780", "99781", "44728", "99207", "2436", "36840", "36841", "73825", "79389"}


class Shape:
    """Studs, underside and boxes of one part, in its own coordinates."""

    def __init__(self, geo, ref):
        self.ref = ref
        self.id = re.sub(r"\.dat$", "", ref.lower())
        text = geo._text(server.norm_ref(ref)) or ""
        self.desc = text.splitlines()[0][2:].strip() if text else "?"
        v = geo.tris(ref, False)[0].reshape(-1, 3).astype(float)
        if not len(v):  # a part that is nothing but a stud primitive, or missing from the library
            v = geo.tris(ref, True)[0].reshape(-1, 3).astype(float)
        self.missing = not len(v)
        if self.missing:
            v = np.zeros((1, 3))
        self.lo, self.hi = v.min(axis=0), v.max(axis=0)
        self.joint = bool(_JOINT.search(self.desc))
        self.studs = _studs(geo, ref)
        seat = lego.SEAT.get(self.id) or lego.NOMINAL.get(self.id)
        slo, shi = (np.array(b, dtype=float) for b in seat) if seat else (self.lo, self.hi)
        self.under_y = shi[1]
        self.seat = slo, shi
        self.under = _undersides(geo, ref, self.lo[1], self.under_y, (slo, shi) if self.id in lego.SEAT else None)
        self.boxy = (bool(_BOX.match(self.desc)) and not _NOT_BOX.search(self.desc)
                     and not self.joint) or self.id in _CORNER_PLATES or self.id == "99206"
        if self.id in _BRACKETS:
            z = self.lo[2]
            self.boxes = [(slo, shi), (np.array([self.lo[0], self.lo[1], z]), np.array([self.hi[0], self.hi[1], z + 4]))]
            self.boxy = True
        elif self.id in _CORNER_PLATES:
            self.boxes = [(np.array([-10.0, 0, -10]), np.array([30.0, 8, 10])),
                          (np.array([-10.0, 0, 10]), np.array([10.0, 8, 30]))]
        elif self.id == "99206":  # two plates thick at the back, one plate under the front step
            self.boxes = [(np.array([-20.0, 0, -10]), np.array([20.0, 16, 10])),
                          (np.array([-20.0, 8, 10]), np.array([20.0, 16, 30]))]
        elif self.id in lego.SEAT:
            self.boxes = [(slo, shi)]
        else:
            self.boxes = [(self.lo, self.hi)]


def _studs(geo, ref, depth=0, cache={}):
    """[(base point, direction)] of every exposed stud."""
    key = (id(geo), server.norm_ref(ref))
    if key in cache:
        return cache[key]
    out = []
    for ln in (geo._text(key[1]) or "").splitlines() if depth < 20 else ():
        t = ln.split()
        if len(t) < 15 or t[0] != "1":
            continue
        name = server.norm_ref(" ".join(t[14:]))
        try:
            n = [float(x) for x in t[2:14]]
        except ValueError:
            continue
        p, R = np.array(n[:3]), np.array(n[3:]).reshape(3, 3)
        if _STUD.match(name):
            d = R @ [0.0, -1.0, 0.0]
            out.append((p, d / (np.linalg.norm(d) or 1)))
        else:
            for q, d in _studs(geo, name, depth + 1):
                e = R @ d
                out.append((R @ q + p, e / (np.linalg.norm(e) or 1)))
    cache[key] = out
    return out


def _undersides(geo, ref, top, bottom, clip):
    """[(y, outline)] of the planes that can sit on studs.

    Many curved slopes are stepped underneath (the thick half starts a plate or two higher than the thin
    edge), so every horizontal plane a whole number of plates above the lowest one counts.
    """
    t = geo.tris(ref, True)[0].astype(float)  # studs included: round plates end in a tube primitive
    flat = t[np.ptp(t[:, :, 1], axis=1) < 0.3] if len(t) else t
    out = []
    y = bottom
    while y > top + 3:
        pts = flat[np.abs(flat[:, :, 1].mean(axis=1) - y) < 0.6].reshape(-1, 3)[:, [0, 2]]
        if not len(pts) and y == bottom and len(t):
            pts = t.reshape(-1, 3)
            pts = pts[np.abs(pts[:, 1] - y) < 0.6][:, [0, 2]]
        if clip is not None and len(pts):
            pts = pts[(pts >= clip[0][[0, 2]] - 0.1).all(axis=1) & (pts <= clip[1][[0, 2]] + 0.1).all(axis=1)]
        h = _hull(pts)
        if h is not None and np.ptp(h, axis=0).min() > 11:
            out.append((y, h))
        y -= 8
    return out


def _hull(pts):
    pts = sorted({(round(float(x), 1), round(float(y), 1)) for x, y in pts})
    if len(pts) < 3:
        return None

    def half(seq):
        h = []
        for p in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (p[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    h = half(pts) + half(reversed(pts))
    return np.array(h) if len(h) >= 3 else None


def _inside(h, p, margin):
    a, b = h, np.roll(h, -1, axis=0)
    e = b - a
    cr = e[:, 0] * (p[1] - a[:, 1]) - e[:, 1] * (p[0] - a[:, 0])
    return bool((cr >= margin * np.linalg.norm(e, axis=1)).all())


def _obb_overlap(a, b, tol):
    """Penetration depth of two oriented boxes (centre, half sizes, axes as columns); 0 when apart."""
    ca, ha, Ra = a
    cb, hb, Rb = b
    axes = np.vstack([Ra.T, Rb.T, np.cross(Ra.T[:, None], Rb.T[None]).reshape(-1, 3)])
    n = np.linalg.norm(axes, axis=1)
    axes = axes[n > 1e-3] / n[n > 1e-3][:, None]
    gap = np.abs(axes @ Ra) @ ha + np.abs(axes @ Rb) @ hb - np.abs(axes @ (cb - ca))
    m = gap.min()
    return m if m > tol else 0.0


def load(path):
    m = server.Model.load(str(path))
    return [(ref, np.asarray(p, dtype=float), np.asarray(r, dtype=float), c) for c, p, r, ref, _ in m.flat()], server.geo_for(m)


def check(model, tol=0.8):
    """model: a lego.Model or a path.  Returns a dict of findings; part indices follow build order."""
    if isinstance(model, lego.Model):
        items, geo = [(part + ".dat", p, M, c) for c, p, M, part in model.parts], GEO
    else:
        items, geo = load(model)
    shapes = {}
    for ref, *_ in items:
        if ref not in shapes:
            shapes[ref] = Shape(geo, ref)
    S = [shapes[it[0]] for it in items]
    n = len(items)
    pos, rot = np.array([it[1] for it in items]), np.array([it[2] for it in items])
    box = np.array([(s.lo + CORNERS * (s.hi - s.lo)) @ r.T + p for s, p, r in zip(S, pos, rot)])
    lo, hi = box.min(axis=1), box.max(axis=1)

    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    links, off, clash, planes = {}, [], [], {}
    for i in range(n):
        for k, (q, d) in enumerate(S[i].studs):
            base, dw = rot[i] @ q + pos[i], rot[i] @ d
            tip = base + 2 * dw
            for j in np.nonzero(np.all((lo <= tip + 1) & (hi >= tip - 1), axis=1))[0]:
                if j == i:
                    continue
                s = S[j]
                dl = rot[j].T @ dw
                b = rot[j].T @ (base - pos[j])
                if dl[1] < -0.995:
                    y = next((y for y, h in s.under if abs(b[1] - y) < 1.0 and _inside(h, b[[0, 2]], -1.0)), None)
                    if y is not None:
                        r = (b[[0, 2]] - s.seat[0][[0, 2]]) / 10
                        if s.boxy and np.abs(r - np.round(r)).max() > 0.12:
                            off.append((i, int(j)))
                        else:
                            links.setdefault((i, int(j)), []).append(k)
                            planes.setdefault(int(j), set()).add(y)
                            parent[find(i)] = find(int(j))
                        continue
                if s.boxy:
                    t = rot[j].T @ (tip - pos[j])
                    r = 5.0 * np.sqrt(np.clip(1 - dl ** 2, 0, 1)) + 1.4 * np.abs(dl)
                    if any(((t + r > bl + tol) & (t - r < bh - tol)).all() for bl, bh in s.boxes):
                        clash.append((i, int(j)))

    joints = []
    for i in range(n):
        near = np.nonzero(np.all((lo[i + 1:] <= hi[i] - 0.5) & (hi[i + 1:] >= lo[i] + 0.5), axis=1))[0] + i + 1
        for j in near:
            if S[i].joint or S[j].joint:
                if not (S[i].joint and S[j].joint):
                    other = S[j] if S[i].joint else S[i]
                    pin = S[i] if S[i].joint else S[j]
                    if not re.search(r"pin|axle|bar|ball", pin.desc, re.I) or other.boxy and not re.search("hole", other.desc, re.I):
                        continue
                if (i, int(j)) not in links and (int(j), i) not in links:
                    joints.append((i, int(j)))
                    parent[find(i)] = find(int(j))

    solid, maybe = [], []
    linked = {frozenset(p) for p in links} | {frozenset(p) for p in joints}
    obb = []
    for s, p, r in zip(S, pos, rot):
        obb.append([(r @ ((a + b) / 2) + p, (b - a) / 2, r) for a, b in s.boxes])
    for i in range(n):
        for j in np.nonzero(np.all((lo[i + 1:] < hi[i] - tol) & (hi[i + 1:] > lo[i] + tol), axis=1))[0] + i + 1:
            depth = max(_obb_overlap(a, b, tol) for a in obb[i] for b in obb[j])
            if depth:
                if S[i].boxy and S[j].boxy:
                    solid.append((i, int(j), round(float(depth), 1)))
                elif frozenset((i, int(j))) not in linked:
                    maybe.append((i, int(j), round(float(depth), 1)))

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    groups = sorted(groups.values(), key=len, reverse=True)
    grip = [0] * n
    for (i, j), ks in links.items():
        grip[i] += len(ks)
        grip[j] += len(ks)
    steps = [j for j, ys in planes.items() if len(S[j].under) > 1 and "curved" in S[j].desc.lower()
             and ys == {S[j].under[0][0]} and not _supported(j, S, pos, rot, lo, hi)]
    jointed = {i for p in joints for i in p}
    weak = [i for i in range(n) if grip[i] == 1 and i not in jointed
            and np.sort(S[i].seat[1][[0, 2]] - S[i].seat[0][[0, 2]])[-1] > 21]
    return {
        "items": items, "names": [s.desc for s in S], "lo": lo, "hi": hi,
        "parts": n, "connections": len(links), "joints": joints,
        "floating": groups[1:], "off_grid": sorted(set(off)), "stud_clashes": sorted(set(clash)),
        "overlaps": solid, "maybe": maybe, "one_stud": weak, "open_steps": steps,
        "missing": sorted({s.ref for s in S if s.missing}),
    }


def _supported(j, S, pos, rot, lo, hi):
    """Is there anything (a stud-less tile, say) right below the raised half of a stepped slope?"""
    y, h = S[j].under[1]
    p = rot[j] @ np.array([h[:, 0].mean(), y + 2, h[:, 1].mean()]) + pos[j]
    return any(i != j and ((lo[i] < p) & (hi[i] > p)).all() for i in range(len(S)))


def ok(r):
    return not (r["floating"] or r["stud_clashes"] or r["overlaps"] or r["off_grid"] or r["missing"])


def report(r, limit=12):
    def tag(i):
        c = (r["lo"][i] + r["hi"][i]) / 2
        return f"#{i} {r['items'][i][0][:-4]} col {r['items'][i][3]} at x{c[0]/20:+.1f} Y{-c[1]/8:.0f}pl z{c[2]/20:+.1f}"

    print(f"{r['parts']} parts, {r['connections']} stud connections, {len(r['joints'])} assumed joints")
    if r["missing"]:
        print("NOT IN LIBRARY:", ", ".join(r["missing"]))
    print(f"floating groups: {len(r['floating'])}")
    for g in r["floating"][:limit]:
        print("   ", len(g), "part(s):", "; ".join(tag(i) for i in g[:4]), "..." if len(g) > 4 else "")
    for key, title in (("stud_clashes", "stud clashes"), ("overlaps", "overlaps"), ("off_grid", "off-grid studs"),
                       ("maybe", "maybe (non-box shapes, check by eye)")):
        print(f"{title}: {len(r[key])}")
        for p in r[key][:limit]:
            print("    " + "  x  ".join(tag(i) for i in p[:2]) + (f"  {p[2]} LDU" if len(p) > 2 else ""))
    print(f"open steps (curved slope whose thick half has a 1-plate gap under it): {len(r['open_steps'])}")
    for i in r["open_steps"][:limit]:
        print("   ", tag(i))
    print(f"held by one stud: {len(r['one_stud'])}")
    for i in r["one_stud"][:limit]:
        print("   ", tag(i))
    print("RESULT:", "buildable as far as this check can see" if ok(r) else "NEEDS FIXING")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--all"]
    if len(args) != 1 or not Path(args[0]).exists():
        sys.exit(__doc__)
    res = check(args[0])
    report(res, 10 ** 6 if "--all" in sys.argv else 12)
    sys.exit(0 if ok(res) else 1)
