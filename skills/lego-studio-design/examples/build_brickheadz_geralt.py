"""Worked example for references/brickheadz-guide.md: a normal 4x4 figure - Geralt of Rivia.

    python build_brickheadz_geralt.py          writes Geralt_BrickHeadz.ldr next to this file and checks it
    python build_brickheadz_geralt.py --io     also converts it to .io for BrickLink Studio

Shows: hair with a fringe and a tied-back tail, a beard row, a studded jerkin on the chest, swords on the back.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

SKIN, HAIR, BEARD, BLACK, DBG, LBG, BROWN, SILVER = 19, 15, 71, 0, 72, 71, 308, 179

m = Model("Geralt")
b = BrickHead(m, skin=SKIN)
b.base()
b.legs([BLACK, BLACK, DBG], hips=BLACK)
b.torso([[BLACK, BLACK, BLACK, BLACK], [BLACK, DBG, DBG, BLACK]], side=BLACK, waist=BROWN, collar=DBG,
        chest=BLACK, cape=BLACK)
b.arms(sleeve=BLACK, hand=SKIN, w1=DBG)
b.head()

# 1. face: beard over the whole lowest row and up the jaw, eyes with the golden ring
f = b.front
f.color(-2, 2, 0, 1, BEARD).color(-1, 1, 0, 1, SKIN)
b.eyes(part="98138pz2")

# 2. hair: a dome, sides that bulge like combed-back hair, a loose strand each side, tied at the back
b.hair(HAIR, sideburns=2)
r, k = b.right, b.back
r.color(-2, -1, 0, 1, BEARD)
for v, h in enumerate((2, 3, 3, 2)):
    r.set(-1, 2, v, v + 1, h)
    k.set(-2, 2, v, v + 1, h)
r.smooth(-1, 2, 0, 4)
k.smooth()
f.color(-2, -1, 3, 4, HAIR).color(1, 2, 3, 4, HAIR)

# 3. jerkin: grey straps over black leather, a medallion in the middle
c = b.chest
c.color(-2, 2, 0, 2, DBG).color(-1, 1, 0, 2, BLACK)
b.nose(SILVER, row=1, panel=c)
b.cape.set(-2, 2, 0, 2, 3).smooth(-2, 2, 1, 2, "stud")

if __name__ == "__main__":
    b.build()
    for u in (-2, 1):                                     # two swords, steel and silver
        b.clipped(b.cape.frame, u, 1, 3, BLACK, "98370", SILVER, grip=7, flip=True)
    out = HERE / "Geralt_BrickHeadz.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
