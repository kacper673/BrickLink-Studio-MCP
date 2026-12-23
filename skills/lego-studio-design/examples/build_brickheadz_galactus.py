"""BrickHeadz-style example for references/brickheadz-guide.md: a helmet far taller than the cube, with chevron horns - Galactus.

    python build_brickheadz_galactus.py [--io]

Compare build_galactus.py, the same character as a display head.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

HELM, BLUE, SKIN, DBG, GEM = 26, 1, 78, 72, 322

m = Model("Galactus")
b = BrickHead(m, skin=HELM)
b.base()
b.legs([HELM, HELM, BLUE], hips=BLUE, feet=HELM)          # boots, blue thighs
b.torso(side=HELM, waist=BLUE, collar=BLUE, chest=BLUE, cape=BLUE)
b.arms(sleeve=BLUE, hand=HELM)                            # gauntlets
b.head()
f, r, k = b.front, b.right, b.back

# 1. face: skin between the cheek guards, a brow over the eyes, blue ear discs
f.color(-2, 2, 0, 2, SKIN)
b.eyes()
f.set(-2, 2, 2, 4, 3)
r.set(-2, -1, 0, 4, 3)
r.smooth(-1, 1, 1, 3, "stud")
k.set(-2, 2, 2, 4, 3)

# 2. armour: chest plate with the gem, magenta ribs, belt, skirt with a longer middle
c, d = b.chest, b.cape
c.set(-2, 2, 1, 2, 3).color(-2, -1, 0, 1, HELM, sym=True)
c.set(-1, 1, 0, 2, 3).smooth(-1, 1, 0, 2, "stud")
c.set(-2, 2, -1, 0, 3)
d.set(-2, 2, 1, 2, 3).color(-2, 2, 0, 1, HELM)
d.set(-2, 2, -1, 0, 3)


def crown():
    """Second storey of the helmet: one more course of side-stud bricks on the crown plate, clad thicker than the cube."""
    y, w = b.CROWN + 1, b.w
    studs = {n: set() for n in ("front", "back", "right")}
    for x in (-2, 0):
        for z, face, n in ((-2, F, "front"), (1, B, "back")):
            w.put("22885", DBG, x, z, y, face)
            studs[n] |= {(x + i, v) for i in (0, 1) for v in (0, 1)}
    for x, face in ((1, R), (-2, L)):
        w.put("22885", DBG, x, -1, y, face)
    studs["right"] = {(u, v) for u in (-1, 0) for v in (0, 1)}
    for part, dy in (("3003", 0), ("3022", 3), ("3022", 4)):
        w.put(part, DBG, -1, -1, y + dy)
    w.put("3958", HELM, -3, -3, y + 5)                    # rests on the panels as well
    cover = {(a, v) for a in range(-2, 2) for v in (0, 1)}
    out = []
    for n, axis, off in (("front", "z", -2), ("back", "z", 2), ("right", "x", 2)):
        def xyz(u, v, e, axis=axis, s=off // 2):
            return (u, v, s * (2 + e)) if axis == "z" else (s * (2 + e), v, u)
        p = b._panel("crown " + n, b._frame(off, axis, y), (-5, 5), (-2, 5), xyz, studs[n], cover, HELM)
        b.panels.remove(p)                                # built below, the right one with its mirror image
        p.S[:] = 1
        p.set(-2, 2, 0, 2, 3)
        out.append(p)
    front, back, right = out
    right.set(-3, 3, 0, 2, 3)                             # closes the corners
    front.set(-1, 1, 0, 2, 3).color(-1, 1, 0, 1, DBG)
    front.smooth(-1, 1, 0, 2, "stud")
    front.build(b.core)
    back.build(b.core)
    with m.mirrored():
        right.build(b.core)
    front.frame.put("2412b", DBG, -1, 0, 3)               # vents, and the small gem above them
    front.frame.put("15573", HELM, -1, 1, 3)
    front.frame.put("98138", GEM, -.5, 1, 4)
    # rim: raised in the middle of every side, the front with the knob
    t = y + 6
    for z in (-3, 2):
        w.put("3710", HELM, -2, z, t)
        for x in (-3, 2):
            w.put("3070b", HELM, x, z, t)
        for x in (-2, 1):
            w.put("3070b", HELM, x, z, t + 1)
    for x in (-3, 2):
        w.put("3710", HELM, x, -2, t, R)
        w.put("2431", HELM, x, -2, t + 1, R)
    for x in (-2, 0):
        w.put("87079", HELM, x, -2, t, R)
    w.put("3023", HELM, -1, 2, t + 1)
    w.put("3069b", HELM, -1, 2, t + 2)
    w.put("3023", HELM, -1, -3, t + 1)
    w.put("15573", HELM, -1, -3, t + 2)
    w.put("6908", HELM, -.5, -3, t + 3)
    m.step()


def horn(lean=30):
    """Chevron horn, x > 0: two clips on the ear disc hold the lower arm `lean` degrees above the horizontal, the upper arm
    stands on it at a right angle. Two studs deep, so that no joint hangs on a single stud."""
    e = r.frame
    e.put("4032b", BLUE, -1, 1, 2)
    e.put("3069b", BLUE, -1, 2, 3)
    a = e.joint("60470b", BLUE, -1, 1, 3, "-v", "48336", HELM, 90 + lean)     # a: v runs along the arm
    a.put("3020", HELM, -1, 0, -2, "-u")
    a.put("3021", HELM, -1, 1, -1, "-u")
    a.put("3068b", HELM, -1, 1, 0)
    a.put("3069b", HELM, -1, 0, 0)
    for i in range(4):
        a.put("3004", HELM, -1, 3, 3 * i)
    a.put("85984", HELM, -1, 3, 12)


if __name__ == "__main__":
    b.build()
    c.frame.put("14769", GEM, -1, 0, 3)
    crown()
    with m.mirrored():
        horn()
    out = HERE / "Galactus_BrickHeadz.ldr"
    m.write(out)
    report(check(m))
    if "--io" in sys.argv:
        print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
