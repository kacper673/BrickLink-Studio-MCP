"""Recipe card for references/brickheadz-guide.md: two figures without visible legs, side by side.

    python build_brickheadz_recipes.py [--io]

Wizard: robe to the ground, beard that falls from the face over the chest, hat with a brim, staff in the hand.
Ghost:  floats on a clear column, no legs, ragged hem, arms without hands.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

SKIN, WHITE, BLUE, GOLD, BROWN, BLACK, CLEAR = 19, 15, 272, 297, 308, 0, 47


def wizard():
    m = Model("Wizard")
    b = BrickHead(m, skin=SKIN)
    b.base()
    b.robe(BLUE)
    b.torso(side=BLUE, waist=GOLD, chest=BLUE)
    b.arms(sleeve=BLUE, hand=SKIN, side="left")
    b.arms(sleeve=BLUE, hand=SKIN, side="right", clip="upright")
    b.head()
    f, c, t = b.front, b.chest, b.top
    b.hair(WHITE, style="flat")
    b.back.set(-2, 2, 0, 4, 3)
    f.color(-2, 2, 0, 1, WHITE).set(-1, 1, 0, 1, 3)       # moustache, one plate proud
    b.eyes()
    c.color(-1, 1, 0, 2, WHITE).set(-1, 1, 0, 2, 3)       # the beard goes on over the chest
    b.crown(BLUE)                                         # hat: round brim, band, tip
    b.build()
    g = t.frame                                           # by hand: one big plate makes a stronger brim than a height map
    g.put("11213", BLUE, -3, -3, 0)
    g.put("3031", GOLD, -2, -2, 1)
    g.put("3941", BLUE, -1, -1, 2)
    g.put("3942c", BLUE, -1, -1, 5)
    b.hold("30374", BROWN, up=True, slide=.4)
    return m


def ghost():
    m = Model("Ghost")
    b = BrickHead(m, skin=WHITE)
    b.base(middle=True)
    b.peg(CLEAR)
    b.torso(side=WHITE, chest=WHITE, cape=WHITE)
    b.arms(sleeve=WHITE, hand=WHITE, clip=False)
    b.head()
    b.hair(WHITE)
    b.eyes()
    b.nose(BLACK, "98138")                                # an open mouth: allowed when the character is known for it
    for p in (b.chest, b.cape):                           # hem: every other stud hangs a row lower
        p.set(-2, -1, -1, 0, 2).set(0, 1, -1, 0, 2)
    b.build()
    return m


if __name__ == "__main__":
    m = lineup("Wizard and ghost", [wizard(), ghost()])
    out = HERE / "Recipes_BrickHeadz.ldr"
    m.write(out)
    # two figures on two bases are two groups on purpose, so each is checked alone
    for one in (wizard(), ghost()):
        report(check(one))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
