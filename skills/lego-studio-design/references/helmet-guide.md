# Building helmets, masks and heads

How to go from "build the head of X" to a finished, buildable BrickLink Studio model in the style of the LEGO
Star Wars Helmet Collection and the Marvel / DC masks.

Contents: [1 Quick start](#1-quick-start) · [2 Pick the archetype](#2-pick-the-archetype) ·
[3 Read the character](#3-read-the-character-before-building) · [4 The chassis](#4-the-chassis) ·
[5 Sculpting with height maps](#5-sculpting-with-height-maps) · [6 Surface finish](#6-surface-finish) ·
[7 Feature recipes](#7-feature-recipes) · [8 Angled modules](#8-angled-modules) · [9 Colour](#9-colour) ·
[10 Small busts](#10-archetype-c-small-busts) · [11 Why sets look good or bad](#11-why-these-sets-look-good-or-bad) ·
[12 Checks](#12-checks-before-you-call-it-done) · [13 Parts](#13-part-vocabulary) ·
[14 Building without scripts](#14-if-you-only-have-the-mcp-tools) · [15 Set catalogue](#15-set-catalogue) ·
[16 Sources](#16-sources-and-confidence)

**Scope.** This project makes non-commercial fan MOCs, and known characters are a normal subject: the examples include Vision, Deadpool,
Galactus and Paul Atreides. Design the model yourself from the character's look. Do not copy an official set part for part, reproduce
instructions or artwork, add official logos, or present the result as an official product. The characters belong to their owners;
selling models or instructions is a different matter that the user has to clear first.

**Faithful to the original.** Build the character the user named and nothing else: no invented characters, no variants of your own, no details the
original does not have. Take shape, colours and every detail from reference pictures of that character. What does not fit the scale is simplified or
left out, never replaced by an idea of your own; tell the user what is missing. If you cannot make the requested character, say so and stop: do not
build something else instead.

Three kinds of statement appear here. **Measured** facts come from full LDraw models of sets 75274, 75276 and 75277, from
part inventories, or from the part library. **Read** facts come from official instructions, designer interviews and reviews.
**House rules** come from the example builds in this repo. Section 16 says which is which where it matters.

---

## 1. Quick start

Work through these steps in order. Do not skip step 2: most bad heads are bad because of proportions, not parts.

1. **Pick the archetype** (section 2): studded helmet, smooth mask, or small bust.
2. **Write the character sheet** (section 3): 5 to 8 features that make the character recognisable, with their
   position on the 0..10 grid, their depth and their colour. Get reference pictures from the front, the side and at 3/4.
3. **Copy the nearest example** from `examples/` and rename it:
   - `build_deadpool.py`: archetype B, smooth, oval eye patches, a sewn seam
   - `build_wolverine.py`: cowl over an open lower face, slanted brow line, beard, big fins on hinges
   - `build_recipes.py`: round eyes, grille, ear discs, crest, hinged brow
   - `build_galactus.py`: tall helmet on a raised core, open face, crown, big angled horns
   - `build_vision.py`: archetype C, small head on shoulders

   There is no finished example of archetype A (studs showing). Start from `Helmet(m, ..., recess=1)` and the visor and cheek recipes in section 7.
4. **Shape only.** `sculpt()` one colour, `build()`, render. Compare the silhouette with the reference from the front and
   the side before adding any feature.
5. **Depth.** Sink the eyes, visor and mouth; raise the brow, nose and cheeks.
6. **Colour**, then **finish** (studs, tiles or curves), then **hand-placed parts** (eyes, grilles, ears, hinged plates).
7. **Render after every step, look at the picture, and run `check()`**. Fix the biggest visible problem first.
8. Convert to `.io` and report what is still weak (section 12).

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from helmet import *

m = Model("My Head")
h = Helmet(m, skin=4, core=72, plate=4)              # skin / hidden core / name tile colours (LDraw codes)
h.sculpt(ellipsoid(0, 5, 0.3, 6.0, 8.2, 6.8, 2.4))   # centre, radii in studs, squareness
for p in h.panels: print(p.show())                   # read the height maps before building
h.build()
m.write("my_head.ldr"); report(check(m))
```

```
python scripts/viz.py render my_head.ldr my_head.png 0,5 32,15 90,5 180,10
```

Views are `azimuth,elevation`: `0` front, `90` side, `180` back. A build takes about 10 seconds and so does a render.

---

## 2. Pick the archetype

| | A. Studded helmet | B. Smooth mask | C. Small bust |
|---|---|---|---|
| Official examples | 75276 Stormtrooper, 75277 Boba Fett, 75328 Mandalorian, 75304 Vader | 76182 Batman, 76285 Spider-Man, 76165 Iron Man | 76326 Iron Spider-Man, 76327 Iron Man MK4, 75438 Yoda, 75439 Vader |
| Use it for | Hard armour, military helmets, anything whose surface is plain | Cloth or skin-tight masks, polished metal, faces | A character who needs shoulders, or whose head alone is not recognisable |
| Surface | Plates with studs out, one-plate steps | Curved slopes and tiles over the same steps | Curved slopes, large shells |
| Core | 8×8 studs, 10 studs high | The same | Only 2 to 5 studs wide |
| Size | about 18–21 cm high with stand | about the same | about 18 cm with shoulders |
| Parts | 471–854 in the Star Wars sets, median about 680 | 372–602 | 349–484 |
| Here | `helmet.py`, `style="stud"` | `helmet.py`, `style="curve"` | `lego.py` Frames by hand, `build_vision.py` |

Real sets mix them: the visor of a studded helmet is smooth, and a smooth mask keeps a few studs. Decide **where** the change
happens and put it on an edge of the design (visor rim, mask seam), never in the middle of a plain area.

"Build the head of X" with no other detail means **A for a helmet and B for a face or mask**. Say which you chose.

---

## 3. Read the character before building

### Proportions on the grid

The core is 8 wide, 8 deep and 10 high. `y` is measured in studs from the core floor, so `y = 0` is the bottom of the core and
`y = 10` the underside of the roof plate. Skins add to that.

| Quantity | Value | Origin |
|---|---|---|
| Dome width | about 12.8 studs (8 core + 5–6 plates each side) | measured, 75276 |
| Whole model with flares and stand | 16.8 w × 17.3 d × 22.4 h studs | measured, 75276 |
| Crown above the core floor | y ≈ 12.4–13.6 (roof + 5 to 8 plates) | measured |
| Chin | y ≈ −1 to −2, hanging below the core | measured |
| Eye line | **half the total head height, so y ≈ 5** | house rule, human proportions |
| Brow edge | y ≈ 6 | measured: brow band sits in row 6 |
| Nose tip | y ≈ 2.5–3 | house rule |
| Mouth | y ≈ 1–2 | house rule |
| Ear centre | y ≈ 4–5, z ≈ 0 to 1 | house rule |
| Depth : width | about 1.15 : 1 for a head | house rule |
| Scale | roughly half of a wearable helmet | set dimensions |

**The narrowest possible head is about 9 studs wide** (8 core + one plate each side). Narrow jaws are therefore suggested with
colour and by sinking the lower front, not by making the core thinner.

### Character sheet

Fill this in before writing code. Example, Deadpool:

| Feature | Cells | Depth | Colour | How |
|---|---|---|---|---|
| Head | everything | 5 to 8 plates, jaw narrows | red | `vault` on every side |
| Eye patches | front u 1..4, v 2..9 (half the face), runs round to the side | 1 plate lower | black | flat tiles, rounded corners |
| Eyes | front u 1..4, v 4..6, low at the nose | flush with the patch | white | wedge tiles 5092 |
| Nose bridge | front u −1..1 | 1 plate over the patches, 2 at the nose | red | leave it alone |
| Seam | u = 0, nose to neck | none | red | `seam(0)` |

Rules for choosing features:

- **Rank them by how much a silhouette or a 5 cm thumbnail would lose without them.** Build the top three first and biggest.
- Everything on the grid is at least 1 stud = 1/12 of the head width. A detail smaller than that needs a part that has the shape in
  it (triangular tile, wedge, grille) or has to go.
- Exaggerate the eyes slightly and **make dark areas bigger than feels right**; they shrink visually next to bright skin.
- Use 3/4 references, not only the front view. Designers of 75349 and 75350 worked from scans and photos from all angles and had to pull
  the visor inwards after a first version that was too wide.

---

## 4. The chassis

All three official helmets that were measured (75274, 75276, 75277) share one chassis, and the reviews and instructions read
for the masks show the same idea. `Helmet()` builds an equivalent that uses only stud connections.

```
Y in plates            what                                        panel rows (v)
56-60   crown          stepped plates on the roof                  top panel
51-52   roof plate     first layer of the top panel
46-51   5-plate course 22885 / 32952, two rows of side studs       8, 9
43-46   brick course   11211 / 87087, one row of side studs        7
41-43   8x8 plate + ring                                           6  (no studs here)
26-41   three 5-plate courses of 22885 / 32952                     0 .. 5
25-26   8x8 floor plate
0-25    stand          10x10 foot, 4x4 column, name tile
```

**Why it works, and the one rule to remember: 5 plates = 2 studs.** A plate is 8 LDU, a stud 20 LDU, so 5 × 8 = 2 × 20. A brick that is 5
plates high with four side studs (22885, 1×2×1⅔; 32952, 1×1×1⅔) therefore puts its studs exactly on a plate's grid, course after
course. The zone 26–51 is 25 plates = 200 LDU = 10 studs. Any other mix must also add up:

- side studs of 22885 / 32952 are 10 and 30 LDU below the top of the brick; of 87087, 11211, 30414, 26604, 4733, 47905 10 below
- two side-stud *bricks* on top of each other are 24 apart and do **not** fit a plate; brick + 2 plates + brick (40) does
- a bracket's thin leg is half a plate (4 LDU)

**Bonding.** In each course either the front and back or the sides own the corner studs, alternating, so the walls interlock. `helmet.py`
does this. Consequence: every second course has no stud at the corner columns, and a panel plate must reach a neighbour there. The
tiler takes care of it.

**Recess.** In 75276 the lower front wall stands one stud further back than the brow. This is the main trick for a deep eye line: the
brow hangs in front of the face instead of the face being drilled into. Use `Helmet(m, recess=1)`; `h.face` is then the
lower front (rows −4..5) and `h.front` the forehead (rows 6..9).

**Hidden parts** should be a neutral grey or a colour already in the model. If anything shows through a gap it must look intentional;
76165 was criticised for tan bricks visible behind the mask.

---

## 5. Sculpting with height maps

The skin of a studded helmet is a stack of plates on each side of the core. That is a **height map**: for every 1×1 stud cell, how many
plates stand on it. The designer's job is to choose the numbers; tiling them with real, overlapping plates is mechanical and `Panel.build()` does it.

### The five panels

| Panel | u | v | Covers |
|---|---|---|---|
| `h.front` | x, −4..3 | y, up | only the core's width |
| `h.face` | x | y | the lower front, only with `recess=1` |
| `h.back` | x | y | only the core's width |
| `h.right` | z, front is negative | y | **runs past the core to the front, back and top**; mirrored to the left automatically |
| `h.top` | x | z, front is negative | the roof plate and the crown, runs past the core to front and back |

**Corner rule (measured in all three sets):** the side panels run past the front and back, about one stud in 75276, and close the
corner. Front, back and top stay within the core's 8 studs. Without this there is a notch in every vertical edge.

### Reference maps

Heights in plates, measured on 75276, top row first. Use them to judge your own numbers, not to copy a set.

```
front dome (u -4..3)      back (u -4..3)                 side (u = z, front -5 .. back 4)
v9  1 2 3 4 4 3 2 1       v9   2  4  5  6  6  5  4  2    v10  . . . 1 2 2 1 . . .
v8  3 3 4 5 5 4 3 3       v8   5  6  6  7  7  6  6  5    v9   . 1 2 3 4 4 3 2 1 .
v7  3 4 5 5 5 5 4 3       v7   5  6  7  7  7  7  6  5    v8   1 2 3 5 5 5 5 3 2 1
v6  brow band             v5   5  6  7  8  8  7  6  5    v7   1 3 4 5 5 5 5 4 3 2
                          v3   6  7  8  8  8  8  7  6    v6   3 6 6 6 6 6 6 5 4 3
                          v0  10 11 12 12 12 12 11 10    (v0 = neck flare)

top (u = x -4..3, rows from the front, z -5, to the back, z 5)
z-5  . . 1 2 2 1 . .      z-1  4 5 5 5 5 5 5 4           z3   1 3 4 5 5 4 3 1
z-4  2 2 3 4 4 3 2 2      z0   4 5 5 5 5 5 5 4           z4   . 1 3 4 4 3 1 .
z-3  2 3 4 5 5 4 3 2      z1   3 4 5 5 5 5 4 3           z5   . 1 1 2 2 1 1 .
z-2  3 4 5 5 5 5 4 3      z2   2 4 5 5 5 5 4 2
```

What to learn from them:

(In `h.top` the roof plate counts as the first layer, so add 1 to the measured top map.)

- **Steps of one plate per stud in the middle, two or three at the edges.** That is what a circle looks like at this resolution.
- A plateau of 4 to 6 studs in the middle of each side. Domes that peak in one point look like onions.
- The back is deeper than the front (6–9 against 4–5 plates).
- 5 to 6 plates is the normal skin. Below 3 the box shows; above 9 the panel gets heavy and hangs on few studs.

### Making the map

`sculpt(solid)` samples a solid shape and fills all panels at once, so the sides always agree with each other.

```python
h.sculpt(ellipsoid(cx, cy, cz, rx, ry, rz, p))        # p = 2 round, 2.4 head, 2.6-3 boxy helmet

def head(x, y, z):                                    # any function of x, y, z in studs works
    t = max(0.0, (4.5 - y) / 7)                       # 0 at the cheekbones, 1 at the chin
    return abs(x / (5.9 - 1.3 * t)) ** 2.4 + abs((y - 5) / 8.3) ** 2.2 + abs(z / (6.6 - 0.7 * t)) ** 2.2 <= 1
h.sculpt(union(head, box(-1, 1, 1, 4, -8, -5)))       # union / intersect / subtract; here with a snout
```

Good starting radii: `rx` 5.8–6.4, `ry` 7.8–8.3, `rz` 6.5–7.3, centre `(0, 5, 0.3)`.
Then edit cells. All ranges exclude the upper bound; `sym=True` repeats the edit on the other side of the face.

| Call | Use |
|---|---|
| `p.set(u0, u1, v0, v1, h)` | exact height; `0` empties the cells for hand-placed parts |
| `p.cut(u0, u1, v0, v1, h)` | lower to at most `h`: eye sockets, visor slot, panel lines |
| `p.raise_(u0, u1, v0, v1, dh)` | brow, nose, crest, cheekbone; negative values engrave |
| `p.color(u0, u1, v0, v1, c)` | colour of the cells |
| `p.smooth(u0, u1, v0, v1, style)` | `"stud"`, `"tile"` or `"curve"` |
| `h.paint(lambda x, y, z: colour_or_None)` | colour by position across all panels: bands, masks, gradients |
| `print(p.show())` | read the map back |

**Overhang.** Cells outside the core's face have no stud behind them. They hold because a larger plate reaches back to one, or because the
next layer ties them in. One lone cell in its own colour at the end of an overhang cannot be held; `build()` removes it and prints a note.
Give coloured details at the rim at least two cells, or extend the colour by a stud.

---

## 6. Surface finish

**Studs (`"stud"`).** The Star Wars designers call the studs part of the look on purpose. Cheapest, strongest, best for matt armour.

**Tiles (`"tile"`).** For visors, glass, plaques. A tiled dome looks like a stepped pyramid; do not use it for whole heads.

**Curves (`"curve"`).** Curved slopes on every one-plate step and tiles on the flat parts. Use it for masks and skin.

### The stepped underside, the fact that decides where a curved slope fits

Curved slopes with a stud notch are **not flat underneath** (measured from the part library). The thick half starts one plate higher
than the thin edge:

```
11477 (2x1) and 15068 (2x2), side view, 2 plates high

        ____------|          level w+2
   __---          |
  |        |______|          level w+1   thick half rests one plate higher
  |________|                 level w     thin half
```

So they fit **exactly on a staircase that rises one plate per stud**, which is what a sculpted height map gives you. On a flat plate the
thick half hangs over a visible 1-plate slot.

| Underside | Parts |
|---|---|
| stepped by 1 plate: 1 stud, then 1 stud | 11477, 15068, 29119/29120 |
| 2 studs, then 1 stud a plate higher | 50950 (1×3), 24309 (2×3) |
| 2, 1, 1: two steps | 61678, 11153 (1×4) |
| both ends low, middle two studs a plate higher | 93273 (1×4 double) |
| **flat**, sits on any plate | 88930 (2×4), 54200 and 85984 (cheese slopes) |

`"curve"` chooses them for you: 15068 and 11477 on one-plate steps, 85984 and 54200 where the step is two plates or more, tiles
elsewhere. It works best with a gentle map, so prefer `p` around 2.2–2.4. `check()` lists any slope with an open step.

To keep a hand-placed part flat on the surface, make its cells `"stud"` and give them one height.

---

## 7. Feature recipes

Recipes that name a file are built there and pass `check()`; the others are described from official sets or follow from the same
rules and have not been test-built here. `f = h.front`, `r = h.right`, `t = h.top`.

**Slanted lines and angry eyes** (`build_deadpool.py`, `build_wolverine.py`). Wedge tiles 5091 / 5092 (1×2, one corner cut at 45°) in rows that
shift one stud each make a clean diagonal of any length: a white eye that rises from the nose, or the edge of a mask across the forehead. Make the
cells underneath `"stud"` at one height, in the colour that should show in the cut corner. On the +x side of the face:

| Cut corner | u−, v+ (inner top) | u+, v− (outer bottom) | u+, v+ | u−, v− |
|---|---|---|---|---|
| lying | 5092 `"-u"` | 5092 `"+u"` | 5091 `"+u"` | 5091 `"-u"` |
| upright | 5091 `"+v"` | 5091 `"-v"` | 5092 `"+v"` | 5092 `"-v"` |

**Oval patches** (`build_deadpool.py`): a flat field of black tiles with quarter-round tiles 25269 in the corners, the plate below them in skin
colour. At the outer edge let the side panel go on in black on a 2-3-4 staircase, so that curved slopes carry the patch round the corner. A flat
black block there looks like goggles.

**Sunken angry eyes, one big triangle.** Two triangular tiles make one 2×2 square with a diagonal lid line.

```python
f.color(1, 4, 3, 7, BLACK, sym=True).set(1, 3, 4, 6, 4, sym=True)
f.smooth(1, 3, 4, 6, "stud", sym=True)
# after build():
f.frame.put("35787", WHITE, 1, 4, 4, corner("35787", -1, 1), sym=True)   # cut corner towards the nose and up
f.frame.put("35787", BLACK, 1, 4, 4, corner("35787", 1, -1), sym=True)
```
Lid sloping down to the nose = angry; `corner("35787", 1, 1)` for the white part = sad or tired.

**Round eyes** (`build_recipes.py`): flat 2×2 well one or two plates deep in black, round tile 14769 in it. For smaller
eyes use a 1×1 cell and the round tile 98138.

**Visor under a brow**: `recess=1`, visor rows on `h.face` at one height, `"tile"`, continued on `h.right` for
2 studs at a lower height so it wraps. Brow: row 6 of `h.front` at least as deep as the dome above, one plate proud in the middle.
Leave 1 to 1.5 studs between brow edge and visor; the shadow does the work.
```python
h.front.set(-4, 4, 6, 7, 6).raise_(-1, 1, 6, 9, 1)                       # brow
f.color(-4, 4, 3, 6, GOLD).set(-4, 4, 3, 6, 4).smooth(-4, 4, 3, 6, "tile")  # visor, f = h.face
r.set(-10, -4, 3, 6, 0).set(-4, -2, 3, 6, 2).color(-4, -2, 3, 6, GOLD).smooth(-4, -2, 3, 6, "tile")  # r = h.right
```

**T-visor**: the same, plus a 2-wide column down the middle of `h.face` in black, one plate lower than the cheeks. Taper the top
bar. 75328 was criticised for a vertical bar that is too wide and does not taper.

**Brow ridge**: `f.raise_(...)` one row high, or a hinged plate (section 8) if it has to slope.

**Nose** (`build_deadpool.py`): a 2-wide column one or two plates above the eye wells. Next to sunken eyes the natural height is often enough. Do not raise it more
than one plate above its surroundings at the bridge: it becomes a post.

**Mouth grille / vents** (`build_recipes.py`): flat strip, `"stud"`, dark colour behind, grille tiles 2412b. Vertical bars: 1-wide columns alternating two heights
with `raise_`. Make the grille wide enough; a too narrow grille was the main complaint about 75349.

**Cheeks**: separate layer in front of a dark plate, so there is a shadow line between cheek and visor. Hinged: section 8.

**Ears, discs, bolts** (`build_recipes.py`): `r.set(-2, 2, 3, 7, 5).smooth(-2, 2, 3, 7, "stud")`, then round plate 60474 and round tile 14769 inside
`with m.mirrored():` so both sides are done.

**Crest, mohawk, fin** (`build_recipes.py`): `t.raise_(-1, 1, -5, 5, 3)` with its own colour. A fin more than 3 plates high should be bricks standing on the roof
with slopes 3040b / 50950 at the ends.

**Horns and bat ears**: build them into the side panel, not on top of the roof, so that their outer face continues the side of the head.
76182 does it with long wedges. Start from a 2×2 flat area at rows 9–11 of `h.right`.

**Clean crown for a smooth skull** (`build_deadpool.py`): a sculpted dome puts curved slopes in all directions and looks patchy. Set `h.top` by
hand as a vault instead: one plate per stud from the brow up and down again to the neck, the outer columns 1 and 3 plates lower.
`panel.vault(rows, drops, v0)` does it for any side; giving front, back and sides the same treatment makes the whole head calm.

**Sewn seam** (`build_deadpool.py`): `panel.seam(0)` keeps every curved slope and tile from crossing the middle, which leaves one straight line from
the nose over the crown to the neck.

**Large fins** (`build_wolverine.py`): a flat blade of wedge plates (54384, 78443, 41769) in two layers whose joints overlap, tiles outside, inverted tiles
11203 inside, on two brick hinges 3937 + 6134 in one line, swung out 25°. Lower the panel in front of the hinge to 3 plates, or the blade's front edge
runs into it. The frame that `joint()` returns there is a mirror image of the panels', so take the opposite part of each wedge pair.

**Large angled horns** (`build_galactus.py`): build the horn flat on its own grid and turn the whole piece by 36.87° (3-4-5 triangle) on a
turntable 3680 + 3679. A second stud 3.5 studs along and half a stud across lands on the head's grid again, 2.5 studs right and 2.5 up,
and locks the angle, so the horn cannot sag. Lift the mount one plate clear of any studded disc behind it.

**Tall helmet or crown** (`build_galactus.py`): `Helmet(m, extra=2)` adds two 5-plate courses, each 2 studs high; `h.height` is then 14.
Keep the face in the lower third, at the usual rows, and let the crown widen in two or three tiers with sharp lower edges.

**Hair**: keep `"stud"` on the hair and `"curve"` on the skin; the change of texture reads as hair. Raise the hair one or two plates above
the forehead so there is a hairline shadow.

**Neck flare**: raise the bottom three rows of `h.back` and the rear of `h.right` by 2 to 4 plates (75276 has 10–12 there).

**Panel lines and seams**: a one-stud groove one plate deep in the same colour. A black line would be a full stud wide and look heavy.

---

## 8. Angled modules

What lifts the official helmets above a stepped box is that cheeks, snouts and eyes **leave the grid**. Measured angles: Boba Fett's cheeks
35.5°, the snouts of 75274 and 75276 16–18°, their halves about 25°, eye assemblies 25–30°.

`joint()` places both halves of a hinge and returns the surface of the moving one, ready to build on:

```python
c = f.frame.joint("3937", DBG, 1, 0, 2, "+u", "6134", DBG, -10)   # base part, colour, u, v, w, direction, moving part, colour, degrees
c.put("11212", GREEN, -1, 0, 0)     # new frame: v = 0 at the hinge and grows away from it, u = 0 is its middle
```

Positive degrees lift the moving part towards the viewer, negative ones turn it back towards the head.

| Pair | Turns about | Takes | Use |
|---|---|---|---|
| 3937 + 6134 | brick hinge, 1×2 / 2×2 | 1×2 studs, surface ends up 3 plates out | cheeks, snouts, name plate |
| 60470b / 61252 / 63868 + 48336 / 60478 | clip and bar, flat | 1 plate high | brows, visor flaps, thin cheeks |
| 60475b / 60897 + 2921 | upright clip and bar | a brick or a plate | turning a module left or right |
| 14418 / 14704 + 22890 / 14417 | ball joint | 1 plate high | anything needing two angles |

Rules:

- **Empty the space first.** A 20° plate that is 3 studs long moves its edge by a full stud. Set the cells beside it to 0 or low, then let
  `check()` confirm; it compares the real part shapes, tilted or not.
- **Turning a brick hinge (3937 + 6134) back:** with a plate on row `v = 0` it is free down to −10°; below that the base runs into the plate.
  Leave row 0 empty and start at `v = 1` for angles down to −25°. Lifting (positive angles) is free up to at least 45°.
  The clip pair 60470b + 48336 has no such limit. Measured on the library geometry.
- Put a dark, plain layer behind the module; the gap around it will be visible.
- Hold large panels in two places. Single ball joints on big panels were criticised as flimsy.
- One symmetric angle on each side is enough. Two different angles on a face already look busy.
- Everything placed with a joint is mirrored with `with m.mirrored():` or `m.mirror_from(start)`.

---

## 9. Colour

- **Three colours plus black** is the norm: skin, dark contrast, one accent. Metallic accents (pearl gold 297, flat silver 179) in small
  amounts.
- A single dark colour loses all shape in photos and renders. Vader (75304) and Kylo (75415) separate areas by gloss: smooth against
  studded, and dark grey in the recesses.
- Put **dark grey or black in every recess**, also in a white helmet. It costs nothing and makes the depth visible.
- White eyes on black read from across a room. Eyes that are too dark were a complaint about 76165.
- Colour changes need whole cells: `h.paint()` with a condition on `y` and `z` gives bands that agree on all sides.
- Check that the colour exists for the parts you use before promising a buyable model. Studio shows this in its palette; this
  toolset does not check it. Pass the plates that do not exist to `h.build(rare={colour: {parts}})` and the tiler works without them. Common traps:
  22885 in dark grey 72 (use 71 for the core), 41539 and 11212 in yellow, nearly all large plates in light nougat 78.

Codes: black 0, blue 1, red 4, white 15, yellow 14, light grey 71, dark grey 72, tan 19, dark tan 28, dark red 320, dark blue 272,
dark green 288, olive green 330, sand green 378, sand blue 379, pearl gold 297, flat silver 179. Use `list_colors` for others.

---

## 10. Archetype C: small busts

`helmet.py` does not cover these; use `Frame`s directly, as in `build_vision.py`. Read from the instructions of 75438, 75439, 76327 and measured
on their inventories:

- **Core only 2 to 5 studs wide**, made of side-stud bricks. The head of 76327 is two halves, jaw and cranium, joined by studs.
- Dome: four quarter domes 88293, or curved slopes over plates two studs wide.
- Face on its own plate, 6 studs wide, sometimes on a tilted hinge (3937 / 3938).
- Helmet skirts and masks as separate panels on clips.
- Shoulders: quarter-round parts or slopes; the torso stops at the chest.
- Pedestal: 4×4 column of 2×4 bricks in alternating courses, 45° slopes at the foot, turntable 61485 on top, name tile on a hinge.
- Curved slopes are 11–20 % of the parts and hinges, clips and balls up to 16 %, both far more than in helmets.

---

## 11. Why these sets look good or bad

From reviews and designer interviews.

| Works | Fails |
|---|---|
| Correct proportions first, detail second | Mask too large for the crown (75304 needed a taller crown) |
| Panels at real angles | Vertical visor bar too wide, no taper (75328) |
| Layers with dark gaps between them (75328 cheeks) | Mouth grille too narrow (75349) |
| Sunken eyes, overhanging brow | Eyes in deep square boxes (75438) |
| One clear split between studded and smooth | Abrupt change in a plain area; single tiles among studs (76182, 76165) |
| Metallic colours only as accents | One dark colour everywhere, a "black blob" |
| Same skin thickness and step size all round | Gaps between cheek and side (76285, 76165) |
| Hidden parts in a matching colour | Interior showing in tan or trans-black |
| Chin slightly behind the brow | Underbite: chin further out than the mask (76165) |
| Big shapes carried by big parts | Large panel on one ball joint |

Designer habits worth copying: the shape is finished before the build is made sturdy (Niels Frederiksen, 75277, about three
months); the building direction changes wherever the grid does not fit (75349, 75350); 10 % more size adds noticeably more volume and price.

---

## 12. Checks before you call it done

### Automatic

```
python scripts/check.py model.ldr
```

| Line | Meaning | Must be |
|---|---|---|
| floating groups | parts not attached to the main body | 0 |
| stud clashes | a stud that runs into the wall of a part instead of its opening | 0 |
| overlaps | two parts in one place, tested on their real shapes, tilted parts included | 0 |
| open steps | curved slope with a gap below its thick half | 0 where visible |
| held by one stud | may rotate | few, none visible |

The first three lines are what the MCP tools `check_connections` and `check_collisions` report; the script adds the last two.

Limits: hinges, clips and pins are assumed to be connected when they meet. The check knows nothing about friction, weight, build order or
whether a part exists in a colour. Tried on LDraw models of official sets: 75276 has no loose part, 75274 four small ones, 75277 one plate and one group of 41 parts
(parts drawn there as raw geometry not counted). It also reports 6 to 17 overlaps of 1.5 to 6 LDU per model, so a small overlap at a
bracket or joint can be a modelling inaccuracy; look at it before redesigning.

### By eye, on renders at `0,5  32,15  90,5  180,10`

1. **Squint test**: shrink the front view to 100 px. Is it still the character?
2. Silhouette against the reference, front and side.
3. Pure side view: brow, nose and chin must form a face, not a row of teeth.
4. Eyes at half height, deeper than brow and cheek, brightest contrast of the model.
5. No core colour visible anywhere, also from slightly below.
6. No single raised or missing cell in a plain area.
7. Left and right match, including wedges and corner parts.
8. The head is wider than the column and stands over the middle of the foot.

### Report honestly

Say what the numbers are (parts, floating, overlaps), which features are weak, and that the model has not been built physically or
opened in Studio unless it has. The heads built with this chassis so far have 290 to 530 parts, fewer than the official sets because less detail is built in.

---

## 13. Part vocabulary

Share of 28 helmet and mask sets that contain the part. IDs are the ones Studio's library knows.

| Job | Parts |
|---|---|
| Core, side studs | 22885 (27/28), 32952 (21), 11211 (23), 87087, 30414, 4070, 99206 |
| Brackets | 99780 (27), 44728 (21), 99207, 36840, 36841 |
| Large plates | 41539 8×8, 3036, 3958, 3035, 3032, 3031 |
| Skin plates | 3023, 2420, 3710, 3020, 3021, 3623, 3022, 3795, 3460 (all 28), 3024 (26), 3666 (25) |
| Curved | 11477 (27), 15068 (25), 50950 (21), 11153 (20), 93273, 88930, 61678, 24309 |
| Curved with cut corner | 29119 / 29120 (26; 8 of 8 busts), 5093 / 5095, 66956 |
| Cheese slopes | 85984 (28), 54200 (25) |
| Corners | 3045 (26), 3675 (28), 25269 (26), 26601 (18–20), 2450 |
| Wedges, always in pairs | 24299 / 24307, 41769 / 41770, 43722 / 43723, 65426 / 65429, 54383 / 54384, 41747 / 41748 |
| Shells and domes | 88293 (5 of 8 busts), 76797, 5852 |
| Tiles | 3069b (27), 3068b, 2431, 87079, 63864, 26603, 35787 triangle, 14769 round, 2412b grille |
| Jumpers | 15573 (23), 87580 |
| Hinges and joints | 6134 and 3937 (28), 60478 (17), 60470b (15), 63868 (14), 44861 (13), 14418 (12) |
| Stand | 32324, 3245c, 64799, 3684c (sold as 98560), 6180 name plate, 87083 axle, 3045, 3037 |

Mix by part count: **helmets** 37–62 % plates, 4–16 % curved slopes, 5–14 % side-stud parts, 3–12 % tiles, 4–14 % slopes, 83–203
different parts.

`98560` is not in Studio's library; use `3684c`. `corner(part, su, sv)` finds the rotation of a corner part and `sym=True` or `mirrored()` the right
partner of a wedge.

---

## 14. If you only have the MCP tools

The scripts are much better than single tool calls for a sculpt. If no shell is available:

1. Write the height maps by hand on paper first, with the reference maps in section 5.
2. Build stand, core and each panel in its **own submodel**, studs up, as an ordinary stack of plates (`create_submodel`, `add_parts`).
   Stacking a panel studs up needs no sideways arithmetic.
   `place_parts` puts a part onto a stud of another part and says what holds it; `mirror_parts` makes the other half.
3. Build each panel around its own origin: surface at y = 0, columns along x, **rows upwards along +z**, first row's lower edge at
   z = 0. Then add the submodel once per side with this `rot` (core centred on x = z = 0, 8 studs wide, floor at y = −208):

   | Side | x, y, z | rot | column direction |
   |---|---|---|---|
   | front | 0, −208, −80 | `1 0 0  0 0 -1  0 1 0` | x |
   | back | 0, −208, 80 | `-1 0 0  0 0 -1  0 -1 0` | −x |
   | right (+x) | 80, −208, 0 | `0 -1 0  0 0 -1  1 0 0` | z, towards the back |
   | left (−x) | −80, −208, 0 | `0 1 0  0 0 -1  -1 0 0` | −z, towards the front |

   Left and right need separate, mirrored submodels. Place one panel, render it, then do the others.
4. Core rule: 5-plate bricks 22885 on all four sides, three courses, 2 plates, one course of 11211, one course of 22885.
5. Each layer must overlap the joints of the layer below; alternate the direction of long plates from layer to layer.
6. Run `check_connections` and `check_collisions` after every panel. `undo` takes back a step that went wrong.

---

## 15. Set catalogue

Piece counts and years from Brickset, Rebrickable and LEGO. Sets dated 2026–2027 were announced or new when this was written.

| Set | Subject | Year | Pieces | Worth studying for |
|---|---|---|---|---|
| 75274 | TIE Fighter Pilot | 2020 | 724 | black on black, hoses, tilted snout |
| 75276 | Stormtrooper | 2020 | 647 | reference dome, brow band, recess |
| 75277 | Boba Fett | 2020 | 625 | T-visor, cheeks on clips, battle damage in colour |
| 75304 | Darth Vader | 2021 | 834 | flared skirt, gloss contrast |
| 75305 | Scout Trooper | 2021 | 471 | big visor, few parts |
| 75327 | Luke Skywalker Red Five | 2022 | 675 | open helmet, printed marks |
| 75328 | The Mandalorian | 2022 | 584 | metallic skin, dark layer behind the cheeks |
| 75343 | Dark Trooper | 2022 | 693 | lit eyes, hard edges |
| 75349 / 75350 | Captain Rex / Cody | 2023 | 854 / 766 | direction changes, visor kept narrow |
| 75351 | Princess Leia (Boushh) | 2023 | 670 | asymmetric details |
| 75408 | Jango Fett | 2025 | 616 | refined T-visor |
| 75415 | Kylo Ren | 2025 | 529 | silver lines in black |
| 75429 | AT-AT Driver | 2025 | 730 | white and grey layering |
| 75458 | AT-RT Driver | 2026 | 775 | open face |
| 75495 | Stormtrooper (concept art) | 2027 | 832 | alternative proportions |
| 76165 | Iron Man | 2020 | 480 | smooth against studs, and its problems |
| 76182 / 76238 | Batman Cowl / Classic TV | 2021 | 410 / 372 | ears in the side panel, brow over eyes |
| 76187 / 76199 | Venom / Carnage | 2021 | 565 / 546 | teeth, large eyes, organic lines |
| 76251 | Star-Lord | 2023 | 602 | round goggles, many small angles |
| 76285 / 76329 | Spider-Man / Miles Morales | 2024 / 2025 | 487 / 487 | big shells, ball-jointed eyes |
| 11373 | Sauron's Helmet | 2026 | 538 | spikes |
| 43014, 43022, 43017, 43023, 43024 | F1 driver helmets | 2026 | 886, 884, 793, 793, 931 | smooth round shell, livery |
| 75227, 77901 | Vader, Sith Trooper busts | 2019 | 327, 484 | small head and shoulders |
| 76326, 76327 | Iron Spider-Man, Iron Man MK4 busts | 2025 | 379, 436 | cladding on a tiny core |
| 75438, 75439, 76345, 76356 | Yoda, Vader, Doctor Doom, Venom busts | 2026 | 399, 349, 380, 413 | separate face modules, skirts on clips |
| 76215 | Black Panther | 2022 | 2961 | near life-size, other rules apply |
| 10018 | Darth Maul | 2001 | 1868 | studs-up sculpture, how it was done before |

Official instructions are free on lego.com/service/building-instructions. Read the ones of the nearest relative before designing: look for the core,
where the direction changes, and how the eyes are held. Do not commit the PDFs or copy a set part for part.

---

## 16. Sources and confidence

- **Measured** on LDraw models of 75274, 75276 and 75277 by Orion Pobursky and Jaco van der Molen, published on the
  [LDraw forum](https://forums.ldraw.org/thread-24018.html) under [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/): chassis layout, height maps,
  angles, sizes. Changes: the models themselves are not included; their skin was converted to plate counts per stud.
- **Counted** in Rebrickable inventories: 28 helmets and masks, 8 busts.
- **Read** in official instructions: 75304, 75328, 75415, 76165, 76182, 76187, 76285, 75438, 75439, 76327, 76345.
- **From the part library**: undersides, joint pivots, stud positions.
- **Weaker**: the notes on 75327 and a few catalogue rows come from summaries, not from reading the instructions. Facial landmarks in section 3
  marked "house rule" are ordinary drawing proportions tested on the examples here.
- Nothing here has been built with real bricks by the authors of this guide.

Overviews and data:
[Brickset, Helmet Collection](https://brickset.com/sets/theme-Star-Wars/subtheme-Helmet-Collection) ·
[StoneWars overview](https://stonewars.com/star-wars/helmet-collection/) ·
[Brick Tracker, Marvel helmets, masks and busts](https://www.brick-tracker.de/blog/en/worth-knowing/an-overview-of-all-lego-marvel-helmets-masks-and-busts/) ·
[Rebrickable downloads](https://rebrickable.com/downloads/) · [LDraw OMR](https://library.ldraw.org/omr) ·
[LDraw forum, Star Wars 2020 models](https://forums.ldraw.org/thread-24018.html)

Designers and technique:
[Blocks, how the team makes helmets](https://blocksmag.com/how-the-lego-star-wars-team-makes-helmets-captain-rex-commander-cody-princess-leia-boushh/) ·
[Boba Fett Fan Club, 75277 designer](https://www.bobafettfanclub.com/news/?p=10044) ·
[LEGO helmet guide](https://www.lego.com/categories/adults-welcome/article/lego-star-wars-helmet-guide-1) ·
[BrickNerd, SNOT basics](https://bricknerd.com/home/snot-basics-geometry-techniques-and-pitfalls-3-18-2021) ·
[BrickNerd, advanced SNOT](https://bricknerd.com/home/lego-snot-advanced-techniques-and-implementations-5-12-21) ·
[The Brick Blogger, 76165 breakdown](https://thebrickblogger.com/2020/08/brick-breakdown-lego-iron-man-helmet/)

Reviews: Brickset [75304](https://brickset.com/article/58556/review-75304-darth-vader-helmet),
[75328](https://brickset.com/article/70551/review-75328-the-mandalorian-helmet),
[75349](https://brickset.com/article/90437/review-75349-captain-rex-helmet),
[76182](https://brickset.com/article/58876/review-76182-batman-cowl),
[76285](https://brickset.com/article/105979/review-76285-spider-man-s-mask),
[75438](https://brickset.com/article/132074/review-75438-yoda-bust),
[75439](https://brickset.com/article/131264/review-75439-darth-vader-bust) ·
[New Elementary 76251](https://www.newelementary.com/2023/07/lego-marvel-review-mocs-76251-star.html) ·
The Brothers Brick [75343 / 75328 / 75327](https://www.brothers-brick.com/2022/02/10/lego-star-wars-helmets-75343-dark-trooper-75328-the-mandalorian-75327-luke-skywalker-red-five-review/),
[76329](https://www.brothers-brick.com/2025/06/15/lego-marvel-76329-miles-morales-mask-review/) ·
Jay's Brick Blog [75304 / 75305](https://jaysbrickblog.com/reviews/review-lego-75304-darth-vader-75305-scout-trooper-helmets/),
[76165](https://jaysbrickblog.com/reviews/review-lego-76165-iron-man-helmet/)
