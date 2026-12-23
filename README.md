# BrickLink Studio MCP

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant (Claude Desktop, Claude Code, …) create and edit
[BrickLink Studio 2.0](https://www.bricklink.com/v3/studio/main.page) models. It reads and writes `.io`, `.ldr` and `.mpd`
files directly and uses the part and colour tables and the LDraw geometry library that ship with Studio, so it needs
**no network access and no BrickLink API keys**.

> Unofficial project. Not affiliated with or endorsed by the LEGO Group or BrickLink. LEGO® is a trademark of the LEGO Group.
> The example models are non-commercial fan works; the characters and their names belong to their respective owners.

![Galactus in his classic helmet, built by script: front, three-quarter, side and back views](docs/images/galactus.png)

*Galactus, 596 parts, designed entirely by an agent with this server and the [`lego-studio-design`](skills/lego-studio-design/SKILL.md) skill
([`build_galactus.py`](skills/lego-studio-design/examples/build_galactus.py)): a three-tier crown and two horns locked at an exact 3-4-5 angle.
Rendered with the outline renderer that `render_model` uses.*

## Requirements

- Python 3.10+
- BrickLink Studio 2.0 installed locally (the server reads its `data` and `ldraw` folders)
- Windows is the primary target (default install path, `open_in_studio`); the rest should work anywhere `STUDIO_DIR` points to a Studio install

## Installation

```bash
git clone https://github.com/kacper673/BrickLink-Studio-MCP.git
cd BrickLink-Studio-MCP
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

### Configuration

| Variable     | Default                          | Meaning                          |
|--------------|----------------------------------|----------------------------------|
| `STUDIO_DIR` | `C:\Program Files\Studio 2.0`    | Studio 2.0 installation folder   |

### Claude Desktop / Claude Code

Use the Python of the virtual environment created above; the system `python` does not have the dependencies.

Claude Code:

```bash
claude mcp add bricklink-studio --env "STUDIO_DIR=C:\Program Files\Studio 2.0" -- "C:\path\to\BrickLink-Studio-MCP\.venv\Scripts\python.exe" "C:\path\to\BrickLink-Studio-MCP\server.py"
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "bricklink-studio": {
      "command": "C:\\path\\to\\BrickLink-Studio-MCP\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\BrickLink-Studio-MCP\\server.py"],
      "env": { "STUDIO_DIR": "C:\\Program Files\\Studio 2.0" }
    }
  }
}
```

## Tools

| Tool | What it does |
|------|--------------|
| `search_parts`, `get_part_info`, `list_colors` | Browse Studio's part and colour catalog |
| `get_model_info`, `list_placements`, `get_parts_list` | Inspect a model |
| `export_parts_list` | Write a BrickLink wanted list (`.xml`) or a parts list for Rebrickable (`.csv`) |
| `render_model` | Render a PNG with part outlines, from one or several angles at once |
| `check_collisions` | Find parts that run into each other, tested on their real shapes in any orientation |
| `check_connections` | Find parts that no stud holds, and studs that run into a wall |
| `get_design_guide` | How official-style helmets, masks, heads, BrickHeadz figures and other display models are designed |
| `create_model`, `convert_model` | Create a model / convert between `.io`, `.ldr`, `.mpd` |
| `place_parts` | Put parts onto the studs of other parts; the server computes positions and says what holds them |
| `copy_parts`, `mirror_parts` | Repeat parts in a row or circle / add their mirror image, swapping left and right parts |
| `add_parts`, `update_parts`, `remove_parts` | Edit placements by coordinates |
| `create_submodel`, `add_step` | Structure the model and build steps |
| `undo`, `redo`, `list_versions`, `restore_version` | Take back edits, or return to any earlier version |
| `compare_models` | Show what changed since a version (e.g. what you did in Studio), or between two files |
| `open_in_studio` | Open the model in Studio |

With `place_parts` an assistant names a part and a stud instead of computing coordinates:

```json
[{"part": "3001", "color": "Red"},
 {"part": "3001", "color": "Red", "on_new": 1, "at": [2, 0]},
 {"part": "3039", "color": "Red", "on_new": 2, "facing": "front"}]
```

This is a 2×4 brick on the ground, a second one on top of it shifted by two studs, and a slope on that, low end to the
front. Studs on the side of a brick work the same way (`"side": "front"`).

Everything else uses LDraw units (LDU): 1 stud = 20 LDU, 1 plate = 8 LDU, 1 brick = 24 LDU. The Y axis points **down**.

To order the bricks, let the assistant run `export_parts_list` with a destination ending in `.xml`, then paste the
contents of the file on BrickLink under *Wanted List → Upload → Upload BrickLink XML format*. The tool only writes the
file; it lists the parts that BrickLink has no number or colour for. A destination ending in `.csv` makes a list with
Rebrickable's colour ids, which differ from LDraw's, for importing there.

## Agent skill: `lego-studio-design`

[`skills/lego-studio-design/`](skills/lego-studio-design/SKILL.md) holds what was learned building the bust:
how official LEGO busts are built (studs-out core, curved cladding), SNOT coordinate rules, a verified part-geometry table,
and sculpting and process lessons.

![Vision bust built by script: front, three-quarter, side and back views](docs/images/vision-bust.png)

*The Vision bust, 300 parts ([`build_vision.py`](skills/lego-studio-design/examples/build_vision.py)).*

For helmets, masks and heads there is a separate [helmet guide](skills/lego-studio-design/references/helmet-guide.md), based on the
Star Wars Helmet Collection and the Marvel / DC masks: chassis, height maps, feature recipes, colour, checks and a set catalogue.
Ask an agent to "build the head of X" and it has a workflow to follow. An MCP client without the skill can read it with the
`get_design_guide` tool.

![Two heads built by following the helmet guide: Master Chief (studded) and Deadpool (smooth)](docs/images/helmet-examples.png)

For small blocky figures in the style of LEGO BrickHeadz there is a [BrickHeadz guide](skills/lego-studio-design/references/brickheadz-guide.md),
based on the parts lists and photos of about 200 sets: the standard chassis in two sizes, faces, hair, hats and helmets, animals, groups, checks and a
set catalogue. Ask an agent to "make a BrickHeadz of X", or call `get_design_guide` with `topic="brickheadz"`. It works next to the helmet guide and changes nothing in it.

![Figures built by following the BrickHeadz guide: Geralt, Master Chief, a fox cub, a wizard and a ghost](docs/images/brickheadz-examples.png)

![Galactus as a BrickHeadz-style figure: front, three-quarter, side and back views](docs/images/brickheadz-galactus.png)

The tools that come with it:

- `scripts/helmet.py`: stand, core and panels; turns a solid shape into bonded plates, tiles and curved slopes
- `scripts/brickheadz.py`: the BrickHeadz chassis with eyes, hair, arms and legs; `lineup` puts several figures in one model
- `scripts/lego.py`: a `Frame` placement library, so no part origin is ever computed by hand, with mirroring and hinges
- `scripts/check.py`: the connection and collision checks in one report, plus gaps under curved slopes and parts on a single stud
- `scripts/viz.py`: contact sheets of `.io`, `.ldr` and `.mpd` files from the command line, and a part-shape profiler
- `examples/`: `build_chief.py`, `build_deadpool.py`, `build_galactus.py`, `build_recipes.py`, the full bust `build_vision.py`, and the figures
  `build_brickheadz_geralt.py`, `build_brickheadz_chief.py`, `build_brickheadz_galactus.py`,
  `build_brickheadz_fox.py`, `build_brickheadz_recipes.py`

To use it in Claude Code, link the folder into `~/.claude/skills/` (or `.claude/skills/` of your project). With a link
the scripts find `server.py` in this repository by themselves:

```powershell
# Windows (PowerShell), run in the repository folder
New-Item -ItemType Directory -Force "$HOME\.claude\skills"
New-Item -ItemType Junction -Path "$HOME\.claude\skills\lego-studio-design" -Target "$PWD\skills\lego-studio-design"
```

```bash
# Linux/macOS, run in the repository folder
mkdir -p ~/.claude/skills
ln -s "$PWD/skills/lego-studio-design" ~/.claude/skills/
```

If you copy the folder instead, set the environment variable `BRICKLINK_STUDIO_MCP_DIR` to this repository's folder.
Either way, the scripts need the Python environment from [Installation](#installation).

![Close-up of the head from four angles](docs/images/vision-head.png)

![Earlier iteration of the bust, front and three-quarter view](docs/images/vision-bust-closeup.png)

## Safety

- Every version is kept in the folder `<file>.history` next to the model (the latest 50, up to 200 MB), as normal model
  files. `undo` never goes back past a version you saved yourself, e.g. in Studio; only `restore_version` does. You can
  delete the folder at any time.
- A version the running server did not write itself (e.g. one you saved in Studio) is also kept as `<file>.bak`, then
  `.bak2` … `.bak10`. `.bak` is never overwritten; after ten, the oldest of the others is reused.
- Tools read and write any path the server process can access. Only connect it to assistants you trust.

## Tests

```bash
python -m unittest discover tests
```

The tests use a tiny generated part library, so Studio does not need to be installed.

## License

The code, the guides and the build scripts are under the [MIT license](LICENSE). It gives no rights to the LEGO, Marvel, Star Wars, Halo, The Witcher or
other characters, names and designs that the examples and guides refer to.

The dome height maps in the [helmet guide](skills/lego-studio-design/references/helmet-guide.md) were derived from LDraw models licensed under
[CC BY 2.0](https://creativecommons.org/licenses/by/2.0/); authors and changes are listed in its section 16.
The levels and hair depths in the [BrickHeadz guide](skills/lego-studio-design/references/brickheadz-guide.md) were measured on LDraw models
under the same license, credited in its section 16. No LEGO instructions, official
images or part geometry files are included in this repository.
