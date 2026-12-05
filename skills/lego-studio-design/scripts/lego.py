"""Small placement library for scripted LEGO models (LDraw output).

World coordinates are LDraw's (x right, y DOWN, z towards the back; the model's
front faces -z).  Use P(x, Y, z) to give points with Y measured UP in LDU.

A Frame is a building surface: origin O, in-plane axes U and V, and the outward
normal N that studs point along.  Parts are placed by the min corner of their
footprint in (u, v) studs and their base height w in plates above the surface,
so no part origin ever has to be worked out by hand.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # repo root, where server.py lives
import server  # noqa: E402

GEO = server._lib_geo
CORNERS = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], dtype=float)

# nominal footprints for parts whose mesh stops short of the stud grid
NOMINAL = {
    "5093": ((-20, -16, -20), (20, 0, 20)),
    "5095": ((-20, -16, -20), (20, 0, 20)),
    "29119": ((-10, -16, -20), (10, 0, 20)),
    "29120": ((-10, -16, -20), (10, 0, 20)),
    "32803": ((-20, 0, -10), (20, 16, 30)),
    "24201": ((-10, 0, -10), (10, 16, 30)),
    "85984": ((-20, -16, -10), (20, 0, 10)),
    "54200": ((-10, -16, -10), (10, 0, 10)),
}
MIRROR_PART = {"5093": "5095", "5095": "5093", "29119": "29120", "29120": "29119"}
MIRROR_FACE = {"+u": "-u", "-u": "+u", "+v": "+v", "-v": "-v"}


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


class Model:
    def __init__(self, name):
        self.name = name
        self.items = []  # (color, pos, M, part) or "STEP"

    def add(self, part, color, pos, M):
        self.items.append((color, np.asarray(pos, dtype=float), np.asarray(M, dtype=float), part))

    def step(self):
        if self.items and self.items[-1] != "STEP":
            self.items.append("STEP")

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
        lo, hi = body_bounds(part)
        offs = (lo + CORNERS * (hi - lo)) @ M.T
        cu, cv, cn = offs @ self.U, offs @ self.V, offs @ self.N
        pos = (self.O + self.U * (u0 * 20 - cu.min()) + self.V * (v0 * 20 - cv.min())
               + self.N * (w * 8 - cn.min()))
        self.m.add(part, color, pos, M)
        du = (cu.max() - cu.min()) / 20
        if sym:
            self.put(MIRROR_PART.get(part, part), color, -(u0 + du), v0, w, MIRROR_FACE[face])
        return du


def world(model, Y=0.0):
    """Ordinary studs-up building frame: u = x, v = z (front is -v), w = plates above Y."""
    return Frame(model, P(0, Y, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0))


# face aliases for the studs-up frame
F, B, L, R = "-v", "+v", "-u", "+u"
