"""Vision bust, built the way the official LEGO Marvel busts are:
studs-out cores for head and torso, every visible face clad in curved slopes and tiles,
a 4x4 brick pedestal on a turntable.

    python build_vision.py            -> Vision_Bust.ldr, collision and connection report
    python build_vision.py --io       -> also Vision_Bust.io
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import numpy as np

from lego import B, F, L, R, Frame, Model, P, server, world

BLACK, DRED, WHITE = 0, 320, 15
BODY, COWL, CAPE, CREAM = 379, 71, 297, 19    # sand blue suit, pale grey cowl, gold cape, cream clasps
TYELLOW, TLBLUE, EYE = 46, 43, 212
UP = (0, -1, 0)

m = Model("Vision Bust")
W = world(m)


def put(part, color, x0, z0, Y, face=F, sym=False):
    """Studs-up placement: footprint min corner (x0, z0) in studs, base at height Y (LDU)."""
    return W.put(part, color, x0, z0, Y / 8, face, sym)


def curve(f, part, color, u, v, w=0, face="-v", sym=False):
    """A curved slope with a stepped underside plus the plate its thick half rests on, so no slot stays open below it."""
    f.put(part, color, u, v, w, face, sym)
    if part in ("5093", "5095"):                        # wedges: only the stud under the thick corner is raised
        right = (part == "5093") == (f.N @ np.cross(f.U, f.V) > 0)
        f.put("3024", color, u + right, v + 1, w, sym=sym)
        return
    wide = part != "11477"
    along = face[1] == "v"
    du, dv = {"-v": (0, 1), "+v": (0, 0), "-u": (1, 0), "+u": (0, 0)}[face]
    f.put("3023" if wide else "3024", color, u + du, v + dv, w, "-v" if along else "-u", sym)


# =============================================================== pedestal ==
put("3958", BLACK, -3, -3, 0)
put("3045", BLACK, -3, -3, 8, L)
put("3045", BLACK, 1, -3, 8, F)
put("3045", BLACK, -3, 1, 8, B)
put("3045", BLACK, 1, 1, 8, R)
put("3039", BLACK, -1, -3, 8, F)
put("3039", BLACK, -1, 1, 8, B)
put("3039", BLACK, -3, -1, 8, L)
put("3039", BLACK, 1, -1, 8, R)
put("3003", BLACK, -1, -1, 8)
m.step()
for i in range(4):
    Y = 32 + 24 * i
    if i % 2 == 0:
        put("3001", BLACK, -2, -2, Y)
        put("3001", BLACK, -2, 0, Y)
    else:
        put("3001", BLACK, -2, -2, Y, L)
        put("3001", BLACK, 0, -2, Y, L)
m.step()
put("3403c01", BLACK, -2, -2, 128)
m.step()
TB = 152  # top of the turntable

# ================================================= bust cut (underside) ===
put("3003", DRED, -1, -2, TB)                          # red strip continues down the centre
put("3003", BODY, -1, 0, TB)
for z in (-2, 0):
    put("3747", BODY, 1, z, TB, R, sym=True)
m.step()
put("3004", BODY, -3, -2, TB + 24, sym=True)
put("3004", DRED, -1, -2, TB + 24)
put("3009", BODY, -3, -1, TB + 24)
put("2456", BODY, -3, 0, TB + 24)
for z in (-2, 0):
    put("3747", BODY, 3, z, TB + 24, R, sym=True)
m.step()
Y0 = TB + 48  # bottom of the torso core

# ============================================================ torso core ==


def plate_layers(Y):
    put("3028", BODY, -6, -3, Y)
    put("3710", CAPE, -6, 3, Y)
    put("3460", CAPE, -2, 3, Y)
    put("3032", BODY, -6, -3, Y + 8, sym=True)
    put("3666", BODY, -6, 1, Y + 8, sym=True)
    put("3795", CAPE, -6, 2, Y + 8, sym=True)


def snot_layer(Y, flip):
    put("30414", BODY, -5, -3, Y, F, sym=True)
    put("11211", BODY, -1, -3, Y, F)
    put("3005", BODY, -6, -3, Y, sym=True)
    put("3010" if flip else "30414", BODY, -6, -2, Y, L, sym=True)     # below the shoulders: studs out for the flanks
    put("3005", BODY, -6, 2, Y, sym=True)
    put("3001", BODY, -5, -2, Y, sym=True)
    put("3003", BODY, -1, -2, Y)
    put("2456", BODY, -5, 0, Y)
    put("3001", BODY, 1, 0, Y)
    put("6111", BODY, -5, 2, Y)
    for x in (-6, -2, 2):
        put("30414", CAPE, x, 3, Y, B)                 # studs out the back carry the cape


plate_layers(Y0)
m.step()
snot_layer(Y0 + 16, False)
m.step()
put("3028", BODY, -6, -3, Y0 + 40)
put("3710", CAPE, -6, 3, Y0 + 40)
put("3460", CAPE, -2, 3, Y0 + 40)
put("3033", BODY, -5, -3, Y0 + 48)                 # shelf that carries the shoulder caps
put("3795", BODY, 5, -3, Y0 + 48, L, sym=True)   # red line round the base of each shoulder
put("3460", CAPE, -6, 3, Y0 + 48)
put("3710", CAPE, 2, 3, Y0 + 48)
m.step()
snot_layer(Y0 + 56, True)
m.step()
YT = Y0 + 80  # top of the torso core

# ---------------------------------------------------------- chest front ---
CH = Frame(m, P(0, Y0, -60), (1, 0, 0), UP, (0, 0, -1))
CH.put("3032", DRED, -6, 0, 0, sym=True)              # 4 tall x 6 wide
curve(CH, "11477", BODY, -6, 0, 1, "-v", sym=True)
curve(CH, "15068", BODY, -6, 2, 1, "+v", sym=True)      # upper chest rolls back to the shoulders
curve(CH, "15068", BODY, -4, 2, 1, "+v", sym=True)
curve(CH, "11477", WHITE, -2, 2, 1, "+v", sym=True)      # the yoke runs down beside the red strip
curve(CH, "15068", DRED, -1, 2, 1, "+v")                # red strip down the centre
curve(CH, "5093", BODY, -5, 0, 1, "-v", sym=True)
curve(CH, "5095", BODY, -3, 0, 1, "-v", sym=True)       # red backing shows in the notches under the pecs
curve(CH, "66956", CREAM, -1, 0, 1, "-v")              # gold diamond emblem
m.step()

# flanks: the ribs curve in below the shoulders instead of ending in a bare brick wall
for sx in (-1, 1):
    FL = Frame(m, P(sx * 120, Y0, -40), (0, 0, 1), UP, (sx, 0, 0))
    FL.put("3020", BODY, 0, 0, 0)
    for u in (0, 2):
        curve(FL, "15068", BODY, u, 0, 1, "-v")
m.step()

# -------------------------------------------------- shoulders and collar --
put("88293", BODY, 6, -3, Y0 + 56, F)
put("88293", BODY, -9, -3, Y0 + 56, L)
put("88293", CAPE, -9, 0, Y0 + 56, B)
put("88293", CAPE, 6, 0, Y0 + 56, R)
put("3028", BODY, -6, -3, YT)
for x, col in ((2, WHITE), (3, WHITE), (4, WHITE), (5, WHITE)):
    put("7302", col, x, -3, YT + 8, F, sym=True)      # silver-white yoke over the collarbones
put("8235", CAPE, 2, 0, YT + 8, B, sym=True)
put("3710", WHITE, 2, -1, YT + 8, sym=True)              # both rest one plate higher where they meet
put("3710", CAPE, 2, 0, YT + 8, sym=True)
put("85984", DRED, -2, -3, YT + 8, F, sym=True)
put("85984", CAPE, -2, 2, YT + 8, B, sym=True)
put("3031", DRED, -2, -2, YT + 8)
put("3031", DRED, -2, -2, YT + 16)
m.step()

# cape: hangs two studs below the chest; pairs of curves that meet in a ridge make three folds
CP = Frame(m, P(0, Y0, 80), (1, 0, 0), UP, (0, 0, 1))
for u in (-6, -2, 2):
    CP.put("3032", CAPE, u, -2, 0, "-u")
    for v in (-2, 0, 2):
        curve(CP, "15068", CAPE, u, v, 1, "-u")
        curve(CP, "15068", CAPE, u + 2, v, 1, "+u")
put("3460", CAPE, -6, 3, YT)                         # fills the recess under the high half of the 15068s,
put("3710", CAPE, 2, 3, YT)                          # which sits one plate above their low half
for x in (-6, -4, -2, 0, 2, 4):
    put("15068", CAPE, x, 3, YT, B)
m.step()

# ------------------------------------------------------------------ neck --
put("87081", DRED, -2, -2, YT + 24)
put("60474", COWL, -2, -2, YT + 48)
put("60474", DRED, -2, -2, YT + 56)
m.step()

# ================================================================== head ==
# 4x4 studs-out core, 6 cladding rows of one stud each, hemisphere crown on top.
# The face and back plates are 6 wide and overlap the side panels; their outer columns
# slope away to round the vertical corners.  Colour blocking: red face and crown, grey cowl.
YH = YT + 64
put("3031", DRED, -2, -2, YH)
put("3031", DRED, -2, -2, YH + 8)
for k in range(3):
    Y = YH + 16 + 40 * k                                # side studs land on rows 1, 3, 5
    put("30414", DRED, -2, -2, Y, L, sym=True)
    put("11211", DRED, -1, -2, Y, F)
    put("11211", DRED, -1, 1, Y, B)
    put("3003", DRED, -1, -1, Y)
    if k < 2:
        put("3031", DRED, -2, -2, Y + 24)
        put("3031", DRED, -2, -2, Y + 32)
m.step()

YC = YH  # bottom of the 6-row cladding grid

# sides: red, with the silver band that frames the temple and runs down past the ear
for sx in (-1, 1):
    HS = Frame(m, P(sx * 40, YC, -40), (0, 0, 1), UP, (sx, 0, 0))     # u runs front to back
    HS.put("3032", DRED, 0, 0, 0, "+u")
    for u in (0, 2):
        curve(HS, "15068", DRED, u, 0, 1, "-v")
    HS.put("3031", DRED, 0, 2, 1)
    HS.put("3069b", DRED, 0, 2, 2, "+u")
    HS.put("14769", COWL, 1, 2, 2)                  # round silver ear piece
    HS.put("3069b", DRED, 3, 2, 2, "+u")
    HS.put("3070b", COWL, 0, 4, 2)
    HS.put("63864", DRED, 1, 4, 2)
    HS.put("63864", COWL, 0, 5, 2)
    HS.put("3070b", DRED, 3, 5, 2)
m.step()

# face
FC = Frame(m, P(0, YC, -40), (1, 0, 0), UP, (0, 0, -1))
FC.put("3020", DRED, -2, 0, 0)                          # jaw corners left open behind the wedges
FC.put("3032", DRED, -3, 2, 0)
FACE = os.environ.get("FACE", "E")
AZ = 212                                                # eye colour
curve(FC, "5093", DRED, -3, 0, 1, "-v", sym=True)          # jaw
FC.put("85984", COWL, -3, 4, 1, "-u", sym=True)         # cowl comes round the temples
FC.put("85984", COWL if FACE == "A" else DRED, -3, 2, 1, "-u", sym=True)   # cheek edge
FC.put("15573", DRED, -1, 2, 1)                         # nose: one curved piece from bridge to tip
curve(FC, "11477", DRED, -0.5, 2, 2, "+v")
FC.put("15573", DRED, -1, 5, 1)                         # forehead with the Mind Stone
FC.put("98138", TYELLOW, -0.5, 5, 2)
FC.put("3024", DRED, -2, 5, 1, sym=True)
FC.put("3070b", DRED, -2, 5, 2, sym=True)
if FACE == "A":                                         # square recessed eyes, flat brow, mouth slot
    FC.put("85984", DRED, -1, 0, 1, "-v")
    FC.put("3069b", DRED, -1, 1, 1)
    FC.put("3024", DRED, -2, 2, 1, sym=True)
    FC.put("3070b", DRED, -2, 2, 2, sym=True)
    FC.put("15573", DRED, -1, 3, 1)
    FC.put("3070b", EYE, -2, 3, 1, sym=True)
    FC.put("3710", DRED, -2, 4, 1)
    FC.put("3069b", DRED, -2, 4, 2, sym=True)
elif FACE == "B":                                       # wide slit eyes, smooth rounded chin
    curve(FC, "15068", DRED, -1, 0, 1, "-v")
    FC.put("3024", DRED, -2, 2, 1, sym=True)
    FC.put("3070b", DRED, -2, 2, 2, sym=True)
    FC.put("15573", AZ, -1, 3, 1)                       # the jumper's shoulders widen each eye by half a stud
    FC.put("3070b", AZ, -2, 3, 1, sym=True)
    FC.put("3710", DRED, -2, 4, 1)
    FC.put("3069b", DRED, -2, 4, 2, sym=True)
elif FACE == "E":                                       # wide slit eyes, mouth slot, silver chin tick
    FC.put("3069b", DRED, -1, 1, 1)
    FC.put("15573", DRED, -1, 0, 1)
    FC.put("3070b", COWL, -0.5, 0, 2)
    FC.put("3024", DRED, -2, 2, 1, sym=True)
    FC.put("3070b", DRED, -2, 2, 2, sym=True)
    FC.put("15573", AZ, -1, 3, 1)
    FC.put("3070b", AZ, -2, 3, 1, sym=True)
    FC.put("3710", DRED, -2, 4, 1)
    FC.put("3069b", DRED, -2, 4, 2, sym=True)
elif FACE == "C":                                       # wide slit eyes, rounded brow bumps, mouth slot, chin stripe
    FC.put("3069b", DRED, -1, 1, 1)
    FC.put("15573", DRED, -1, 0, 1)
    FC.put("3070b", COWL, -0.5, 0, 2)
    FC.put("3024", DRED, -2, 2, 1, sym=True)
    FC.put("3070b", DRED, -2, 2, 2, sym=True)
    FC.put("15573", AZ, -1, 3, 1)
    FC.put("3070b", AZ, -2, 3, 1, sym=True)
    FC.put("3710", DRED, -2, 4, 1)
    FC.put("49307", DRED, -2, 4, 2, "+v", sym=True)
    FC.put("3069b", DRED, -1, 4, 2)
elif FACE == "D":                                       # hooded eyes: quarter-round iris on white, brow bumps, smooth chin
    curve(FC, "15068", DRED, -1, 0, 1, "-v")
    FC.put("3024", DRED, -2, 2, 1, sym=True)
    FC.put("3070b", DRED, -2, 2, 2, sym=True)
    FC.put("15573", DRED, -1, 3, 1)
    FC.put("3024", WHITE, -2, 3, 1, sym=True)
    FC.put("25269", EYE, -2, 3, 2, "-v")
    FC.put("25269", EYE, 1, 3, 2, "-u")
    FC.put("3710", DRED, -2, 4, 1)
    FC.put("3023", DRED, -2, 4, 2, sym=True)
    FC.put("49307", DRED, -2, 4, 3, "+v", sym=True)
    FC.put("3069b", DRED, -1, 4, 3)
m.step()

# back of the head: plain red
BK = Frame(m, P(0, YC, 40), (1, 0, 0), UP, (0, 0, 1))
BK.put("3020", DRED, -2, 0, 0)
BK.put("3032", DRED, -3, 2, 0)
curve(BK, "5093", DRED, -3, 0, 1, "-v", sym=True)
curve(BK, "15068", DRED, -1, 0, 1, "-v")
for v in (2, 4):
    BK.put("85984", DRED, -3, v, 1, "-u", sym=True)
BK.put("3031", DRED, -2, 2, 1)
BK.put("87079", DRED, -2, 2, 2)
BK.put("87079", DRED, -2, 4, 2)
m.step()

# crown: a hemisphere of four quarter domes, capped with a round tile
YK = YH + 120
put("88293", DRED, 0, -3, YK, F)
put("88293", DRED, -3, -3, YK, L)
put("88293", DRED, -3, 0, YK, B)
put("88293", DRED, 0, 0, YK, R)
if os.environ.get("CROWN", "bare") == "tile":
    put("14769", DRED, -1, -1, YK + 48)

# ================================================================ output ==
if __name__ == "__main__":
    HERE = Path(__file__).resolve().parent
    ldr, io = HERE / "Vision_Bust.ldr", HERE / "Vision_Bust.io"
    m.write(ldr)
    lo, hi = m.bounds()
    print(f"parts: {len(m.parts)}   size (studs): {(hi[0]-lo[0])/20:.1f} x {(hi[2]-lo[2])/20:.1f} x {(hi[1]-lo[1])/20:.1f} high")
    hits = m.collisions()
    print("collisions:", len(hits))
    for i, j, a, b in hits[:60]:
        pa, pb = m.parts[i][1], m.parts[j][1]
        print(f"  {a}@({pa[0]:.0f},{-pa[1]:.0f},{pa[2]:.0f})  x  {b}@({pb[0]:.0f},{-pb[1]:.0f},{pb[2]:.0f})")
    con = server.check_connections(str(ldr))
    print("loose groups:", con["loose_group_count"], "  blocked studs:", con["blocked_stud_count"])
    for g in con["loose_groups"]:
        print(f"  {g['status']}: " + ", ".join(f"{q['part']}@{q['pos']}" for q in g["parts"]))
    if "--io" in sys.argv:
        print(server.convert_model(str(ldr), str(io), overwrite=True))
