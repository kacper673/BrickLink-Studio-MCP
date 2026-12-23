"""Wolverine: a yellow cowl that ends in a point on the nose, a black eye mask and two large fins; mouth and beard are open.

    python build_wolverine.py          writes Wolverine_Mask.ldr next to this file and checks it
    python build_wolverine.py --io     also converts it to .io for BrickLink Studio
    python build_wolverine.py --fast   fewer tiling attempts, for trying things out
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
from lego import server  # noqa: E402

YELLOW, BLACK, WHITE, SKIN, BEARD, LIPS, LBG, DBG = 14, 0, 15, 78, 70, 92, 71, 72
RARE = {YELLOW: {"41539", "11212"}, BEARD: {"41539", "78329"},       # plates that do not exist in that colour
        SKIN: {"78329", "3666", "3460", "3795", "3034", "11212", "3031", "3032", "3035", "3958", "3036", "41539"}}

m = Model("Wolverine Mask")
h = Helmet(m, skin=BLACK, core=LBG, plate=YELLOW)          # black: the floor plate shows under the beard
f, r, b, t = h.front, h.right, h.back, h.top
for p in h.panels:
    p.smooth().color(-20, 20, -20, 20, YELLOW)


# 1. cowl, by hand: every side is a vault that curves up and down only
f.vault((6, 6, 6, 6, 5, 4), (0, 0, 0, 1), 4)
b.vault((2, 3, 4, 5, 6, 7, 7, 7, 7, 6, 5), (0, 0, 1, 2), -1)
t.vault((3, 4, 5, 6, 7, 8, 8, 8, 7, 6, 5, 4), (0, 0, 1, 2), -6)
t.set(-4, 4, -10, -6, 0).set(-4, 4, 6, 10, 0).set(3, 4, -6, -5, 0, sym=True).set(3, 4, 5, 6, 0, sym=True)
b.set(2, 4, -1, 0, 0, sym=True)
r.set(-10, 10, -4, 14, 0)
for v, top in zip(range(0, 12), (2, 3, 4, 5, 5, 5, 5, 5, 5, 4, 3, 2)):
    for z, drop in zip(range(-5, 6), (2, 1, 0, 0, 0, 0, 0, 0, 0, 1, 2)):
        r.set(z, z + 1, v, v + 1, max(top - drop, 0))
r.set(-5, -4, 9, 12, 0).set(4, 6, 10, 12, 0).set(-4, -2, 11, 12, 0).set(2, 4, 11, 12, 0)

# 2. eye mask: black, its upper edge climbs from the nose to the temple, the eyes lie deep under it
f.set(1, 4, 5, 8, 5, sym=True).set(1, 3, 7, 8, 6, sym=True).set(1, 2, 6, 7, 6, sym=True)
f.smooth(1, 4, 5, 6, "stud", sym=True).smooth(2, 4, 6, 7, "stud", sym=True).smooth(3, 4, 7, 8, "stud", sym=True)
f.color(2, 4, 5, 6, BLACK, sym=True).color(3, 4, 6, 7, BLACK, sym=True)
f.set(1, 4, 4, 5, 3, sym=True).color(1, 4, 4, 5, BLACK, sym=True).smooth(1, 4, 4, 5, "stud", sym=True)
f.set(1, 4, 3, 4, 6, sym=True).color(1, 4, 3, 4, BLACK, sym=True).smooth(1, 4, 3, 4, "tile", sym=True)
r.color(-5, -4, 3, 8, BLACK).color(-4, -2, 3, 9, BLACK).color(-2, 3, 3, 10, BLACK)

# 3. nose: the cowl runs down to a point
f.set(-1, 1, 2, 4, 6).smooth(-1, 1, 2, 4, "stud")

# 4. face below the mask: skin smooth, beard with studs
f.set(-4, 4, 0, 2, 4).color(-4, 4, 0, 2, BEARD).smooth(-4, 4, -4, 2, "stud")
f.set(1, 3, 2, 3, 5, sym=True).color(1, 4, 2, 3, SKIN, sym=True).smooth(1, 3, 2, 3, "stud", sym=True)
f.set(3, 4, 1, 3, 3, sym=True).color(3, 4, 1, 3, SKIN, sym=True).smooth(3, 4, 1, 3, "tile", sym=True)
f.set(3, 4, 0, 1, 3, sym=True)
f.set(-1, 1, 0, 1, 3).color(-1, 1, 0, 1, LIPS).smooth(-1, 1, 0, 1, "tile")
f.set(-3, 3, -1, 0, 4).set(-2, 2, -1, 0, 5).set(-2, 2, -2, -1, 4).color(-4, 4, -2, 0, BEARD)
r.set(-5, -4, 0, 3, 2).set(-4, -3, 0, 3, 3).color(-5, -3, 0, 3, BEARD).smooth(-5, -3, 0, 3, "stud")

# 5. cheek guards, and the pocket for the hinges of the fins
r.set(-3, 0, -1, 3, 4).set(-3, -1, -2, -1, 3).color(-3, 0, -2, 3, BLACK).smooth(-3, 0, -2, 3, "tile")
r.set(0, 2, 4, 9, 2).smooth(0, 2, 4, 9, "stud")
r.set(-1, 0, 3, 9, 3).set(0, 3, 3, 4, 3).smooth(-1, 0, 3, 9, "tile")         # room for the blade's front edge


def mask():
    """Hand-placed tiles, x > 0: the slanted brow, the eye and the point of the nose."""
    g = f.frame
    g.put("5092", BLACK, 1, 5, 5, "-u")
    g.put("3070b", BLACK, 3, 5, 5)
    g.put("5092", BLACK, 2, 6, 5, "-u")
    g.put("25269", BLACK, 3, 7, 5, corner("25269", -1, 1))
    g.put("5092", WHITE, 1, 4, 3, "-u")
    g.put("5092", BLACK, 1, 2, 5, "+u")
    g.put("5091", YELLOW, 0, 2, 6, "-v")


def fin():
    """One fin, x > 0: a flat blade on two brick hinges, swung out 25 degrees; u runs up, v to the back.

    This frame is a mirror image of the panels' (N x U = -V), so the wedges are the opposite ones of the pair.
    """
    e = r.frame
    e.joint("3937", DBG, 0, 7, 2, "+u", "6134", DBG, 25)
    c = e.joint("3937", DBG, 0, 4, 2, "+u", "6134", DBG, 25)
    # outline
    c.put("3958", BLACK, -2, 0, 0)
    c.put("78443", BLACK, -2, 6, 0, "-u")
    c.put("54384", BLACK, 4, 5, 0, "+u")
    c.put("41769", BLACK, 4, 1, 0, "-v")
    # second layer ties the four together, tiles round the rim
    c.put("3032", BLACK, -1, 1, 1, "-u")
    c.put("3020", BLACK, 3, 1, 1, "-u")
    c.put("54384", BLACK, 3, 5, 1, "+u")
    c.put("6636", BLACK, -2, 0, 1, "-u")
    c.put("2431", BLACK, -1, 0, 1)
    c.put("3070b", BLACK, 3, 0, 1)
    c.put("3070b", BLACK, 9, 7, 1)
    for u in (-1, 1):
        c.put("69729", BLACK, u, 1, 2, "-u")
    c.put("87079", BLACK, 3, 1, 2, "-u")
    c.put("3068b", BLACK, 3, 5, 2)
    c.put("3070b", BLACK, 5, 6, 2)
    for u, v in ((3, 7), (6, 7)):
        c.put("63864", BLACK, u, v, 2)
    # inner face
    for u in (-2, 0, 2):
        for v in (2, 4):
            c.put("11203", BLACK, u, v, -1)


if __name__ == "__main__":
    h.build(tries=4 if "--fast" in sys.argv else 24, rare=RARE)
    with m.mirrored():
        mask()
        fin()
    out = HERE / "Wolverine_Mask.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
