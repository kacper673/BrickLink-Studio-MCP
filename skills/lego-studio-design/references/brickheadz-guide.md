# Building BrickHeadz-style figures

How to go from "make a BrickHeadz of X" to a finished, buildable BrickLink Studio model in the style of the LEGO BrickHeadz line:
a blocky figure 8 to 10 cm high with a cube for a head, on a black 6×6 plate.

Contents: [1 Quick start](#1-quick-start) · [2 BrickHeadz or helmet?](#2-brickheadz-or-helmet) ·
[3 The style rules](#3-the-style-rules) · [4 The chassis](#4-the-chassis) · [5 Read the character](#5-read-the-character-before-building) ·
[6 Face](#6-the-face) · [7 Hair](#7-hair) · [8 Hats, helmets, ears](#8-hats-helmets-ears) · [9 Body](#9-body-arms-and-legs) ·
[10 Small figures, animals, groups](#10-small-figures-animals-and-groups) · [11 Colour and prints](#11-colour-and-prints) ·
[12 Checks](#12-checks-before-you-call-it-done) · [13 Parts](#13-part-vocabulary) ·
[14 Building without scripts](#14-if-you-only-have-the-mcp-tools) · [15 Set catalogue](#15-set-catalogue) ·
[16 Sources](#16-sources-and-confidence)

**Scope.** This project makes non-commercial fan MOCs, and known characters are a normal subject. Design the figure yourself from the
character's look. Do not copy an official set part for part, reproduce instructions or artwork, add official logos or series numbers, or
present the result as an official product. The characters belong to their owners; selling models or instructions is a different matter that
the user has to clear first.

**Faithful to the original.** Build the character the user named and nothing else: no invented characters, no variants of your own, no details the
original does not have. Take shape, colours and every detail from reference pictures of that character. What does not fit the scale is simplified or
left out, never replaced by an idea of your own; tell the user what is missing. If you cannot make the requested character, say so and stop: do not
build something else instead.

Four kinds of statement appear here. **Counted** facts come from the parts lists of 196 official sets. **Measured** facts were read from LDraw
models of 76 official sets. **Seen** facts were read from product photos of 194 sets. **House rules** come from the example builds in this repo. Section 16 says how sure each group is.

---

## 1. Quick start

1. **Check that it is the right guide** (section 2): a whole little figure, not a display head.
2. **Look at the nearest official relatives** in the catalogue (section 15) and at pictures of the character from the front and the side.
3. **Write the character sheet** (section 5): three things that make the character recognisable, and where each goes.
4. **Copy the nearest example** from `examples/` and rename it:
   - `build_brickheadz_galactus.py`: an open face under a helmet much taller than the cube, horns on a double clip
   - `build_brickheadz_dune.py`: people with curls, a headscarf, a cloak, coloured eyes; a creature with a swollen head in a tank
   - `build_brickheadz_fox.py`: `size=3`, an animal with snout, ears and tail
   - `build_brickheadz_recipes.py`: robe, beard over the chest, hat with a brim, staff; a figure floating on a clear column; several figures
5. **Bare figure first**: skin, clothes, eyes. Render it. It should already look like a BrickHeadz.
6. **Then the hair or headgear**, which is what makes the character. Give it most of the time.
7. **Then one or two accessories.** Render and run `check()` after every step; fix the biggest visible problem first.
8. Convert to `.io` and report what is still weak (section 12).

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from brickheadz import *

m = Model("My figure")
b = BrickHead(m, skin=19)                              # LDraw colour codes; size=3 for a child or pet
b.base()
b.legs([0, 72, 72], hips=72)                           # from the sole up
b.torso([[4, 4, 4, 4], [4, 15, 15, 4]], side=4)        # from the waist up, seen from the front
b.arms(sleeve=4, hand=19)
b.head().eyes()
b.hair(6)                                              # a start; then edit b.top, b.right, b.back, b.front
for p in b.panels: print(p.show())
b.build()
m.write("my_figure.ldr"); report(check(m))
```

```
python scripts/viz.py render my_figure.ldr my_figure.png 0,5 32,15 90,5 150,15
```

Views are `azimuth,elevation`: `0` front, `90` side, `180` back. The figure above has 79 parts and passes the check. A build takes a few seconds.

---

## 2. BrickHeadz or helmet?

| The user says | Use |
|---|---|
| "BrickHeadz", "brick head figure", a set number 40xxx / 41xxx of this line, "little blocky figure of X", "a couple / group of ..." | this guide, `brickheadz.py` |
| "head of X", "helmet", "mask", "cowl", "bust", "display head", a set number such as 75304 or 76182 | [helmet-guide.md](helmet-guide.md), `helmet.py` |
| Something else: vehicle, building, scenery, animal sculpture | neither; `SKILL.md` |

If it is not clear, "head" means the helmet guide. The two never mix: this chassis is 4×4 studs and about 10 cm high, the helmet chassis 8×8
and about 20 cm. `brickheadz.py` only borrows the height map class `Panel` from `helmet.py`; a helmet built with `helmet.py` is not
changed by anything here. `build_galactus.py` and `build_brickheadz_galactus.py` show one character both ways.

---

## 3. The style rules

What makes a model read as BrickHeadz. BrickNerd's study names four features: a cube for a head, minimalist black eyes,
the same standard for legs and arms everywhere, and no mouth or nose. The numbers are from sections 4 and 16.

1. **The head is a cube, 4×4×4 studs**, not a rectangle and not a dome. Hair, ears and hats are added *outside* it.
2. **The head is nearly as high as everything below it**: 10 plates of cube on 12 plates of legs, torso and neck.
3. **Eyes: black round 1×1 tiles with two white squares, in the two outer columns, second row from the chin.** 170 of 196 sets use that one
   print. The wide gap and the low position make the figure cute; closer or higher eyes look like another toy.
4. **No nose, no mouth**, unless the character is known for it (Mickey, Joker, SpongeBob, animals).
5. **Flat, straight sides.** Tiles and plate edges, few studs. Curves belong to hair, fur, capes, helmets.
6. **Same body for everybody**: 4 studs wide, 2 deep legs, stub arms hanging straight down with a clip as a hand. Big characters keep the body and
   get thicker arms (Hulk). The designers' reason: extra shapes on the body dilute the square look.
7. **6×6 black base plate** with a ring of studs around smooth tiles.
8. **One idea per figure in the silhouette**: pigtails, hat, horns, ears, beard. The rest is colour.

A figure without hair or accessories has 80 to 100 parts, a normal one about 130 (quartiles 110 and 152 for 94 sets with one figure), in 12 colours.

---

## 4. The chassis

The parts lists give it away: 46 of 94 single-figure sets contain exactly fourteen 22885, twelve for the head and two for the arms.
`BrickHead()` builds this one:

```
Level in plates     what                                                  size 4            size 3
crown plate         closes the cube; the hair line                        24-25             17-18
head                side studs on all four sides                          14-24  (10)       9-17  (8)
neck plate          collar, scarf, neckline                               13-14             none
torso               waist plate + 2 bricks / 1 brick + 2 plates           6-13              4-9
legs                1x2 plates, then a plate that joins them              2-6               2-4
base tiles          one row with studs, the rest smooth                   1-2               1-2
base plate          6x6                                                   0-1               0-1
```

**The numbers to remember**: legs 4, torso 7, neck 1, head 10, crown 1: **23 plates** above the base tiles, plus hair.
Size 3: legs 2, torso 5, head 8, crown 1: **16 plates**; the small cube stands on the torso without a neck plate.

All these levels are measured: size 4 in LDraw models of official sets (68 of 77 normal figures have their eyes at exactly the height this chassis gives),
size 3 in Yoda (41627) and two more small figures (40353, 41618).

**Head, size 4.** The 5-plate brick 22885 (1×2×1⅔, four side studs) again puts its studs on the plate grid: **5 plates = 2 studs**, so two
courses of it are 10 plates = 4 studs, and every side of the cube is a clean 4×4 field.

```
lower course (rows 0, 1)      upper course (rows 2, 3)        F B R L = side its studs face
  L B B R                       B B B B
  L . . R                       L . . R          the 2x2 hole: 2x2 brick, 2x2 brick,
  L . . R                       L . . R          round 2x2 plate, 2x2 brick = 10 plates
  L F F R                       F F F F
```

Two thirds of the measured heads have this order, the others have the courses swapped, which is just as good.

Consequence: **the outer columns of the front have no stud in rows 0 and 1, those of the sides none in rows 2 and 3.** That includes the two eye cells: the
eyes hang on the 1×4 plate of their row. A single coloured cell there has nothing to hang on. `brickheadz.py` gives the plate underneath the colour of its neighbour, so only the outer tile changes colour. By hand, do the same.

**The brain.** The hidden 2×2 brick on top is pink in nearly every set (187 of 196 have one or more), and the bricks below it are odd bright colours.
A joke of the designers and worth keeping; `guts=(brain, stomach, heart)`.

**Eyes and feet share a part.** 41740 (older: 92593), a 1×4 plate with studs only at the two ends. In the face it holds both eyes with a smooth
bridge between them, on the base it holds both legs.

**Base, from the front**: 2×4 tile, then 41740, then a 1×4 tile. For a single column in the middle: two 33909 with their studs together, and a 1×4 tile
on either side (`base(middle=True)`). For size 3: two jumpers 87580 between two 1×4 tiles, because an odd width sits half a stud off the grid.
Sets up to about 2019 had a printed series tile on the front of the base and the figure one stud further back; later ones centre it, and so does the module.

**Arms.** The two 22885 in the torso face sideways, one plate below the neck plate, and carry a 2×2 field: sleeve above, hand below.

**Head, size 3.** One course of 11211 and one of 22885 on top, each a pinwheel of four round a single stud. The side stud of the brick is 10 LDU below its top,
the lower stud of 22885 10 above its bottom: again 20 apart. Three rows on 8 plates; 4 LDU stay open at the bottom, so the lower bricks have the skin colour.
The official small heads reach the same rows with other parts: corner bricks 26604 below, 32952 above.

---

## 5. Read the character before building

Fill this in first. Example, Galactus (`build_brickheadz_galactus.py`):

| Rank | What | Where | How |
|---|---|---|---|
| 1 | Helmet far taller than the head | on the crown plate | a second course of side-stud bricks, clad 3 plates thick |
| 2 | Chevron horns | sides | arms on a double clip, 30° above the horizontal |
| 3 | Open face between cheek guards | rows 0 and 1 | skin colour, brow and sides one plate proud |
| 4 | Large round gem | chest | 2×2 round tile 14769 |
| 5 | Blue ear discs | sides, rows 1 and 2 | round 2×2 plate |

- **Cover the eyes with a thumb: is it still the character?** If not, the hair or headgear is not strong enough yet.
- **Exaggerate one thing.** Reviewers of Ahsoka (40539) call her montrals too large and say in the same breath that this is the style.
- **Everything is one stud = a quarter of the face.** What does not fit that size becomes a colour, or a print if one exists, or is dropped.
- Two characters of one story should share a chassis size only if they are about the same height. Yoda, Grogu, Hedwig, Rocket and children use size 3.

---

## 6. The face

`f = b.front`: columns u −2..1, rows v 0..3 from the chin. It starts as plate + tile = 2 plates high, all skin.
Ranges exclude the upper bound; `sym=True` repeats an edit on the other side.

| Row | Usual content |
|---|---|
| 3 | forehead, fringe, headband |
| 2 | forehead, eyelids, mask |
| 1 | **eyes** in columns −2 and 1 (77 of 77 measured pairs of normal figures are 3 studs apart, 68 at exactly this height) |
| 0 | chin, beard, moustache, muzzle |

| Feature | Seen in | How |
|---|---|---|
| Normal eyes | almost all | `b.eyes()`; one plate proud of the face |
| Other eye colour | Hedwig, Tails | `b.eyes(part="98138pz2")` gold; `b.eyes(1, "98138pz4")` a blue ring round a black pupil (Paul and Chani; check that the colour exists); plain 98138 in any colour for robots and masks |
| Big cartoon eyes | WALL-E, SpongeBob, Wile E. Coyote | 2×2 round tile 14769pz0 / pz1 on a 2×2 field of studs |
| Mask over the eyes | Captain America, Batgirl, Robin | `b.eyes(holder=mask colour)` colours the whole eye row, `f.color` the rows above |
| White eyes | Batman, Spider-Man | plain white 98138, `b.eyes(color=15, part="98138")` |
| Two large lids | Mickey, Donald, Goofy | four quarter tiles 25269 in row 3, round corners up, on a darker plate; plain row 2 below them |
| Glasses | Harry, Robin, Mirabel (8 of 196 sets) | 35365 round or 35366 square: one part that clamps round the eyes |
| Nose, open mouth | Bear, Minnie, Ghost | `b.nose(color)`: round tile on a jumper, in the middle of row 0 |
| Snout | Hedgehogs, dogs, fox | raise the middle of row 0 by 1 or 2 plates, then `b.nose()` |
| Wide muzzle or beak | Mickey, Donald, Goofy | a band in front of row 0 that turns the corners with two 6091; wider than the head |
| Beak, big nose | Hedwig, Witch, Cockatiel | curved slope or 45° slope hanging from row 1 or 2 over row 0 |
| Beard | Obi-Wan, Aragorn, Hagrid | row 0 in the hair colour, 2 skin cells as the mouth, the same colour on the front cells of the sides |
| Long beard | Gandalf, Dumbledore, wizard | `chest=` panel in the beard colour, continue row 0 downwards |
| Moustache | Dr. Strange, Master Wu | raise the middle of row 0 one plate |

Reviewers' most frequent complaint about the line is a face that is too blank; the cure is hair, brows and colour, not a drawn mouth. Where a character *lives* from
the mouth (Joker, Gollum), its absence was criticised.

---

## 7. Hair

The hair decides whether the figure works; the line's design lead called it one of the most discussed topics in the team, because it has to be
organic and still square. Three decisions: **hair line**, **outline**, **texture**.

`b.hair(color)` paints the crown plate, back and sides, leaves the face side of the sides skin-coloured below the sideburns, and makes the top. Then edit:

| Style | Seen in | How |
|---|---|---|
| Flat, short | Finn, Buzz, all small children | `style="flat"`: the studs of the crown plate stay; studs read as texture |
| Smooth dome | Vader, Obi-Wan, Arwen, Wonder Woman | default: two rows of 15068 that meet in the middle, or one 6081 / 88930 / four 93273 |
| Parting, quiff | Superman, Han Solo | dome on one side, one plate more on the other; `t.raise_(...)` |
| Combed back | Harry | sides as a bulge: heights 2, 3, 3, 2 from bottom to top with `smooth()` |
| Fringe | Hermione, Wednesday, Ron, Luke | row 3 (and 2) of `f` in the hair colour one plate higher, curved slopes low end down; leave a gap over one eye |
| Zigzag fringe | Harry, Mirabel, Shimao | quarter tiles 25269 and half rounds 24246 along the lower edge of row 3 |
| Long, open | Ariel, Wonder Woman, Tonks | `r` and `b.back` 3 to 5 plates; let the lowest pieces hang below row 0 behind the arms (cells z ≥ 0); 11477 in changing directions |
| Curls | Bellatrix, Mirabel, Merida, Hagrid | `"stud"` finish, plates in broken steps; round plates 6141, half rounds 24246 or 1×2 rounds on the sides; top wider than the cube (`build_brickheadz_dune.py`) |
| Strands | Kylo, Aquaman | 1-wide vertical columns that alternate by one plate |
| Bun, pigtail, ponytail | Leia, Black Widow, Belle | a separate block of 2×2 plates and curves on studs of `r` or `b.back` |
| Hair over the ear | Obi-Wan, Frodo, Arwen | the ear itself is a 1×2 tile or a 1×3 tile on the skin-coloured front column of the side, one plate proud |

**How thick is official hair?** Measured in plates outside the 4×4×4 cube, one number per cell, top row first (`b.right` reads front to back).
A plain face is 2. A `-1` row hangs below the chin line.

```
              side, short     side, long      side, bulge     back, long      back, bun       top, across
row           41602 Rey       41599 W. Woman  41616 Hermione  41599 W. Woman  41602 Rey       most domes
 3            1 2 2 1         2 2 3 1         1 1 2 1         2 3 2 2         3 4 4 3         1 2 2 1
 2            1 2 2 1         3 3 4 2         2 2 2 2         3 4 3 3         3 5 5 3         or wider than the cube:
 1            1 1 3 2         3 3 4 2         2 3 3 2         3 4 3 3         2 5 5 2         1 2 3 3 2 1
 0            1 1 3 2         4 5 4 3         3 4 4 3         3 4 4 2         2 6 6 2
-1            -               4 2 2 3         2 4 4 2         3 3 4 3         1 4 4 1
```

Read from it: **2 to 4 plates, 5 or 6 only for a bun; thickest low, thinnest at the crown; long hair hangs about one row below the head.**
Fringes are 3 plates, one more than the face.

Rules:

- The hair stands **at least one plate proud** of the face. The edge is the hair line; without it the head looks painted.
- Start the sides one column back (`z ≥ -1`): a skin-coloured column between face and hair gives the temple.
- The dome stands on the crown plate and is only 4 wide, so there is a step to the sides. That is how the official ones look; do not fill it.
- Change the slope direction inside long hair. All slopes in one direction look like a roof.
- Limits: hair on the sides more than 4 plates high can touch a staff or a wing; `check()` says so.

---

## 8. Hats, helmets, ears

| What | Seen in | How |
|---|---|---|
| Flat cap, crown, tiara | Donald, Aragorn, Lady Liberty | plate or band around rows 3 and the crown; the peak from curved slopes that point forward |
| Hat with a brim | Gandalf, Elphaba, Woody, Luffy, Master Wu | **one big plate on the crown**: 11213 6×6 round, 3958 square; then 4×4 band, then 2×2 round bricks, cone 3942c |
| Top hat, party hat | Snowman, Scrooge, clown | 4×4 round plate 60474, 2×2 round bricks or a cone |
| Helmet | Mandalorian, Cody, Stormtrooper | the cube in the helmet colour; visor rows 1 and 2 dark and lowest; brow row 3 two plates proud and running on over the first two cells of the sides; jaw row 0 one plate proud |
| Flared helmet | Vader | sides 3 to 4 plates with curved slopes low end down and out, a dome with a ridge |
| Cowl, bat ears | Batman, Batgirl | ears in the back corners of the top or in the top rows of the sides, continuing the side of the head |
| Cat, dog, fox ears | Tabby, Fox | two corner cells of the top raised by 2 plates, slope 54200 or 85984 on them |
| Hanging ears | Goofy, Pluto, Dalmatian | black curved pieces on the sides, rows 0 to 3, one stud wide |
| Big ears at an angle | Stitch, Bunny, Oswald | clip and bar, or hinge 3937 + 6134, at 15 to 30°; both sides with `m.mirrored()` |
| Round ears | Mickey, Jerry | dishes 6256 held by clips at the back corners of the crown |
| Horns, montrals | Maleficent, Ahsoka | 45° slopes and 1-wide curves on the outer cells of the top |
| Antennae, plant | Bee, Groot | single bars in open studs |

Measured the same way: Stormtrooper (41620) has a face of 2 at the brow, 3 to 4 at the jaw and a dome of 1 2 2 1; the plain cowls of Batman and Batgirl
(41585, 41586) are 1 or 2 plates on every side, with ears two cells wide and 4 to 5 plates high. **A helmet or cowl is thin; hair is thick.**

Only 15 of 196 sets use a brick hinge, but 77 a clip and a bar. Angles are the exception here, the opposite of the big helmets.

---

## 9. Body, arms and legs

**Torso** (`b.torso(...)`): rows of 4 studs, bricks standing normally. Clothes are made from vertical colour blocks:

- open jacket: `[[J, S, S, J]] * 2`; tie or zip: a print, or a chest panel with a 2-wide strip
- belt: `waist=` plate or the lower row; collar, scarf, neckline: `collar=` (the neck plate is the cheapest clothing detail there is)
- `chest=colour` / `cape=colour` replace the front / back wall with side studs and give you the height maps `b.chest` / `b.cape`, 4 columns × 2 rows,
  2 plates high to begin with. Use them for armour, bellies, long beards, capes, backpacks, tails, wings. They may hang lower: rows −1, −2.

**Arms** (`b.arms(sleeve, hand)`): 177 of 196 sets have the hand 11476, a plate with a clip pointing down. Its two studs stay visible.

- `clip=True` holds a bar that runs front to back: lightsaber, wand, blaster → `b.hold("30374", 41)`
- `clip="upright"` holds a staff, broom or spear upright at the front edge → `b.hold("30374", 308, up=True, slide=0.4)`
- `clip=False`: paws, wings, ghosts
- different hands: call `arms` once per side, `side="left"` / `"right"` (right is +x)
- strong characters: replace the arm by a bigger block on the same 2×2 field; the body stays

**Swords and tools on the back**: `b.clipped(b.cape.frame, u, 1, 3, 0, "98370", 179, grip=7, flip=True)`; `grip` is the y of the handle's middle in the part file.

**Legs**

| Stance | Call | Seen in |
|---|---|---|
| Two legs | `b.legs([sole, shin, knee], hips=...)` | most |
| Shoes | `b.legs(..., feet=colour)` | Mickey, Sonic |
| Dress, robe, coat to the ground | `b.robe(colour)` | Arwen, Elsa, Dumbledore |
| Flared skirt | `robe`, plus slopes or curved slopes on the front and sides | Minnie, Mirabel, Belle |
| Floating, swimming | `base(middle=True)`, `b.peg(47, bricks=n)` | Ghost, EVE, Goldfish |
| Sitting animal | no legs: torso straight on the base, paws as 1×2 blocks in front, hind legs on the sides | Dalmatian, French Bulldog |

A **cape** needs the back: 3 to 4 plates of curved slopes, low end down, one stud lower than the waist. Kylo, Vader and Frodo also cover the
back half of the arms with it.

---

## 10. Small figures, animals and groups

**`size=3`** came into the line with Hedwig (41615, 2018) and is used for children, pets and short sidekicks. Differences:

- Head cells are −1, 0, 1, rows 0 to 2; eyes in the outer columns of the middle row. **Cell 0 is the middle**, so noses and snouts need no jumper.
- Legs one plate, then a 3×3 plate. Arms one stud wide with the clip 61252.
- Top stays flat with studs. Slopes that meet in the middle need an even width.
- Many parts come in even lengths only, so more 1-wide and 3-wide parts (3623, 63864, 11212, 26603) and more visible joints. Keep it simple.

**Animals** break rule 4: muzzle, nose and ears *are* the character. Order: ears, muzzle colour, nose, chest colour, tail. Pets sit; the adult is size 4, the young size 3,
both on one base with a border and a name tile on a hinge.

**Groups** (`lineup("Name", [m1, m2], gap=1)`): build and check every figure alone, each centred on x = 0, and put them together last. `check()` on the group reports the
figures as separate groups because they stand on separate bases; that is correct. Official pairs share a story, contrast in height or colour, and keep one base each.

**Seasonal scenes** (Santa, Ghost, Clown): the base grows small half-round wings (plates with round corners) with two or three tiny props, never higher than the hips.

---

## 11. Colour and prints

- About 12 colours per set counting the hidden ones; **four or five visible**: skin, hair, two for clothes, one accent.
- Neighbouring areas need contrast, since there is hardly any relief. Black on black is saved by gloss, dark grey edges and one bright accent (Vader's red eyes and buttons).
- Skin: tan 19, light nougat 78, medium nougat 84, nougat 92, reddish brown 70, dark brown 308; yellow 14 for classic minifigure characters.
- Hidden colours are free. Everything else visible at an edge must match: plate edges show at every corner of the cube.
- **Prints**: single-figure sets have about two printed parts besides the eyes: forehead and chest. The LDraw library marks 203 of them with the keyword
  *Brickheadz*; their numbers end in `pz…` or `py…`. Search with `search_parts`, e.g. "Brick 1 x 4 pattern collar". Use `98138pz0` for the eyes;
  avoid the printed base tiles and logos of the official line.
- No print available? Build it from colours or leave it out, and say so. Do not promise stickers that do not exist.

---

## 12. Checks before you call it done

```
python scripts/check.py model.ldr
```

Floating groups, stud clashes and overlaps must be 0 (for each figure of a group). The meaning and the limits of each line are in section 12 of the
helmet guide; they are the same here. The clip tile 15712 has no clip primitive in the library: it is recognised together with weapons and tools, not with a plain bar.

By eye, on renders at `0,5  32,15  90,5  150,15`:

1. Thumbnail at 100 px: is it the character, and is it a BrickHeadz?
2. Eyes in the outer columns, second row, both the same, nothing in front of them.
3. The hair has a clear edge against the face, and from the side the head is not a plain box.
4. Head about as high as everything below it; headgear not higher than the head unless the character needs it.
5. No grey core visible: look at the sides of the torso beside the arms and under the chin.
6. The back is designed too. It is the side most often forgotten.
7. Left and right match, unless the difference is a feature.
8. It stands: accessories do not reach below the top of the base studs, and the weight is over the feet.

**Report honestly**: number of parts, floating, overlaps, which features are weak, that colours were not checked for availability, and that it was not built
physically or opened in Studio unless it was.

---

## 13. Part vocabulary

Share of 196 official sets that contain the part. IDs are the ones the LDraw library knows.

| Job | Parts |
|---|---|
| Base | 3958 6×6 (180), 87079 (192), 2431 (196), 41740 (110) / 92593 (84), 33909, 87580 |
| Core | 22885 (195), 3003 (196), 4032a (190), 3941 (168), 11211 (86), 32952 (85), 87087 (69), 4070 (60), 26604 (48), 99206 (69) |
| Plates | 3023, 3024, 3022, 3020, 3710, 3031 (167), 3021, 2420 (134), 3623, 11212 3×3 (39) |
| Tiles | 87079, 2431, 3069b (183), 3070b (155), 3068b, 26603, 63864, 14719 corner (60), 35787 triangle |
| Eyes, noses | 98138 (185), 6141, 14769, 24246 half round (57), 25269 quarter round (128) |
| Curves | 11477 (141), 15068 (127), 93273 (66), 6091 (60), 88930 (48), 50950 (46), 29119 / 29120 (61), 49307, 11153 |
| Slopes | 54200 (137), 85984 (133), 3040b, 15571, 3665 inverted, 24201 / 32803 inverted curves |
| Hands | 11476 (177), 61252 (31), 60897, 15712 (52), 4085c |
| Brackets | 99780 (78), 36840 (39), 93274 (39), 99781, 44728 (37); any bracket: 137 |
| Jumpers | 15573 (110), 87580 (55), 34103, 18674 |
| Accessories | 30374 bar 4L (25), 64567 hilt (not in the LDraw library under this number), 87994, 35365 / 35366 glasses |

Mix by part count: plates 41 %, tiles 18 %, side-stud and other special bricks 12 %, curved slopes 9 %, bricks 6 %, other slopes 6 %.
Compared with helmets: more tiles, no large plates, hardly any hinges.

---

## 14. If you only have the MCP tools

The script is faster, but a figure is small enough to place by hand. Use `place_parts` (it computes positions) and one submodel per figure.
Corners in studs, x to the right, z to the back, the figure centred on 0; levels in plates.

| Level | Parts (corner x, z) |
|---|---|
| 0 | 3958 (−3, −3) |
| 1 | 87079 (−2, −2); 41740 (−2, 0); 2431 (−2, 1) |
| 2, 3, 4 | 3023 along z at (−2, −1) and (1, −1) |
| 5 | 3020 (−2, −1) |
| 6 | 3031 (−2, −2) |
| 7 | 3941 (−1, −1); 3010 (−2, −2) front and (−2, 1) back; 3023 along z at (−2, −1) and (1, −1) |
| 8 | 22885 on both 3023, studs facing left and right |
| 10 | 3941; 3010 front and back |
| 13 | 3031 (−2, −2) |
| 14 | 22885: two left (−2, −2), (−2, 0), two right (1, −2), (1, 0), one in front (−1, −2), one at the back (−1, 1), all studs outwards; 3003 (−1, −1) |
| 17 | 3003 |
| 19 | 22885: two in front (−2, −2), (0, −2), two at the back (−2, 1), (0, 1), one each side (−2, −1), (1, −1) |
| 20 | 4032a |
| 21 | 3003 bright pink |
| 24 | 3031 |

Then the skin, on the side studs (`"side": "front"` and so on): plates first, tiles on top. Face: 3020 on rows 2–3, 3020 on rows 0–1; on them 87079 on rows 2–3, 41740 on row 1,
2431 on row 0; eyes on the studs of 41740. Sides and back: 3031 or two 3020, then two 87079. Arms: 3023 + 3023, then 3069b above and 11476 below.
Run `check_connections` and `check_collisions` after head, body and hair. `mirror_parts` makes the second side.

---

## 15. Set catalogue

Numbers of parts from Rebrickable. The line has about 200 entries, 2016 to 2027. Use this list to find the nearest relative and look at pictures of it.

### Recommended studies

| Set | Figures | Year | Parts | Worth studying for |
|---|---|---|---|---|
| 41597 | Go Brick Me | 2018 | 708 | the bare white figure, hair and beard kits: the best introduction |
| 41599 | Wonder Woman | 2018 | 143 | long hair with changing slope directions, tiara |
| 41615 | Harry & Hedwig | 2018 | 180 | zigzag fringe, glasses, scarf, first 3×3 figure, wings on hinges |
| 41619 | Darth Vader | 2018 | 104 | flared helmet, gloss, triangle as a mask |
| 41623 | Ariel & Ursula | 2018 | 361 | swept hair, body without legs, tentacles |
| 41624 / 41625 | Mickey / Minnie | 2018 | 109 / 129 | eyelids, wide muzzle, ears on clips, shoes, flared skirt |
| 41627 | Luke & Yoda | 2018 | 215 | layered fringe; 3×3 with a robe and pointed ears |
| 40274 | Mr. & Mrs. Claus | 2018 | 341 | beard, bent hat, scenery on the base |
| 40351 | Ghost | 2019 | 136 | floating on clear bricks, ragged hem |
| 40377 / 40378 | Donald / Goofy & Pluto | 2020 | 90 / 214 | beak, cap, tall hat, hanging ears; Goofy was criticised as too squat |
| 75317 | The Mandalorian & The Child | 2020 | 295 | helmet with wedges, pram, wide ears |
| 40442 | Goldfish and Fry | 2021 | 186 | heads only, clear column, scales from half rounds |
| 40479 | Dalmatian and Puppy | 2021 | 252 | sitting, hind legs on hinges, spots from quarter tiles |
| 40495 | Harry, Hermione, Ron & Hagrid | 2021 | 466 | three children in size 3 told apart by hair alone |
| 40496 | Voldemort, Nagini & Bellatrix | 2021 | 344 | bald head, curls from round plates, a coiled snake |
| 40539 | Ahsoka Tano | 2022 | 164 | head shape far outside the cube |
| 40547 | Obi-Wan Kenobi & Darth Vader | 2022 | 260 | open robe, beard, second version of the helmet |
| 40619 | EVE & WALL-E | 2023 | 155 | leaving the chassis: big eyes, no cube |
| 40622 | Disney 100th Celebration | 2023 | 501 | black-and-white palette, ears at an angle, dress |
| 40623 | Battle of Endor Heroes | 2023 | 549 | R2-D2 on the standard head, Ewok fur and hood |
| 40630 / 40631 / 40632 | Frodo & Gollum / Gandalf & Balrog / Aragorn & Arwen | 2023 | 184 / 348 / 261 | size contrast; hat, long beard, wings and fire round the cube; crown, straight hair, robe |
| 40674 | Stitch | 2024 | 152 | big ears at an angle, large nose, brows from curves |
| 40675 | Commander Cody | 2024 | 148 | layered helmet: the brow stands far out over the visor |
| 40676 | The Phantom Menace | 2024 | 732 | Amidala's headdress, Jar Jar's snout and ears, six figures with one chassis |

### Relatives by type

| Looking for | Sets |
|---|---|
| Cowls and masks | 41585 Batman, 41586 Batgirl, 41587 Robin, 41589 Captain America, 41598 Flash, 40670 Iron Spider-Man, 40748, 40859 |
| Robots, armour | 41590 / 41604 / 40669 Iron Man, 41620 Stormtrooper, 41486 Phasma, 41629 Boba Fett, 75232 Kylo Ren & Sith Trooper, 40615 Tusken Raider, 40803 Optimus Prime, 40804 Bumblebee, 40924 Megatron, 40796 |
| Short hair | 41485 Finn, 41608 Han Solo, 41611 Marty & Doc, 41614 Owen, 40617 Draco & Cedric |
| Long hair | 41591 Black Widow, 41602 Rey, 41616 Hermione, 41628 Leia, 40618 Tonks, 40751 Legolas, 40802 Luna, 40750 Wednesday & Enid |
| Curls | 40621 Moana & Merida, 40753 Mirabel, 40548 Spice Girls, 40412 Hagrid, 40879 |
| Beards | 41600 Aquaman, 41488 Master Wu, 41621 Dumbledore, 40751 Gimli |
| Hats | 40272 Witch, 40352 Scarecrow, 40384 Groom, 40492 La Catrina, 40553 Woody, 40794 Elphaba, 40799 Luffy, 40925 Mad Hatter |
| Dresses | 41595 Belle, 41617 Elsa, 40383 Bride, 40492, 40620 Maleficent, 40794 Glinda |
| Dogs, cats, other pets | 40440, 40543, 40544, 40546 dogs; 40441, 40480 cats; 40482 hamsters; 40443, 40481 birds; 40545 koi |
| Other animals | 40270 Bee, 40271 Bunny, 40273 Turkey, 40350 Chick, 40379 Bear, 40380 Sheep, 40466 Pandas, 40792 Dumbo, 40797 Eeyore, 40798 Red panda |
| Cartoon faces | 41632 Homer & Krusty, 40420 / 40421 Minions, 40627 Sonic, 40628 Tails, 40672 Knuckles & Shadow, 40793 Tom & Jerry, 40858 SpongeBob, 40749 Inside Out, 40923 Shrek |
| Monsters, aliens | 41592 Hulk, 41605 Thanos, 41626 Groot & Rocket, 40422 Frankenstein, 40549 Demogorgon, 40919 Gremlins, 40861 Sulley & Mike |
| Blocky originals | 41612 Steve & Creeper, 40624 Alex, 40625 Llama, 40626 Zombie: the smallest builds, no curves at all |
| Off the chassis | 41498 Han Solo in Carbonite, 40554 wheelchair, 40802 Thestral, 40803 / 40804 / 40924 vehicles |

Official instructions are free on lego.com/service/building-instructions. Read those of the nearest relative before designing: look for how the hair is
attached and what changes in the body. Do not commit the PDFs or copy a set part for part.

---

## 16. Sources and confidence

- **Counted**: [Rebrickable downloads](https://rebrickable.com/downloads/), December 2026: 205 entries in the theme, 196 with a parts list. Shares are sets that contain a part,
  prints counted with their plain version.
- **Seen**: product photos of 194 sets. Which part sits where was read from them, together with the parts lists; hidden joints were not visible.
- **Measured**: LDraw models of 76 official sets from the [LDraw Official Model Repository](https://library.ldraw.org/omr/sets) (CC BY 2.0, most of them by
  Vincent Messenet [Cheenzo] and Damien Roux [Darats], single ones by Orion Pobursky, Philippe Hurbain and Magnus Forsberg). Levels, courses of the head, eye positions and hair depths were read from them. The models are not part of this repo.
- **The chassis** was first worked out from parts lists and photos and then compared with those models. Legs, torso, arm mounts, head, hidden 2×2 stack and crown of
  size 4 agree plate for plate, the levels of size 3 as well. This project's own solutions are the pinwheels inside the size 3 head, `robe()`, `peg()` and the upright hand.
- **From the part library**: stud positions, clip axes, print numbers.
- **Weaker**: designers' and reviewers' statements were read as search excerpts, not in full articles. The "how" columns in sections 6 to 9 describe what the photos show; only what the
  example builds of this project used has been test-built here. Catalogue rows for 2026 and 2027 come from the database and one photo each.
- Nothing here has been built with real bricks by the authors of this guide.

Design and anatomy:
[Brickset, The anatomy of a BrickHeadz](https://brickset.com/article/26620/the-anatomy-of-a-brickheadz) ·
[BrickNerd, BrickHeadz Blueprints](https://bricknerd.com/home/brickheadz-blueprints-a-study-of-shape-and-form-1-19-23) ·
[Belle-Ve Bricks, Designing a BrickHeadz MOC](https://bellevebricks.com/designing-lego-brickheadz-mocs/) ·
[The Brick Blogger, BrickHeadz system](https://thebrickblogger.com/2018/08/brick-breakdown-lego-brickheadz-system/) ·
[StoneWars, list of all figures](https://stonewars.com/brickheadz/)

Interviews:
[Brickset, Austin Carlson](https://brickset.com/article/27035/interview-with-brickheadz-designer-austin-carlson) ·
[Brickset, Carlson and Bessa](https://brickset.com/article/28602/interview-with-brickheadz-designers-austin-and-marcos) ·
New Elementary, Marcos Bessa [1](https://www.newelementary.com/2018/09/lego-brickheadz-marcos-bessa-interview.html),
[2](https://www.newelementary.com/2018/09/lego-brickheadz-marcos-bessa-interview_8.html) ·
[Bricks World, Marcos Bessa](https://www.bricksworld.com/blogs/news/lego-brickheadz-lead-designer-marcos-bessa-talks-to-lego-certified-stores-bricks-world-1)

Reviews:
Brickset [40539](https://brickset.com/article/67901/review-40539-ahsoka-tano), [40675](https://brickset.com/article/114985/review-40675-clone-commander-cody),
[41597](https://brickset.com/article/35172/review-41597-go-brick-me), [Pets](https://brickset.com/article/57936/review-brickheadz-pets) ·
The Brothers Brick [40377 / 40378](https://www.brothers-brick.com/2020/01/18/hands-on-with-lego-brickheadz-40337-donald-duck-40378-pluto-goofy-review/),
[40479 / 40480](https://www.brothers-brick.com/2021/07/28/lego-brickheadz-pets-40479-dalmatian-dog-and-40480-ginger-tabby-cat-review/) ·
[Jay's Brick Blog 40630–40632](https://jaysbrickblog.com/reviews/review-lego-lord-of-the-rings-brickheadz-40630-40631-40632/) ·
[New Elementary, Harry Potter, Frozen and Star Wars](https://www.newelementary.com/2018/09/lego-brickheadz-harry-potter-frozen-star-wars.html) ·
[Merlin's Bricks 40539](https://www.merlinsbricks.com/sets/lego-40539/)
