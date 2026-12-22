# BrickLink Studio MCP

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant (Claude Desktop, Claude Code, …) create and edit
[BrickLink Studio 2.0](https://www.bricklink.com/v3/studio/main.page) models. It reads and writes `.io`, `.ldr` and `.mpd`
files directly and uses the part and colour tables and the LDraw geometry library that ship with Studio, so it needs
**no network access and no BrickLink API keys**.

> Unofficial project. Not affiliated with or endorsed by the LEGO Group or BrickLink. LEGO® is a trademark of the LEGO Group.
> The example models are non-commercial fan works; the characters and their names belong to their respective owners.

![Vision bust built by script: front, three-quarter, side and back views](docs/images/vision-bust.png)

*A Vision bust designed entirely by an agent with this server and the [`lego-studio-design`](skills/lego-studio-design/SKILL.md) skill,
rendered with the skill's outline renderer.*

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

Add to your MCP config (`claude_desktop_config.json`) or use `claude mcp add`:

```json
{
  "mcpServers": {
    "bricklink-studio": {
      "command": "python",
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
| `render_model` | Render a PNG preview from any angle |
| `check_collisions` | Find overlapping parts |
| `check_buildability` | Find parts that no stud or joint holds, stud clashes, overlaps of tilted parts |
| `get_design_guide` | How official-style helmets, masks, heads and other display models are designed |
| `create_model`, `convert_model` | Create a model / convert between `.io`, `.ldr`, `.mpd` |
| `add_parts`, `update_parts`, `remove_parts` | Edit placements |
| `create_submodel`, `add_step` | Structure the model and build steps |
| `open_in_studio` | Open the model in Studio |

Units are LDraw units (LDU): 1 stud = 20 LDU, 1 plate = 8 LDU, 1 brick = 24 LDU. The Y axis points **down**.

## Agent skill: `lego-studio-design`

[`skills/lego-studio-design/`](skills/lego-studio-design/SKILL.md) holds what was learned building the bust:
how official LEGO busts are built (studs-out core, curved cladding), SNOT coordinate rules, a verified part-geometry table,
and sculpting and process lessons.

For helmets, masks and heads there is a separate [helmet guide](skills/lego-studio-design/references/helmet-guide.md), based on the
Star Wars Helmet Collection and the Marvel / DC masks: chassis, height maps, feature recipes, colour, checks and a set catalogue.
Ask an agent to "build the head of X" and it has a workflow to follow. An MCP client without the skill can read it with the
`get_design_guide` tool.

![Two heads built by following the helmet guide: Master Chief (studded) and Deadpool (smooth)](docs/images/helmet-examples.png)

The tools that come with it:

- `scripts/helmet.py`: stand, core and panels; turns a solid shape into bonded plates, tiles and curved slopes
- `scripts/lego.py`: a `Frame` placement library, so no part origin is ever computed by hand, with mirroring and hinges
- `scripts/check.py`: finds parts that no stud holds, stud clashes and overlaps
- `scripts/viz.py`: a depth-buffered renderer with outlines, and a part-shape profiler
- `examples/`: `build_chief.py`, `build_deadpool.py`, `build_recipes.py` and the full bust `build_vision.py`

To use it in Claude Code, copy or link the folder into `.claude/skills/` of your project (or `~/.claude/skills/`).

![Close-up of the head from four angles](docs/images/vision-head.png)

![Earlier iteration of the bust, front and three-quarter view](docs/images/vision-bust-closeup.png)

## Safety

- The first time an `.io` file is modified, a `.io.bak` backup is created next to it.
- Tools read and write any path the server process can access. Only connect it to assistants you trust.

## License

The code, the guides and the build scripts are under the [MIT license](LICENSE). It gives no rights to the LEGO, Marvel, Star Wars, Halo or
other characters, names and designs that the examples and guides refer to.

The dome height maps in the [helmet guide](skills/lego-studio-design/references/helmet-guide.md) were derived from LDraw models licensed under
[CC BY 2.0](https://creativecommons.org/licenses/by/2.0/); authors and changes are listed in its section 16. No LEGO instructions, official
images or part geometry files are included in this repository.
