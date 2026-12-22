"""Small placement library for scripted LEGO models (LDraw output).

World coordinates are LDraw's (x right, y DOWN, z towards the back; the model's
front faces -z).  Use P(x, Y, z) to give points with Y measured UP in LDU.

A Frame is a building surface: origin O, in-plane axes U and V, and the outward
normal N that studs point along.  Parts are placed by the min corner of their
footprint in (u, v) studs and their base height w in plates above the surface,
so no part origin ever has to be worked out by hand.
"""
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # repo root, where server.py lives
import server  # noqa: E402

GEO = server._lib_geo
CORNERS = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], dtype=float)

# nominal footprints for parts whose mesh stops short of the stud grid
_W1 = ((-10, -16, -20), (10, 0, 20))
NOMINAL = {
    "5093": ((-20, -16, -20), (20, 0, 20)),
    "5095": ((-20, -16, -20), (20, 0, 20)),
    "29119": _W1, "29120": _W1, "61409": _W1,
    "32803": ((-20, 0, -10), (20, 16, 30)),
    "24201": ((-10, 0, -10), (10, 16, 30)),
    "85984": ((-20, -16, -10), (20, 0, 10)),
    "54200": ((-10, -16, -10), (10, 0, 10)),
    "24299": ((-20, 0, -20), (20, 8, 20)), "24307": ((-20, 0, -20), (20, 8, 20)),
    "51739": ((-40, 0, -20), (40, 8, 20)),
    "65426": ((-20, 0, -40), (20, 8, 40)), "65429": ((-20, 0, -40), (20, 8, 40)),
    "54383": ((-30, 0, -60), (30, 8, 60)), "54384": ((-30, 0, -60), (30, 8, 60)),
    "78443": ((-20, 0, -60), (20, 8, 60)), "78444": ((-20, 0, -60), (20, 8, 60)),
    "5414": ((-10, 0, -40), (10, 24, 40)), "5415": ((-10, 0, -40), (10, 24, 40)),
    "80177": ((-20, 0, -30), (20, 24, 30)), "80178": ((-20, 0, -30), (20, 24, 30)),
    "5091": ((-10, 0, -20), (10, 8, 20)), "5092": ((-10, 0, -20), (10, 8, 20)),
    "35787": ((-20, 0, -20), (20, 8, 20)),
    "6141": ((-10, 0, -10), (10, 8, 10)),
}
# Parts with a leg, clip, bar or ball sticking out of a plain plate/brick: position them by that
# plate/brick.  Used for placement only; the collision check still sees the whole part.
_P11, _P12 = ((-10, 0, -10), (10, 8, 10)), ((-20, 0, -10), (20, 8, 10))
_B11, _B12 = ((-10, 0, -10), (10, 24, 10)), ((-20, 0, -10), (20, 24, 10))
SEAT = {
    **{p: _P12 for p in ("99780", "99781", "44728", "99207", "2436", "60478", "60470b", "63868", "44861",
                         "48336", "14418", "14704", "14417", "22890", "32028")},
    **{p: _P11 for p in ("36840", "36841", "73825", "79389", "60897")},
    "41682": ((-20, 0, -20), (20, 8, 20)),
    "2921": _B11, "60475b": _B11, "3937": _B12,
}
# Moving joints: part -> (pivot, axis) in the part's own coordinates; axis None = ball, turns any way.
# Pivots read from the library geometry and confirmed on the hinges and clips of official helmet models.
JOINTS = {
    "3937": ((0, 10, 0), "x"), "6134": ((0, 10, 0), "x"),                              # brick hinge: base, top
    "60470b": ((0, 2, -20), "x"), "61252": ((0, 2, -20), "x"), "48336": ((0, 2, -20), "x"),  # clips / bar on the side
    "63868": ((30, 2, 0), "z"), "60478": ((30, 2, 0), "z"),                             # clip / bar on the end
    "60897": ((0, 4, -20), "y"), "60475b": ((0, 12, -20), "y"), "2921": ((0, 12, -20), "y"),  # upright clips / bar
    "14418": ((30, 4, 0), None), "22890": ((30, 4, 0), None),                           # socket / ball on the end
    "14704": ((0, 4, -20), None), "14417": ((0, 4, -20), None),                         # socket / ball on the side
}
MATES = [{"3937", "6134"}, *({c, b} for c in ("60470b", "61252", "63868") for b in ("48336", "60478")),
         *({c, "2921"} for c in ("60897", "60475b")), *({s, b} for s in ("14418", "14704") for b in ("22890", "14417"))]
MIRROR_PART = {}
for _a, _b in (("5093", "5095"), ("29119", "29120"), ("24299", "24307"), ("43722", "43723"), ("41769", "41770"),
               ("65426", "65429"), ("54383", "54384"), ("78443", "78444"), ("5414", "5415"), ("80177", "80178"),
               ("5091", "5092"), ("41747", "41748"), ("41749", "41750")):
    MIRROR_PART[_a], MIRROR_PART[_b] = _b, _a
MIRROR_FACE = {"+u": "-u", "-u": "+u", "+v": "+v", "-v": "-v"}
_FACES = {"+u": (1, 0, 0), "-u": (-1, 0, 0), "+v": (0, 0, 1), "-v": (0, 0, -1)}  # in a studs-up frame
_mirror_cache = {}


def _outline(part, face, flip):
    """Vertices of the part (studs included) in a studs-up frame, min corner of its seat at 0."""
    f, N = np.array(_FACES[face], dtype=float), np.array([0.0, -1.0, 0.0])
    M = np.column_stack([np.cross(N, f), -N, -f])
    lo, hi = seat_bounds(part)
    pts = GEO.tris(part + ".dat", True)[0].reshape(-1, 3).astype(float) @ M.T
    box = (lo + CORNERS * (hi - lo)) @ M.T
    if flip:
        pts, box = pts * [-1, 1, 1], box * [-1, 1, 1]
    pts = np.unique(np.round(pts - box.min(axis=0), 1), axis=0)
    return pts[::max(1, len(pts) // 1200)]


def _misfit(a, b):
    """Mean distance (LDU) from each point set to the other, whichever is worse."""
    d = np.sqrt(((a[:, None] - b[None]) ** 2).sum(axis=2))
    return max(d.min(axis=0).mean(), d.min(axis=1).mean())


def mirror(part, face):
    """(part, face) that looks like the reflection of this one across u = 0.

    Corner pieces (2420, 3045, 25269 ...) need a different face and wedges a different part number;
    both are found by comparing the actual geometry.  Raises if no single part is the mirror image.
    """
    key = (part, face)
    if key not in _mirror_cache:
        want = _outline(part, face, True)
        best = None
        for q in dict.fromkeys((MIRROR_PART.get(part, part), part)):
            for g in dict.fromkeys((MIRROR_FACE[face], *_FACES)):
                s = _misfit(want, _outline(q, g, False))
                if best is None or s < best[0] - 0.25:
                    best = (s, q, g)
        if best[0] > 1.5:
            raise ValueError(f"{part}: no mirror part known (best candidate is off by {best[0]:.1f} LDU); place "
                             "both sides by hand or add the pair to MIRROR_PART")
        _mirror_cache[key] = best[1:]
    return _mirror_cache[key]


def corner(part, su, sv):
    """Face to use so that a corner part's outer (low or cut away) corner points to (su, sv), each +1 or -1.

    For 3045, 3675, 25269, 26601, 88293, 5852, 2420, 2450 ... whose outer corner is not obvious from the id.
    """
    N = np.array([0.0, -1.0, 0.0])
    t = GEO.tris(part + ".dat", True)[0].astype(float)
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    lo, hi = seat_bounds(part)
    height = hi[1] - t[:, :, 1].mean(axis=1)
    mass = area * (height + 1)
    c = (t.mean(axis=1) * mass[:, None]).sum(axis=0) / mass.sum() - (lo + hi) / 2
    best = None
    for face, f in _FACES.items():
        f = np.array(f, dtype=float)
        w = np.column_stack([np.cross(N, f), -N, -f]) @ c
        s = -(w[0] * su + w[2] * sv)
        if best is None or s > best[0]:
            best = (s, face)
    return best[1]


def P(x, Y, z):
    return np.array([x, -Y, z], dtype=float)


def body_bounds(part):
    if part in NOMINAL:
        lo, hi = NOMINAL[part]
        return np.array(lo, dtype=float), np.array(hi, dtype=float)
    b = GEO.bounds(part + ".dat", False)
    if b is None:
        raise KeyError(f"unknown part {part}")
    lo, hi = np.round(np.asarray(b[0], dtype=float), 2), np.round(np.asarray(b[1], dtype=float), 2)
    return lo, hi


def seat_bounds(part):
    """Bounds used to position a part (ignores clips, bars, balls and bracket legs)."""
    if part in SEAT:
        lo, hi = SEAT[part]
        return np.array(lo, dtype=float), np.array(hi, dtype=float)
    return body_bounds(part)


class Model:
    def __init__(self, name):
        self.name = name
        self.items = []  # (color, pos, M, part) or "STEP"

    def add(self, part, color, pos, M):
        self.items.append((color, np.asarray(pos, dtype=float), np.asarray(M, dtype=float), part))

    def step(self):
        if self.items and self.items[-1] != "STEP":
            self.items.append("STEP")

    def mirror_from(self, start):
        """Add the mirror image across x = 0 of everything placed since index `start` (= len(items) then)."""
        X, Ru = np.diag([-1.0, 1, 1]), np.diag([-1.0, 1, 1])
        N = np.array([0.0, -1.0, 0.0])

        def basis(face):
            f = np.array(_FACES[face], dtype=float)
            return np.column_stack([np.cross(N, f), -N, -f])

        def centre(part):
            lo, hi = seat_bounds(part)
            return (lo + hi) / 2
        for it in self.items[start:]:
            if it == "STEP":
                continue
            color, pos, M, part = it
            q, g = mirror(part, "-v")
            W = X @ M @ basis("-v").T @ Ru @ basis(g)
            self.add(q, color, X @ (M @ centre(part) + pos) - W @ centre(q), W)

    @contextmanager
    def mirrored(self):
        """with m.mirrored(): build the x > 0 half only; its mirror image is added at the end."""
        start = len(self.items)
        yield
        self.mirror_from(start)

    @property
    def parts(self):
        return [it for it in self.items if it != "STEP"]

    def write(self, ldr_path):
        out = [f"0 {self.name}", f"0 Name: {Path(ldr_path).name}", "0 Author: Claude"]
        for it in self.items:
            if it == "STEP":
                out.append("0 STEP")
                continue
            color, pos, M, part = it
            nums = [*pos, *M.reshape(-1)]
            out.append(f"1 {color} " + " ".join(f"{round(float(v), 4):g}" for v in nums) + f" {part}.dat")
        Path(ldr_path).write_text("\n".join(out) + "\n", encoding="utf-8")

    def aabbs(self):
        res = []
        for color, pos, M, part in self.parts:
            lo, hi = body_bounds(part)
            pts = (lo + CORNERS * (hi - lo)) @ M.T + pos
            res.append((pts.min(axis=0), pts.max(axis=0)))
        return res

    def collisions(self, tol=1.0):
        """Pairs of parts whose stud-less bounding boxes overlap by more than tol on every axis."""
        bb = self.aabbs()
        lo = np.array([b[0] for b in bb]) + tol
        hi = np.array([b[1] for b in bb]) - tol
        hits = []
        parts = self.parts
        for i in range(len(bb)):
            ov = np.all((lo[i] < hi[i + 1:]) & (hi[i] > lo[i + 1:]), axis=1)
            for j in np.nonzero(ov)[0] + i + 1:
                hits.append((i, int(j), parts[i][3], parts[j][3]))
        return hits

    def bounds(self):
        bb = self.aabbs()
        return np.min([b[0] for b in bb], axis=0), np.max([b[1] for b in bb], axis=0)


class Frame:
    def __init__(self, model, O, U, V, N):
        self.m = model
        self.O = np.asarray(O, dtype=float)
        self.U, self.V, self.N = (np.asarray(a, dtype=float) for a in (U, V, N))

    def put(self, part, color, u0, v0, w=0.0, face="-v", sym=False):
        """Footprint min corner at (u0, v0) studs, base w plates above the surface.

        face: the direction the part's local -z (the low end of a slope, the side a SNOT
        stud points to) faces: '+u', '-u', '+v' or '-v'.
        sym=True also places the mirror image across u=0.
        """
        f = {"+u": self.U, "-u": -self.U, "+v": self.V, "-v": -self.V}[face]
        M = np.column_stack([np.cross(self.N, f), -self.N, -f])
        lo, hi = seat_bounds(part)
        offs = (lo + CORNERS * (hi - lo)) @ M.T
        cu, cv, cn = offs @ self.U, offs @ self.V, offs @ self.N
        pos = (self.O + self.U * (u0 * 20 - cu.min()) + self.V * (v0 * 20 - cv.min())
               + self.N * (w * 8 - cn.min()))
        self.m.add(part, color, pos, M)
        du = (cu.max() - cu.min()) / 20
        if sym:
            q, g = mirror(part, face)
            self.put(q, color, -(u0 + du), v0, w, g)
        return du

    def joint(self, part_a, color_a, u0, v0, w, face, part_b, color_b, deg):
        """Put part_a on this surface, hook part_b to it turned by deg, return the surface on top of part_b.

        face: where part_b sticks out to (a clip on the end of a plate still points along the plate).

        deg = 0: both plates level, side by side (brick hinge 3937 + 6134: closed); deg > 0 lifts part_b
        towards this frame's normal (upright clips: turns it about the normal).  In the returned frame u runs
        along the joint's axis with 0 at the middle of part_b, v = 0 is the edge next to the joint and grows
        away from it, w = 0 is part_b's stud surface.
        """
        if {part_a, part_b} not in MATES:
            raise ValueError(f"{part_a} and {part_b} do not fit together; see MATES")
        hinge = part_b in ("3937", "6134")
        self.put(part_a, color_a, u0, v0, w, {"+u": "-u", "-u": "+u", "+v": "-v", "-v": "+v"}[face] if hinge else face)
        _, pos, M, _ = self.m.items[-1]
        up = np.array([0.0, -1.0, 0.0])

        def outward(part):  # from the plate to the pivot, in the part's coordinates
            lo, hi = seat_bounds(part)
            d = np.array(JOINTS[part][0], dtype=float) - (lo + hi) / 2
            d[1] = 0
            return d / np.linalg.norm(d) if np.linalg.norm(d) > 1 else None
        oa, ob = outward(part_a), outward(part_b)
        if hinge:
            away, ob = M @ [0.0, 0.0, 1.0], np.array([0.0, 0.0, -1.0])
        else:
            away = M @ oa
        n = M @ up
        k = n if JOINTS[part_a][1] == "y" else np.cross(away, n)
        a = np.radians(deg)

        def turn(v):
            return v * np.cos(a) + np.cross(k, v) * np.sin(a) + k * (k @ v) * (1 - np.cos(a))
        away, n = turn(away), turn(n)
        world_axes, own_axes = np.column_stack([away, n, np.cross(away, n)]), np.column_stack([-ob, up, np.cross(-ob, up)])
        W = world_axes @ own_axes.T
        p = pos + M @ np.array(JOINTS[part_a][0], dtype=float) - W @ np.array(JOINTS[part_b][0], dtype=float)
        self.m.add(part_b, color_b, p, W)
        lo, hi = seat_bounds(part_b)
        box = (lo + CORNERS * (hi - lo)) @ W.T + p
        U = np.cross(away, n)
        U = U if U @ self.U > 1e-6 or (abs(U @ self.U) <= 1e-6 and U @ self.V >= 0) else -U
        cu = box @ U
        O = U * (cu.min() + cu.max()) / 2 + away * (box @ away).min() + n * ((W @ [0.0, lo[1], 0.0] + p) @ n)
        return Frame(self.m, O, U, away, n)

    def tilt(self, u, v, w, deg, axis="u"):
        """A new frame hinged at (u, v, w), turned by deg about its own u or v axis (no parts; see joint()).

        axis="u", deg > 0: the +v edge leans outward (towards the normal). axis="v", deg > 0: the +u edge does.
        """
        a = np.radians(deg)
        O = self.O + self.U * u * 20 + self.V * v * 20 + self.N * w * 8
        if axis == "u":
            return Frame(self.m, O, self.U, self.V * np.cos(a) + self.N * np.sin(a),
                         self.N * np.cos(a) - self.V * np.sin(a))
        return Frame(self.m, O, self.U * np.cos(a) + self.N * np.sin(a), self.V,
                     self.N * np.cos(a) - self.U * np.sin(a))


def world(model, Y=0.0):
    """Ordinary studs-up building frame: u = x, v = z (front is -v), w = plates above Y."""
    return Frame(model, P(0, Y, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0))


# face aliases for the studs-up frame
F, B, L, R = "-v", "+v", "-u", "+u"
