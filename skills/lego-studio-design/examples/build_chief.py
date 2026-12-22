"""Worked example for references/helmet-guide.md: a studded helmet (archetype A) with a recessed
visor and tilted cheek plates - Master Chief.

    python build_chief.py [--io]
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from helmet import *  # noqa: E402,F403
from lego import server  # noqa: E402

GREEN, GOLD, DBG, BLACK = 330, 297, 72, 0

m = Model("Master Chief Helmet")
h = Helmet(m, skin=GREEN, core=DBG, recess=1, plate=GREEN)

# 1. shape
h.sculpt(ellipsoid(0, 5.2, 0.4, 6.4, 8.0, 7.3, 2.5))

# 2. brow: a band one plate proud that overhangs the visor
h.front.set(-4, 4, 6, 7, 6).cut(-4, -3, 6, 7, 5).cut(3, 4, 6, 7, 5)
h.front.raise_(-1, 1, 6, 9, 1)
h.right.raise_(-6, 1, 6, 7, 1)

# 3. visor: gold, smooth, a stud and more behind the brow, running on round the temples
f = h.face
f.color(-4, 4, 3, 6, GOLD).set(-4, 4, 3, 6, 4).smooth(-4, 4, 3, 6, "tile")
f.cut(-4, -3, 3, 6, 3).cut(3, 4, 3, 6, 3)
r = h.right
r.set(-10, -4, 3, 6, 0).set(-4, -2, 3, 6, 2).color(-4, -2, 3, 6, GOLD).smooth(-4, -2, 3, 6, "tile")

# 4. jaw: dark breather in the middle, room for the cheek plates beside it
f.set(-4, 4, -2, 3, 2).color(-4, 4, -2, 3, DBG)
f.set(-1, 1, -2, 3, 7).set(-1, 1, 1, 2, 5).smooth(-1, 1, -2, 3, "tile")
r.set(-10, -4, -4, 3, 0).cut(-4, -3, -4, 3, 1)

if __name__ == "__main__":
    h.build()
    # cheek plates on brick hinges, turned back 20 degrees
    s = len(m.items)
    c = f.frame.joint("3937", DBG, 1, 0, 2, "+u", "6134", DBG, -20)
    c.put("11212", GREEN, -1, 0, 0)               # u runs up the face, v away from the nose
    c.put("3021", GREEN, -1, 0, 1)
    for u in (-1, 0, 1):
        c.put("11477", GREEN, u, 1, 1, "+v")      # thin half on the 3x3, thick half on the 2x3 above it
    c.put("63864", GREEN, -1, 0, 2, "-v")
    m.mirror_from(s)
    for p in h.panels:
        print(p.show())
    out = HERE / "Master_Chief_Helmet.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
