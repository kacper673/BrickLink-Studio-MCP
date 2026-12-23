"""Worked example for references/brickheadz-guide.md: a helmet on the 4x4 cube - Master Chief.

    python build_brickheadz_chief.py [--io]

The same character as build_chief.py, which is an 8x8 display helmet: compare what is left of him at this size.
Shows: a visor without eyes, a brow that stands out over it, armour on chest, shoulders and feet, a backpack.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

GREEN, GOLD, DBG, BLACK = 330, 297, 72, 0

m = Model("Master Chief")
b = BrickHead(m, skin=GREEN)
b.base()
b.legs([GREEN, GREEN, BLACK], hips=BLACK, feet=GREEN)
b.torso(side=BLACK, waist=DBG, collar=BLACK, chest=GREEN, cape=GREEN)
b.arms(sleeve=GREEN, hand=BLACK)
b.head()

# 1. visor: golden and smooth, one plate behind the jaw and three behind the brow, running on round the temples
f, r, k, t = b.front, b.right, b.back, b.top
f.set(-2, 2, 1, 3, 2).color(-2, 2, 1, 3, GOLD)
f.set(-2, 2, 3, 4, 4)                                     # brow
r.color(-2, -1, 1, 3, GOLD)
r.set(-2, 0, 3, 4, 3)                                     # the brow goes on over the temples
f.set(-2, 2, 0, 1, 3).color(-1, 1, 0, 1, DBG)             # jaw with the breather
f.smooth(-1, 1, 0, 1, "stud")

# 2. shell: ear pads, rounded back, a ridge over the crown
r.set(0, 2, 1, 3, 3)
for v, d in enumerate((2, 3, 3, 2)):
    k.set(-2, 2, v, v + 1, d)
k.smooth()
b.crown(GREEN)
t.set(-2, 2, -2, 2, 2).set(-1, 1, -2, 2, 3).smooth()

# 3. armour: chest plate, dark belly, backpack
c = b.chest
c.set(-2, 2, 1, 2, 3).set(-2, 2, 0, 1, 2).color(-1, 1, 0, 1, DBG)
b.cape.set(-1, 1, 0, 2, 4).color(-1, 1, 0, 2, DBG)

if __name__ == "__main__":
    b.build()
    f.frame.put("2412b", BLACK, -1, 0, 3)
    out = HERE / "Master_Chief_BrickHeadz.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
