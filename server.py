"""MCP server for BrickLink Studio 2.0 models (.io / .ldr / .mpd).

Reads and writes Studio .io files directly (a zip holding an LDraw-style
model.ldr) and uses the part / colour tables and LDraw geometry library that
ship with Studio, so no network access is needed.

Coordinates are LDraw units (LDU): 1 stud = 20 LDU, 1 plate = 8 LDU,
1 brick = 24 LDU.  The Y axis points DOWN, so "up" is negative Y.
"""
from __future__ import annotations

import filecmp
import functools
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
import threading
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Any, Callable, Literal, NamedTuple

import numpy as np
from PIL import Image as PILImage, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

import rebrickable
import studio_collide
import studio_render
from studio_history import History

try:
    from mcp.server.mcpserver import Image, MCPServer  # mcp 2.x
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer, Image  # mcp 1.x
    from mcp.server.fastmcp.exceptions import ToolError

SKILL_DIR = Path(__file__).resolve().parent / "skills" / "lego-studio-design"
STUDIO_DIR = Path(os.environ.get("STUDIO_DIR", r"C:\Program Files\Studio 2.0"))
LDRAW_DIR = STUDIO_DIR / "ldraw"
DATA_DIR = STUDIO_DIR / "data"
# what Studio downloads for the user, e.g. the colours in which BrickLink knows each part
STUDIO_USER_DIR = Path(os.environ.get("STUDIO_USER_DIR") or Path(os.environ.get("LOCALAPPDATA", "")) / "Stud.io")
IO_PASSWORD = b"soho0909"  # old Studio versions encrypt the zip with this
STALE_ENTRIES = {"model.ldr", "model2.ldr", "modelv2.ldr", "model.lxfml", ".info"}

mcp = MCPServer(
    "bricklink-studio",
    instructions=(
        "Create and edit BrickLink Studio LEGO models (.io files). Prefer place_parts, which puts parts onto the studs "
        "of other parts and computes the coordinates itself; add_parts takes raw coordinates. "
        "Units are LDU: stud pitch 20, plate height 8, brick height 24; Y points DOWN "
        "(a brick stacked on top of another has a SMALLER y). A part's origin is usually "
        "the centre of its top face (studs stick up 4 LDU above it), so a 2x4 brick "
        "occupies y..y+24 below its origin. Use get_part_info to check a part's exact "
        "bounds before placing it, render_model to look at the result and "
        "check_collisions and check_connections to catch overlaps and loose parts. "
        "Many parts were never made in every colour: check_colors lists those that cannot be bought. "
        "Placement ids are 1-based per submodel and follow the file order: remove_parts, create_submodel "
        "and adding parts to an earlier step shift them, so re-list before further id-based edits. "
        "Every edit is kept as a version: use undo to take one back and compare_models to see what changed, "
        "also after the user has edited the model in Studio. "
        "Before designing a helmet, mask, head or bust, or any sculpted display model, read get_design_guide. "
        "For a BrickHeadz-style figure read get_design_guide(topic='brickheadz') instead. "
        "Models of characters must be faithful to the original the user named: take every detail from references, "
        "never invent characters or details, and never build something else instead of what was asked."
    ),
)

# mcp 2.x runs tools in worker threads. Every edit is a load-modify-save of a whole file and the
# catalogue caches are filled lazily, so tools must run one at a time.
_tool_lock = threading.RLock()
_running: list[str] = []  # names of the tools being run, outermost first


def tool(fn: Callable) -> Callable:
    """Register an MCP tool that never runs at the same time as another one."""
    @functools.wraps(fn)
    def locked(*args, **kwargs):
        with _tool_lock:
            _running.append(fn.__name__)
            try:
                return fn(*args, **kwargs)
            finally:
                _running.pop()

    @functools.wraps(fn)
    def for_client(*args, **kwargs):
        try:
            return locked(*args, **kwargs)
        except (ValueError, OSError, zipfile.BadZipFile) as e:
            raise ToolError(str(e)) from e  # mcp 2.x hides the message of any other exception from the client

    mcp.tool()(for_client)
    return locked


# --------------------------------------------------------------------------
# Catalog: parts and colours from Studio's data tables
# --------------------------------------------------------------------------
_parts: list[dict] | None = None
_parts_by_ldraw: dict[str, dict] = {}
_parts_by_bl: dict[str, dict] = {}
_colors: list[dict] | None = None
_color_by_ldraw: dict[int, dict] = {}
_ldconfig: dict[int, tuple[int, int, int, int]] | None = None
_lib_index: dict[str, Path] | None = None


def _read_tsv(path: Path) -> list[list[str]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return [ln.split("\t") for ln in text.splitlines() if ln.strip()]


def load_parts() -> list[dict]:
    global _parts
    if _parts is None:
        rows = _read_tsv(DATA_DIR / "StudioPartDefinition2.txt")
        out = []
        for r in rows[1:]:
            r += [""] * (16 - len(r))
            if not r[4]:
                continue
            p = {
                "ldraw": r[4].strip(),
                "bl": r[2].strip(),
                "description": r[6].strip(),
                "decorated": r[13].strip() == "True",
                "assembly": r[11].strip() == "True",
            }
            p["_hay"] = f'{p["ldraw"]} {p["bl"]} {p["description"]}'.lower()
            out.append(p)
            _parts_by_ldraw.setdefault(p["ldraw"].lower(), p)
            if p["bl"]:
                _parts_by_bl.setdefault(p["bl"].lower(), p)
        _parts = out
    return _parts


def load_colors() -> list[dict]:
    global _colors
    if _colors is None:
        rows = _read_tsv(DATA_DIR / "StudioColorDefinition.txt")
        out = []
        for r in rows[1:]:
            r += [""] * (13 - len(r))
            try:
                code = int(r[2])
            except ValueError:
                continue
            c = {
                "ldraw_code": code,
                "bricklink_code": r[1].strip(),
                "name": r[4].strip(),
                "bricklink_name": r[5].strip(),
                "ldraw_name": r[6].strip(),
                "rgb": r[8].strip(),
                "alpha": r[9].strip(),
                "group": r[10].strip(),
                "_primary": r[12].strip() == "o",
            }
            out.append(c)
            if code not in _color_by_ldraw or (c["_primary"] and not _color_by_ldraw[code]["_primary"]):
                _color_by_ldraw[code] = c
        _colors = out
    return _colors


def color_name(code: int) -> str:
    load_colors()
    c = _color_by_ldraw.get(code)
    return c["name"] if c else f"color {code}"


def resolve_color(color: int | str) -> int:
    """Accept an LDraw colour code or a colour name; return the LDraw code."""
    load_colors()
    if isinstance(color, int):
        return color
    s = str(color).strip()
    if s.lstrip("-").isdigit():
        return int(s)
    key = s.lower().replace("_", " ")
    for field in ("name", "bricklink_name", "ldraw_name"):
        for c in _colors or []:
            if c[field].lower().replace("_", " ") == key:
                return c["ldraw_code"]
    raise ValueError(f"Unknown colour {color!r}. Use list_colors to find valid names/codes.")


def valid_color(color: int | str) -> int:
    """resolve_color for a colour that is about to be written: the code must exist."""
    code = resolve_color(color)
    color_rgba(code)  # fills _ldconfig
    # 16 = colour of the parent, 24 = edge colour, 0x2RRGGBB / 0x3RRGGBB = direct colours
    if code in (16, 24) or code in _ldconfig or 0x2000000 <= code <= 0x3FFFFFF:
        return code
    raise ValueError(f"Unknown colour code {code}. Use list_colors to find valid names/codes.")


def color_rgba(code: int) -> tuple[int, int, int, int]:
    global _ldconfig
    if _ldconfig is None:
        _ldconfig = {}
        # Studio's own values come first: LDraw's are quite different for some colours, e.g. Medium Nougat
        for c in sorted(load_colors(), key=lambda c: not c["_primary"]):
            h = c["rgb"].lstrip("#")
            if len(h) == 6 and c["ldraw_code"] not in _ldconfig and c["ldraw_code"] not in (16, 24):
                try:
                    a = round(float(c["alpha"] or 1) * 255)
                except ValueError:
                    a = 255
                _ldconfig[c["ldraw_code"]] = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
        cfg = LDRAW_DIR / "LDConfig.ldr"
        if cfg.exists():
            for ln in cfg.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                t = ln.split()
                if len(t) > 6 and t[1] == "!COLOUR" and "CODE" in t and "VALUE" in t:
                    try:
                        code_ = int(t[t.index("CODE") + 1])
                        h = t[t.index("VALUE") + 1].lstrip("#")
                        a = int(t[t.index("ALPHA") + 1]) if "ALPHA" in t else 255
                        _ldconfig.setdefault(code_, (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a))
                    except (ValueError, IndexError):
                        pass
    if code >= 0x2000000:  # direct colour
        return ((code >> 16) & 255, (code >> 8) & 255, code & 255, 255)
    return _ldconfig.get(code, (128, 128, 128, 255))


_elements: dict[str, set[str]] | None = None
_known_colors: dict[str, frozenset[str]] = {}


def known_colors(number: str) -> frozenset[str]:
    """BrickLink colour ids in which a BrickLink part exists, from Studio's data; empty if Studio has none for it."""
    global _elements
    if _elements is None:  # LEGO's element numbers, one per part and colour
        _elements = {}
        try:
            for e in json.loads((DATA_DIR / "elementInfoList.json").read_text(encoding="utf-8-sig")):
                _elements.setdefault(str(e["blItemNo"]).lower(), set()).add(str(e["blColorCode"]))
        except (OSError, ValueError, KeyError, TypeError):
            pass
    key = number.lower()
    if key not in _known_colors:
        ids = set(_elements.get(key, ()))
        try:  # one small file per part, updated by Studio
            info = json.loads((STUDIO_USER_DIR / "BLBrickMetaInfoV2" / number).read_text(encoding="utf-8-sig"))
            ids |= {str(c["ColorId"]) for c in info["AvailableColors"]}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        _known_colors[key] = frozenset(ids - {"0"})  # 0 = not applicable
    return _known_colors[key]


def _made_in(number: str) -> list[dict]:
    """The colours of known_colors as entries of the colour table."""
    ids = known_colors(number)
    return list({c["bricklink_code"]: c for c in load_colors() if c["_primary"] and c["bricklink_code"] in ids}.values())


def _lab(rgb: tuple[int, ...]) -> np.ndarray:
    """An sRGB colour in CIELAB, where distances match how different colours look."""
    c = np.array(rgb, dtype=float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ c
    f = np.cbrt(xyz / [0.9505, 1.0, 1.089])
    f = np.where(f > 6 / 29, f, (f ** 3) * 841 / 108 + 4 / 29)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def _closest(color: int, among: list[dict], limit: int = 4) -> list[dict]:
    """The colours that look most like 'color'; transparent ones are only compared with each other."""
    *rgb, alpha = color_rgba(color)
    lab = _lab(rgb)
    same = [c for c in among if (color_rgba(c["ldraw_code"])[3] < 255) == (alpha < 255)]
    return sorted(same, key=lambda c: np.linalg.norm(_lab(color_rgba(c["ldraw_code"])[:3]) - lab))[:limit]


def color_problems(pairs: Counter) -> tuple[list[dict], list[dict]]:
    """Which (part, colour) pairs do not exist, and for which that is unknown."""
    load_parts()
    load_colors()
    missing, unknown = [], []
    for (ref, color), n in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0])):
        number, code, problem = _shop_ids(ref, color, "bricklink")
        row = {"part": ref, "description": _parts_by_ldraw.get(norm_ref(ref), {}).get("description", ""),
               "color": color, "color_name": color_name(color), "quantity": n}
        if not problem and not known_colors(number):
            problem = "Studio has no colour data for this part"
        if problem:
            unknown.append({**row, "reason": problem})
        elif code not in known_colors(number):
            missing.append({**row, "bricklink": number, "closest_colors": [
                {"color": c["ldraw_code"], "name": c["name"]} for c in _closest(color, _made_in(number))]})
    return missing, unknown


def color_warnings(placements) -> list[str]:
    """Warnings for placements whose part does not exist in their colour."""
    missing, _ = color_problems(Counter((norm_ref(p.ref), p.color) for p in placements if p.color not in (16, 24)))
    return [f"{r['part'].removesuffix('.dat')} is not known to exist in {r['color_name']}"
            + (f"; closest: {', '.join(c['name'] for c in r['closest_colors'])}" if r["closest_colors"] else "")
            for r in missing[:20]]


def lib_index() -> dict[str, Path]:
    """Map 'name.dat' / 's/name.dat' / '48/name.dat' -> file in Studio's LDraw library."""
    global _lib_index
    if _lib_index is None:
        idx: dict[str, Path] = {}
        # later roots do not override earlier ones
        for root in (LDRAW_DIR / "parts", LDRAW_DIR / "p", LDRAW_DIR / "UnOfficial" / "parts",
                     LDRAW_DIR / "UnOfficial" / "p", LDRAW_DIR / "LEGO", DATA_DIR / "parts"):
            if not root.is_dir():
                continue
            for dp, dn, fn in os.walk(root):
                if "textures" in dn:
                    dn.remove("textures")
                rel = os.path.relpath(dp, root).replace("\\", "/").lower()
                prefix = "" if rel == "." else rel + "/"
                for f in fn:
                    if f.lower().endswith(".dat"):
                        idx.setdefault(prefix + f.lower(), Path(dp) / f)
        _lib_index = idx
    return _lib_index


def norm_ref(ref: str) -> str:
    return ref.strip().replace("\\", "/").lower()


def resolve_part(part: str) -> str:
    """Accept an LDraw file name, an LDraw id or a BrickLink item number; return 'xxxx.dat'."""
    load_parts()
    s = part.strip()
    low = s.lower()
    if low.endswith(".dat"):
        return s
    if low + ".dat" in lib_index() or low + ".dat" in _parts_by_ldraw:
        return s + ".dat"
    if low in _parts_by_bl:
        return _parts_by_bl[low]["ldraw"]
    raise ValueError(f"Unknown part {part!r}. Use search_parts to find a valid part id.")


# --------------------------------------------------------------------------
# Model file handling
# --------------------------------------------------------------------------
class Placement:
    __slots__ = ("line", "id", "color", "pos", "rot", "ref", "step")

    def __init__(self, line, id_, color, pos, rot, ref, step):
        self.line, self.id, self.color, self.pos, self.rot, self.ref, self.step = line, id_, color, pos, rot, ref, step

    def as_dict(self) -> dict:
        d = {
            "id": self.id,
            "part": self.ref,
            "color": self.color,
            "color_name": color_name(self.color),
            "pos": [round(v, 3) for v in self.pos],
            "step": self.step,
        }
        if not np.allclose(self.rot, np.eye(3), atol=1e-4):
            d["rot"] = [round(float(v), 5) for v in self.rot.flatten()]
        return d


def fmt_line(color: int, pos, rot: np.ndarray, ref: str) -> str:
    nums = list(pos) + [float(v) for v in np.asarray(rot).flatten()]
    return f"1 {color} " + " ".join(f"{v:.6f}" for v in nums) + f" {ref}"


class Sub:
    def __init__(self, name: str, lines: list[str]):
        self.name = name
        self.lines = lines

    def placements(self) -> list[Placement]:
        out: list[Placement] = []
        steps = 0
        lead = None
        for i, ln in enumerate(self.lines):
            t = ln.split(None, 14)
            if not t:
                continue
            if t[0] == "0" and len(t) > 1 and t[1] == "STEP":
                if lead is None:
                    lead = not out
                steps += 1
            elif t[0] == "1" and len(t) == 15:
                try:
                    v = [float(x) for x in t[2:14]]
                    color = int(t[1], 0)
                except ValueError:
                    continue
                step = steps if lead else steps + 1
                out.append(Placement(i, len(out) + 1, color, v[0:3], np.array(v[3:12]).reshape(3, 3),
                                     t[14].strip(), max(step, 1)))
        return out

    def step_count(self) -> int:
        ps = self.placements()
        return max((p.step for p in ps), default=0)


class Model:
    def __init__(self, path: Path):
        self.path = path
        self.subs: list[Sub] = []
        self.custom: dict[str, str] = {}  # normalised ref -> zip entry name
        self.is_io = path.suffix.lower() == ".io"

    # ---- load -----------------------------------------------------------
    @classmethod
    def load(cls, path: str) -> "Model":
        p = Path(path).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"{p} does not exist. Use create_model to make a new model.")
        m = cls(p)
        if m.is_io:
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
                if "model.ldr" not in names:
                    raise ValueError("Not a Studio .io file: no model.ldr inside")
                text = _zread(z, "model.ldr").decode("utf-8-sig", errors="replace")
                for n in names:
                    if n.startswith("CustomParts/") and n.lower().endswith(".dat"):
                        m.custom[norm_ref(n[len("CustomParts/"):])] = n
        else:
            text = p.read_bytes().decode("utf-8-sig", errors="replace")
            if "\r\r\n" in text:  # written by an old version on Windows, which doubled the lines on each save
                text = "\n".join(ln for ln in text.splitlines() if ln.strip())
        m._parse(text)
        return m

    def _parse(self, text: str) -> None:
        cur: Sub | None = None
        for ln in text.splitlines():
            s = ln.strip()
            if s.startswith("0 FILE "):
                cur = Sub(s[7:].strip(), [])
                self.subs.append(cur)
            elif s == "0 NOFILE":
                cur = None
            else:
                if cur is None:
                    if not s:
                        continue
                    cur = Sub(self.path.name, [])
                    self.subs.append(cur)
                cur.lines.append(ln.rstrip())
        if not self.subs:
            self.subs.append(Sub(self.path.name, []))

    # ---- lookup ---------------------------------------------------------
    def sub(self, name: str = "") -> Sub:
        if not name:
            return self.subs[0]
        key = name.strip().lower()
        for s in self.subs:
            if s.name.lower() == key:
                return s
        raise ValueError(f"No submodel named {name!r}. Submodels: {[s.name for s in self.subs[1:]]}")

    def sub_by_ref(self, ref: str) -> Sub | None:
        key = ref.strip().lower()
        for s in self.subs:
            if s.name.lower() == key:
                return s
        return None

    def flat(self, sub: Sub | None = None, _parents: tuple[Sub, ...] = ()):
        """Yield (color, pos(3,), rot(3,3), ref, top_level_id) for every real part, submodels expanded.

        A submodel placed inside itself (see cycles) is skipped: it has no meaningful contents.
        """
        sub = sub or self.subs[0]
        parents = _parents + (sub,)
        for p in sub.placements():
            child = self.sub_by_ref(p.ref)
            if child is None:
                yield (p.color, np.asarray(p.pos, dtype=float), p.rot, p.ref, p.id)
            elif child not in parents:
                for c, cp, cr, ref, _ in self.flat(child, parents):
                    yield (p.color if c == 16 else c, p.rot @ np.asarray(cp) + np.asarray(p.pos),
                           p.rot @ cr, ref, p.id)

    def contains(self, outer: Sub, inner: Sub) -> bool:
        """Is 'inner' the same as 'outer', or used anywhere inside it?"""
        seen, todo = [], [outer]
        while todo:
            s = todo.pop()
            if s is inner:
                return True
            if s not in seen:
                seen.append(s)
                todo += [c for c in map(self.sub_by_ref, {p.ref for p in s.placements()}) if c is not None]
        return False

    def cycles(self) -> list[str]:
        """Names of submodels that contain themselves, directly or through others."""
        return [s.name for s in self.subs
                if any(self.contains(c, s) for c in map(self.sub_by_ref, {p.ref for p in s.placements()}) if c)]

    def total_parts(self, sub: Sub | None = None) -> int:
        return sum(1 for _ in self.flat(sub))

    # ---- save -----------------------------------------------------------
    def serialize(self) -> str:
        out: list[str] = []
        for s in self.subs:
            n = self.total_parts(s)
            lines = list(s.lines)
            for i, ln in enumerate(lines):
                if ln.startswith("0 NumOfBricks:"):
                    lines[i] = f"0 NumOfBricks:  {n}"
                    break
            out.append(f"0 FILE {s.name}")
            out.extend(lines)
            out.append("0 NOFILE")
        return "\r\n".join(out) + "\r\n"

    def save(self, keep_entries: bool = True) -> None:
        """Write the model. keep_entries carries over the other files (custom parts, ...) of an existing .io."""
        text = self.serialize()
        if self.is_io:
            replace_file(self.path, lambda tmp: self._write_io(tmp, text, keep_entries))
        else:
            replace_file(self.path, lambda tmp: tmp.write_bytes(text.encode("utf-8")))
        _geo_cache.pop(str(self.path), None)

    def _write_io(self, tmp: Path, text: str, keep_entries: bool) -> None:
        data = ("\ufeff" + text).encode("utf-8")
        info = json.dumps({"version": studio_version(), "total_parts": self.total_parts()}, indent=2)
        small = self.total_parts() <= 400  # re-rendering the thumbnail of a big model is too slow per edit
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            zout.writestr("model.ldr", data)
            if keep_entries and self.path.exists():
                with zipfile.ZipFile(self.path) as zin:
                    for n in zin.namelist():
                        # derived copies of the model would be stale, Studio rebuilds them on save
                        if n in STALE_ENTRIES or (n == "thumbnail.png" and small):
                            continue
                        zout.writestr(n, _zread(zin, n))
            if small:
                try:
                    zout.writestr("thumbnail.png", png(render_views(self, [(35, 25)], 512, 512)))
                except Exception:
                    pass
            zout.writestr(".info", info)


MAX_BACKUPS = 10
_written: dict[Path, tuple[int, int]] = {}  # file -> (mtime, size) right after this process wrote it


def _stamp(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def back_up(path: Path) -> None:
    """Keep the current contents of a file that is about to be overwritten, if this process did not write them.

    Such a version (the user's own work) is kept as <file>.bak, .bak2, ... for good, while the history is limited.
    .bak is never overwritten, the oldest of the others is reused once there are MAX_BACKUPS.
    """
    if not path.exists():
        return
    if _written.get(path.resolve()) == _stamp(path):
        return
    slots = [path.with_name(f"{path.name}.bak{n if n > 1 else ''}") for n in range(1, MAX_BACKUPS + 1)]
    used = [s for s in slots if s.exists()]
    if any(filecmp.cmp(path, s, shallow=False) for s in used):
        return
    free = [s for s in slots if s not in used]
    shutil.copy2(path, free[0] if free else min(slots[1:], key=lambda s: s.stat().st_mtime_ns))


def replace_file(path: Path, write: Callable[[Path], Any]) -> None:
    """Replace 'path' in one go with what write(tmp) produces, and keep the old and new contents in its history."""
    if path.resolve().parent.name.endswith(".history"):
        raise ValueError(f"{path} is an earlier version of a model and must not be changed. "
                         "Use restore_version, or convert_model to make a copy.")
    tmp = path.with_name(f"{path.stem}.{os.getpid()}{path.suffix}.tmp")
    history = History(path)
    try:
        write(tmp)
        back_up(path)
        history.sync()
        version = history.store(tmp)
        try:
            os.replace(tmp, path)
        except OSError:
            history.discard(version)
            raise
    finally:
        tmp.unlink(missing_ok=True)
    _written[path.resolve()] = _stamp(path)
    history.commit(version, _running[0] if _running else "script")


def go_to(history: History, version: int) -> None:
    """Make a version of the history the current contents of the model file."""
    path = history.path
    tmp = path.with_name(f"{path.stem}.{os.getpid()}{path.suffix}.tmp")
    try:
        shutil.copyfile(history.file(version), tmp)
        back_up(path)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    _written[path.resolve()] = _stamp(path)
    _geo_cache.pop(str(path), None)
    history.current = version
    history.save()


def _zread(z: zipfile.ZipFile, name: str) -> bytes:
    try:
        return z.read(name)
    except RuntimeError:
        return z.read(name, pwd=IO_PASSWORD)


def studio_version() -> str:
    try:
        lines = (STUDIO_DIR / "version.txt").read_text(encoding="utf-8-sig").split()
        return lines[1]
    except Exception:
        return "2.26.10_1"


def new_sub_header(name: str, title: str, author: str = "") -> list[str]:
    return [f"0 {title}", f"0 Name:  {name}", f"0 Author:  {author}", "0 CustomBrick", "0 NumOfBricks:  0"]


# --------------------------------------------------------------------------
# Geometry (bounds, collisions, rendering)
# --------------------------------------------------------------------------
# LDraw primitives for a stud that sticks out of a part. The others (stud3, stud4, stud8, ...) are underside tubes.
STUD_PRIMITIVE = re.compile(r"stud(a|2|2a|6|6a|9|10|13|15|17|17a|26|el|h|hl|hr|p01|2?-logo\d?)?\.dat")
# clips, pins, axles, the holes for them and ball joints
JOINT_PRIMITIVE = re.compile(r"(clip|connect|confric|axle|axl\dhol|axl\dend|n?peghol|beamhol|joint8)[^/]*\.dat")
# parts that fit into others without studs or joint primitives, by the title in the part file
FITTED_PART = re.compile(r"0 [~_=]?(Tyre|Tire|Wheel|Hinge|Turntable|Minifig|Door|Window|Glass)\b", re.IGNORECASE)
EMPTY = (np.zeros((0, 3, 3), dtype=np.float32), np.zeros((0,), dtype=np.int64))


class Geo:
    """Flattens LDraw files into triangle soups. One instance per set of custom parts."""

    def __init__(self, model: Model | None = None):
        self.cache: dict[tuple[str, bool], tuple[np.ndarray, np.ndarray]] = {}
        self.custom_text: dict[str, str] = {}
        self._connectors: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._collisions: dict[tuple, tuple[float, np.ndarray | None]] = {}
        self._solids: dict[str, studio_collide.Solid] = {}
        self._undersides: dict[str, Underside] = {}
        self._mirrors: dict[str, MirrorImage | None] = {}
        if model is not None and model.custom:
            with zipfile.ZipFile(model.path) as z:
                for key, entry in model.custom.items():
                    self.custom_text[key] = _zread(z, entry).decode("utf-8-sig", errors="replace")

    def _text(self, key: str) -> str | None:
        if key in self.custom_text:
            return self.custom_text[key]
        p = lib_index().get(key)
        if p is None and "/" in key:  # e.g. custom 's/s/x.dat' style paths
            p = lib_index().get(key.split("/", 1)[1])
        if p is None:
            return None
        return p.read_text(encoding="utf-8-sig", errors="replace")

    def tris(self, ref: str, studs: bool = True, _depth: int = 0) -> tuple[np.ndarray, np.ndarray]:
        key = norm_ref(ref)
        ck = (key, studs)
        if ck in self.cache:
            return self.cache[ck]
        base = key.rsplit("/", 1)[-1]
        if not studs and base.startswith(("stud", "stug")):
            return EMPTY
        text = self._text(key)
        if text is None or _depth > 40:
            self.cache[ck] = EMPTY
            return EMPTY
        vs: list[np.ndarray] = []
        cs: list[np.ndarray] = []
        own_v: list[list[float]] = []
        own_c: list[int] = []
        for ln in text.splitlines():
            t = ln.split()
            if not t:
                continue
            k = t[0]
            try:
                if k == "3" and len(t) >= 11:
                    own_v.append([float(x) for x in t[2:11]])
                    own_c.append(int(t[1], 0))
                elif k == "4" and len(t) >= 14:
                    q = [float(x) for x in t[2:14]]
                    own_v.append(q[0:9])
                    own_v.append(q[0:3] + q[6:12])
                    c = int(t[1], 0)
                    own_c += [c, c]
                elif k == "1" and len(t) >= 15:
                    v = [float(x) for x in t[2:14]]
                    c = int(t[1], 0)
                    cv, cc = self.tris(" ".join(t[14:]), studs, _depth + 1)
                    if len(cv):
                        R = np.array(v[3:12], dtype=np.float32).reshape(3, 3)
                        vs.append(cv @ R.T + np.array(v[0:3], dtype=np.float32))
                        cs.append(np.where(cc == 16, c, cc) if c != 16 else cc)
            except ValueError:
                continue
        if own_v:
            vs.append(np.array(own_v, dtype=np.float32).reshape(-1, 3, 3))
            cs.append(np.array(own_c, dtype=np.int64))
        res = (np.concatenate(vs), np.concatenate(cs)) if vs else EMPTY
        self.cache[ck] = res
        return res

    def connectors(self, ref: str, _depth: int = 0) -> tuple[np.ndarray, np.ndarray]:
        """Where a part can connect, in its own coordinates.

        Returns (studs, joints): studs is (n, 2, 3), the centre of each stud's base and the direction it points in;
        joints is (n, 2, 3), the min and max corner of every clip, pin, axle, ball joint or hole for one.
        """
        key = norm_ref(ref)
        if key in self._connectors:
            return self._connectors[key]
        studs, joints = [np.zeros((0, 2, 3))], [np.zeros((0, 2, 3))]
        for ln in (self._text(key) or "").splitlines() if _depth <= 40 else ():
            t = ln.split()
            if len(t) < 15 or t[0] != "1":
                continue
            try:
                v = np.array([float(x) for x in t[2:14]])
            except ValueError:
                continue
            pos, rot, child = v[:3], v[3:].reshape(3, 3), norm_ref(" ".join(t[14:]))
            base = child.rsplit("/", 1)[-1]
            if STUD_PRIMITIVE.fullmatch(base):
                size = np.linalg.norm(rot, axis=0)
                if np.allclose(size, 1, atol=0.05):  # a scaled one is used as some other shape
                    studs.append(np.array([[pos, -rot[:, 1]]]))
            elif JOINT_PRIMITIVE.fullmatch(base):
                b = self.bounds(child)
                if b is not None:
                    pts = (b[0] + CORNERS * (b[1] - b[0])) @ rot.T + pos
                    joints.append(np.array([[pts.min(axis=0), pts.max(axis=0)]]))
            else:
                s, j = self.connectors(child, _depth + 1)
                if len(s):
                    studs.append(np.stack([s[:, 0] @ rot.T + pos, s[:, 1] @ rot.T], axis=1))
                if len(j):
                    pts = (j[:, None, 0] + CORNERS * (j[:, None, 1] - j[:, None, 0])) @ rot.T + pos
                    joints.append(np.stack([pts.min(axis=1), pts.max(axis=1)], axis=1))
        res = np.concatenate(studs), np.concatenate(joints)
        self._connectors[key] = res
        return res

    def bounds(self, ref: str, studs: bool = True) -> tuple[np.ndarray, np.ndarray] | None:
        v, _ = self.tris(ref, studs)
        if not len(v):
            return None
        pts = v.reshape(-1, 3)
        return pts.min(axis=0), pts.max(axis=0)


_lib_geo = Geo()
_geo_cache: dict[str, tuple[float, Geo]] = {}


def geo_for(model: Model) -> Geo:
    if not model.custom:
        return _lib_geo
    key = str(model.path)
    mt = model.path.stat().st_mtime
    hit = _geo_cache.get(key)
    if hit and hit[0] == mt:
        return hit[1]
    g = Geo(model)
    _geo_cache[key] = (mt, g)
    return g


CORNERS = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], dtype=float)


def world_aabb(geo: Geo, ref: str, pos, rot, studs: bool):
    b = geo.bounds(ref, studs)
    if b is None:
        return None
    lo, hi = b
    pts = (lo + CORNERS * (hi - lo)) @ np.asarray(rot).T + np.asarray(pos)
    return pts.min(axis=0), pts.max(axis=0)


def model_bounds(model: Model, sub: Sub | None = None):
    geo = geo_for(model)
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for _, pos, rot, ref, _ in model.flat(sub):
        bb = world_aabb(geo, ref, pos, rot, True)
        if bb is not None:
            lo = np.minimum(lo, bb[0])
            hi = np.maximum(hi, bb[1])
    return (lo, hi) if np.isfinite(lo).all() else None


# --------------------------------------------------------------------------
# Connections
# --------------------------------------------------------------------------
# A stud has a radius of 6 LDU and is 4 high. The underside of a part holds it if, in cross-sections through the
# stud, it has walls about 6 LDU from the stud's axis on opposite sides. This needs no list of parts: it works for
# walls, tubes, pins and Technic holes alike, because LDraw parts are modelled to the real dimensions.
GRIP_MIN, GRIP_MAX = 5.3, 6.7
STUD_CUTS = (0.6, 2.0, 3.4)  # heights above the stud's base


def cross_section(tris: np.ndarray, axis: np.ndarray, e1: np.ndarray, e2: np.ndarray, offset: float) -> np.ndarray:
    """Cut triangles with the plane axis . p = offset; returns line segments (n, 2, 2) in the (e1, e2) plane."""
    d = tris @ axis - offset - 1e-3  # the nudge avoids planes that run exactly through vertices
    cut = (d.min(axis=1) < 0) & (d.max(axis=1) > 0)
    t, d = tris[cut], d[cut]
    if not len(t):
        return np.zeros((0, 2, 2))
    pts, crossed = [], []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        k = (d[:, i] < 0) != (d[:, j] < 0)
        f = d[:, i] / np.where(k, d[:, i] - d[:, j], 1)
        pts.append(t[:, i] + (t[:, j] - t[:, i]) * f[:, None])
        crossed.append(k)
    first = np.argsort(~np.stack(crossed, axis=1), axis=1, kind="stable")[:, :2]  # the two crossed edges
    p = np.stack(pts, axis=1)[np.arange(len(t))[:, None], first]
    return np.stack([p @ e1, p @ e2], axis=2)


def nearest_points(segments: np.ndarray, centre: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The point of each segment nearest to 'centre' (relative to it), and its distance."""
    a, b = segments[:, 0] - centre, segments[:, 1] - centre
    ab = b - a
    length2 = (ab ** 2).sum(axis=1)
    t = np.clip(-(a * ab).sum(axis=1) / np.where(length2 > 1e-9, length2, 1), 0, 1)
    p = a + ab * t[:, None]
    return p, np.hypot(p[:, 0], p[:, 1])


Contacts = dict[tuple, list[np.ndarray]]  # (stud direction, height) -> directions in which walls touch the studs


def stud_contacts(tris: np.ndarray, studs: np.ndarray, sections: dict) -> tuple[Contacts, bool]:
    """Where a part with triangles 'tris' touches studs (n, 2, 3), given in the part's coordinates.

    Also returns whether some stud runs into the material of the part. 'sections' caches its cross-sections.
    """
    contacts: Contacts = {}
    blocked = False
    for base, axis in studs:
        axis = np.round(axis, 4) + 0.0
        e1 = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(axis, e1)
        centre = np.array([base @ e1, base @ e2])
        near = []
        for h in STUD_CUTS:
            key = (*axis, round(float(base @ axis) + h, 1))
            if key not in sections:
                sections[key] = cross_section(tris, axis, e1, e2, key[3])
            near.append(nearest_points(sections[key], centre))
        if any(len(d) and d.min() < GRIP_MIN for _, d in near):
            blocked = True
            continue
        if not (near[0][1] < 12).any():  # the part starts above the stud's base: a gap
            continue
        for h, (p, d) in zip(STUD_CUTS, near):
            q = p[d <= GRIP_MAX]
            if len(q):
                contacts.setdefault((*axis, h), []).append(np.arctan2(q[:, 1], q[:, 0]))
    return contacts, blocked


def grips(contacts: list[Contacts]) -> bool:
    """Do these contacts together enclose the studs, instead of only touching them on one side?"""
    for key in {k for c in contacts for k in c}:
        a = np.sort(np.concatenate([x for c in contacts for x in c.get(key, [])]))
        if np.diff(np.append(a, a[0] + 2 * math.pi)).max() < math.radians(190):
            return True
    return False


class Connections:
    """Which parts of a model hold on to each other. With 'focus' (placement ids), only links of those are found."""

    def __init__(self, model: Model, sub: Sub | None = None, focus: set[int] | None = None):
        geo = geo_for(model)
        self.parts = [f for f in model.flat(sub) if geo.bounds(f[3]) is not None]  # (color, pos, rot, ref, id)
        n = len(self.parts)
        boxes = [world_aabb(geo, ref, pos, rot, True) for _, pos, rot, ref, _ in self.parts]
        self.lo = np.array([b[0] for b in boxes]).reshape(n, 3)
        self.hi = np.array([b[1] for b in boxes]).reshape(n, 3)
        self.stud_links: list[tuple[int, int]] = []   # (part with the studs, part held by them)
        self.joint_links: list[tuple[int, int]] = []  # clip, pin, axle, hinge, ...: assumed, not verified
        self.blocked: list[tuple[int, int]] = []      # (part with the stud, part it runs into)
        wanted = np.array([focus is None or p[4] in focus for p in self.parts], dtype=bool)
        inverse = [np.linalg.pinv(p[2]) for p in self.parts]
        sections: dict[str, dict] = {}
        contacts: dict[int, list[tuple[int, Contacts]]] = {}  # part -> the parts whose studs it touches
        for i, (_, pos, rot, ref, _) in enumerate(self.parts):
            studs = geo.connectors(ref)[0]
            if not len(studs):
                continue
            base, axis = studs[:, 0] @ rot.T + pos, studs[:, 1] @ rot.T
            tip = base + 2 * axis
            for j in self._near(tip.min(axis=0) - 5, tip.max(axis=0) + 5, i):
                if not (wanted[i] or wanted[j]):
                    continue
                _, jpos, _, jref, _ = self.parts[j]
                local = np.stack([(base - jpos) @ inverse[j].T, axis @ inverse[j].T], axis=1)
                inside = ((tip > self.lo[j]) & (tip < self.hi[j])).all(axis=1)
                # a stud on the edge of a part cannot hold it, but it can run into its wall
                edge = ((tip + 5 > self.lo[j]) & (tip - 5 < self.hi[j])).all(axis=1) & ~inside
                cache = sections.setdefault(jref, {})
                found, blocked = stud_contacts(geo.tris(jref)[0], local[inside], cache)
                if found:
                    contacts.setdefault(j, []).append((i, found))
                if blocked or stud_contacts(geo.tris(jref)[0], local[edge], cache)[1]:
                    self.blocked.append((i, j))
        for j, touching in contacts.items():
            weak = []
            for i, found in touching:
                if grips([found]):
                    self.stud_links.append((i, j))
                else:
                    weak.append((i, found))
            # parts without tubes may only be held by several studs together, which can belong to different parts
            if weak and grips([found for _, found in weak]):
                self.stud_links += [(i, j) for i, _ in weak]
        linked = {pair for i, j in self.stud_links for pair in ((i, j), (j, i))}
        for i, (_, pos, rot, ref, _) in enumerate(self.parts):
            for lo, hi in geo.connectors(ref)[1]:
                lo, hi = lo + 1, hi - 1
                pts = (np.minimum(lo, hi) + CORNERS * np.abs(hi - lo)) @ rot.T + pos
                for j in self._near(pts.min(axis=0), pts.max(axis=0), i):
                    if (i, j) in linked or not (wanted[i] or wanted[j]):
                        continue
                    _, jpos, jrot, jref, _ = self.parts[j]
                    v = ((geo.tris(jref)[0] @ jrot.T + jpos) - pos) @ inverse[i].T
                    if ((v.min(axis=1) < hi) & (v.max(axis=1) > lo)).all(axis=1).any():
                        self.joint_links.append((i, j))
                        linked |= {(i, j), (j, i)}
        fitted = [i for i, p in enumerate(self.parts) if FITTED_PART.match(geo._text(norm_ref(p[3])) or "")]
        if fitted:
            bodies = [world_aabb(geo, p[3], p[1], p[2], False) or (hi, lo)  # nothing but studs: an empty box
                      for p, lo, hi in zip(self.parts, self.lo, self.hi)]
            lo, hi = np.array([b[0] for b in bodies]) + 1, np.array([b[1] for b in bodies]) - 1
            for i in fitted:
                for j in np.nonzero(((lo < hi[i]) & (hi > lo[i])).all(axis=1))[0].tolist():
                    if j != i and (i, j) not in linked and (wanted[i] or wanted[j]):
                        self.joint_links.append((i, j))
                        linked |= {(i, j), (j, i)}

    def _near(self, lo, hi, skip: int) -> list[int]:
        """Parts whose bounding box overlaps the given one."""
        hit = ((self.lo < hi) & (self.hi > lo)).all(axis=1)
        return [int(j) for j in np.nonzero(hit)[0] if j != skip]

    def groups(self) -> list[list[int]]:
        """Sets of parts that hang together, largest first."""
        root = list(range(len(self.parts)))

        def find(i):
            while root[i] != i:
                root[i] = root[root[i]]
                i = root[i]
            return i

        for i, j in self.stud_links + self.joint_links:
            root[find(i)] = find(j)
        out: dict[int, list[int]] = {}
        for i in range(len(root)):
            out.setdefault(find(i), []).append(i)
        return sorted(out.values(), key=lambda g: (-len(g), g[0]))

    def neighbours(self, group: list[int]) -> list[int]:
        """Parts outside the group that (almost) touch it, judged by bounding boxes."""
        found = {j for i in group for j in self._near(self.lo[i] - 0.5, self.hi[i] + 0.5, i)}
        return sorted(found - set(group))


# --------------------------------------------------------------------------
# Collisions
# --------------------------------------------------------------------------
COLLISION_TOLERANCE = 1.0  # LDU; parts of official assemblies overlap by less than this in 97% of the cases
FITTED_TOLERANCE = 4.0     # the same for hands in arms, tyres on rims, turntables, ...


def collisions(geo: Geo, parts: list[tuple], tolerance: float = COLLISION_TOLERANCE,
               focus: set[int] | None = None) -> list[tuple[int, int, float, np.ndarray]]:
    """Pairs of parts (pos, rot, ref) that overlap by more than 'tolerance': (index, index, depth, position).

    With 'focus' (indices), only pairs with one of those. Results are remembered by the parts' relative position,
    so repeated arrangements and later checks of the same model cost next to nothing.
    """
    n = len(parts)
    boxes = [world_aabb(geo, ref, pos, rot, True) for pos, rot, ref in parts]
    known = np.array([b is not None for b in boxes], dtype=bool)
    lo = np.array([b[0] if b else (0, 0, 0) for b in boxes], dtype=float).reshape(n, 3)
    hi = np.array([b[1] if b else (0, 0, 0) for b in boxes], dtype=float).reshape(n, 3) - tolerance
    if len(geo._collisions) > 200_000:
        geo._collisions.clear()
    found = []
    for i in range(n) if focus is None else sorted(focus):
        if not known[i]:
            continue
        near = np.nonzero(known & ((lo < hi[i]) & (hi > lo[i])).all(axis=1))[0].tolist()
        pos, rot, ref = parts[i]
        inverse = np.linalg.pinv(rot)
        for j in near:
            if j == i or (j < i and (focus is None or j in focus)):
                continue
            pos2, rot2, ref2 = parts[j]
            turn, shift = inverse @ rot2, inverse @ (np.asarray(pos2, dtype=float) - pos)
            key = (norm_ref(ref), norm_ref(ref2), tolerance, *(np.round(turn, 4) + 0.0).flat, *(np.round(shift, 2) + 0.0))
            if key not in geo._collisions:
                for k in key[:2]:
                    if k not in geo._solids:
                        geo._solids[k] = studio_collide.Solid(geo.tris(k)[0])
                geo._collisions[key] = studio_collide.penetration(
                    geo._solids[key[0]], geo._solids[key[1]], turn, shift, tolerance)
            depth, where = geo._collisions[key]
            fitted = key[0] != key[1] and all(FITTED_PART.match(geo._text(k) or "") for k in key[:2]) if depth else False
            if depth > (max(tolerance, FITTED_TOLERANCE) if fitted else tolerance):
                found.append((min(i, j), max(i, j), depth, rot @ where + pos))
    return found


# --------------------------------------------------------------------------
# Placing parts on studs
# --------------------------------------------------------------------------
class Underside(NamedTuple):
    """Where a part sits on studs, in its own coordinates."""
    lo: np.ndarray  # (x, z) corners of the footprint, on the stud grid
    hi: np.ndarray
    y: float        # height of the surface the studs start from
    sockets: int    # studs that fit; 0 if the part does not go onto studs


def underside(geo: Geo, ref: str) -> Underside:
    """Find the openings for studs below a part by trying studs on every possible grid and height."""
    key = norm_ref(ref)
    if key not in geo._undersides:
        geo._undersides[key] = _find_underside(geo, ref)
    return geo._undersides[key]


def _find_underside(geo: Geo, ref: str) -> Underside:
    body = geo.bounds(ref, False) or geo.bounds(ref)
    if body is None:
        raise ValueError(f"No geometry found for {ref} in Studio's library")
    blo, bhi = (np.asarray(b, dtype=float) for b in body)
    tris = geo.tris(ref)[0]
    plain = Underside(blo[[0, 2]], bhi[[0, 2]], float(bhi[1]), 0)
    if np.prod(np.ceil((plain.hi - plain.lo) / 20)) > 300:  # baseplates and the like: slow, and flat below
        return plain
    flat = tris[np.ptp(tris[:, :, 1], axis=1) < 0.01]
    area = np.abs(np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])[:, 1])
    heights = np.round(flat[:, 0, 1], 1)
    sections: dict = {}
    for y in np.unique(heights)[::-1]:  # Y points down: lowest surface first
        if y < blo[1] + 3 or area[heights == y].sum() < 30:
            continue
        best = None
        for phase in ((0, 0), (0, 10), (10, 0), (10, 10)):
            axes = [np.arange(np.floor((blo[k] - p) / 20) * 20 + p, bhi[k], 20) for k, p in zip((0, 2), phase)]
            axes = [a[a > blo[k] + 1] for a, k in zip(axes, (0, 2))]
            cells, contacts, blocked = [], [], 0
            for x in axes[0]:
                for z in axes[1]:
                    found, hit = stud_contacts(tris, np.array([[[x, y, z], [0, -1, 0]]], dtype=float), sections)
                    blocked += hit
                    if found:
                        cells.append((x, z))
                        contacts.append(found)
            if cells and grips(contacts) and (best is None or len(cells) - blocked > best[0]):
                best = (len(cells) - blocked, np.array(cells))
        if best is None:
            continue
        cells = best[1]
        lo, hi = cells.min(axis=0) - 10, cells.max(axis=0) + 10
        # Slopes and wedges are longer than their openings: cover the whole body where it ends (nearly) on the
        # grid. Clips, handles, pins, ... that stick out are narrower or round and do not count.
        points = tris.reshape(-1, 3)
        for k, axis in enumerate((0, 2)):
            for box, side, sign in ((blo, lo, -1), (bhi, hi, 1)):
                extra = sign * (box[axis] - side[k]) / 20
                end = np.ptp(points[np.abs(points[:, axis] - box[axis]) < 0.1], axis=0)
                is_face = end[1] > 1 and end[2 - axis] > max(17, 0.45 * (hi[1 - k] - lo[1 - k]))
                if round(extra) > 0 and -0.2 <= extra - round(extra) <= 0.05 and is_face:
                    side[k] += sign * 20 * round(extra)
        return Underside(lo, hi, float(y), len(cells))
    return plain


DIRECTIONS = {"up": (0, -1, 0), "down": (0, 1, 0), "front": (0, 0, -1), "back": (0, 0, 1),
              "left": (-1, 0, 0), "right": (1, 0, 0)}


class Surface(NamedTuple):
    """Something to build on. Columns run along u and rows along v, counted from 'corner'; studs point along n."""
    corner: np.ndarray
    u: np.ndarray
    v: np.ndarray
    n: np.ndarray


GROUND = Surface(np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0]))


def stud_surface(model: Model, sub: Sub, pid: int, side: str | None) -> Surface:
    """The studs on one side of placement 'pid' (the topmost layer of them) as a surface."""
    geo = geo_for(model)
    found = []  # (base, direction, rotation of the part)
    for _, pos, rot, ref, owner in model.flat(sub):
        if owner == pid:
            found += [(rot @ base + pos, rot @ axis, rot) for base, axis in geo.connectors(ref)[0]]
    if not found:
        raise ValueError(f"Placement {pid} has no studs to build on")
    sides = {name for name, d in DIRECTIONS.items() if any(np.dot(f[1], d) > 0.7 for f in found)}
    if side is None:
        side = "up" if "up" in sides or len(sides) != 1 else next(iter(sides))
    if side not in sides:
        raise ValueError(f"Placement {pid} has no studs on its {side!r} side, only on: {sorted(sides)}")
    n, rot = max(((f[1], f[2]) for f in found), key=lambda f: np.dot(f[0], DIRECTIONS[side]))
    n = n / np.linalg.norm(n)
    bases = np.array([f[0] for f in found if np.dot(f[1], n) > 0.999])
    bases = bases[bases @ n > (bases @ n).max() - 0.5]
    # rows and columns follow the part's own axes, named after the nearest world directions
    want_u = (0, 0, 1) if side in ("left", "right") else (1, 0, 0)
    want_v = (0, 0, 1) if side in ("up", "down") else (0, -1, 0)
    axes = [s * rot[:, k] / np.linalg.norm(rot[:, k]) for k in range(3) for s in (1, -1)]
    axes = [a for a in axes if abs(a @ n) < 0.1]
    u = max(axes, key=lambda a: a @ want_u)
    v = max((a for a in axes if abs(a @ u) < 0.1), key=lambda a: a @ want_v)
    corner = u * ((bases @ u).min() - 10) + v * ((bases @ v).min() - 10) + n * (bases[0] @ n)
    return Surface(corner, u, v, n)


def place_on(surface: Surface, under: Underside, column: float, row: float, facing: str | None,
             level: float) -> tuple[np.ndarray, np.ndarray]:
    """Position and rotation that put a part's footprint on a surface with its first corner at (column, row)."""
    _, u, v, n = surface
    f = -v
    if facing is not None:
        f = max((u, -u, v, -v), key=lambda a: np.dot(a, DIRECTIONS[facing]))
        if np.dot(f, DIRECTIONS[facing]) < 0.5:
            raise ValueError(f"facing {facing!r} points into or away from the surface; use a direction along it")
    rot = np.column_stack([np.cross(n, f), -n, -f])  # the part's front, local -Z, points along f
    corners = np.array([[x, under.y, z] for x in (under.lo[0], under.hi[0]) for z in (under.lo[1], under.hi[1])]) @ rot.T
    pos = (surface.corner + u * (20 * column - (corners @ u).min()) + v * (20 * row - (corners @ v).min())
           + n * (8 * level - corners[0] @ n))
    return np.round(pos, 4) + 0.0, np.round(rot, 6) + 0.0


class MirrorImage(NamedTuple):
    """How to build the mirror image of a part: x = flip @ (x' - centre2) + centre maps part 'ref' onto the original."""
    ref: str
    flip: np.ndarray
    centre: np.ndarray
    centre2: np.ndarray


FLIPS = [np.array(f, dtype=float) for f in (((-1, 0, 0), (0, 1, 0), (0, 0, 1)), ((1, 0, 0), (0, 1, 0), (0, 0, -1)),
                                            ((0, 0, 1), (0, 1, 0), (1, 0, 0)), ((0, 0, -1), (0, 1, 0), (-1, 0, 0)))]


def mirror_image(geo: Geo, ref: str) -> MirrorImage | None:
    """The part itself if it is symmetric, else its left/right counterpart, else None."""
    key = norm_ref(ref)
    if key in geo._mirrors:
        return geo._mirrors[key]

    def shape(r):
        b = geo.bounds(r)
        if b is None:
            return None
        centre = (np.asarray(b[0], dtype=float) + b[1]) / 2
        tris, colors = geo.tris(r)
        points = np.column_stack([tris.reshape(-1, 3) - centre, np.repeat(colors, 3)])  # colours: prints count too
        return centre, np.unique(np.round(points, 1), axis=0)

    def covers(a, b):  # nearly every point of a has a point of b next to it
        a = a[np.linspace(0, len(a) - 1, min(len(a), 400)).astype(int)]
        near = [(np.abs(b - p).max(axis=1) < 0.6).any() for p in a]
        return np.mean(near) > 0.97

    result = None
    own = shape(ref)
    if own is not None:
        load_parts()
        text = _parts_by_ldraw.get(key, {}).get("description", "")
        swapped = re.sub(r"\b(left|right)\b", lambda m: {"left": "right", "right": "left", "Left": "Right", "Right": "Left"}
                         .get(m[0], m[0]), text, flags=re.IGNORECASE)
        others = [p["ldraw"] for p in load_parts() if p["description"] == swapped] if swapped != text else []
        for other in [ref] + others:
            image = shape(other)
            for flip in FLIPS if image else ():
                flipped = np.column_stack([own[1][:, :3] @ flip.T, own[1][:, 3]])
                if covers(flipped, image[1]) and covers(image[1], flipped):
                    result = MirrorImage(other, flip, own[0], image[0])
                    break
            if result:
                break
    geo._mirrors[key] = result
    return result


def missing_geometry(model: Model, sub: Sub | None = None) -> dict[str, int]:
    """Parts without geometry in Studio's library (wrong id?) and how often each is used."""
    geo = geo_for(model)
    counts = Counter(f[3] for f in model.flat(sub))
    return {ref: n for ref, n in sorted(counts.items()) if geo.bounds(ref) is None}


def model_triangles(model: Model, sub: Sub | None = None, highlight_ids: list[int] | None = None,
                    max_triangles: int = 2_000_000) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Triangles, RGB colours, alpha and part number (one per part, submodels expanded) for studio_render.draw."""
    geo = geo_for(model)
    flat = list(model.flat(sub))
    highlighted = set(highlight_ids or [])
    studs = sum(len(geo.tris(f[3])[0]) for f in flat) <= max_triangles
    vs, cs, ps = [np.zeros((0, 3, 3), dtype=np.float32)], [np.zeros(0, dtype=np.int64)], [np.zeros(0, dtype=np.int64)]
    for n, (color, pos, rot, ref, pid) in enumerate(flat):
        v, c = geo.tris(ref, studs)
        vs.append(v @ np.asarray(rot, dtype=np.float32).T + np.asarray(pos, dtype=np.float32))
        cs.append(np.full(len(v), -1) if pid in highlighted else np.where(c == 16, color, c))
        ps.append(np.full(len(v), n))
    codes, index = np.unique(np.concatenate(cs), return_inverse=True)
    rgba = np.array([(255, 40, 200, 255) if c == -1 else color_rgba(int(c)) for c in codes],
                    dtype=np.float32).reshape(-1, 4)[index]
    return np.concatenate(vs), rgba[:, :3], rgba[:, 3], np.concatenate(ps)


def render_views(model: Model, views: list[tuple[float, float]], width: int, height: int, sub: Sub | None = None,
                 highlight_ids: list[int] | None = None, caption: str = "", columns: int = 0) -> PILImage.Image:
    """Picture of a model; several (azimuth, elevation) views are put side by side, each width x height."""
    scene = model_triangles(model, sub, highlight_ids)
    columns = columns or min(len(views), 2 if len(views) == 4 else 3)
    rows = (len(views) + columns - 1) // columns
    sheet = PILImage.new("RGB", (width * columns, height * rows), (243, 243, 243))
    # numpy releases the GIL for most of the work; one at a time for big models, to save memory
    with ThreadPoolExecutor(3 if len(scene[0]) < 1_000_000 else 1) as pool:
        images = list(pool.map(lambda v: studio_render.draw(*scene, *v, width, height), views))
    for k, ((azimuth, elevation), img) in enumerate(zip(views, images)):
        if len(views) > 1:
            ImageDraw.Draw(img).text((6, height - 16), f"azimuth {azimuth:g}, elevation {elevation:g}", fill=(90, 90, 90))
        sheet.paste(img, (k % columns * width, k // columns * height))
    if caption:
        ImageDraw.Draw(sheet).text((6, 6), caption, fill=(200, 0, 0))
    return sheet


def png(img: PILImage.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# --------------------------------------------------------------------------
# Rotation helpers
# --------------------------------------------------------------------------
def rot_xyz(rx: float = 0, ry: float = 0, rz: float = 0) -> np.ndarray:
    """Rotation matrix for rotations (degrees) applied in order X, then Y, then Z."""
    a, b, c = (math.radians(v) for v in (rx, ry, rz))
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    R = Rz @ Ry @ Rx
    R[np.abs(R) < 1e-9] = 0.0
    return R


def vec3(name: str, v) -> np.ndarray:
    a = np.array(v, dtype=float)
    if a.shape != (3,) or not np.isfinite(a).all():
        raise ValueError(f"{name} must be 3 finite numbers, got {v!r}")
    return a


class PartSpec(BaseModel):
    """A part to place. Give the position as x, y, z or as pos, and the rotation as rx, ry, rz or as rot."""
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    part: str = Field(description='LDraw id from search_parts (e.g. "3001" or "3001.dat"), a BrickLink number, '
                                  "or the name of a submodel in this file")
    color: int | str | None = Field(None, description="LDraw colour code or colour name (default 16 for submodels, "
                                                      "else 71 Light Bluish Gray)")
    x: FiniteFloat = Field(0, description="Position of the part's origin in LDU, 20 per stud")
    y: FiniteFloat = Field(0, description="LDU, 8 per plate, 24 per brick; -y is up")
    z: FiniteFloat = Field(0, description="LDU, 20 per stud")
    pos: Annotated[list[FiniteFloat], Field(min_length=3, max_length=3)] | None = Field(
        None, description="[x, y, z] as returned by list_placements, instead of x, y, z")
    rx: FiniteFloat = Field(0, description="Rotation about X in degrees; applied X, then Y, then Z")
    ry: FiniteFloat = Field(0, description="Rotation about the vertical axis in degrees; 90 is a quarter turn")
    rz: FiniteFloat = Field(0, description="Rotation about Z in degrees")
    rot: Annotated[list[FiniteFloat], Field(min_length=9, max_length=9)] | None = Field(
        None, description="Row-major 3x3 rotation matrix, instead of rx, ry, rz")

    @model_validator(mode="before")
    @classmethod
    def _drop_nulls(cls, data):
        return {k: v for k, v in data.items() if v is not None} if isinstance(data, dict) else data

    @model_validator(mode="after")
    def _check(self):
        if self.pos is not None and (self.x or self.y or self.z):
            raise ValueError("give either pos or x, y, z, not both")
        if self.rot is not None:
            if self.rx or self.ry or self.rz:
                raise ValueError("give either rot or rx, ry, rz, not both")
            m = np.array(self.rot).reshape(3, 3)
            if not np.allclose(m @ m.T, np.eye(3), atol=2e-3) or np.linalg.det(m) < 0:
                raise ValueError("rot must be a pure rotation matrix (no scaling, skewing or mirroring)")
        return self

    def position(self) -> list[float]:
        return list(self.pos) if self.pos is not None else [self.x, self.y, self.z]

    def rotation(self) -> np.ndarray:
        return np.array(self.rot).reshape(3, 3) if self.rot is not None else rot_xyz(self.rx, self.ry, self.rz)


def check_ref(model: Model, part: str, into: Sub) -> str:
    """Resolve a part id or a submodel name to the reference written into submodel 'into'."""
    s = model.sub_by_ref(part)
    if s is not None:
        if model.contains(s, into):
            raise ValueError(f"Cannot place {s.name!r} in {into.name!r}: the submodel would contain itself")
        return s.name.lower()
    if norm_ref(part) in model.custom:
        return part
    ref = resolve_part(part)
    if norm_ref(ref) not in lib_index():
        raise ValueError(f"Part file {ref!r} is not in Studio's part library. Use search_parts.")
    return ref


# --------------------------------------------------------------------------
# Tools: catalog
# --------------------------------------------------------------------------
@tool
def search_parts(query: str, limit: int = 25, include_decorated: bool = False) -> list[dict]:
    """Search Studio's part catalog by description words and/or part number.

    All words must match, e.g. "brick 2 x 4", "plate 1 x 2", "slope 45 2 x 2", "technic pin", "3001".
    Returns the LDraw id to use in add_parts ('part'), the BrickLink item number and description.
    """
    words = query.lower().split()
    hits = []
    for p in load_parts():
        if p["decorated"] and not include_decorated:
            continue
        if all(w in p["_hay"] for w in words):
            exact = query.lower() in (p["ldraw"].lower().removesuffix(".dat"), p["bl"].lower())
            starts = p["description"].lower().startswith(query.lower())
            hits.append((not exact, not starts, not p["bl"], len(p["description"]), p))
    hits.sort(key=lambda h: h[:4])
    return [{"part": h[4]["ldraw"], "bricklink": h[4]["bl"], "description": h[4]["description"]}
            for h in hits[: max(1, min(limit, 200))]]


@tool
def get_part_info(part: str) -> dict:
    """Describe a part: catalog names and its bounding box in the part's own coordinates (LDU).

    'bounds' includes studs; 'body_bounds' excludes them (studs add 4 LDU above the top face).
    Remember Y points down: min y is the top of the part. Size is also given in studs/plates.
    'colors' are the colours the part was made in, as far as Studio knows.
    """
    ref = resolve_part(part)
    load_parts()
    info: dict[str, Any] = {"part": ref}
    cat = _parts_by_ldraw.get(ref.lower())
    if cat:
        info.update(bricklink=cat["bl"], description=cat["description"])
        load_colors()
        info["colors"] = sorted(c["name"] for c in _made_in(cat["bl"])) if cat["bl"] else []
    for label, studs in (("bounds", True), ("body_bounds", False)):
        b = _lib_geo.bounds(ref, studs)
        if b is None:
            info["warning"] = "No geometry found for this part in Studio's library"
            break
        lo, hi = b
        info[label] = {"min": [round(float(v), 2) for v in lo], "max": [round(float(v), 2) for v in hi]}
        if not studs:
            size = hi - lo
            info["size_ldu"] = [round(float(v), 2) for v in size]
            info["size_studs_x_z"] = [round(float(size[0]) / 20, 2), round(float(size[2]) / 20, 2)]
            info["height_plates"] = round(float(size[1]) / 8, 2)
    return info


@tool
def list_colors(query: str = "") -> list[dict]:
    """List Studio colours (optionally filtered by name). Use 'ldraw_code' or 'name' as the colour in other tools."""
    q = query.lower()
    seen, out = set(), []
    for c in load_colors():
        if not c["_primary"] or c["ldraw_code"] in seen:
            continue
        if q and q not in f'{c["name"]} {c["bricklink_name"]} {c["ldraw_name"]} {c["group"]}'.lower():
            continue
        seen.add(c["ldraw_code"])
        out.append({k: c[k] for k in ("ldraw_code", "name", "bricklink_code", "rgb", "group")})
    return out


# --------------------------------------------------------------------------
# Tools: reading models
# --------------------------------------------------------------------------
@tool
def get_model_info(path: str) -> dict:
    """Summarise a Studio model (.io, .ldr or .mpd): part count, steps, submodels, bounding box, colours used."""
    m = Model.load(path)
    main = m.subs[0]
    flat = list(m.flat())
    info: dict[str, Any] = {
        "path": str(m.path),
        "name": main.name,
        "total_parts": len(flat),
        "top_level_placements": len(main.placements()),
        "steps": main.step_count(),
        "unique_parts": len({norm_ref(f[3]) for f in flat}),
        "submodels": [{"name": s.name, "placements": len(s.placements()), "steps": s.step_count()}
                      for s in m.subs[1:]],
        "custom_parts": sorted(k for k in m.custom if "/" not in k),
        "colors": [{"color": c, "name": color_name(c), "count": n}
                   for c, n in Counter(f[0] for f in flat).most_common(15)],
    }
    missing = missing_geometry(m)
    if missing:
        info["missing_geometry"] = missing
    cycles = m.cycles()
    if cycles:
        info["warning"] = f"Submodels that contain themselves (skipped, remove the reference): {cycles}"
    b = model_bounds(m)
    if b:
        lo, hi = b
        info["bounds_ldu"] = {"min": [round(float(v), 1) for v in lo], "max": [round(float(v), 1) for v in hi]}
        size = hi - lo
        info["size_studs"] = {"x": round(float(size[0]) / 20, 1), "z": round(float(size[2]) / 20, 1),
                              "height_bricks": round(float(size[1]) / 24, 1)}
    return info


@tool
def list_placements(path: str, submodel: str = "", step: int | None = None, part: str = "",
                    color: int | str | None = None, offset: int = 0, limit: int = 100) -> dict:
    """List the parts placed in a model (or one of its submodels) with their ids, positions and rotations.

    Filter by building step, part id or colour. 'rot' (row-major 3x3) is omitted when it is the identity.
    A 'part' without .dat is a reference to a submodel. 'part', 'color', 'pos' and 'rot' can be passed
    to add_parts as they are.
    """
    m = Model.load(path)
    ps = m.sub(submodel).placements()
    if step is not None:
        ps = [p for p in ps if p.step == step]
    if part:
        key = norm_ref(part).removesuffix(".dat")
        ps = [p for p in ps if norm_ref(p.ref).removesuffix(".dat") == key]
    if color is not None:
        code = resolve_color(color)
        ps = [p for p in ps if p.color == code]
    limit = max(1, min(limit, 500))
    return {"total": len(ps), "offset": offset,
            "placements": [p.as_dict() for p in ps[offset: offset + limit]]}


@tool
def get_parts_list(path: str, submodel: str = "") -> list[dict]:
    """Bill of materials: every part/colour combination in the model with quantities (submodels expanded)."""
    m = Model.load(path)
    load_parts()
    counts = Counter((f[3].lower(), f[0]) for f in m.flat(m.sub(submodel)))
    out = []
    for (ref, color), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        cat = _parts_by_ldraw.get(ref, {})
        out.append({"part": ref, "bricklink": cat.get("bl", ""), "description": cat.get("description", ""),
                    "color": color, "color_name": color_name(color), "quantity": n})
    return out


def _shop_ids(ref: str, color: int, shop: str) -> tuple[str, str, str]:
    """Part number and colour id of a part in a shop's catalogue, and why it cannot be ordered there ("" if it can)."""
    key = norm_ref(ref)
    moved = None if key in _parts_by_ldraw else re.match(r"0 ~Moved to (\S+)", _lib_geo._text(key) or "")
    cat = _parts_by_ldraw.get(norm_ref(moved[1]) + ".dat" if moved else key)
    c = _color_by_ldraw.get(color)
    if cat is None:
        return "", "", "not in Studio's part catalogue"
    if shop == "bricklink":
        number, code = cat["bl"], c["bricklink_code"] if c else ""
        if not number:
            return "", "", "no BrickLink number"
    else:
        number = rebrickable.part_number(Path(cat["ldraw"]).stem)
        code = str(rebrickable.color_id(color, c["bricklink_name"], c["ldraw_name"], c["name"]) if c else "")
    return number, code, "" if code.isdigit() else f"no {'BrickLink' if shop == 'bricklink' else 'Rebrickable'} colour"


@tool
def check_colors(path: str, submodel: str = "") -> dict:
    """Find parts that do not exist in the colour they have in the model, so that they could not be bought.

    Compares every part/colour pair with the colours BrickLink and LEGO know for the part (data that comes with Studio;
    it can have gaps, so tell the user to look a part up before giving up on it).
    'unavailable' lists such pairs with the closest colours the part does exist in. Fix them with update_parts (find the
    ids with list_placements, which filters by part and colour): another colour, or other parts of the same shape, e.g.
    two 2x4 plates for a 4x4. A part that is hidden inside the model can have any colour.
    'unknown' lists parts for which there is no data, e.g. custom parts.
    """
    m = Model.load(path)
    pairs = Counter((norm_ref(f[3]), f[0]) for f in m.flat(m.sub(submodel)))
    missing, unknown = color_problems(pairs)
    return {"total_parts": sum(pairs.values()), "unavailable_parts": sum(r["quantity"] for r in missing),
            "unavailable": missing, "unknown": unknown}


@tool
def export_parts_list(path: str, destination: str, condition: Literal["any", "new", "used"] = "any", submodel: str = "",
                      overwrite: bool = False) -> dict:
    """Write the model's parts list to a file for ordering the bricks.

    destination ending in .xml - a BrickLink wanted list: on bricklink.com, Wanted List > Upload > "Upload BrickLink XML
                                 format", paste the contents of the file. 'condition' applies to this format only.
    destination ending in .csv - a parts list for Rebrickable (Part, Color, Quantity).
    Nothing is uploaded or ordered. 'not_exported' lists parts that the shop's catalogue has no number or colour for,
    e.g. custom parts; tell the user about them.
    """
    dst = Path(destination).expanduser()
    shop = {".xml": "bricklink", ".csv": "rebrickable"}.get(dst.suffix.lower())
    if shop is None:
        raise ValueError("destination must end in .xml (BrickLink) or .csv (Rebrickable)")
    if shop == "rebrickable" and condition != "any":
        raise ValueError("condition is only possible in a BrickLink list (.xml)")
    if dst.exists() and not overwrite:
        raise FileExistsError(f"{dst} already exists. Pass overwrite=true to replace it.")
    items: Counter = Counter()
    skipped = []
    for row in get_parts_list(path, submodel):
        number, code, problem = _shop_ids(row["part"], row["color"], shop)
        if problem:
            skipped.append({**{k: row[k] for k in ("part", "description", "color_name", "quantity")}, "reason": problem})
        else:
            items[number, int(code)] += row["quantity"]  # several LDraw parts can be one part in the shop
    if not items:
        raise ValueError("There are no parts to export" + (f"; not exported: {skipped[:10]}" if skipped else ""))
    rows = sorted(items.items())
    if shop == "bricklink":
        wanted = {"any": "", "new": "<CONDITION>N</CONDITION>", "used": "<CONDITION>U</CONDITION>"}[condition]
        # BrickLink does not accept an XML declaration
        lines = ["<INVENTORY>", *(f"<ITEM><ITEMTYPE>P</ITEMTYPE><ITEMID>{html.escape(number)}</ITEMID><COLOR>{code}</COLOR>"
                                  f"<MINQTY>{n}</MINQTY>{wanted}</ITEM>" for (number, code), n in rows), "</INVENTORY>"]
    else:
        lines = ["Part,Color,Quantity", *(f"{number},{code},{n}" for (number, code), n in rows)]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return {"path": str(dst), "format": shop, "lots": len(rows), "total_parts": sum(items.values()),
            "not_exported_parts": sum(s["quantity"] for s in skipped), "not_exported": skipped}


MAX_VIEWS = 6


@tool
def render_model(path: str, azimuth: float = 35, elevation: float = 25, width: int = 900, height: int = 700,
                 submodel: str = "", highlight_ids: list[int] | None = None,
                 views: list[list[float]] | None = None) -> Image:
    """Render a picture of the model, with outlines around every part, so you can see what it looks like.

    azimuth rotates the camera around the vertical axis (0 = front, looking along +Z; 90 = from the +X side;
    180 = back); elevation is degrees above the horizon (90 = top-down, negative = from below).
    views renders up to 6 [azimuth, elevation] pairs into one picture instead, e.g. [[0, 8], [35, 25], [90, 8], [180, 8]]
    for front, three-quarter, side and back; the picture is at most width x height for each view and 2000 on a side.
    highlight_ids paints the given top-level placement ids bright magenta.
    A red caption lists parts that could not be drawn because Studio's library has no geometry for them.
    """
    m = Model.load(path)
    sub = m.sub(submodel) if submodel else None
    if views is None:
        views = [[azimuth, elevation]]
    if not 1 <= len(views) <= MAX_VIEWS or any(len(v) != 2 or not np.isfinite(v).all() for v in views):
        raise ValueError(f"views must be 1 to {MAX_VIEWS} [azimuth, elevation] pairs")
    columns = min(len(views), 2 if len(views) == 4 else 3)
    rows = (len(views) + columns - 1) // columns
    width, height = max(64, min(width, 2000 // columns)), max(64, min(height, 2000 // rows))
    missing = missing_geometry(m, sub)
    caption = "\n".join(["NOT DRAWN (no geometry):", *(f"{n} x {ref}" for ref, n in missing.items())]) if missing else ""
    return Image(data=png(render_views(m, [tuple(v) for v in views], width, height, sub, highlight_ids, caption, columns)),
                 format="png")


@tool
def check_collisions(path: str, submodel: str = "", tolerance: float = COLLISION_TOLERANCE, limit: int = 50) -> dict:
    """Find parts that occupy the same space, tested on their real shapes including studs, in any orientation.

    Lists the deepest overlaps first, with the approximate depth and a point ('at') where the parts meet.
    Overlaps up to 'tolerance' LDU are ignored, as parts that fit together tightly often overlap by a hair.
    Hollow, sloped and rotated parts are handled, so a reported pair is nearly always a mistake. Exceptions are
    parts that sit inside another by design: pistons, springs, electric parts, animal heads. Minifigure parts,
    tyres, hinges and turntables may overlap each other by up to 4 LDU for the same reason.
    'id' values are top-level placement ids in the chosen (sub)model.
    'missing_geometry' lists parts that could not be checked because Studio's library has no geometry for them.
    """
    m = Model.load(path)
    sub = m.sub(submodel)
    if not 0 <= tolerance < math.inf:
        raise ValueError("tolerance must be 0 or more")
    geo = geo_for(m)
    parts = [f for f in m.flat(sub) if geo.bounds(f[3]) is not None]
    hits = sorted(collisions(geo, [p[1:4] for p in parts], tolerance), key=lambda h: -h[2])

    def name(i: int) -> dict:
        return {"id": parts[i][4], "part": parts[i][3]}

    missing = missing_geometry(m, sub)
    return {"checked": len(parts), "overlap_count": len(hits),
            "overlaps": [{"a": name(i), "b": name(j), "depth_ldu": round(depth, 1), "at": [round(float(v), 1) for v in at]}
                         for i, j, depth, at in hits[:max(1, limit)]],
            **({"missing_geometry": missing} if missing else {})}


@tool
def check_connections(path: str, submodel: str = "", limit: int = 30) -> dict:
    """Check that the model holds together: finds parts and groups of parts that no stud attaches to the rest.

    Studs are tested against the real shape of the part they plug into. Each entry of 'loose_groups' is a set of
    parts that is not attached to the largest group: status 'floating' means nothing even touches it (surely wrong);
    'touching' means it is next to the parts in 'near' but no stud holds it. That is a mistake too, unless it is a
    connection this check does not know (e.g. a bar in a hollow stud).
    'assumed_links' counts clips, pins, axles, ball joints, hinges, wheels, windows and minifigure parts, which are
    taken for granted when the parts meet there.
    'blocked_studs' lists studs that run into the wall of another part instead of its opening.
    Ids are top-level placement ids in the chosen (sub)model; pass them to render_model(highlight_ids=...).
    Run check_collisions as well: overlapping parts can count as connected.
    """
    m = Model.load(path)
    sub = m.sub(submodel)
    con = Connections(m, sub)
    limit = max(1, limit)

    def name(i: int) -> dict:
        _, pos, _, ref, pid = con.parts[i]
        return {"id": pid, "part": ref, "pos": [round(float(v), 1) for v in pos]}

    groups = con.groups()
    loose = []
    for g in groups[1:]:
        near = con.neighbours(g)
        loose.append({"status": "touching" if near else "floating", "size": len(g),
                      "parts": [name(i) for i in g[:10]], "near": [name(i) for i in near[:4]]})
    loose.sort(key=lambda g: g["status"] != "floating")
    missing = missing_geometry(m, sub)
    return {"checked": len(con.parts), "connected": len(groups) <= 1, "main_group_size": len(groups[0]) if groups else 0,
            "loose_group_count": len(loose), "loose_groups": loose[:limit],
            "assumed_links": len(con.joint_links),
            "blocked_stud_count": len(con.blocked),
            "blocked_studs": [{"stud_of": name(i), "runs_into": name(j)} for i, j in con.blocked[:limit]],
            **({"missing_geometry": missing} if missing else {})}


# --------------------------------------------------------------------------
# Tools: design knowledge
# --------------------------------------------------------------------------
@tool
def get_design_guide(topic: str = "helmets", section: int = 0) -> str:
    """How to design LEGO display models the way official sets are built. Read this before building.

    topic   - "helmets": helmets, masks, cowls, heads and small busts of any character
              "brickheadz": small blocky BrickHeadz-style figures with a cube for a head, alone or in groups
              "general": scripted building, SNOT coordinates, part geometry, sculpting lessons
    section - 0 for the whole guide, or the number of one section
    """
    files = {"helmets": "references/helmet-guide.md", "brickheadz": "references/brickheadz-guide.md",
             "general": "SKILL.md"}
    if topic not in files:
        raise ValueError(f"Unknown topic {topic!r}; use one of {sorted(files)}")
    text = (SKILL_DIR / files[topic]).read_text(encoding="utf-8").replace("<skill>", SKILL_DIR.as_posix())
    if section:
        parts = re.split(r"(?m)^(?=## \d+\.? )", text)
        hit = [p for p in parts if re.match(rf"## {section}\.? ", p)]
        if not hit:
            raise ValueError(f"No section {section}; the guide has {len(parts) - 1}")
        text = hit[0]
    return f"(files named here are in {SKILL_DIR.as_posix()})\n\n{text}"


# --------------------------------------------------------------------------
# Tools: creating and editing
# --------------------------------------------------------------------------
@tool
def create_model(path: str, name: str = "", author: str = "", overwrite: bool = False) -> dict:
    """Create a new, empty Studio model. 'path' should end in .io (or .ldr for plain LDraw)."""
    p = Path(path).expanduser()
    if p.suffix.lower() not in (".io", ".ldr", ".mpd"):
        p = p.with_name(p.name + ".io")  # not with_suffix: "Falcon v1.2" would become "Falcon v1.io"
    if p.exists() and not overwrite:
        raise FileExistsError(f"{p} already exists. Pass overwrite=true to replace it.")
    p.parent.mkdir(parents=True, exist_ok=True)
    m = Model(p)
    title = name or p.stem
    m.subs.append(Sub(p.name, new_sub_header(title, title, author)))
    m.save(keep_entries=False)
    return {"path": str(p), "name": title}


def _is_step(line: str) -> bool:
    return line.split()[:2] == ["0", "STEP"]


def _insert(sub: Sub, lines: list[str], step: int | None, new_step: bool) -> int:
    """Insert placement lines as described in add_parts; returns the line number of the first."""
    if step is not None and new_step:
        raise ValueError("Give either step or new_step, not both")
    ps = sub.placements()
    if step is not None:
        ps = [p for p in ps if p.step == step]
        if not ps:
            raise ValueError(f"Step {step} has no parts; the model has {sub.step_count()} steps")
        at = ps[-1].line + 1
        sub.lines[at:at] = lines
        return at
    # Studio starts the first step with a STEP line too; never leave a step empty
    in_step = any(_is_step(ln) for ln in sub.lines[ps[-1].line + 1 if ps else 0:])
    if not in_step and (new_step or not ps):
        sub.lines.append("0 STEP")
    sub.lines.extend(lines)
    return len(sub.lines) - len(lines)


def _added(sub: Sub, at: int, count: int) -> list[Placement]:
    return [p for p in sub.placements() if at <= p.line < at + count]


@tool
def add_parts(path: str, parts: list[PartSpec], submodel: str = "", step: int | None = None,
              new_step: bool = False) -> dict:
    """Add parts to a model at raw coordinates. To build on other parts, use place_parts instead.

    Parts go at the end of the model, at the end of building step 'step', or into a fresh step when
    new_step is true. Returns the ids given to the new placements; with 'step', the ids of all
    placements in later steps shift up.
    """
    specs = [PartSpec.model_validate(p) for p in parts]  # plain dicts when called from Python
    m = Model.load(path)
    sub = m.sub(submodel)
    lines = []
    for spec in specs:
        ref = check_ref(m, spec.part, sub)
        default = 71 if m.sub_by_ref(ref) is None else 16
        color = valid_color(default if spec.color is None else spec.color)
        lines.append(fmt_line(color, spec.position(), spec.rotation(), ref))
    at = _insert(sub, lines, step, new_step)
    m.save()
    new = _added(sub, at, len(lines))
    return {"added": len(lines), "ids": [p.id for p in new], "step": new[0].step if new else None,
            "warnings": color_warnings(p for p in new if m.sub_by_ref(p.ref) is None), "total_parts": m.total_parts()}


Direction = Literal["up", "down", "front", "back", "left", "right"]


class PlaceSpec(BaseModel):
    """A part to put onto the studs of another part, or on the ground."""
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    part: str = Field(description='LDraw id (e.g. "3001") or BrickLink number; not a submodel')
    color: int | str = Field(71, description="LDraw colour code or colour name")
    on: int | None = Field(None, description="Id of the placement (a part or a submodel) whose studs to build on")
    on_new: int | None = Field(None, description="Instead of on: build on an earlier part of this call, 1 = the first")
    at: Annotated[list[FiniteFloat], Field(min_length=2, max_length=2)] = Field(
        [0, 0], description="[column, row] of the stud under the first corner of the part. [0, 0] is the left front stud "
                            "(on a vertical side: left bottom, or front bottom on the left and right sides). May be "
                            "negative to overhang, or end in .5 for jumpers. Without on: studs from the origin")
    facing: Direction | None = Field(
        None, description="Where the part's front points: the low end of a slope, the side studs of a SNOT brick. Long "
                          "parts run across it: left-right when facing front or back, front-back when facing left or "
                          "right. Default front; down on vertical sides")
    side: Direction | None = Field(None, description="Which studs of the other part to use; default up, or the only side")
    level: FiniteFloat = Field(0, description="Plates above the studs' surface, e.g. to bridge from another part")

    @model_validator(mode="before")
    @classmethod
    def _drop_nulls(cls, data):
        return {k: v for k, v in data.items() if v is not None} if isinstance(data, dict) else data

    @model_validator(mode="after")
    def _check(self):
        if self.on is not None and self.on_new is not None:
            raise ValueError("give either on or on_new, not both")
        if self.side is not None and self.on is None and self.on_new is None:
            raise ValueError("side needs on or on_new")
        return self


def _new_parts_report(m: Model, sub: Sub, new: list[Placement]) -> dict:
    """What was placed, what holds it and what looks wrong."""
    ids = {p.id for p in new}
    con = Connections(m, sub, ids)
    geo = geo_for(m)
    owner = [p[4] for p in con.parts]
    held: dict[int, set[int]] = {i: set() for i in ids}
    for i, j in con.stud_links + con.joint_links:
        if owner[i] != owner[j]:
            held.get(owner[i], set()).add(owner[j])
            held.get(owner[j], set()).add(owner[i])
    warnings = [f"{owner[j]}: a stud of {owner[i]} runs into its wall" for i, j in con.blocked]
    ground = con.hi[:, 1].max(initial=-np.inf) - 0.5
    standing = {owner[k] for k in np.nonzero(con.hi[:, 1] > ground)[0]}  # the lowest parts need nothing to hold them
    alone = [i for i in sorted(ids) if not held[i] and i not in standing]
    if alone:
        warnings.append(f"not attached to anything: {alone}")
    hits = collisions(geo, [p[1:4] for p in con.parts], focus={k for k, o in enumerate(owner) if o in ids})
    overlaps = {tuple(sorted((owner[i], owner[j]))) for i, j, _, _ in hits if owner[i] != owner[j]}
    if overlaps:
        warnings.append("overlapping parts: " + ", ".join(f"{a} and {b}" for a, b in sorted(overlaps)[:20]))
    warnings += color_warnings(new)
    placed = [{**{k: v for k, v in p.as_dict().items() if k in ("id", "part", "pos", "rot")},
               "attached_to": sorted(held[p.id])} for p in new]
    return {"ids": [p.id for p in new], "step": new[0].step if new else None, "placements": placed[:100],
            "warnings": warnings, "total_parts": m.total_parts()}


@tool
def place_parts(path: str, parts: list[PlaceSpec], submodel: str = "", step: int | None = None,
                new_step: bool = False) -> dict:
    """Put parts onto the studs of other parts; positions and rotations are computed from the real part shapes.

    Name the part to build on ('on', or 'on_new' for one placed earlier in the same call) and the stud ('at') that the
    part's first corner covers. Without 'on' the part stands on the ground (y = 0), with 'at' in studs from the origin.
    Example, two bricks in running bond with a slope on top that is low at the front:
    [{"part": "3001"}, {"part": "3001", "on_new": 1, "at": [2, 0]}, {"part": "3039", "on_new": 2, "facing": "front"}]
    Studs on the side of a part work the same way: {"part": "3024", "on": 7, "side": "front"}.
    Returns the new placements, the ids each one is attached to, and warnings about parts that nothing holds, studs
    that run into a wall, overlaps and parts that do not exist in their colour. step and new_step work as in add_parts.
    """
    specs = [PlaceSpec.model_validate(p) for p in parts]
    m = Model.load(path)
    sub = m.sub(submodel)
    geo = geo_for(m)
    scratch = Sub(sub.name, list(sub.lines))  # new parts are appended here, so that later ones can build on them
    count = len(sub.placements())
    lines: list[str] = []
    for n, spec in enumerate(specs, 1):
        try:
            if m.sub_by_ref(spec.part) is not None:
                raise ValueError(f"{spec.part!r} is a submodel; use add_parts to place it")
            ref = check_ref(m, spec.part, sub)
            surface = GROUND
            if spec.on is not None:
                _select(sub, [spec.on])
                surface = stud_surface(m, scratch, spec.on, spec.side)
            elif spec.on_new is not None:
                if not 1 <= spec.on_new < n:
                    raise ValueError(f"on_new must be the number of an earlier part, 1 to {n - 1}")
                surface = stud_surface(m, scratch, count + spec.on_new, spec.side)
            pos, rot = place_on(surface, underside(geo, ref), *spec.at, spec.facing, spec.level)
            lines.append(fmt_line(valid_color(spec.color), pos, rot, ref))
            scratch.lines.append(lines[-1])
        except ValueError as e:
            raise ValueError(f"parts[{n}] ({spec.part}): {e}") from e
    at = _insert(sub, lines, step, new_step)
    m.save()
    return _new_parts_report(m, sub, _added(sub, at, len(lines)))


@tool
def copy_parts(path: str, ids: list[int], count: int = 1, move: list[float] | None = None,
               rotate: list[float] | None = None, pivot: list[float] | None = None, submodel: str = "",
               new_step: bool = False) -> dict:
    """Repeat placements in a row or a circle: each copy is moved and rotated once more than the one before.

    count  - number of copies to add
    move   - [dx, dy, dz] between copies, in LDU (20 per stud, 8 per plate, 24 per brick; -y is up)
    rotate - [rx, ry, rz] degrees between copies, about 'pivot' (default [0, 0, 0]); e.g. [0, 90, 0] with count 3
             repeats something on all four sides
    Returns the same report as place_parts.
    """
    if not 1 <= count <= 500:
        raise ValueError("count must be 1 to 500")
    if not move and not rotate:
        raise ValueError("Give move and/or rotate, or the copies would all be in the same place")
    if pivot and not rotate:
        raise ValueError("pivot only has a meaning together with rotate")
    m = Model.load(path)
    sub = m.sub(submodel)
    shift = vec3("move", move) if move else np.zeros(3)
    centre = vec3("pivot", pivot) if pivot else np.zeros(3)
    turn = rot_xyz(*vec3("rotate", rotate)) if rotate else np.eye(3)
    current = [(p, np.array(p.pos, dtype=float), p.rot) for p in sorted(_select(sub, ids), key=lambda p: p.line)]
    lines = []
    for _ in range(count):
        current = [(p, turn @ (pos - centre) + centre + shift, turn @ rot) for p, pos, rot in current]
        lines += [fmt_line(p.color, pos, rot, p.ref) for p, pos, rot in current]
    at = _insert(sub, lines, None, new_step)
    m.save()
    return _new_parts_report(m, sub, _added(sub, at, len(lines)))


@tool
def mirror_parts(path: str, ids: list[int], axis: Literal["x", "z"] = "x", at: float = 0, submodel: str = "",
                 new_step: bool = False) -> dict:
    """Add the mirror image of placements on the other side of a vertical plane.

    axis "x" mirrors left-right about the plane x = at, "z" front-back about z = at (LDU). Parts that are not
    symmetric are replaced by their left/right counterpart. Parts whose image is already there (those in the
    middle) are skipped. Fails without changing anything if a part has no mirror image, e.g. printed ones.
    Returns the same report as place_parts, and the skipped ids.
    """
    if not math.isfinite(at):
        raise ValueError("at must be a finite number")
    m = Model.load(path)
    sub = m.sub(submodel)
    geo = geo_for(m)
    k = {"x": 0, "z": 2}[axis]
    world = np.eye(3)
    world[k, k] = -1
    offset = np.zeros(3)
    offset[k] = 2 * at

    def spot(ref, pos, rot):
        """Identifies a part by what it looks like in place: a symmetric part can be turned without a difference."""
        box = world_aabb(geo, ref, pos, rot, True)
        return (norm_ref(ref), *(np.round(np.concatenate(box)) + 0.0)) if box is not None else None

    taken = {spot(p.ref, p.pos, p.rot) for p in sub.placements() if m.sub_by_ref(p.ref) is None}
    lines, skipped, impossible = [], [], []
    for p in sorted(_select(sub, ids), key=lambda p: p.line):
        image = mirror_image(geo, p.ref) if m.sub_by_ref(p.ref) is None else None
        if image is None:
            impossible.append(f"{p.id} ({p.ref})")
            continue
        rot = world @ p.rot @ image.flip
        pos = world @ (np.array(p.pos) + p.rot @ image.centre) + offset - rot @ image.centre2
        if spot(image.ref, pos, rot) in taken:
            skipped.append(p.id)
        else:
            lines.append(fmt_line(p.color, np.round(pos, 4) + 0.0, np.round(rot, 6) + 0.0, image.ref))
    if impossible:
        raise ValueError(f"No mirror image exists for {', '.join(impossible)}; leave them out and place them by hand"
                         " (mirror the contents of a submodel inside it)")
    if not lines:
        return {"ids": [], "step": None, "placements": [], "warnings": [], "total_parts": m.total_parts(), "skipped": skipped}
    at_line = _insert(sub, lines, None, new_step)
    m.save()
    return {**_new_parts_report(m, sub, _added(sub, at_line, len(lines))), "skipped": skipped}


def _select(sub: Sub, ids: list[int]) -> list[Placement]:
    ids = list(dict.fromkeys(ids))  # a repeated id must not be edited, copied or deleted twice
    ps = {p.id: p for p in sub.placements()}
    missing = [i for i in ids if i not in ps]
    if missing:
        raise ValueError(f"No placement with id {missing} (valid ids: 1..{len(ps)})")
    return [ps[i] for i in ids]


@tool
def remove_parts(path: str, ids: list[int], submodel: str = "") -> dict:
    """Delete placements by id. Ids of the remaining placements shift down afterwards, so list again."""
    m = Model.load(path)
    sub = m.sub(submodel)
    for p in sorted(_select(sub, ids), key=lambda p: -p.line):
        del sub.lines[p.line]
    m.save()
    return {"removed": len(set(ids)), "total_parts": m.total_parts()}


@tool
def update_parts(path: str, ids: list[int], submodel: str = "", color: int | str | None = None,
                 part: str | None = None, move: list[float] | None = None,
                 position: list[float] | None = None, rotate: list[float] | None = None,
                 pivot: list[float] | None = None, set_rotation: list[float] | None = None) -> dict:
    """Change existing placements (selected by id). Any combination of:

      color        - recolour (LDraw code or name)
      part         - swap for another part id
      move         - [dx, dy, dz] translate by an offset in LDU
      position     - [x, y, z] set an absolute position (one part only; use move for a group)
      rotate       - [rx, ry, rz] degrees; rotates the selected parts together about 'pivot'
                     (default: the centre of their origins), like rotating a selection in Studio
      set_rotation - [rx, ry, rz] degrees; replace each part's orientation outright
    """
    m = Model.load(path)
    sub = m.sub(submodel)
    sel = _select(sub, ids)
    code = valid_color(color) if color is not None else None
    ref = check_ref(m, part, sub) if part else None
    if position and len(sel) > 1:
        raise ValueError("position would put all selected parts on the same spot; use move, or update them one by one")
    if pivot and not rotate:
        raise ValueError("pivot only has a meaning together with rotate")
    R = rot_xyz(*vec3("rotate", rotate)) if rotate else None
    if R is not None:
        piv = vec3("pivot", pivot) if pivot else np.mean([p.pos for p in sel], axis=0)
    for p in sel:
        pos = np.array(p.pos, dtype=float)
        rot = p.rot
        if set_rotation:
            rot = rot_xyz(*vec3("set_rotation", set_rotation))
        if R is not None:
            pos = R @ (pos - piv) + piv
            rot = R @ rot
        if position:
            pos = vec3("position", position)
        if move:
            pos = pos + vec3("move", move)
        sub.lines[p.line] = fmt_line(code if code is not None else p.color, pos.tolist(), rot, ref or p.ref)
    m.save()
    after = {p.id: p for p in sub.placements()}
    changed = [after[p.id] for p in sel] if code is not None or ref else []
    return {"updated": len(sel), "placements": [after[i].as_dict() for i in ids[:50]],
            "warnings": color_warnings(p for p in changed if m.sub_by_ref(p.ref) is None)}


@tool
def create_submodel(path: str, name: str, from_ids: list[int] | None = None) -> dict:
    """Create a submodel (a reusable group, like Studio's 'Create into Submodel').

    With from_ids, those placements of the main model are moved into the new submodel and replaced by a
    single instance of it at the same place (ids after it shift). The submodel's origin is the origin of its
    first part, so it stays on the stud grid. Without, an empty submodel is created; fill it with
    add_parts(submodel=name) and place it with add_parts(parts=[{"part": name, ...}]).
    """
    m = Model.load(path)
    if m.sub_by_ref(name) is not None:
        raise ValueError(f"A submodel named {name!r} already exists")
    new = Sub(name, new_sub_header(name, name))
    result: dict[str, Any] = {"submodel": name}
    if from_ids:
        main = m.subs[0]
        sel = sorted(_select(main, from_ids), key=lambda p: p.line)
        origin = np.array(sel[0].pos)
        for p in sel:
            new.lines.append(fmt_line(p.color, (np.array(p.pos) - origin).tolist(), p.rot, p.ref))
        first = sel[0].line
        main.lines[first] = fmt_line(16, origin.tolist(), np.eye(3), name.lower())
        for p in sorted(sel, key=lambda p: -p.line):
            if p.line != first:
                del main.lines[p.line]
        result["moved"] = len(sel)
    m.subs.append(new)
    m.save()
    return result


@tool
def add_step(path: str, after_id: int, submodel: str = "") -> dict:
    """Start a new building step right after the given placement id (splits the step it is in)."""
    m = Model.load(path)
    sub = m.sub(submodel)
    p = _select(sub, [after_id])[0]
    sub.lines.insert(p.line + 1, "0 STEP")
    m.save()
    return {"steps": sub.step_count()}


# --------------------------------------------------------------------------
# Versions
# --------------------------------------------------------------------------
def _differences(old: Sub, new: Sub) -> dict[str, list]:
    """What was done to the placements of a (sub)model. Entries are placements, or (old, new) pairs."""
    def key(p):
        return norm_ref(p.ref), p.color, *(np.round(p.pos, 2) + 0.0), *(np.round(p.rot, 3) + 0.0).flat

    def take_pairs(group):
        """Pair up what is left on both sides by group(placement): in file order, or the nearest if some have no pair."""
        groups: dict[Any, tuple[list, list]] = {}
        for k, side in enumerate((left, right)):
            for p in side:
                groups.setdefault(group(p), ([], []))[k].append(p)
        pairs = []
        for ps, qs in groups.values():
            if len(ps) != len(qs) and ps and qs:
                far = np.linalg.norm(np.array([p.pos for p in ps])[:, None] - np.array([q.pos for q in qs]), axis=2)
                chosen: list[tuple[int, int]] = []
                for i, j in zip(*np.unravel_index(np.argsort(far, axis=None, kind="stable"), far.shape)):
                    if len(chosen) == min(far.shape):
                        break
                    if np.isfinite(far[i, j]):
                        chosen.append((i, j))
                        far[i], far[:, j] = np.inf, np.inf
                ps, qs = [ps[i] for i, _ in chosen], [qs[j] for _, j in chosen]
            pairs += zip(ps, qs)
        pairs.sort(key=lambda pair: pair[1].id)
        used = {id(p) for pair in pairs for p in pair}
        left[:], right[:] = ([p for p in side if id(p) not in used] for side in (left, right))
        return pairs

    left, right = old.placements(), new.placements()
    same = take_pairs(key)
    out = {
        "recolored": take_pairs(lambda p: (key(p)[0], key(p)[2:])),
        "replaced": take_pairs(lambda p: key(p)[2:]),
        "moved": take_pairs(lambda p: key(p)[:2]),
        "other_step": [(p, q) for p, q in same if p.step != q.step],
    }
    return {"added": right, "removed": left, **out}


def compare(old: Model, new: Model, limit: int = 30) -> dict:
    """The report of compare_models."""
    def describe(kind, entry):
        if kind in ("added", "removed"):
            d = entry.as_dict()
            return {k: d[k] for k in ("id", "part", "color_name", "pos")}
        p, q = (e.as_dict() for e in entry)
        d = {"id": q["id"], "old_id": p["id"], "part": q["part"]}
        if kind == "moved":
            d.update({"from": p["pos"], "to": q["pos"]})
            if not np.allclose(entry[0].rot, entry[1].rot, atol=1e-3):
                d["rotated"] = True
        else:
            field = {"recolored": "color_name", "replaced": "part", "other_step": "step"}[kind]
            d.update({"from": p[field], "to": q[field]})
        return d

    # the main model may have another name; submodels are told apart by theirs
    pairs = [(old.subs[0], new.subs[0])] + [(s, t) for s in old.subs[1:] for t in new.subs[1:] if s.name.lower() == t.name.lower()]
    paired = {id(s) for pair in pairs for s in pair}
    counts: dict[str, int] = {}
    changes = []
    for n, (s, t) in enumerate(pairs):
        found = {k: v for k, v in _differences(s, t).items() if v}
        for k, v in found.items():
            counts[k] = counts.get(k, 0) + len(v)
        if found:
            changes.append({"submodel": t.name if n else "", **{k: [describe(k, e) for e in v[:limit]] for k, v in found.items()}})
    result = {"counts": counts, "changes": changes}
    for name, one, other in (("submodels_added", new, old), ("submodels_removed", old, new)):
        names = [s.name for s in one.subs[1:] if id(s) not in paired]
        if names:
            result[name] = names
    return {"same_parts": not counts and len(result) == 2, **result,
            "total_parts": {"old": old.total_parts(), "new": new.total_parts()}}


def summary(report: dict) -> str:
    texts = [f"{n} {kind.replace('other_step', 'in another step')}" for kind, n in report["counts"].items()]
    texts += [f"{len(report[k])} {k.replace('_', ' ')}" for k in ("submodels_added", "submodels_removed") if k in report]
    return ", ".join(texts) or "no part changed"


def _history(path: str) -> tuple[History, Model]:
    m = Model.load(path)  # also checks that the file exists
    return History(m.path), m


def _went_to(history: History, before: Model, version: int) -> dict:
    go_to(history, version)
    now = Model.load(str(history.path))
    return {"version": version, "changes": summary(compare(before, now)), "total_parts": now.total_parts()}


@tool
def undo(path: str, steps: int = 1) -> dict:
    """Take back the latest edits of a model. redo brings them back.

    Stops at a version that was saved outside this server, e.g. by the user in Studio. Placement ids are those of
    the earlier version again. 'changes' says what going back did, e.g. "2 removed" after undoing add_parts.
    """
    if steps < 1:
        raise ValueError("steps must be at least 1")
    history, m = _history(path)
    history.sync()
    undone = [history.current, *history.earlier(steps)]
    actions = [history.versions[n]["action"] for n in undone[:-1]]
    return {"undone": actions, **_went_to(history, m, undone[-1])}


@tool
def redo(path: str, steps: int = 1) -> dict:
    """Bring back edits that undo has taken back. Not possible any more once the model has been edited after the undo;
    use restore_version then."""
    if steps < 1:
        raise ValueError("steps must be at least 1")
    history, m = _history(path)
    history.sync()
    versions = history.later(steps)
    return {"redone": [history.versions[n]["action"] for n in versions], **_went_to(history, m, versions[-1])}


@tool
def list_versions(path: str, limit: int = 15) -> dict:
    """List the kept versions of a model, newest first: what made each one, when, and what changed in it.

    'made_from' is the version that was edited; 'file' can be passed to any tool that reads a model, such as
    render_model or list_placements. Up to 50 versions are kept in the folder <model>.history.
    """
    history, _ = _history(path)
    versions = sorted(history.versions, reverse=True)
    loaded: dict[int, Model] = {}

    def load(n):
        if n not in loaded:
            loaded[n] = Model.load(str(history.file(n)))
        return loaded[n]

    rows = []
    for n in versions[:max(1, limit)]:
        v = history.versions[n]
        row = {"version": n, "time": v["time"], "action": v["action"], "total_parts": load(n).total_parts()}
        if v["parent"] in history.versions:
            row.update(made_from=v["parent"], changes=summary(compare(load(v["parent"]), load(n))))
        rows.append({**row, "file": str(history.file(n))})
    return {"current": history.current, "changed_outside_since": history.changed_outside(),
            "version_count": len(versions), "versions": rows}


@tool
def restore_version(path: str, version: int) -> dict:
    """Make any kept version (see list_versions) the current model again. The present contents are kept as a version too."""
    history, m = _history(path)
    if version not in history.versions:
        raise ValueError(f"No version {version}; there are {sorted(history.versions)}")
    history.sync()
    if version not in history.versions:  # dropped just now to make room
        raise ValueError(f"Version {version} is no longer kept")
    return _went_to(history, m, version)


@tool
def compare_models(path: str, version: int | None = None, other: str = "", limit: int = 30) -> dict:
    """Show which parts were added, removed, moved, recolored, replaced or put into another step in a model.

    By default compares with the version before the latest change; if the user has saved the model in Studio since the
    server's last edit, that shows what the user changed. A part that was removed while the same one was added
    elsewhere counts as moved. 'version' compares with a certain version (see
    list_versions), 'other' with another model file instead. 'id' values are those in 'path', 'old_id' and the ids
    under 'removed' those in the older version. Pass new ids to render_model(highlight_ids=...) to see them.
    """
    if version is not None and other:
        raise ValueError("Give either version or other, not both")
    history, new = _history(path)
    if other:
        old, name = Model.load(other), {"compared_with": other}
    else:
        if version is None:
            version = history.current
            if version is not None and not history.changed_outside():
                version = history.versions[version]["parent"]
            if version not in history.versions:
                raise ValueError("No earlier version is kept; pass 'version' or 'other'")
        elif version not in history.versions:
            raise ValueError(f"No version {version}; there are {sorted(history.versions)}")
        old, name = Model.load(str(history.file(version))), {"compared_with": version}
    return {**name, **compare(old, new, max(1, limit))}


@tool
def convert_model(source: str, destination: str, overwrite: bool = False) -> dict:
    """Convert between Studio .io and LDraw .ldr/.mpd (e.g. import an LDraw file as a new .io, or export one)."""
    src = Model.load(source)
    dst = Path(destination).expanduser()
    if dst.suffix.lower() not in (".io", ".ldr", ".mpd"):
        raise ValueError("destination must end in .io, .ldr or .mpd")
    if dst.exists() and not overwrite:
        raise FileExistsError(f"{dst} already exists. Pass overwrite=true to replace it.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_io and dst.suffix.lower() == ".io":
        replace_file(dst, lambda tmp: shutil.copyfile(src.path, tmp))
        return {"path": str(dst), "total_parts": src.total_parts()}
    out = Model(dst)
    out.subs = src.subs
    if out.is_io:
        out.subs[0].name = dst.name
        if not any(ln.startswith("0 NumOfBricks:") for ln in out.subs[0].lines):
            n = next((i for i, ln in enumerate(out.subs[0].lines) if ln.split()[:1] == ["1"]), len(out.subs[0].lines))
            out.subs[0].lines.insert(n, "0 NumOfBricks:  0")
    out.save(keep_entries=False)
    note = "Custom parts stored inside the .io are not included in LDraw output." if src.custom and not out.is_io else ""
    return {"path": str(dst), "total_parts": out.total_parts(), **({"note": note} if note else {})}


@tool
def open_in_studio(path: str) -> dict:
    """Open a model in the BrickLink Studio application so the user can see and continue editing it."""
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(str(p))
    exe = STUDIO_DIR / "Studio.exe"
    if not exe.exists():
        raise FileNotFoundError(f"Studio.exe not found in {STUDIO_DIR}; set the STUDIO_DIR environment variable")
    subprocess.Popen([str(exe), str(p)], close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return {"opened": str(p), "note": "If the model is already open in Studio, reopen it there to see file changes."}


if __name__ == "__main__":
    mcp.run()
