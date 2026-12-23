"""Chassis and sculpting helpers for display helmets, masks and heads (see references/helmet-guide.md).

    from helmet import *
    m = Model("My helmet")
    h = Helmet(m, skin=4)                              # stand + 8x8x10 stud core with studs on all four sides
    h.sculpt(ellipsoid(0, 5, 0, 6.2, 8, 7))            # solid shape -> one height map per side
    h.paint(lambda x, y, z: 0 if 4 < y < 6 else None)  # colour by position, None = keep
    h.front.cut(-3, 3, 2, 5, 1)                        # sink an eye window down to 1 plate
    h.build()                                          # turn the height maps into real, bonded plates
    m.write("x.ldr"); report(check(m))

Coordinates, all in studs: x right, y UP from the core floor (y = 0 is 208 LDU above the table),
z towards the back (the face looks to -z).  The core fills x -4..4, y 0..10, z -4..4.

Panels are height maps: H[v][u] = number of plates standing on that 1x1 stud cell of a core side.
    front, back   u = x, v = y       face (only with recess=1)  the lower front, one stud further in
    right         u = z, v = y       (built once, mirrored to the left)
    top           u = x, v = z       its first layer is the roof plate, so everything over the core needs >= 1
"""
import random

import numpy as np

from lego import B, F, Frame, L, Model, P, R, corner, mirror, seat_bounds, world  # noqa: F401  (re-exported)
from check import check, report  # noqa: F401

FLOOR = 208  # LDU, underside of the first SNOT course
SIDE = 4

PLATES = {(1, 1): "3024", (1, 2): "3023", (1, 3): "3623", (1, 4): "3710", (1, 5): "78329", (1, 6): "3666",
          (1, 8): "3460", (2, 2): "3022", (2, 3): "3021", (2, 4): "3020", (2, 6): "3795", (2, 8): "3034",
          (3, 3): "11212", (4, 4): "3031", (4, 6): "3032", (4, 8): "3035", (6, 6): "3958", (6, 8): "3036",
          (8, 8): "41539"}
TILES = {(1, 1): "3070b", (1, 2): "3069b", (1, 3): "63864", (1, 4): "2431", (2, 2): "3068b", (2, 3): "26603",
         (2, 4): "87079", (2, 6): "69729"}


# ---------------------------------------------------------------- solids
def ellipsoid(cx, cy, cz, rx, ry, rz, p=2.0):
    """Solid test function; p > 2 gives a boxier shape (2.5-3 suits most helmets)."""
    return lambda x, y, z: abs((x - cx) / rx) ** p + abs((y - cy) / ry) ** p + abs((z - cz) / rz) ** p <= 1


def box(x0, x1, y0, y1, z0, z1):
    return lambda x, y, z: x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1


def union(*fs):
    return lambda x, y, z: any(f(x, y, z) for f in fs)


def intersect(*fs):
    return lambda x, y, z: all(f(x, y, z) for f in fs)


def subtract(a, *bs):
    return lambda x, y, z: a(x, y, z) and not any(b(x, y, z) for b in bs)


# ---------------------------------------------------------------- panels
class Panel:
    """A height map on one side of the core, turned into plates by build()."""

    def __init__(self, name, frame, u, v, to_xyz, anchors, color):
        self.name, self.frame, self.to_xyz, self.anchors = name, frame, to_xyz, anchors
        self.u0, self.u1, self.v0, self.v1 = *u, *v
        n = (self.v1 - self.v0, self.u1 - self.u0)
        self.H = np.zeros(n, dtype=int)
        self.C = np.full(n, color, dtype=int)
        self.S = np.zeros(n, dtype=int)  # top finish: 0 studs, 1 tiles, 2 curved slopes and tiles
        self.seams = set()  # columns whose left edge no curved slope or tile of the "curve" finish may cross

    def _box(self, u0, u1, v0, v1):
        return (slice(max(v0 - self.v0, 0), max(v1 - self.v0, 0)), slice(max(u0 - self.u0, 0), max(u1 - self.u0, 0)))

    def _boxes(self, u0, u1, v0, v1, sym):
        return [self._box(u0, u1, v0, v1)] + ([self._box(-u1, -u0, v0, v1)] if sym else [])

    # All edits take cells u0..u1 x v0..v1 with the upper bounds excluded, like a slice.
    # sym=True repeats the edit at -u (front, face, back and top panels).
    def set(self, u0, u1, v0, v1, h, sym=False):
        """Exact height; 0 leaves the cells free for hand-placed parts."""
        for b in self._boxes(u0, u1, v0, v1, sym):
            self.H[b] = h
        return self

    def cut(self, u0, u1, v0, v1, h, sym=False):
        """Limit the height: sinks an eye, a visor slot, a groove."""
        for b in self._boxes(u0, u1, v0, v1, sym):
            self.H[b] = np.minimum(self.H[b], h)
        return self

    def raise_(self, u0, u1, v0, v1, dh=1, sym=False):
        """Add dh plates where there already is something: brow, band, crest."""
        for b in self._boxes(u0, u1, v0, v1, sym):
            self.H[b] = np.where(self.H[b] > 0, np.maximum(self.H[b] + dh, 0), 0)
        return self

    def color(self, u0, u1, v0, v1, c, sym=False):
        for b in self._boxes(u0, u1, v0, v1, sym):
            self.C[b] = c
        return self

    def smooth(self, u0=-99, u1=99, v0=-99, v1=99, style="curve", sym=False):
        """Finish of the outermost layer: "curve" (curved slopes on 1-plate steps, tiles elsewhere), "tile", "stud"."""
        for b in self._boxes(u0, u1, v0, v1, sym):
            self.S[b] = ("stud", "tile", "curve").index(style)
        return self

    def vault(self, rows, drops, v0):
        """Heights by hand for a panel that curves up and down only, so that all curved slopes lie in one direction.

        rows: heights in the middle from row v0 upwards; drops: plates less for each column outwards from u = 0.
        """
        for i, top in enumerate(rows):
            for u, drop in enumerate(drops):
                self.set(u, u + 1, v0 + i, v0 + i + 1, max(top - drop, 1), sym=True)
        return self

    def seam(self, *us):
        """A straight joint in the "curve" finish along the left edge of these columns: the sewn seam of a cloth mask."""
        self.seams |= set(us)
        return self

    def height(self, u, v):
        return int(self.H[v - self.v0, u - self.u0])

    def show(self):
        """The map as text, top row first (for 'top': the back row first)."""
        rows = [f"{self.name}: columns u {self.u0}..{self.u1 - 1}"]
        for i in reversed(range(len(self.H))):
            if self.H[i].any():
                rows.append(f"{i + self.v0:4d} | " + " ".join(f"{h:2d}" if h else " ." for h in self.H[i]))
        return "\n".join(rows)

    # -- tiling
    def _labels(self, H, k):
        """Per cell of layer k: -1 empty, 0 hidden (any colour), else 1 + 2 * colour + tiled."""
        pad = np.pad(H, 1)
        low = np.minimum.reduce([pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
        top = H == k + 1
        seen = top | (low <= k)
        if k == 0:
            seen |= ~self._over_core()
        lab = np.where(seen, 1 + 2 * self.C, 0)
        lab = np.where(top & (self.S == 1), 2 + 2 * self.C, lab)
        return np.where(H > k, lab, -1)

    def _over_core(self):
        m = np.zeros(self.H.shape, dtype=bool)
        for u, v in self.anchors["cover"]:
            if self.v0 <= v < self.v1 and self.u0 <= u < self.u1:
                m[v - self.v0, u - self.u0] = True
        return m

    def _try(self, H, rng, hidden, rare):
        nv, nu = H.shape
        parent = {-1: -1}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        below = np.full(H.shape, -2)
        for u, v in self.anchors["studs"]:
            if self.v0 <= v < self.v1 and self.u0 <= u < self.u1:
                below[v - self.v0, u - self.u0] = -1
        shapes = {t: [(a * b, dv, du, part, sum(((1 << du) - 1) << r * nu for r in range(dv)))
                      for (a, b), part in d.items() for dv, du in sorted({(a, b), (b, a)})]
                  for t, d in ((False, PLATES), (True, TILES))}
        out, weak = [], 0
        for k in range(H.max()):
            lab = self._labels(H, k)
            todo = lab >= 0
            owner = np.full(H.shape, -2)
            flip = (k % 2 == 0) != (rng.random() < 0.15)
            order = [(i, j) for i in range(nv) for j in range(nu)] if flip else \
                    [(i, j) for j in range(nu) for i in range(nv)]
            if rng.random() < 0.5:
                order.reverse()
            held = np.argwhere(below != -2)
            if len(held):  # cells farthest from a stud first, so they get a plate that reaches one
                order.sort(key=lambda c: -np.abs(held - c).max(axis=1).min())
            # cells as bits of one integer: row * nu + column
            weight = 1 << np.arange(nv * nu, dtype=object)
            bits = lambda m: int(weight[m.ravel()].sum()) if m.any() else 0  # noqa: E731
            left, wild, held = bits(todo), bits(lab == 0), bits(below != -2)
            colors = {int(x): bits(lab == x) for x in np.unique(lab) if x > 0}
            ids, labels = below.ravel().tolist(), lab.ravel().tolist()
            for i, j in order:
                if not left >> (i * nu + j) & 1:
                    continue
                here, best = labels[i * nu + j], None
                tile = here > 0 and here % 2 == 0
                for area, dv, du, part, mask in shapes[tile]:
                    for si in {i, i - dv + 1}:
                        for sj in {j, j - du + 1}:
                            if si < 0 or sj < 0 or si + dv > nv or sj + du > nu:
                                continue
                            w = mask << (si * nu + sj)
                            if w & left != w:
                                continue
                            rest = w if tile else w & ~wild
                            label = here
                            if rest:
                                if not here:
                                    low = (rest & -rest).bit_length() - 1
                                    label = labels[low]
                                if rest & ~colors[label] or (label % 2 == 0) != tile:
                                    continue
                            if part in rare.get((label - 1) // 2 if label else hidden, ()):
                                continue
                            g, hold, grip = w & held, set(), 0
                            while g:
                                hold.add(ids[(g & -g).bit_length() - 1])
                                g &= g - 1
                                grip += 1
                            s = area + 1.5 * len(hold) + (0 if grip else -30) + (-4 if grip == 1 and area > 1 else 0)
                            s += (1.0 if (du > dv) == flip else 0) + rng.random() * 3
                            if best is None or s > best[0]:
                                best = (s, w, part, dv, du, label, hold, grip, si, sj)
                _, w, part, dv, du, label, hold, grip, si, sj = best
                pid = len(out)
                parent[pid] = pid
                for o in hold:
                    parent[find(pid)] = find(o)
                weak += grip == 1 and dv * du > 1
                left &= ~w
                owner[si:si + dv, sj:sj + du] = pid
                out.append((part, (label - 1) // 2 if label else hidden, sj + self.u0, si + self.v0, k, dv, du))
            below = owner
        root = find(-1)
        loose = [i for i in range(len(out)) if find(i) != root]
        return len(loose) * 1000 + weak * 3 + len(out), loose, out

    def _caps(self, B):
        """Curved finish over the plate stack B: [(part, colour, u, v, w, face)].

        Curved slopes 11477 / 15068 are stepped underneath: the thin half sits on level w, the thick half on
        level w + 1, and the top ends at w + 2.  So they fit exactly on a staircase of one plate per stud.
        """
        nv, nu = B.shape
        free = (self.S == 2) & (self.H > B)
        at = lambda i, j: B[i, j] if 0 <= i < nv and 0 <= j < nu and self.H[i, j] else -1  # noqa: E731
        cand = []
        for face, di, dj in (("-v", 1, 0), ("+v", -1, 0), ("-u", 0, 1), ("+u", 0, -1)):  # d: from thin to thick end
            for i, j in np.argwhere(free):
                w = B[i, j]
                if at(i - di, j - dj) > w:
                    continue  # would face a wall
                sharp = at(i - di, j - dj) < w
                for n, long_part, short_part in ((2, "15068", "85984"), (1, "11477", "54200")):
                    row = [(i + abs(dj) * t, j + abs(di) * t) for t in range(n)]
                    if not all(a < nv and b < nu and free[a, b] and B[a, b] == w and at(a - di, b - dj) <= w
                               for a, b in row):
                        continue
                    back = [(a + di, b + dj) for a, b in row]
                    if all(0 <= a < nv and 0 <= b < nu and free[a, b] and B[a, b] == w + 1 for a, b in back):
                        cand.append((10 * n + sharp, long_part, face, w, row + back))
                    elif sharp and all(at(a, b) >= w + 2 for a, b in back):
                        cand.append((4 * n + sharp, short_part, face, w, row))
        for (a, b), part in TILES.items():
            for dv, du in {(a, b), (b, a)}:
                for i in range(nv - dv + 1):
                    for j in range(nu - du + 1):
                        s = (slice(i, i + dv), slice(j, j + du))
                        if free[s].all() and np.ptp(B[s]) == 0:
                            cells = [(i + y, j + x) for y in range(dv) for x in range(du)]
                            long_x = np.ptp(np.array(seat_bounds(part)), axis=0)
                            cand.append((0.1 * a * b, part, "-v" if (du >= dv) == (long_x[0] >= long_x[2]) else "-u",
                                         B[i, j], cells))

        if self.seams:
            def crosses(cells):
                us = [c[1] + self.u0 for c in cells]
                return any(min(us) < s <= max(us) for s in self.seams)
            cand = [c for c in cand if not crosses(c[4])]

        def mirrored_order(c):  # equal pieces outside in, so both halves come out alike
            return -c[0], -abs(sum(x[1] for x in c[4]) / len(c[4]) + 0.5 + self.u0)
        out = []
        for _, part, face, w, cells in sorted(cand, key=mirrored_order):
            if all(free[c] for c in cells) and len({self.C[c] for c in cells}) == 1:
                for c in cells:
                    free[c] = False
                out.append((part, int(self.C[cells[0]]), min(c[1] for c in cells) + self.u0,
                            min(c[0] for c in cells) + self.v0, int(w), face))
        return out

    def build(self, hidden=71, tries=24, seed=1, rare=None):
        """Tile every layer with plates; keeps the best-bonded of `tries` random attempts.

        Overhanging cells that nothing can hold (usually a lone cell in its own colour) are removed.
        rare: {colour: parts} that do not exist in that colour and must not be used, e.g. {14: {"41539"}}.
        """
        if not self.H.max():
            return 0
        # tiles and curved slopes need one real plate under them, or neighbouring caps have nothing in common
        core = self._over_core()
        self.H = np.where(core, np.maximum(self.H, 1), self.H)
        self.H = np.where((self.S > 0) & (self.H > 0), np.maximum(self.H, 2), self.H)
        trimmed = 0
        for attempt in range(40):
            stack = np.where(self.S == 2, np.maximum(self.H - 1, 0), self.H)
            rng = random.Random(seed + attempt)
            best = min((self._try(stack, rng, hidden, rare or {}) for _ in range(tries)), key=lambda r: r[0])
            if not best[1]:
                break
            if attempt < 3:
                continue  # luck may do better before anything is cut off
            for i in best[1]:
                _, _, u, v, w, dv, du = best[2][i]
                b = self._box(u, u + du, v, v + dv)
                drop = (self.H[b] > w) & ~core[b]
                trimmed += int(drop.sum())
                self.H[b] = np.where(drop, w if w > 1 or not self.S[b].any() else 0, self.H[b])
        if trimmed:
            print(f"note: {self.name}: removed {trimmed} overhanging cells that no stud could hold")
        if best[1]:
            print(f"WARNING {self.name}: {len(best[1])} plates are still loose, see check()")
        for part, c, u, v, w, dv, du in best[2]:
            lo, hi = seat_bounds(part)
            long_x = hi[0] - lo[0] >= hi[2] - lo[2]
            self.frame.put(part, c, u, v, w, "-v" if (du >= dv) == long_x else "-u")
        caps = self._caps(stack)
        for part, c, u, v, w, face in caps:
            self.frame.put(part, c, u, v, w, face)
        return len(best[2]) + len(caps)


# ---------------------------------------------------------------- chassis
def stand(m, color=0, plate=None):
    """Pedestal 25 plates (200 LDU) high on a 10x10 stud foot; the core's floor plate sits on it.

    plate: colour of a 2x4 name tile on the front of the column, None = no name tile.
    """
    w = world(m)
    for z in (-5, 1):
        w.put("3030", color, -5, z, 0)
    w.put("3832", color, -5, -1, 0)
    w.put("41539", color, -4, -4, 1)
    for a in (-5, 4):  # tile border
        w.put("4162", color, -4, a, 1)
        w.put("4162", color, a, -4, 1, R)
        for b in (-5, 4):
            w.put("3070b", color, a, b, 1)
    # two rings of 45 degree slopes, then a 4x4 column
    for half, mid, y in ((4, "3037", 2), (3, "3039", 5)):
        for su in (-1, 1):
            for sv in (-1, 1):
                w.put("3045", color, -half if su < 0 else half - 2, -half if sv < 0 else half - 2, y,
                      corner("3045", su, sv))
        q = half - 2
        for u, v, face in ((-q, -half, F), (-q, half - 2, B), (-half, -q, L), (half - 2, -q, R)):
            w.put(mid, color, u, v, y, face)
        if half == 4:
            w.put("3001", color, -2, -2, y)
            w.put("3001", color, -2, 0, y)
        else:
            w.put("3003", color, -1, -1, y)

    def course(y, turned):
        for a in (-2, 0):
            w.put("3001", color, *((a, -2, y, R) if turned else (-2, a, y)))
    if plate is None:
        for i in range(5):
            course(8 + 3 * i, i % 2 == 0)
    else:  # one 5-plate course of 2x2 side-stud bricks carries the name tile
        course(8, True)
        for a in (-2, 0):
            w.put("22885", color, a, -2, 11, F)
        w.put("3010", color, -2, -1, 11)
        w.put("3001", color, -2, 0, 11)
        for y in (14, 15):
            w.put("3710", color, -2, -1, y)
            w.put("3020", color, -2, 0, y)
        course(16, True)
        course(19, False)
        w.put("3031", color, -2, -2, 22)
        Frame(m, P(0, 88, -40), (1, 0, 0), (0, 1, 0) * np.array([1, -1, 1]), (0, 0, -1)).put("87079", plate, -2, 0, 0)
    w.put("3031", color, -2, -2, 23)
    w.put("3958", color, -3, -3, 24)


class Helmet:
    """Stand, SNOT core and the panels around it."""

    def __init__(self, model, skin=15, core=71, stand_color=0, recess=0, with_stand=True, plate=None, extra=0):
        """extra: 5-plate courses added on top; each makes the core 2 studs higher (tall helmets, crowns)."""
        self.m, self.recess, self.core_color, self.extra = model, recess, core, extra
        top = self.height = 10 + 2 * extra  # studs from the core floor to the roof
        if with_stand:
            stand(model, stand_color, plate)
            model.step()
        self._studs = {"front": set(), "back": set(), "right": set(), "face": set()}
        self._core(core, skin)
        ring = {(a, b) for a in range(-4, 4) for b in range(-4, 4) if a in (-4, 3) or b in (-4, 3)}
        side_cells = {(a, b) for a in range(-4, 4) for b in range(0, top)}  # cells with core behind them
        x, y, z = np.eye(3) * [1, -1, 1]
        S = SIDE * 20
        fl = lambda dx, dz: P(dx, FLOOR, dz)  # noqa: E731
        lowest = 6 if recess else -4

        def panel(name, frame, u, v, to_xyz, studs, cover):
            return Panel(name, frame, u, v, to_xyz, {"studs": studs, "cover": cover}, skin)
        self.front = panel("front", Frame(model, fl(0, -S), x, y, -z), (-4, 4), (lowest, top),
                           lambda u, v, d: (u, v, -SIDE - d), self._studs["front"], side_cells)
        self.back = panel("back", Frame(model, fl(0, S), x, y, z), (-4, 4), (-4, top),
                          lambda u, v, d: (u, v, SIDE + d), self._studs["back"], side_cells)
        self.right = panel("right", Frame(model, fl(S, 0), z, y, x), (-10, 10), (-4, top + 4),
                           lambda u, v, d: (SIDE + d, v, u), self._studs["right"], side_cells)
        self.top = panel("top", Frame(model, P(0, FLOOR + 20 * top, 0), x, z, y), (-4, 4), (-10, 10),
                         lambda u, v, d: (u, top + d, v), ring, {(a, b) for a in range(-4, 4) for b in range(-4, 4)})
        self.panels = [self.front, self.back, self.right, self.top]
        self.face = self.front
        if recess:
            self.face = panel("face", Frame(model, fl(0, -S + 20), x, y, -z), (-4, 4), (-4, 6),
                              lambda u, v, d: (u, v, -SIDE + 1 - d), self._studs["face"], side_cells)
            self.panels.append(self.face)

    def _ring(self, w, Y, rows, z0, full_front, two, one, color):
        """One course of side-stud bricks round the core. rows: panel rows its studs land on."""
        def run(a, b):
            while b - a >= 2:
                yield a, 2
                a += 2
            if a < b:
                yield a, 1
        fx = (-4, 4) if full_front else (-3, 3)
        fz = (z0 + 1, 3) if full_front else (z0, 4)
        name = "front" if z0 == -4 else "face"
        for a, n in run(*fx):
            part = two if n == 2 else one
            w.put(part, color, a, z0, Y, F)
            w.put(part, color, a, 3, Y, B)
            for c in range(a, a + n):
                self._studs[name] |= {(c, r) for r in rows}
                self._studs["back"] |= {(c, r) for r in rows}
        for a, n in run(*fz):
            part = two if n == 2 else one
            w.put(part, color, 3, a, Y, R)
            w.put(part, color, -4, a, Y, L)
            for c in range(a, a + n):
                self._studs["right"] |= {(c, r) for r in rows}

    def _core(self, color, floor):
        """25 plates between floor and roof = 10 studs: 3 x 5 plates, 2 plates, a brick, 5 plates."""
        w, z0 = world(self.m), -4 + self.recess
        if self.recess:
            w.put("3036", floor, -4, -2, 25)
            w.put("3460", floor, -4, -3, 25)
        else:
            w.put("41539", floor, -4, -4, 25)
        for i in range(3):
            self._ring(w, 26 + 5 * i, (2 * i, 2 * i + 1), z0, i % 2 == 0, "22885", "32952", color)
        w.put("41539", color, -4, -4, 41)
        for a in (-4, 3):
            w.put("3460", color, -4, a, 42)
            w.put("3666", color, a, -3, 42, R)
        self._ring(w, 43, (7,), -4, False, "11211", "87087", color)
        for i in range(1 + self.extra):
            self._ring(w, 46 + 5 * i, (8 + 2 * i, 9 + 2 * i), -4, i % 2 == 0, "22885", "32952", color)
        self.m.step()

    # -- sculpting
    def sculpt(self, solid, panels=None):
        """Fill the height maps from solid(x, y, z) -> bool, sampled at the middle of every plate."""
        for p in panels or self.panels:
            for i in range(p.H.shape[0]):
                for j in range(p.H.shape[1]):
                    u, v, k = j + p.u0 + 0.5, i + p.v0 + 0.5, 0
                    while k < 40 and solid(*p.to_xyz(u, v, (k + 0.5) * 0.4)):
                        k += 1
                    p.H[i, j] = k
        return self

    def paint(self, color_at):
        """color_at(x, y, z) -> colour code or None, asked at the surface of every cell."""
        for p in self.panels:
            for i, j in np.argwhere(p.H > 0):
                c = color_at(*p.to_xyz(j + p.u0 + 0.5, i + p.v0 + 0.5, p.H[i, j] * 0.4))
                if c is not None:
                    p.C[i, j] = c
        return self

    def build(self, **kw):
        n = 0
        for p in self.panels:
            if p is self.right:
                with self.m.mirrored():
                    n += 2 * p.build(self.core_color, **kw)
            else:
                n += p.build(self.core_color, **kw)
            self.m.step()
        return n
