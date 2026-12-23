"""Chassis and helpers for BrickHeadz-style figures (see references/brickheadz-guide.md).

    from brickheadz import *
    m = Model("My figure")
    b = BrickHead(m, skin=19)                          # 4x4 figure; size=3 for a child, pet or sidekick
    b.base()                                           # black 6x6 plate, two studs for the feet
    b.legs([0, 72, 72], hips=72)                       # or b.robe(color), b.peg()
    b.torso([[4, 4, 4, 4], [4, 15, 15, 4]], side=4)    # rows of bricks from the waist up, seen from the front
    b.arms(sleeve=4, hand=19)
    b.head()                                           # the cube: studs out on four sides
    b.eyes()                                           # always the same place
    b.hair(6)                                          # start for the hair: edit b.top, b.right, b.left, b.back
    b.build()                                          # height maps -> real plates, tiles and curved slopes
    m.write("x.ldr"); report(check(m))

This is separate from helmet.py: that one makes 8x8 display heads on a stand, this one 4x4 figures 8-10 cm high.
Only the height map class `Panel` is shared.

Coordinates in studs: x right, z towards the back, the figure stands on x = z = 0 and looks to -z.
Heights ("levels") are in plates above the table.  size 4 / size 3:
    base plate 0-1, tiles 1-2, legs 2-6 / 2-4, torso 6-13 / 4-9, neck plate 13-14 / none, head 14-24 / 9-17, crown plate 24-25 / 17-18

Panels are height maps as in helmet.py: H[v][u] = plates standing on that stud cell.
    front, back   u = x, v up from the chin      right, left   u = z (front is negative), v up from the chin
    top           u = x, v = z, standing on the crown plate
    chest, cape   front / back of the torso, only with torso(chest=...) / torso(cape=...)
The head has cells -2..1 on each axis and v 0..3; with size=3 cells -1..1 and v 0..2 (cell 0 is the middle one).
"""
import numpy as np

import lego
from helmet import Panel, box, ellipsoid, intersect, subtract, union  # noqa: F401  (re-exported)
from lego import B, F, Frame, L, Model, P, R, corner, mirror, seat_bounds, world  # noqa: F401
from check import check, report  # noqa: F401

# clip plates sit by their plate, not by the clip
for _p, _seat in (("11476", ((-20, 0, -10), (20, 8, 10))), ("61252", ((-10, 0, -10), (10, 8, 10))),
                  ("4085c", ((-10, 0, -10), (10, 8, 10))), ("15712", ((-10, 0, -10), (10, 8, 10)))):
    lego.SEAT.setdefault(_p, _seat)

EYE = "98138pz0"  # black 1x1 round tile with two white squares, BrickLink 98138pb072
GUTS = (13, 27, 4)  # brain (bright pink), stomach and heart: any colours, nobody sees them
BRICKS = {1: "3005", 2: "3004", 3: "3622", 4: "3010"}
ROW_PLATES = {1: "3024", 2: "3023", 3: "3623", 4: "3710"}
ROW_TILES = {1: "3070b", 2: "3069b", 3: "63864", 4: "2431"}


def runs(colors):
    """[4, 15, 15, 4] -> (start, length, colour) of equal neighbours."""
    out = []
    for i, c in enumerate(colors):
        if out and out[-1][2] == c:
            out[-1][1] += 1
        else:
            out.append([i, 1, c])
    return [tuple(r) for r in out]


class _Panel(Panel):
    """helmet.Panel for a cube of 4 or 3 studs; sym=True also works on an odd number of cells (cell 0 is the middle)."""
    odd = 0

    def _boxes(self, u0, u1, v0, v1, sym):
        return [self._box(u0, u1, v0, v1)] + ([self._box(self.odd - u1, self.odd - u0, v0, v1)] if sym else [])

    def _labels(self, H, k):
        """Under a covered cell without a stud of its own (every second corner of the cube) the first layer takes the
        colour of a neighbour that has one, so that a detail of a single cell still hangs on something."""
        lab = super()._labels(H, k)
        if k == 0:
            studs = {(v - self.v0, u - self.u0) for u, v in self.anchors["studs"]}
            for i, j in np.argwhere((lab > 0) & (H > 1) & self._over_core()):
                if (i, j) not in studs:
                    for q in ((i, j - 1), (i, j + 1), (i - 1, j), (i + 1, j)):
                        if q in studs and lab[q] >= 0:
                            lab[i, j] = 1 + 2 * self.C[q]
                            break
        return lab


class BrickHead:
    def __init__(self, model, skin=19, size=4, core=71, guts=GUTS, symmetric=True):
        """symmetric=False: b.left is a height map of its own instead of a copy of b.right."""
        if size not in (3, 4):
            raise ValueError("size must be 4 (normal figure) or 3 (child, pet, sidekick)")
        self.m, self.w, self.skin, self.size, self.core, self.guts = model, world(model), skin, size, core, guts
        self.symmetric = symmetric
        self.h = size / 2                             # half the width in studs
        big = size == 4
        self.LEGS, self.TORSO, self.NECK, self.HEAD, self.CROWN = (2, 6, 13, 14, 24) if big else (2, 4, 9, 9, 17)
        self.plate = "3031" if big else "11212"       # 4x4 / 3x3
        self.panels, self._late = [], []              # _late: parts that go on after the height maps
        self.chest = self.cape = None

    # ------------------------------------------------------------ base and lower body
    def base(self, color=0, middle=False, stands_on=None):
        """6x6 plate; tiles all round the one row of studs that holds the feet.

        middle=True: a 2x2 field of studs in the centre instead, for peg() and other single columns.
        """
        w = self.w
        w.put("3958", stands_on if stands_on is not None else color, -3, -3, 0)
        if middle:
            for x in (-2, 1):
                w.put("2431", color, x, -2, 1, R)
            w.put("33909", color, -1, -2, 1, F)       # studs of 33909 are on the side away from its face
            w.put("33909", color, -1, 0, 1, B)
        elif self.size == 4:
            w.put("87079", color, -2, -2, 1)
            w.put("41740", color, -2, 0, 1)
            w.put("2431", color, -2, 1, 1)
        else:                                         # half a stud off the grid, both ways
            for z in (-2, 1):
                w.put("2431", color, -2, z, 1)
            for x in (-2, 0):
                w.put("87580", color, x, -1, 1)
        self.m.step()
        return self

    def legs(self, colors, hips=None, feet=None):
        """colors: one per plate from the sole up (3 for size 4, 1 for size 3). hips: plate that joins both legs.

        feet: colour of shoes that stick out one stud to the front; they replace the lowest plate.
        """
        w, h = self.w, self.h
        n = self.TORSO - self.LEGS - 1
        colors = list(colors) if isinstance(colors, (list, tuple)) else [colors] * n
        if len(colors) != n:
            raise ValueError(f"{n} leg plate colours needed, from the sole up")
        z = -1 if self.size == 4 else -1.5
        for x in (-h, h - 1):
            for i, c in enumerate(colors):
                if i == 0 and feet is not None and self.size == 4:
                    w.put("3623", feet, x, z - 1, self.LEGS, R)
                else:
                    w.put("3023", c, x, z, self.LEGS + i, R)
        hips = colors[-1] if hips is None else hips
        if self.size == 4:
            w.put("3020", hips, -2, -1, self.LEGS + n)
        else:
            w.put("3021", hips, -1.5, -1.5, self.LEGS + n)
        self.m.step()
        return self

    def robe(self, colors, front=None):
        """Legs hidden by a skirt, dress or coat down to the ground. colors: one, or one per side stud of the front."""
        w, h, s = self.w, self.h, self.size
        colors = list(colors) if isinstance(colors, (list, tuple)) else [colors] * s
        side = colors[0]
        if s == 4:                                    # plate, brick course; the torso's 4x4 plate closes it
            w.put("3031", side, -2, -2, self.LEGS)
            for a, n, c in runs(front or colors):
                w.put(BRICKS[n], c, a - h, -2, self.LEGS + 1)
            w.put("3010", side, -2, 1, self.LEGS + 1)
            w.put("3003", self.core, -1, -1, self.LEGS + 1)
            for x in (-2, 1):
                w.put("3004", side, x, -1, self.LEGS + 1, R)
        else:                                         # two 3x3 plates
            w.put("11212", side, -1.5, -1.5, self.LEGS)
            w.put("11212", side, -1.5, -1.5, self.LEGS + 1)
        self.m.step()
        return self

    def peg(self, color=47, bricks=1):
        """Clear 2x2 column for something that floats or swims; needs base(middle=True) and size 4.

        Everything above moves up when the column is higher than the legs it replaces.
        """
        if self.size != 4:
            raise ValueError("peg() needs size 4")
        w = self.w
        for i in range(bricks):
            w.put("3003", color, -1, -1, self.LEGS + 3 * i)
        w.put("3022", color, -1, -1, self.LEGS + 3 * bricks)
        up = self.LEGS + 3 * bricks + 1 - self.TORSO
        for a in ("TORSO", "NECK", "HEAD", "CROWN"):
            setattr(self, a, getattr(self, a) + up)
        self.m.step()
        return self

    # ------------------------------------------------------------ torso
    def _panel(self, name, frame, u, v, to_xyz, studs, cover, color):
        p = _Panel(name, frame, u, v, to_xyz, {"studs": studs, "cover": cover}, color)
        p.odd = self.size % 2
        self.panels.append(p)
        return p

    def torso(self, rows=None, side=None, back=None, waist=None, collar=None, chest=None, cape=None):
        """rows: colours of the front, from the waist up, one list (or one colour) per course.

        size 4 has 2 courses of bricks, size 3 one brick and 2 plates (3 rows).
        collar: colour of the neck plate; size 3 has none, there it recolours the top row of plates all round.
        chest / cape: a colour turns the front / back wall into side studs with a height map 2 rows high on it
        (b.chest, b.cape), for beards, armour, bellies, coats, wings.
        """
        w, h, s, T = self.w, self.h, self.size, self.TORSO
        count = 2 if s == 4 else 3
        rows = [chest if chest is not None else self.skin] * count if rows is None else rows
        rows = rows if isinstance(rows, (list, tuple)) else [rows] * count
        rows = [list(r) if isinstance(r, (list, tuple)) else [r] * s for r in rows]
        if len(rows) != count or any(len(r) != s for r in rows):
            raise ValueError(f"torso rows: {count} rows of {s} colours, from the waist up")
        side = rows[0][0] if side is None else side
        back = side if back is None else back
        waist = side if waist is None else waist
        base = T
        if s == 4:
            w.put("3031", waist, -2, -2, T)
            base = T + 1
            heights = (3, 3)
            for i in (0, 1):
                w.put("3941", self.guts[1 + i], -1, -1, base + 3 * i)
            for x, face in ((-2, L), (1, R)):         # arm mounts: side studs one plate below the neck plate
                w.put("3023", side, x, -1, base, R)
                w.put("22885", side, x, -1, base + 1, face)
        else:
            heights = (3, 1, 1)
            w.put("3005", self.guts[1], -.5, -.5, base)
            for i in (3, 4):
                w.put("3024", self.guts[2], -.5, -.5, base + i)
            for x, face in ((-1.5, L), (.5, R)):
                w.put("32952", side, x, -.5, base, face)
        for name, z, face, out, special in (("chest", -h, F, -1, chest), ("cape", h - 1, B, 1, cape)):
            if special is not None:
                self._studded_wall(name, z, face, out, base, special, waist, side)
                continue
            y = base
            wall = rows if name == "chest" else [[back] * s] * count
            if s == 3 and collar is not None:
                wall = wall[:2] + [[collar] * s]
            for r, n in zip(wall, heights):
                for a, k, c in runs(r):
                    w.put((BRICKS if n == 3 else ROW_PLATES)[k], c, a - h, z, y)
                y += n
        if s == 4:                                    # the small cube stands on the torso without a plate between
            w.put(self.plate, side if collar is None else collar, -h, -h, self.NECK)
        self.m.step()
        return self

    def _studded_wall(self, name, z, face, out, base, color, waist, side):
        """Front or back of the torso made of 5-plate side-stud bricks, and the height map on it."""
        w, h, s = self.w, self.h, self.size
        lift = 1 if s == 4 else 0                     # size 4: a plate below, so the rows meet those of the arms
        if lift:
            w.put("3710", waist, -2, z, base)
            for a in (-2, 0):
                w.put("22885", side, a, z, base + 1, face)     # their ends show beside the arms
        else:
            w.put("22885", side, -1.5, z, base, face)
            w.put("32952", side, .5, z, base, face)
        cells = {(a, b) for a in self._cells() for b in (0, 1)}
        p = self._panel(name, self._frame(out * h, "z", base + lift), (self._cells()[0] - 2, self._cells()[-1] + 3),
                        (-4, 3), lambda u, v, d: (u, v, out * (h + d)), cells, cells, color)
        p.S[:] = 1
        p.set(p.u0 + 2, p.u1 - 2, 0, 2, 2)
        setattr(self, name, p)

    def arms(self, sleeve, hand, side="both", clip=True, w1=None):
        """Upper half sleeve, lower half hand. side: "both", "right" (x > 0) or "left".

        clip: True = the usual clip pointing down, it holds bars that run front to back; "upright" = a clip at the front
        edge for staffs and brooms, see hold(up=True); False = a smooth paw.  w1: colour of the sleeve's outer tile.
        """
        for s in (1, -1):
            if side in ("both", "right" if s > 0 else "left"):
                f = self._arm_frame(s)
                w1 = sleeve if w1 is None else w1
                if self.size == 4:
                    f.put("3023", hand, -1, 0, 0)
                    f.put("3023", sleeve, -1, 1, 0)
                    if clip == "upright":
                        f.put("3023", hand, -1, 0, 1)            # keeps the staff clear of the head
                        f.put("61252", hand, -1, 0, 2, "-u")
                        f.put("3070b", hand, 0, 0, 2)
                    else:
                        f.put("11476" if clip else "3069b", hand, -1, 0, 1, "-v")
                    f.put("3069b", w1, -1, 1, 1)
                else:
                    f.put("3023", hand if hand == sleeve else sleeve, 0, 0, 0, "-u")
                    if clip == "upright":
                        f.put("3024", hand, 0, 0, 1)
                        f.put("61252", hand, 0, 0, 2, "-u")
                    else:
                        f.put("61252" if clip else "3070b", hand, 0, 0, 1, "-v")
                    f.put("3070b", w1, 0, 1, 1)
        self.m.step()
        return self

    def _arm_frame(self, s):
        """Surface with the arm studs on the side s = 1 (right, +x) or -1: u = z, v = up."""
        level = self.TORSO + (2 if self.size == 4 else 0)
        shift = 0 if self.size == 4 else -10
        return Frame(self.m, P(s * self.h * 20, level * 8, shift), (0, 0, 1), (0, -1, 0), (s, 0, 0))

    def hold(self, part, color, side="right", slide=0.0, up=False):
        """Put a bar (30374, 87994 ...) or anything else modelled along its y axis into the hand.

        The usual clip holds it front to back; slide (in studs, + = towards the front) shifts it.
        up=True: upright, for a hand made with arms(clip="upright"); + slides it up, and it never reaches into the base.
        """
        f = self._arm_frame(1 if side == "right" else -1)
        lo, hi = lego.body_bounds(part)
        first = -20 if self.size == 4 else 0          # u of the hand's front edge
        if up:
            c, M = f.O + f.N * 22 + f.U * (first - 10) + f.V * (10 + 20 * slide), np.eye(3)
            c[1] = min(c[1], -13 - (hi[1] - lo[1]) / 2)   # not into the studs of the base
        else:
            c = f.O + f.N * 14 + f.U * (first + (20 if self.size == 4 else 10) - 20 * slide) - f.V * 10
            M = np.column_stack([(1, 0, 0), (0, 0, 1), (0, -1, 0)]).astype(float)
        self.m.add(part, color, c - M @ ((lo + hi) / 2), M)
        return self

    def clipped(self, frame, u, v, w, clip_color, part, color, grip=0.0, along="v", flip=False):
        """Clip tile 15712 at cell (u, v), level w of a frame, holding a part that is modelled along its y axis.

        grip: y of the middle of the part's handle (swords 98370: 7, bars: half their length).  along: "u" or "v".
        The part's -y end (the blade of a sword) points to +v / +u, with flip=True to -v / -u.
        """
        frame.put("15712", clip_color, u, v, w, "+v" if along == "v" else "+u")
        axis, side = (frame.V, frame.U) if along == "v" else (frame.U, frame.V)
        axis = -axis if flip else axis
        M = np.column_stack([np.cross(-axis, side), -axis, side])   # guard (local z) flat along the surface
        c = frame.O + frame.U * (u * 20 + 10) + frame.V * (v * 20 + 10) + frame.N * (w * 8 + 14)
        self.m.add(part, color, c - M @ np.array([0.0, grip, 0.0]), M)
        return self

    # ------------------------------------------------------------ head
    def _cells(self):
        return range(-2, 2) if self.size == 4 else range(-1, 2)

    def _frame(self, off, axis, level, rise=0):
        """Vertical surface at off studs along axis "x" or "z"; cell (0, 0) starts at its origin."""
        shift = 0 if self.size == 4 else -10
        n = np.sign(off)
        y = level * 8 + rise
        if axis == "z":
            return Frame(self.m, P(shift, y, off * 20), (1, 0, 0), (0, -1, 0), (0, 0, n))
        return Frame(self.m, P(off * 20, y, shift), (0, 0, 1), (0, -1, 0), (n, 0, 0))

    def head(self):
        """The cube. Every side gets a height map of 2 plates in the skin colour, the crown stays studded."""
        w, h, s, H = self.w, self.h, self.size, self.HEAD
        studs = {k: set() for k in ("front", "back", "right", "left")}

        def ring(y, rows, bricks, color=self.core):
            for part, x, z, face, name, cells in bricks:
                w.put(part, color, x, z, y, face)
                studs[name] |= {(c, r) for c in cells for r in rows}
        if s == 4:
            for i in (0, 1):                          # 2 courses of 6 bricks; the corners belong to the sides, then front
                a, b = ((-2, 0), (-1,)) if i == 1 else ((-1,), (-2, 0))
                ring(H + 5 * i, (2 * i, 2 * i + 1),
                     [("22885", x, z, f, n, (x, x + 1)) for x in a for z, f, n in ((-2, F, "front"), (1, B, "back"))]
                     + [("22885", x, z, f, n, (z, z + 1)) for z in b for x, f, n in ((1, R, "right"), (-2, L, "left"))])
            for part, c, y in (("3003", self.guts[1], 0), ("3003", self.guts[2], 3), ("4032a", self.core, 6),
                               ("3003", self.guts[0], 7)):
                w.put(part, c, -1, -1, H + y)
            rise, nv = 0, 4
        else:
            # pinwheels round one stud: a brick with its side stud 10 below the top, then a 5-plate brick whose lower
            # stud is 10 above the bottom: 20 apart, so three rows line up on 8 plates
            ring(H, (0,), [("11211", -1.5, -1.5, F, "front", (-1, 0)), ("11211", .5, -1.5, R, "right", (-1, 0)),
                           ("11211", -.5, .5, B, "back", (0, 1)), ("11211", -1.5, -.5, L, "left", (0, 1))],
                 self.skin)                           # its lowest 4 LDU show under the panels
            ring(H + 3, (1, 2), [("22885", -.5, -1.5, F, "front", (0, 1)), ("22885", .5, -.5, R, "right", (0, 1)),
                                 ("22885", -1.5, .5, B, "back", (-1, 0)), ("22885", -1.5, -1.5, L, "left", (-1, 0))])
            for part, c, y in (("3024", self.guts[1], 0), ("3005", self.guts[2], 1), ("3024", self.guts[1], 4),
                               ("3005", self.guts[0], 5)):
                w.put(part, c, -.5, -.5, H + y)
            rise, nv = 4, 3
        w.put(self.plate, self.skin, -h, -h, self.CROWN)
        self._crown = len(self.m.items) - 1
        self.m.step()
        c0, c1 = self._cells()[0], self._cells()[-1] + 1
        self.rows = nv
        mid = 0 if s == 4 else -.5                    # cell index -> x of its lower edge
        cover = {(a, b) for a in self._cells() for b in range(nv)}
        v = (-6, nv + 4)
        for name, axis, off in (("front", "z", -h), ("back", "z", h), ("right", "x", h), ("left", "x", -h)):
            def xyz(u, v, d, axis=axis, n=np.sign(off)):
                return (u + mid, v, n * (h + d)) if axis == "z" else (n * (h + d), v, u + mid)
            setattr(self, name, self._panel(name, self._frame(off, axis, H, rise), (c0 - 3, c1 + 3), v, xyz,
                                            studs[name], cover, self.skin))
            p = getattr(self, name)
            p.S[:] = 1
            p.set(c0, c1, 0, nv, 2)
        sq = {(a, b) for a in self._cells() for b in self._cells()}
        shift = 0 if s == 4 else -10
        self.top = self._panel("top", Frame(self.m, P(shift, (self.CROWN + 1) * 8, shift), (1, 0, 0), (0, 0, 1), (0, -1, 0)),
                               (c0 - 3, c1 + 3), (c0 - 3, c1 + 3), lambda u, v, d: (u + mid, nv + .4 + d, v + mid),
                               sq, sq, self.skin)
        return self

    def eyes(self, color=0, part=EYE, row=1, holder=None, spread=None):
        """Two 1x1 round tiles in the outer columns of the second row from the chin, one plate proud of the face.

        holder: colour of that row of the face (default: whatever the height map says there).
        row, spread: other row / other column (0 = the inner pair) for a character that needs it.
        """
        f = self.front
        c0, c1 = self._cells()[0], self._cells()[-1] + 1
        u = (c0 if spread is None else -1 - spread if self.size == 4 else -spread)
        cols = (u, f.odd - u - 1)
        if holder is not None:
            f.color(c0, c1, row, row + 1, holder)
        i = row - f.v0
        across = {int(x) for x in f.C[i, c0 - f.u0:c1 - f.u0]}
        level = f.height(c0, row)
        whole = (f.H[i, c0 - f.u0:c1 - f.u0] == level).all()
        one_piece = self.size == 4 and len(across) == 1 and spread is None and whole and level >= 2
        if one_piece:
            f.set(c0, c1, row, row + 1, level - 1).smooth(c0, c1, row, row + 1, "stud")
            self._late.append((f, "41740", across.pop(), c0, row, level - 1))   # one part: stud, smooth, smooth, stud
        else:
            for a in cols:
                f.smooth(a, a + 1, row, row + 1, "stud")
        for a in cols:
            self._late.append((f, part, color, a, row, f.height(a, row) + one_piece))
        return self

    def nose(self, color, part="98138", row=0, holder=None, panel=None):
        """One round tile (or other 1x1 part) in the middle of the face: nose, open mouth; or of b.chest: button, medal.

        Four columns have no middle stud, so a jumper 15573 of the colour holder goes on the two inner ones.
        """
        p = panel or self.front
        a, b = (-1, 1) if self.size == 4 else (0, 1)
        w = max(p.height(a, row), 2)
        holder = int(p.C[row - p.v0, a - p.u0]) if holder is None else holder
        if self.size == 4:
            p.set(a, b, row, row + 1, w - 1).smooth(a, b, row, row + 1, "stud")
            self._late += [(p, "15573", holder, -1, row, w - 1), (p, part, color, -.5, row, w)]
        else:
            p.color(a, b, row, row + 1, holder).smooth(a, b, row, row + 1, "stud")
            self._late.append((p, part, color, 0, row, w))
        return self

    # ------------------------------------------------------------ hair and finish
    def hair(self, color, style=None, fringe=0, sideburns=1):
        """Paint and shape a simple head of hair as a start; edit the height maps afterwards.

        style "flat": the studded crown plate in the hair colour (the only one for size 3, as in the official small
        figures). "dome": curved slopes that meet in the middle (default for size 4).
        fringe: rows of the face covered by hair.  sideburns: rows left free of hair at the front of the sides.
        """
        c0, c1, nv = self._cells()[0], self._cells()[-1] + 1, self.rows
        style = style or ("dome" if self.size == 4 else "flat")
        if style not in ("dome", "flat") or (style == "dome" and self.size == 3):
            raise ValueError('style: "dome" (size 4 only) or "flat"')
        self.crown(color)
        self.back.color(-9, 9, -9, 9, color)
        for p in (self.right, self.left):
            p.color(-9, 9, -9, 9, color)
            p.color(c0, c0 + 1, 0, max(0, nv - sideburns), self.skin)
        if fringe:
            self.front.color(c0, c1, nv - fringe, nv, color)
        self.top.C[:] = color
        if style == "dome":
            self.top.set(c0, c1, c0, c1, 2)
            self.top.set(c0 + 1, c1 - 1, c0, c1, 3)
            self.top.smooth()
        return self

    def crown(self, color):
        """Colour of the plate that closes the cube (the hair line)."""
        _, pos, M, part = self.m.items[self._crown]
        self.m.items[self._crown] = (color, pos, M, part)
        return self

    def build(self, **kw):
        """Turn all height maps into parts. Returns the number of parts added."""
        n = 0
        for p in self.panels:
            if p is getattr(self, "left", None) and self.symmetric:
                p.H, p.C, p.S = self.right.H.copy(), self.right.C.copy(), self.right.S.copy()
                if self.size == 4:
                    continue                          # done as the mirror image of the right side
            if p is getattr(self, "right", None) and self.symmetric and self.size == 4:
                with self.m.mirrored():
                    n += 2 * p.build(self.core, **kw)
            else:
                n += p.build(self.core, **kw)
            self.m.step()
        for p, part, c, u, v, w in self._late:
            p.frame.put(part, c, u, v, w)
        self.m.step()
        return n


def lineup(name, figures, gap=1):
    """Several finished models side by side in one, gap studs between their 6x6 base plates."""
    out = Model(name)
    for i, m in enumerate(figures):
        dx = (i - (len(figures) - 1) / 2) * (6 + gap) * 20
        for it in m.items:
            out.items.append(it if it == "STEP" else (it[0], it[1] + np.array([dx, 0, 0]), it[2], it[3]))
        out.step()
    return out
