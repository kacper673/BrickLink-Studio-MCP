"""Galactus in his classic helmet: a tall crown on a raised core, an open face and two chevron horns.

    python build_galactus.py          writes Galactus_Head.ldr next to this file and checks it
    python build_galactus.py --io     also converts it to .io for BrickLink Studio
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
import lego  # noqa: E402
from lego import server  # noqa: E402

HELM, BLUE, SKIN, BLACK, WHITE, DBG, LIPS, LBG = 26, 1, 78, 0, 15, 72, 92, 71

m = Model("Galactus Head")
h = Helmet(m, skin=HELM, core=DBG, plate=BLUE, extra=2)
TOP = h.height                           # 14


# 1. shape: a bucket that widens upwards in three tiers, each edge a plate or two proud of the one below
def bucket(x, y, z):
    tier = 0 if y < 6 else 1 if y < 10 else 2
    if not -2 <= y <= TOP + 0.9:
        return False
    rx, rz = (5.3, 6.0, 6.5)[tier], (5.6, 6.4, 6.9)[tier]
    return abs(x / rx) ** 3 + abs(z / rz) ** 3 <= 1


h.sculpt(bucket)
f, r, b, t = h.front, h.right, h.back, h.top
for p in h.panels:
    p.smooth()

# 2. face: an open window in the helmet, two plates deep, between cheek guards and a chin bar
f.set(-3, 3, -1, 4, 3).color(-3, 3, -1, 4, SKIN).smooth(-3, 3, -1, 4, "tile")
f.set(-3, 3, 2, 4, 2).set(-1, 1, 2, 4, 5)                       # hollow cheeks, nose
f.set(-2, 2, 0, 1, 2).color(-2, 2, 0, 1, LIPS)                  # mouth: a groove between lip and chin
f.set(-2, 2, -1, 0, 4)                                          # chin
f.set(-4, 4, -2, -1, 5).set(-4, -3, -1, 6, 4).set(3, 4, -1, 6, 4)  # chin bar, cheek guards
# mask: slanted eye slots in shadow, the brow above them higher towards the nose, a point on each cheek
f.set(-3, 3, 4, 6, 4).smooth(-4, 4, 4, 6, "tile").raise_(-2, 2, 5, 6, 1)
f.set(1, 3, 4, 5, 2, sym=True).color(1, 3, 4, 5, BLACK, sym=True).smooth(1, 3, 4, 5, "stud", sym=True)
f.set(2, 3, 3, 4, 4, sym=True).color(2, 3, 3, 4, HELM, sym=True)

# 3. forehead: a raised shield with vents and a blue gem, brow in front of everything
f.raise_(-2, 2, 6, 14, 1).raise_(-4, 4, 6, 7, 1)
f.set(-2, 2, 7, 9, 5).color(-2, 2, 7, 9, BLACK).smooth(-2, 2, 7, 9, "stud")
f.set(-2, 2, 9, 13, 7).smooth(-2, 2, 9, 14, "tile").smooth(-1, 1, 10, 12, "stud")

# 4. crown: hollow, with a rim that has a tooth on every side and a dome on the front one
t.set(-4, 4, -5, 5, 2).smooth(-4, 4, -10, 10, "tile")
t.set(-4, 4, -7, -5, 4).set(-2, 2, -8, -5, 6).set(-4, 4, 5, 7, 4).set(-2, 2, 5, 7, 6)
t.set(-4, -3, -7, -6, 0).set(3, 4, -7, -6, 0).set(-4, -3, 6, 7, 0).set(3, 4, 6, 7, 0)
t.smooth(-1, 1, -7, -5, "stud")
r.set(-2, 2, 15, 16, 5).smooth(-2, 2, 15, 16, "tile")

# 5. ears: flat 4x4 seat for the horn mounts
r.set(-2, 2, 2, 6, 5).smooth(-2, 2, 2, 6, "stud")
for u in (-2, 1):
    for v in (2, 5):
        r.smooth(u, u + 1, v, v + 1, "tile")   # the corners show beside the round plate


def horn():
    """One chevron horn, x > 0.

    The chevron is a right angle built on its own grid and turned by 36.87 degrees (a 3-4-5 triangle).  It turns on a
    2x2 turntable; a second stud, 3.5 studs along the arm and half a stud up, lands on the helmet's grid again at
    (2.5, 2.5) and locks the angle.
    """
    e = r.frame
    e.put("60474", BLUE, -2, 2, 5)
    e.put("4032b", BLUE, -1, 3, 6)                                # lifts the mount clear of the disc's studs
    e.put("22885", BLACK, -1, 3, 7, "-u")
    e.put("22885", BLACK, 0, 3, 7, "+u")
    e.put("14769", BLUE, -1, 3, 12)
    x, up, front = np.array([1.0, 0, 0]), np.array([0, -1.0, 0]), np.array([0, 0, -1.0])
    a = Frame(m, P(7.8 * 20, FLOOR + 80, -20), x, up, front)      # (0, 0) = middle of the four side studs
    Frame(m, P(7.8 * 20, FLOOR + 80, 20), x, up, -front).put("3068b", BLACK, -1, -1, 0)
    a.put("2420", BLACK, -1, -1, 0, corner("2420", 1, 1))
    a.put("2450", BLACK, 0, 0, 0, corner("2450", -1, 1))
    a.put("3680", BLACK, -1, -1, 1)
    for w in (1, 2):
        a.put("6141", BLACK, 2, 2, w)
    c = Frame(m, a.O + front * 24, 0.8 * x + 0.6 * up, -0.6 * x + 0.8 * up, front)
    # lower arm: u -1..8, v -1..1; upper arm: u 6..8, v -1..15 with a slanted tip
    c.put("3679", LBG, -0.875, -0.875, -1)
    c.put("3034", HELM, -1, -1, 0)
    c.put("3023", HELM, 7, -1, 0, "-u")
    c.put("3034", HELM, 6, 1, 0, "-u")
    c.put("3023", HELM, -1, -1, 1, "-u")
    c.put("3795", HELM, 0, -1, 1)
    c.put("3795", HELM, 6, -1, 1, "-u")
    c.put("3795", HELM, 6, 5, 1, "-u")
    c.put("3021", HELM, 6, 9, 0, "-u")
    c.put("41770", HELM, 6, 11, 1, "+v")
    c.put("87079", HELM, -1, -1, 2)
    c.put("26603", HELM, 3, -1, 2)
    c.put("87079", HELM, 6, -1, 2, "-u")
    c.put("87079", HELM, 6, 3, 2, "-u")
    c.put("26603", HELM, 6, 7, 2, "-u")
    c.put("5092", HELM, 6, 10, 2, "+v")
    c.put("63864", HELM, 7, 10, 2, "-u")
    c.put("3069b", HELM, 7, 13, 2, "-u")
    # back: inverted tiles, smooth below, wherever the turntable and the locking stud leave room
    for u, v in ((4, -1), (6, -1), (6, 1), (6, 3), (6, 5), (6, 7), (6, 9)):
        c.put("11203", HELM, u, v, -1)
    return c


# Plates and tiles that no set has in magenta -> smaller ones that do exist: (part, column, row) in studs, long side first
SPLIT = {
    "41539": (8, 8, [("3035", 0, 0, 8, 4), ("3035", 0, 4, 8, 4)]),
    "69729": (6, 2, [("87079", 0, 0, 4, 2), ("3068b", 4, 0, 2, 2)]),
    "11212": (3, 3, [("3021", 0, 0, 3, 2), ("3623", 0, 2, 3, 1)]),
    "78329": (5, 1, [("3710", 0, 0, 4, 1), ("3024", 4, 0, 1, 1)]),
}


def split_rare(color):
    """Replace parts of SPLIT in that colour; layers of 8x8 plates get their seams crosswise."""
    out = []
    for it in m.items:
        if it == "STEP" or it[0] != color or it[3] not in SPLIT:
            out.append(it)
            continue
        c, pos, M, part = it
        lo, hi = lego.body_bounds(part)
        size = np.round((hi - lo) / 20)
        a, b = (0, 2) if size[0] >= size[2] else (2, 0)       # long and short axis of the old part
        if part == "41539":
            key = round(float(pos @ M[:, 1]) / 8)
            if key % 2:
                a, b = b, a
        for new, i, j, du, dv in SPLIT[part][2]:
            nlo, nhi = lego.body_bounds(new)
            nsize = np.round((nhi - nlo) / 20)
            N = np.eye(3)
            if (nsize[0] >= nsize[2]) != (a == 0) and du != dv:
                N = np.array([[0.0, 0, 1], [0, 1, 0], [-1, 0, 0]])
            centre = np.zeros(3)
            centre[a], centre[b] = lo[a] + (i + du / 2) * 20, lo[b] + (j + dv / 2) * 20
            out.append((c, pos + M @ (centre - N @ ((nlo + nhi) / 2) * [1, 0, 1]), M @ N, new))
    m.items[:] = out


if __name__ == "__main__":
    fast = "--fast" in sys.argv
    h.build(tries=4 if fast else 24)
    g = f.frame
    g.put("5092", WHITE, 1, 4, 2, "-u", sym=True)
    for u in (-2, 0):
        for v in (7, 8):
            g.put("2412b", DBG, u, v, 5)
    g.put("14769", BLUE, -1, 10, 7)
    t.frame.put("30367c", HELM, -1, -7, 6)
    with m.mirrored():
        horn()
    split_rare(HELM)
    out = HERE / "Galactus_Head.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
