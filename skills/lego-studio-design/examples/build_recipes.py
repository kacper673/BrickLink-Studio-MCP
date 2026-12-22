"""Feature recipes from references/helmet-guide.md on one (made-up) robot head, so each can be copied as it is.

    python build_recipes.py [--io]
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
from lego import server  # noqa: E402

BLUE, WHITE, BLACK, LBG, YELLOW = 1, 15, 0, 71, 14

m = Model("Recipe Head")
h = Helmet(m, skin=BLUE, core=LBG, plate=YELLOW)
h.sculpt(ellipsoid(0, 5, 0, 6.0, 7.8, 6.6, 2.6))
f, r, t = h.front, h.right, h.top
for p in h.panels:
    p.smooth()

# round eye: a flat 2x2 well, one plate deeper than its surroundings, with a round tile in it
f.set(1, 3, 4, 6, 3, sym=True).smooth(1, 3, 4, 6, "stud", sym=True).color(1, 3, 4, 6, BLACK, sym=True)

# mouth grille: a flat strip of studs for 1x2 grille tiles
f.set(-2, 2, 1, 3, 4).smooth(-2, 2, 1, 3, "stud").color(-2, 2, 1, 3, BLACK)

# ear disc: a flat 4x4 on the side, round plate and round tile on top
r.set(-2, 2, 3, 7, 5).smooth(-2, 2, 3, 7, "stud")

# crest: three plates higher along the middle of the crown, in its own colour
t.raise_(-1, 1, -5, 5, 3).color(-1, 1, -5, 5, YELLOW).smooth(-1, 1, -5, 5, "tile")

# tilted brow: studs for the clip plate in row 8, a deeper pocket below for the plate that swings in it
f.set(1, 3, 8, 9, 3, sym=True).smooth(1, 3, 8, 9, "stud", sym=True)
f.set(1, 3, 6, 8, 2, sym=True).smooth(1, 3, 6, 8, "tile", sym=True).color(1, 3, 6, 8, BLACK, sym=True)

if __name__ == "__main__":
    h.build()
    f.frame.put("14769", WHITE, 1, 4, 3, sym=True)
    for u in (-2, 0):
        for v in (1, 2):
            f.frame.put("2412b", LBG, u, v, 4)
    with m.mirrored():
        r.frame.put("60474", LBG, -2, 3, 5)
        r.frame.put("14769", YELLOW, -1, 4, 6)
        # brow: clip plate on the head, bar plate hooked to it and leaning out over the eye
        b = f.frame.joint("60470b", BLUE, 1, 8, 3, "-v", "48336", BLUE, 35)
        b.put("3069b", YELLOW, -1, 0, 0)
    for p in h.panels:
        print(p.show())
    out = HERE / "Recipe_Head.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
