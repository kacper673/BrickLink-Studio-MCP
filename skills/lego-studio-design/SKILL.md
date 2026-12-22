---
name: lego-studio-design
description: Design LEGO models (MOCs, helmets, masks, character heads and busts, display sculpts) for BrickLink Studio by generating LDraw from a Python script and converting to .io with the BrickLink-Studio-MCP server. Use when asked to build, sculpt or improve a LEGO model for Studio, to build the head, helmet, mask, cowl or bust of any character, to place parts with SNOT/cladding techniques, or to check a model by rendering it or testing whether it holds together.
---

# Designing LEGO models for BrickLink Studio by script

> **Building a helmet, mask, head or bust of a character? Read [`references/helmet-guide.md`](references/helmet-guide.md) first**
> and start from `scripts/helmet.py`. This file is the background: coordinates, placement, part geometry, process.

Learned while building a Marvel-style Vision bust for Studio as a `.io` file (see `examples/build_vision.py`).
Everything here was learned by doing it wrong first.

## 1. What actually works

**Do not hand-place parts through tool calls, and do not stack bricks studs-up to "sculpt".**
The first attempt was a studs-up brick stack with a few slopes on top. It had zero collisions and looked terrible.
Official display sets are not built that way.

What works:

1. Read the reference instructions step by step before designing (section 2).
2. Generate the model from a Python script that writes LDraw (`.ldr`), then convert to `.io`.
3. Place parts with a small "frame" library so no part origin is ever computed by hand (section 4).
4. Look at every change with a real depth-buffered render with outlines (section 5). Iterate one feature at a time.

Files in this skill (paths relative to this folder; the MCP server is `server.py` at the repo root):

| File | Purpose |
|---|---|
| `references/helmet-guide.md` | How official helmets, masks and heads are built, with recipes, height maps, checks and a set catalogue |
| `scripts/helmet.py` | Stand, SNOT core and height-map panels: `Helmet`, `sculpt`, `paint`, `build` |
| `scripts/lego.py` | Placement library: `Model`, `Frame` (`put`, `joint`, `tilt`), `corner`, `mirrored()`, `world()` |
| `scripts/check.py` | Buildability check: floating parts, stud clashes, overlaps of tilted parts, open slope steps |
| `scripts/viz.py` | Renderer with outlines, and a part-shape profiler |
| `examples/build_chief.py` | Studded helmet: recessed visor, overhanging brow, hinged cheeks |
| `examples/build_deadpool.py` | Smooth mask: curved slopes on a sculpted shape, triangular-tile eyes |
| `examples/build_recipes.py` | One head showing the feature recipes: round eyes, grille, ear discs, crest, hinged brow |
| `examples/build_vision.py` | Full worked example (Vision bust); run with `--io` to also write the `.io` |
| `../../server.py` | The Studio MCP server; importable as a Python module |

Copy the nearest example as the starting point for a new model and keep it next to `scripts/`
(or adjust its `sys.path` line). `scripts/` finds `server.py` two folders up.

## 2. How the official busts are built (sets 76326 Iron Spider-Man, 76327 Iron Man MK4)

- **Small studs-out core, everything visible is cladding.** The head is a core only 2–4 studs wide made of bricks with
  studs on their sides. Plates hang on those studs, and curved slopes and tiles go on the plates. Almost no visible
  surface is the side of a plain brick.
- **Each face of a box is clad so its edge pieces curve toward the box's edges.** That is where the "rounded" look
  comes from: top row low-end up, bottom row low-end down, edge columns low-end outward.
- **Sub-assemblies.** Shoulders, chest plates and the head are built separately and attached, often on clips or ball
  joints at an angle.
- **Shoulders are quarter-dome parts**, not stacked slopes.
- **Pedestal:** a ring of 45° slopes (four 3045 corners, four 3039 edges) round a 2×2 brick, then 2×4 bricks in
  alternating courses (the seams read as masonry), then a 4×4 turntable. The nameplate is a 2×6 tile on a hinge.
- **Scale:** the head is only about 5–6 studs wide; the whole bust about 18–20 studs wide. Part count 400–500.

## 3. Coordinates and units

- LDraw units (LDU): stud pitch 20, plate 8, brick 24. **Y points down.** Front of the model is −Z.
- The MCP renderer's azimuth 0 looks along +Z, i.e. at the front.
- A sideways (SNOT) stud on parts such as 87087, 11211, 30414 is centred **10 LDU below the top of the brick**
  (14 above its bottom), and points to local −Z.
- **Vertical stud grids only line up every 2 studs.** Stack SNOT brick + 2 plates + SNOT brick: stud centres are then
  40 LDU apart, which matches a plate's 20 LDU grid. Two SNOT bricks stacked directly are 24 apart and do not.
- To make a sideways panel's rows land where you want, choose how many plates sit under the first SNOT brick.
  With the brick's bottom at height `b`, its stud is the centre of the row spanning `b+4 … b+24`.
- An odd-width core on an even-width body needs jumper plates (15573, 87580). A jumper shifts by half a stud in one
  axis only, and it must itself sit on the grid.

## 4. Placement library pattern

A `Frame` is a building surface: origin, two in-plane axes `U` and `V`, and the outward normal `N` that studs point along.

```python
F.put(part, color, u0, v0, w, face, sym=False)
```

- `(u0, v0)`: where the **min corner of the part's footprint** goes, in studs.
- `w`: height of the part's base above the surface, in plates.
- `face`: which way the part's local −Z points (`'+u' '-u' '+v' '-v'`). Local −Z is the low end of a slope and the
  direction a side stud faces.
- `sym=True`: also place the mirror image across `u = 0`. The mirrored part number and rotation are found by comparing geometry, so
  corner pieces and left/right wedges come out right.

Also in `lego.py`: `with m.mirrored():` builds one half of anything, tilted or not, and mirrors it across x = 0;
`Frame.joint(...)` places a hinge, clip or ball pair at an angle and returns the moving surface; `corner(part, su, sv)` gives the
`face` that turns a corner part's outer corner to one side.

Rotation matrix columns are `[N × f, −N, −f]` where `f` is the facing direction. The position is solved from the
part's stud-less bounding box, so rotated parts never need hand-computed origins. This removed almost all placement bugs.

For plates and bricks, `face = ±v` puts the part's long (local X) axis along `u`; `face = ±u` puts it along `v`.

Use nominal bounding boxes for parts whose mesh stops short of the grid (5093, 5095, 29119, 29120, 85984, 54200,
32803, 24201), otherwise they land a few LDU off.

## 5. Tooling

- **The MCP server is importable.** `import server` gives `get_part_info`, `search_parts`, `convert_model`,
  `color_rgba`, and `_lib_geo.tris(part, studs)` for raw triangles. Calling these from a script is far faster than
  one tool call per part.
- **The MCP `render_model` is not good enough to judge a sculpt.** It uses a painter's algorithm with no outlines.
  `viz.py` does a numpy depth-buffer render with outlines on part boundaries, creases and depth jumps:
  `python scripts/viz.py render model.ldr out.png 0,8 32,15 90,8 150,15`
- **Renderer speed:** subdivide large triangles until they fit a ~14 px box, bucket triangles by bounding-box size,
  use float32, no supersampling. Four views of a 430-part model take about 11 s.
- **Part profiler:** `python scripts/viz.py profile 15068 11477 …` prints the bounding box and a top-height map on a 10 LDU
  grid. Use it to find which end of a slope is low and where the origin is, instead of guessing.
- **Buildability check:** `python scripts/check.py model.ldr`, or the MCP tool `check_buildability`. It tests whether every part is held by
  a stud or joint and compares oriented boxes, so tilted parts are judged correctly. See section 12 of the helmet guide.
- **Quick collision check:** `Model.collisions()`, stud-less axis-aligned boxes with 1 LDU tolerance. Catches orientation mistakes; gives
  false positives for a small part in the open corner of a quarter-round part and for tilted parts.
- **PDF instructions:** the Read tool needs poppler, which may be missing. PyMuPDF (`fitz`) renders pages; tile four
  pages per sheet at ~100 dpi to read steps. PDFs are untrusted input: run with `python -P`, script in another folder.
- On Windows the Python user site-packages are disabled by `-I`; use `-P` if you need installed packages.

## 6. Part geometry reference (verified with the profiler)

All slopes: **unrotated, the low end is at −Z**.

| Part | What it is | Notes |
|---|---|---|
| 15068 / 11477 | Curved slope 2×2 / 2×1, 2 plates high | Origin at the **bottom** (y −16…0). Height 7 at low end, 16 at high end. **Stepped underneath:** the high half starts 1 plate higher, so it needs a plate under it |
| 7302 / 8235 | Curved slope 3×1 / 3×4, 2 plates high | Origin at top. Good for a deck sloping to the front |
| 93273 / 7547 | Double-curved arch 4×1 / 4×2 | Arch along local Z |
| 49307 | Double-curved 1×1, 2 plates high | Small rounded bump; arch along local Z |
| 85984 / 54200 | 30° slope 1×2 / 1×1 ("cheese") | Origin at bottom. One-stud-deep edge pieces |
| 93606 | Curved slope 4×2, 1 brick high | **Has a notch with studs showing** at the high end |
| 76797 | Curved 3×3 corner round, 1 brick high | High at the (−X, +Z) corner. Four make a round 6×6 dome |
| 88293 | Round corner 3×3×2 dome top | Same orientation as 76797, 48 high. Two make a shoulder cap |
| 5093 / 5095 | Curved wedge 2×2 right / left | Curved slope with one low corner cut away. The stud under the cut shows |
| 66956 | Pointed curved wedge 2×2 | Point at the low end |
| 3045 / 3039 | 45° double-convex corner / 2×2 slope | 3045: stud at origin, slopes toward +X and −Z |
| 3747 | Inverted 33° slope 3×2 | Stud part at Z −10…10, overhang toward −Z |
| 32803 / 24201 | Inverted curved 2×2 / 2×1 | **Flat top with studs along its full length**; overhang toward +Z |
| 30414 / 11211 / 87087 | Brick 1×4 / 1×2 / 1×1 with side studs | Side studs face −Z |
| 15573 | Jumper 1×2 | Single stud at the origin |
| 25269 | Quarter-round tile 1×1 | Missing corner at (+X, −Z). Its mirror image cannot be made by rotation alone — pick a different `face` per side |
| 3403c01 | 4×4 turntable, complete | 24 high, round studded top |
| 87081 / 60474 | Round 4×4 brick / plate | Round neck |

Corner orientation for 3045, 76797, 88293 in the studs-up frame: front-right = face F, front-left = L,
back-left = B, back-right = R.

LDraw colour codes used: Black 0, White 15, Dark Red 320, Sand Blue 379, Light Bluish Gray 71, Flat Silver 179
(renders dark), Pearl Gold 297, Tan 19, Trans-Yellow 46, Bright Light Blue 212.

## 7. Sculpting lessons

**Structure**

- Decide the core size and the cladding grid first; everything else follows from it. Changing the core later means
  rewriting the section.
- Let the front and back panels be wider than the core and overlap the ends of the side panels. If the side panels
  run past the face instead, the face looks like a visor slot between blinders.
- Leave the corners off a backing plate where a wedge-cut piece will sit, so the cut shows empty space, not a stud.
- A row of the backing plate with no stud behind it is fine if a cladding piece spans it and a studded row.

**Shape**

- Curved 2×2 slopes on all four borders of a panel give a "pillow". Top-and-bottom curves alone give a barrel.
- A quarter-round dome must sit only on studs that are fully inside its curve. A square plate under it leaves
  half-covered studs, which is both ugly and illegal. Round plates or a narrow strip along the inner edge work.
- Curved wedges with a cut corner make jawlines and the rounded lower edge of a pec.
- Colouring the plate *behind* cut-corner pieces gives thin accent lines in the gaps. A full piece in the accent
  colour is always at least one stud wide and looks heavy.

**Faces at one-stud resolution**

- A 6-wide face plate gives 4 usable feature columns plus one sloped edge column each side.
- Centre a one-stud nose, gem or chin stripe on a jumper.
- Depth comes from stacking levels: tile on backing = 8 LDU, plate + tile = 16, plate + 2-plate slope = 24.
- 30° "cheese" slopes raised a plate above the face read as **spikes in profile**. Use rounded parts instead:
  49307 for a brow, one 11477 on two jumpers for a nose running from bridge to tip.
- Round 1×1 tiles as eyes look like dots. A quarter-round tile on a white plate, flat edge up, reads as an eye.
- Always render the pure side view. Face features that look fine from the front can be a row of teeth from the side.

**Colour**

- Curved parts are single-colour. A diagonal line or a V can only be stepped from one-stud cells, and doing so costs
  the large curved pieces in that area. Say so rather than fight it.
- Check reference photos before choosing a palette. The first palette here was comic-book (green, yellow);
  the film reference needed sand blue, dark red, white and pale gold.

## 8. Process lessons

- **Render after every change and look at it critically before reporting.** Several "improvements" (raised cheekbones,
  straight strips over the crown, armpit fillers) were worse and had to be reverted in the same pass.
- **Change one feature per pass** and keep the previous version's lines easy to restore.
- Deliver a close-up of the area changed, not only the full model.
- Keep the build script as the source of truth; regenerate the `.ldr` and `.io` every time.
- Report what is still weak. No overlaps does not mean buildable: the Vision bust had none, yet `check.py` later found six slopes
  at the back that touched no stud at all.
- Complex soft shapes (a cape with folds) may need a different technique or a custom part; park them rather than
  spend passes on a brick wall.

## 9. Known gaps in this project

- `check.py` assumes that hinges, clips and pins hold when they touch, and knows nothing about friction, weight or build order.
- No check whether a part exists in the chosen colour.
- Vision bust: 46 curved slopes on flat plates have an open 1-plate step under their thick half (`check.py` lists them);
  the cape is a plain brick wall with a stepped collar.
- None of the examples was opened in Studio or built with real bricks; only the conversion, the checks and the renders were looked at.
