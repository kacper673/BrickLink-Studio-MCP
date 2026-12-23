"""Deadpool: a smooth cloth mask (archetype B) with tall oval eye patches, narrow white eyes and a seam down the middle.

    python build_deadpool.py          writes Deadpool_Mask.ldr next to this file and checks it
    python build_deadpool.py --io     also converts it to .io for BrickLink Studio
    python build_deadpool.py --fast   fewer tiling attempts, for trying things out
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
from lego import server  # noqa: E402

RED, BLACK, WHITE, LBG = 4, 0, 15, 71

m = Model("Deadpool Mask")
h = Helmet(m, skin=RED, core=LBG, plate=RED)
f, r, b, t = h.front, h.right, h.back, h.top
for p in h.panels:
    p.smooth()
for p in (f, b, t):
    p.seam(0)                                      # the mask is sewn together along the middle

# 1. shape, by hand: every side is a vault that curves up and down only, so the curved slopes all lie in one direction
f.vault((3, 4, 4, 5, 6, 7, 6, 6, 6, 6, 5, 5), (0, 0, 1, 2), -2)            # chin, mouth, nose, brow
b.vault((2, 3, 4, 5, 6, 7, 7, 7, 7, 6, 5), (0, 0, 1, 2), -1)
t.vault((3, 4, 5, 6, 7, 8, 8, 8, 7, 6, 5, 4), (0, 0, 1, 2), -6)
t.set(-4, 4, -10, -6, 0).set(-4, 4, 6, 10, 0).set(3, 4, -6, -5, 0, sym=True).set(3, 4, 5, 6, 0, sym=True)
r.set(-10, 10, -4, 14, 0)
for v, top in zip(range(0, 12), (2, 3, 4, 5, 5, 5, 5, 5, 5, 4, 3, 2)):
    for z, drop in zip(range(-5, 6), (2, 1, 0, 0, 0, 0, 0, 0, 0, 1, 2)):
        r.set(z, z + 1, v, v + 1, max(top - drop, 0))
r.set(-5, -4, 9, 12, 0).set(4, 6, 10, 12, 0)                                # follow the crown
r.set(-4, -2, 11, 12, 0).set(2, 4, 11, 12, 0)
f.set(-4, 4, -2, -1, 0).set(-2, 2, -2, -1, 3)                               # the jaw is narrower than the skull
f.set(-4, 4, -1, 0, 0).set(-3, 3, -1, 0, 2).set(-2, 2, -1, 0, 4)
b.set(2, 4, -1, 0, 0, sym=True)

# 2. eye patches: flat ovals that reach from the forehead to the cheek and run on round the temple
f.set(1, 4, 2, 9, 4, sym=True).color(1, 4, 2, 9, BLACK, sym=True).smooth(1, 4, 2, 9, "stud", sym=True)
for u in (1, 3):
    for v in (2, 8):
        f.color(u, u + 1, v, v + 1, RED, sym=True)                         # shows beside the rounded corners
r.set(-6, -5, 3, 8, 2).set(-5, -4, 3, 8, 3).color(-6, -4, 3, 8, BLACK)


def patch():
    """Tiles of one patch, x > 0, one plate thick on the flat."""
    g = f.frame
    for v, sv in ((2, -1), (8, 1)):
        g.put("25269", BLACK, 1, v, 4, corner("25269", -1, sv))
        g.put("3070b", BLACK, 2, v, 4)
        g.put("25269", BLACK, 3, v, 4, corner("25269", 1, sv))
    for v in (3, 6, 7):
        g.put("63864", BLACK, 1, v, 4)
    # the eye: a slanted white slit, low at the nose
    g.put("5092", WHITE, 1, 4, 4, "-u")
    g.put("5092", WHITE, 2, 5, 4, "-u")
    g.put("25269", WHITE, 3, 4, 4, corner("25269", 1, -1))
    g.put("3070b", BLACK, 1, 5, 4)


if __name__ == "__main__":
    h.build(tries=4 if "--fast" in sys.argv else 24)
    with m.mirrored():
        patch()
    out = HERE / "Deadpool_Mask.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
