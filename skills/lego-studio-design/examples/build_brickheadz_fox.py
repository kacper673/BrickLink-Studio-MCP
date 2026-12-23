"""Worked example for references/brickheadz-guide.md: a small 3x3 figure - a fox cub.

    python build_brickheadz_fox.py [--io]

Shows: size=3, an animal: snout, two-coloured face, ears on the crown, paws instead of hands, a tail on the back.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

ORANGE, WHITE, BROWN, BLACK = 25, 15, 308, 0

m = Model("Fox cub")
b = BrickHead(m, skin=ORANGE, size=3)
b.base()
b.legs(BROWN, hips=ORANGE)
b.torso([[ORANGE, WHITE, ORANGE]] * 3, side=ORANGE, cape=ORANGE)
b.arms(sleeve=ORANGE, hand=BROWN, clip=False)
b.head()

# 1. face: white cheeks, a snout one stud wide and two plates proud, black nose
f = b.front
f.color(-1, 2, 0, 1, WHITE)
b.eyes()
f.set(0, 1, 0, 1, 4)
b.nose(BLACK)

# 2. cheek fur and ears: dark tips on the outer corners of the crown
for p in (b.right, b.left):
    p.color(-1, 1, 0, 1, WHITE)
b.top.set(-1, 2, 1, 2, 1)
b.top.set(-1, 0, 0, 1, 2, sym=True)

# 3. seat for the tail
t = b.cape
t.smooth(0, 1, 0, 2, "stud")

if __name__ == "__main__":
    b.build()
    # tail: stands off the back, reaches up behind the head and turns white at the end
    g = t.frame
    g.put("3623", ORANGE, 0, 0, 2, "-u")
    for w in (3, 4):
        g.put("3023", ORANGE, 0, 0, w, "-u")
        g.put("3024", WHITE, 0, 2, w)
    for w, part in ((5, "3023"), (6, "3069b")):
        g.put(part, ORANGE, 0, 0, w, "-u")
        g.put(part, WHITE, 0, 2, w, "-u")
    with m.mirrored():
        b.w.put("54200", BROWN, .5, -.5, b.CROWN + 3, F)
    out = HERE / "Fox_Cub_BrickHeadz.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
