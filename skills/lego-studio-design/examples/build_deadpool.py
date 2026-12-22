"""Worked example for references/helmet-guide.md: a smooth mask (archetype B) - Deadpool.

    python build_deadpool.py          writes Deadpool_Mask.ldr next to this file and checks it
    python build_deadpool.py --io     also converts it to .io for BrickLink Studio
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
from lego import server  # noqa: E402

RED, BLACK, WHITE, DBG = 4, 0, 15, 72

m = Model("Deadpool Mask")
h = Helmet(m, skin=RED, core=DBG, plate=RED)


# 1. shape: a boxy ellipsoid whose lower half narrows to the jaw
def head(x, y, z):
    t = max(0.0, (4.5 - y) / 7)          # 0 above the cheekbones, 1 at the chin
    rx, rz = 5.9 - 1.3 * t, 6.6 - 0.7 * t
    zc = -0.4 * t                        # the chin sits a little forward
    return abs(x / rx) ** 2.4 + abs((y - 5.0) / 8.3) ** 2.2 + abs((z - 0.3 - zc) / rz) ** 2.2 <= 1


h.sculpt(head)

# 2. face: black patches, sunk one plate, with the eye surface flat for a tile
f = h.front
f.color(1, 4, 3, 7, BLACK, sym=True).color(1, 2, 3, 4, RED, sym=True)
f.set(1, 3, 4, 6, 4, sym=True)
h.right.color(-7, -4, 4, 7, BLACK)       # the patch runs on round the temple

for p in h.panels:
    p.smooth()
f.smooth(1, 3, 4, 6, "stud", sym=True)

if __name__ == "__main__":
    h.build()
    f.frame.put("35787", WHITE, 1, 4, 4, corner("35787", -1, 1), sym=True)
    f.frame.put("35787", BLACK, 1, 4, 4, corner("35787", 1, -1), sym=True)
    for p in h.panels:
        print(p.show())
    out = HERE / "Deadpool_Mask.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
