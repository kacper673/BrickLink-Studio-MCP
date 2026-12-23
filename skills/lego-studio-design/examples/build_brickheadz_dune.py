"""BrickHeadz-style examples for references/brickheadz-guide.md: Paul Atreides, Chani and the Guild Navigator from Dune.

    python build_brickheadz_dune.py [paul] [chani] [navigator] [--io]        no name = all three and the line-up

Paul and Chani follow Dune: Part Two (2024), the Navigator the film of 1984.
Paul:       curls from broken steps with studs, an open cloak, a scarf, a knife in the hand.
Chani:      hair tied back under a headscarf that runs from ear to ear over the dome.
Navigator:  a swollen skull, floating on a clear column in an open tank; an 8x8 base instead of 6x6.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from brickheadz import *  # noqa: E402,F403
from lego import server  # noqa: E402

BLACK, DBG, BROWN, TAN, DTAN, WHITE = 0, 72, 308, 19, 28, 15
LNOUGAT, MNOUGAT, BLUE, MBLUE, TORANGE, DRED = 78, 84, 1, 73, 57, 320
IBAD = "98138pz4"      # two white squares on a small black circle: the ring keeps the colour of the tile
EYE_L, EYE_R = "98138pxl", "98138pxm"   # sand blue iris in wrinkled skin
NOUGAT, CRUST, GLASS = 92, 28, B
KNIFE = "37341b"       # curved blade


def rows(panel, u0, table):
    """{v: (heights from u0 on)}"""
    for v, hs in table.items():
        for i, h in enumerate(hs):
            panel.set(u0 + i, u0 + i + 1, v, v + 1, h)


def paul():
    m = Model("Paul Atreides")
    b = BrickHead(m, skin=LNOUGAT)
    b.base()
    b.legs([DTAN, DBG, DBG], hips=DBG)
    b.torso(side=DBG, waist=BLACK, collar=TAN, chest=DBG, cape=BLACK)
    b.arms(sleeve=BLACK, hand=DBG)
    b.head()
    f, r, k, t = b.front, b.right, b.back, b.top

    # 1. the curls: broken steps with studs, wider than the cube, falling over the forehead
    b.hair(BROWN, style="flat")
    r.color(-2, -1, 2, 4, BROWN).color(-2, -1, 0, 2, LNOUGAT)
    rows(r, -2, {3: (3, 4, 3, 4), 2: (3, 3, 4, 3), 1: (2, 4, 3, 4), 0: (2, 3, 4, 3)})
    rows(k, -2, {3: (3, 4, 3, 3), 2: (4, 3, 4, 3), 1: (3, 4, 3, 4), 0: (3, 3, 4, 3)})
    r.smooth(-1, 2, 0, 4, "stud").smooth(-2, -1, 2, 4, "stud")
    k.smooth(style="stud")
    f.color(-2, 2, 3, 4, BROWN).color(-2, -1, 2, 3, BROWN).color(0, 2, 2, 3, BROWN)
    rows(f, -2, {3: (4, 3, 4, 3), 2: (3, 2, 3, 4)})
    f.smooth(-2, 2, 3, 4, "stud").smooth(-2, -1, 2, 3, "stud").smooth(0, 2, 2, 3, "stud")
    rows(t, -3, {-3: (0, 1, 2, 2, 1, 0), -2: (1, 3, 2, 3, 3, 1), -1: (2, 3, 4, 3, 4, 2), 0: (1, 4, 3, 4, 3, 1),
                 1: (2, 3, 3, 3, 3, 2), 2: (0, 2, 1, 2, 1, 0)})
    t.smooth(style="stud")
    b.eyes(BLUE, IBAD)

    # 2. black cloak open over the stillsuit, sand-coloured scarf, hood lying on the back
    c, d = b.chest, b.cape
    c.color(-2, -1, 0, 2, BLACK, sym=True).set(-2, -1, 0, 2, 3, sym=True)
    c.color(-1, 1, 1, 2, TAN).set(-1, 1, 1, 2, 3)
    c.color(-2, -1, -1, 0, BLACK, sym=True).set(-2, -1, -1, 0, 3, sym=True)
    c.smooth(-1, 1, 0, 1, "stud")
    rows(d, -2, {1: (4, 5, 5, 4), 0: (3, 3, 3, 3), -1: (3, 3, 3, 3), -2: (3, 3, 3, 3)})
    d.smooth()
    b.build()
    c.frame.put("2412b", BLACK, -1, 0, 2)                 # ribs of the stillsuit
    b.hold(KNIFE, WHITE, slide=1.1)                       # crysknife
    return m


def chani():
    m = Model("Chani")
    b = BrickHead(m, skin=MNOUGAT)
    b.base()
    b.legs([DTAN, DBG, DBG], hips=DBG)
    b.torso(side=DBG, waist=BLACK, collar=TAN, chest=DBG, cape=DBG)
    b.arms(sleeve=DBG, hand=BLACK)
    b.head()
    f, r, k, t = b.front, b.right, b.back, b.top

    # 1. hair tied back, the blue scarf over it from ear to ear and proud of it, curls gathered low at the back
    b.hair(BROWN, sideburns=1)
    f.color(-2, 2, 3, 4, BROWN).set(-2, 2, 3, 4, 3)
    r.color(-2, -1, 2, 3, BROWN)
    r.set(-2, 2, 0, 4, 2).color(-1, 1, 1, 4, MBLUE).set(-1, 1, 1, 4, 3)
    r.set(1, 2, 0, 3, 3).smooth(1, 2, 0, 3, "stud")
    rows(t, -2, {-2: (2, 3, 3, 2), -1: (3, 4, 4, 3), 0: (3, 4, 4, 3), 1: (2, 3, 3, 2)})
    t.color(-2, 2, -1, 1, MBLUE).smooth()
    rows(k, -2, {3: (2, 3, 3, 2), 2: (3, 5, 4, 3), 1: (3, 4, 5, 3), 0: (3, 5, 4, 3)})
    k.smooth(-2, 2, 0, 3, "stud")
    b.eyes(BLUE, IBAD)

    # 2. stillsuit with its harness, sand-coloured scarf wound round the neck with a loose end behind
    c, d = b.chest, b.cape
    c.color(-2, 2, 0, 1, BLACK).smooth(-1, 1, 0, 1, "stud")
    c.color(-2, 2, 1, 2, TAN).color(-2, -1, 0, 1, TAN)
    rows(c, -2, {1: (4, 4, 3, 3), 0: (3, 2, 2, 2)})
    d.color(-2, 2, 1, 2, TAN).set(-2, 2, 1, 2, 3)
    d.color(0, 2, -2, 1, TAN).set(0, 2, -2, 1, 3)
    b.build()
    c.frame.put("2412b", DBG, -1, 0, 2)
    b.hold(KNIFE, WHITE, side="left", slide=1.1)
    return m


def navigator():
    m = Model("Guild Navigator")
    b = BrickHead(m, skin=TAN)
    w = b.w
    # 1. floor of the tank: black 8x8 with a rim, spice gas in trans-orange
    w.put("41539", BLACK, -4, -4, 0)
    for x in (-2, 1):
        w.put("2431", BLACK, x, -2, 1, R)
    w.put("33909", BLACK, -1, -2, 1, F)
    w.put("33909", BLACK, -1, 0, 1, B)
    for z in (-3, 2):
        w.put("6636", TORANGE, -3, z, 1)
    for x in (-3, 2):
        w.put("2431", TORANGE, x, -2, 1, R)
    w.put("3666", BLACK, -3, -4, 1)
    w.put("6636", BLACK, -3, -4, 2)
    for x in (-4, 3):
        w.put("3666", BLACK, x, -3, 1, R)
        w.put("6636", BLACK, x, -3, 2, R)
        w.put("3005", BLACK, x, -4, 1)                    # stumps of the front posts
        w.put("98138", BLACK, x, -4, 4)
    m.step()
    b.peg(TORANGE)
    b.torso(side=TAN, chest=TAN, cape=TAN)
    b.arms(sleeve=TAN, hand=TAN, clip=False)
    b.head()
    f, r, k, t = b.front, b.right, b.back, b.top

    # 2. face: swollen forehead, jowls grown over with a coral-like crust, small V of a mouth
    f.color(-2, 2, 0, 1, CRUST).color(-1, 1, 1, 2, CRUST)
    rows(f, -2, {3: (4, 5, 5, 4), 2: (4, 4, 4, 4), 1: (2, 3, 3, 2), 0: (4, 2, 2, 4)})
    f.smooth(-2, 2, 0, 1, "stud").smooth(-1, 1, 1, 2, "stud").smooth(-2, 2, 2, 4)
    r.color(-2, 0, 0, 1, CRUST).color(-2, -1, 1, 2, CRUST)
    rows(r, -2, {3: (4, 5, 5, 4), 2: (4, 5, 5, 4), 1: (3, 3, 3, 3), 0: (4, 3, 3, 2)})
    r.smooth(-2, 0, 0, 1, "stud").smooth(-2, -1, 1, 2, "stud").smooth(-2, 2, 2, 4)

    # 3. the two lobes of the skull with a furrow between them
    for v, extra in ((-3, 0), (-2, 1), (-1, 2), (0, 2), (1, 1), (2, 0)):
        rows(t, -3, {v: tuple(h + extra for h in (1, 2, 1, 1, 2, 1))})
    for v in (-3, 2):                                     # round corners
        rows(t, -3, {v: (0, 2, 2, 2, 2, 0)})
    t.smooth()
    # eyes with folds of skin round them, one print for each side
    f.smooth(-2, -1, 1, 2, "stud").smooth(1, 2, 1, 2, "stud")

    # 4. body: withered, shrinks towards the tail
    c, d = b.chest, b.cape
    c.set(-1, 1, 0, 1, 3).set(-1, 1, -1, 0, 2)
    d.set(-1, 1, -1, 0, 2)
    b.build()
    f.frame.put(EYE_L, NOUGAT, -2, 1, 2)
    f.frame.put(EYE_R, NOUGAT, 1, 1, 2)
    f.frame.put("15573", CRUST, -1, 0, 2)
    f.frame.put("24246", BLACK, -.5, 0, 3, "+v")

    # 5. back of the tank: two posts, the glass with the gas behind it, a beam on top
    for y in (1, 16):
        for x in (-4, 3):
            w.put("2453b", BLACK, x, 3, y)
        w.put("59349", TORANGE, -3, 3, y, GLASS)
    w.put("3460", BLACK, -4, 3, 31)
    w.put("4162", BLACK, -4, 3, 32)
    m.step()
    return m


FIGURES = {"paul": (paul, "Paul_Atreides_BrickHeadz"), "chani": (chani, "Chani_BrickHeadz"),
           "navigator": (navigator, "Guild_Navigator_BrickHeadz")}

if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if a in FIGURES] or list(FIGURES)
    done = []
    for n in names:
        make, file = FIGURES[n]
        one = make()
        done.append((one, HERE / f"{file}.ldr"))
        one.write(done[-1][1])
        print(f"== {one.name}")
        report(check(one))
    if len(names) == 3:
        done.append((lineup("Dune", [d[0] for d in done], gap=3), HERE / "Dune_BrickHeadz_Trio.ldr"))
        done[-1][0].write(done[-1][1])
    if "--io" in sys.argv:
        for _, out in done:
            print(server.convert_model(str(out), str(out.with_suffix(".io")), overwrite=True))
