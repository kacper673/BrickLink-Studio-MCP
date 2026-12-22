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
import io
import json
import math
import os
import shutil
import subprocess
import threading
import zipfile
from collections import Counter
from pathlib import Path
from typing import Annotated, Any, Callable

import numpy as np
from PIL import Image as PILImage, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

try:
    from mcp.server.mcpserver import Image, MCPServer  # mcp 2.x
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer, Image  # mcp 1.x
    from mcp.server.fastmcp.exceptions import ToolError

STUDIO_DIR = Path(os.environ.get("STUDIO_DIR", r"C:\Program Files\Studio 2.0"))
LDRAW_DIR = STUDIO_DIR / "ldraw"
DATA_DIR = STUDIO_DIR / "data"
IO_PASSWORD = b"soho0909"  # old Studio versions encrypt the zip with this
STALE_ENTRIES = {"model.ldr", "model2.ldr", "modelv2.ldr", "model.lxfml", ".info"}

mcp = MCPServer(
    "bricklink-studio",
    instructions=(
        "Create and edit BrickLink Studio LEGO models (.io files). "
        "Units are LDU: stud pitch 20, plate height 8, brick height 24; Y points DOWN "
        "(a brick stacked on top of another has a SMALLER y). A part's origin is usually "
        "the centre of its top face (studs stick up 4 LDU above it), so a 2x4 brick "
        "occupies y..y+24 below its origin. Use get_part_info to check a part's exact "
        "bounds before placing it, render_model to look at the result and "
        "check_collisions to catch overlaps. Placement ids are 1-based per submodel and follow "
        "the file order: remove_parts, create_submodel and add_parts(step=...) shift them, so "
        "re-list before further id-based edits."
    ),
)

# mcp 2.x runs tools in worker threads. Every edit is a load-modify-save of a whole file and the
# catalogue caches are filled lazily, so tools must run one at a time.
_tool_lock = threading.RLock()


def tool(fn: Callable) -> Callable:
    """Register an MCP tool that never runs at the same time as another one."""
    @functools.wraps(fn)
    def locked(*args, **kwargs):
        with _tool_lock:
            return fn(*args, **kwargs)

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
        cfg = LDRAW_DIR / "LDConfig.ldr"
        if cfg.exists():
            for ln in cfg.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                t = ln.split()
                if len(t) > 6 and t[1] == "!COLOUR" and "CODE" in t and "VALUE" in t:
                    try:
                        code_ = int(t[t.index("CODE") + 1])
                        h = t[t.index("VALUE") + 1].lstrip("#")
                        a = int(t[t.index("ALPHA") + 1]) if "ALPHA" in t else 255
                        _ldconfig[code_] = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
                    except (ValueError, IndexError):
                        pass
        for c in load_colors():
            h = c["rgb"].lstrip("#")
            if len(h) == 6 and c["ldraw_code"] not in _ldconfig:
                try:
                    a = int(float(c["alpha"] or 1) * 255)
                except ValueError:
                    a = 255
                _ldconfig[c["ldraw_code"]] = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
    if code >= 0x2000000:  # direct colour
        return ((code >> 16) & 255, (code >> 8) & 255, code & 255, 255)
    return _ldconfig.get(code, (128, 128, 128, 255))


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
                    zout.writestr("thumbnail.png", render_png(self, None, 35, 25, 512, 512))
                except Exception:
                    pass
            zout.writestr(".info", info)


MAX_BACKUPS = 10
_written: dict[Path, tuple[int, int]] = {}  # file -> (mtime, size) right after this process wrote it


def _stamp(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_mtime_ns, st.st_size


def back_up(path: Path) -> None:
    """Keep the current contents of a file that is about to be overwritten.

    <file>.prev is always the version before the latest write. A version this process did not write itself
    (the user's own work) is also kept as <file>.bak, .bak2, ...; .bak is never overwritten, the oldest of
    the others is reused once there are MAX_BACKUPS.
    """
    if not path.exists():
        return
    shutil.copy2(path, path.with_name(path.name + ".prev"))
    if _written.get(path.resolve()) == _stamp(path):
        return
    slots = [path.with_name(f"{path.name}.bak{n if n > 1 else ''}") for n in range(1, MAX_BACKUPS + 1)]
    used = [s for s in slots if s.exists()]
    if any(filecmp.cmp(path, s, shallow=False) for s in used):
        return
    free = [s for s in slots if s not in used]
    shutil.copy2(path, free[0] if free else min(slots[1:], key=lambda s: s.stat().st_mtime_ns))


def replace_file(path: Path, write: Callable[[Path], Any]) -> None:
    """Back up 'path', then replace it in one go with what write(tmp) produces."""
    tmp = path.with_name(f"{path.stem}.{os.getpid()}{path.suffix}.tmp")
    try:
        write(tmp)
        back_up(path)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    _written[path.resolve()] = _stamp(path)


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
EMPTY = (np.zeros((0, 3, 3), dtype=np.float32), np.zeros((0,), dtype=np.int64))


class Geo:
    """Flattens LDraw files into triangle soups. One instance per set of custom parts."""

    def __init__(self, model: Model | None = None):
        self.cache: dict[tuple[str, bool], tuple[np.ndarray, np.ndarray]] = {}
        self.custom_text: dict[str, str] = {}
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


def missing_geometry(model: Model, sub: Sub | None = None) -> dict[str, int]:
    """Parts without geometry in Studio's library (wrong id?) and how often each is used."""
    geo = geo_for(model)
    counts = Counter(f[3] for f in model.flat(sub))
    return {ref: n for ref, n in sorted(counts.items()) if geo.bounds(ref) is None}


def render_png(model: Model, sub: Sub | None, azimuth: float, elevation: float,
               width: int, height: int, highlight_ids: list[int] | None = None,
               max_triangles: int = 1_200_000, caption: str = "") -> bytes:
    geo = geo_for(model)
    flat = list(model.flat(sub))
    hl = set(highlight_ids or [])
    studs = True
    est = sum(len(geo.tris(ref, True)[0]) for *_, ref, _ in flat)
    if est > max_triangles:
        studs = False
    vs, cs = [], []
    for color, pos, rot, ref, pid in flat:
        v, c = geo.tris(ref, studs)
        if not len(v):
            continue
        vs.append(v @ np.asarray(rot, dtype=np.float32).T + np.asarray(pos, dtype=np.float32))
        c = np.where(c == 16, color, c)
        if hl:
            c = np.where(True, -1 if pid in hl else c, c)
        cs.append(c)
    ss = 2
    W, H = width * ss, height * ss
    img = PILImage.new("RGB", (W, H), (238, 240, 243))
    if vs:
        V = np.concatenate(vs)
        C = np.concatenate(cs)
        az, el = math.radians(azimuth), math.radians(elevation)
        # camera basis in LDraw space (Y down): look from front-right-above for positive angles
        fwd = np.array([-math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])
        right = np.array([math.cos(az), 0.0, math.sin(az)])
        up = np.cross(right, fwd)  # points to screen-up
        M = np.stack([right, -up, fwd]).astype(np.float32)  # rows: screen x, screen y(down), depth
        S = V @ M.T
        xy = S[:, :, :2]
        lo = xy.reshape(-1, 2).min(axis=0)
        hi = xy.reshape(-1, 2).max(axis=0)
        span = np.maximum(hi - lo, 1e-3)
        scale = min((W * 0.94) / span[0], (H * 0.94) / span[1])
        off = np.array([W, H]) / 2 - (lo + hi) / 2 * scale
        P = xy * scale + off
        # lighting from face normals
        n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
        ln_ = np.linalg.norm(n, axis=1)
        ok = ln_ > 1e-9
        n[ok] /= ln_[ok][:, None]
        light = np.array([0.35, -0.8, -0.5])
        light = light / np.linalg.norm(light)
        # two-sided: orient normal towards the camera first
        facing = n @ fwd
        n = np.where((facing > 0)[:, None], -n, n)
        shade = 0.55 + 0.45 * np.clip(n @ light, 0, 1) + 0.12 * np.clip(-(n @ fwd), 0, 1) - 0.06
        # drop degenerate / sub-pixel triangles
        a = np.abs((P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1])
                   - (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1])) * 0.5
        keep = ok & (a > 0.15)
        Q = np.concatenate([P, S[:, :, 2:3] * scale], axis=2)[keep]  # screen x, y, depth
        C, shade = C[keep], shade[keep]
        # Painter's algorithm mis-sorts large triangles, so split them until they are small.
        for _ in range(7):
            e = np.maximum.reduce([np.abs(Q[:, i, :2] - Q[:, (i + 1) % 3, :2]).max(axis=1) for i in range(3)])
            big = e > (22 if len(Q) < 150_000 else 90)
            if not big.any():
                break
            B = Q[big]
            m01, m12, m20 = (B[:, 0] + B[:, 1]) / 2, (B[:, 1] + B[:, 2]) / 2, (B[:, 2] + B[:, 0]) / 2
            kids = np.concatenate([np.stack([B[:, 0], m01, m20], 1), np.stack([m01, B[:, 1], m12], 1),
                                   np.stack([m20, m12, B[:, 2]], 1), np.stack([m01, m12, m20], 1)])
            Q = np.concatenate([Q[~big], kids])
            C = np.concatenate([C[~big], np.tile(C[big], 4)])
            shade = np.concatenate([shade[~big], np.tile(shade[big], 4)])
        P, depth = Q[:, :, :2], Q[:, :, 2].mean(axis=1)
        order = np.argsort(-depth)  # far to near (painter's algorithm)
        uniq = {int(c): (color_rgba(int(c)) if c != -1 else (255, 40, 200, 255)) for c in np.unique(C)}
        rgb = np.array([uniq[int(c)][:3] for c in C], dtype=np.float32) * shade[:, None]
        rgb = np.clip(rgb, 0, 255).astype(np.uint8)
        alpha = np.array([uniq[int(c)][3] for c in C])
        draw = ImageDraw.Draw(img, "RGBA")
        Pl = P.reshape(-1, 6).tolist()
        rl = rgb.tolist()
        al = alpha.tolist()
        for i in order.tolist():
            r = rl[i]
            draw.polygon(Pl[i], fill=(r[0], r[1], r[2], al[i]))
    img = img.resize((width, height), PILImage.LANCZOS)
    if caption:
        ImageDraw.Draw(img).text((6, 6), caption, fill=(200, 0, 0))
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
    """
    ref = resolve_part(part)
    load_parts()
    info: dict[str, Any] = {"part": ref}
    cat = _parts_by_ldraw.get(ref.lower())
    if cat:
        info.update(bricklink=cat["bl"], description=cat["description"])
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


@tool
def render_model(path: str, azimuth: float = 35, elevation: float = 25, width: int = 900, height: int = 700,
                 submodel: str = "", highlight_ids: list[int] | None = None) -> Image:
    """Render a picture of the model so you can see what it looks like.

    azimuth rotates the camera around the vertical axis (0 = front, looking along +Z; 90 = from the +X side;
    180 = back); elevation is degrees above the horizon (90 = top-down, negative = from below).
    highlight_ids paints the given top-level placement ids bright magenta.
    A red caption lists parts that could not be drawn because Studio's library has no geometry for them.
    """
    m = Model.load(path)
    width, height = max(64, min(width, 2000)), max(64, min(height, 2000))
    sub = m.sub(submodel) if submodel else None
    missing = missing_geometry(m, sub)
    caption = "\n".join(["NOT DRAWN (no geometry):", *(f"{n} x {ref}" for ref, n in missing.items())]) if missing else ""
    return Image(data=render_png(m, sub, azimuth, elevation, width, height, highlight_ids, caption=caption),
                 format="png")


@tool
def check_collisions(path: str, submodel: str = "", tolerance: float = 0.5, limit: int = 50) -> dict:
    """Heuristic overlap check: reports pairs of parts whose stud-less bounding boxes intersect.

    Boxes are axis-aligned, so hollow, sloped or rotated parts can give false positives; treat the result
    as a list of places to look at. 'id' values are top-level placement ids in the chosen (sub)model.
    'missing_geometry' lists parts that could not be checked because Studio's library has no geometry for them.
    """
    m = Model.load(path)
    geo = geo_for(m)
    items, los, his = [], [], []
    for color, pos, rot, ref, pid in m.flat(m.sub(submodel)):
        bb = world_aabb(geo, ref, pos, rot, False)
        if bb is None:
            continue
        items.append((pid, ref))
        los.append(bb[0] + tolerance)
        his.append(bb[1] - tolerance)
    missing = missing_geometry(m, m.sub(submodel))
    extra = {"missing_geometry": missing} if missing else {}
    if not items:
        return {"checked": 0, "overlap_count": 0, "overlaps": [], **extra}
    lo, hi = np.array(los), np.array(his)
    order = np.argsort(lo[:, 0])
    lo, hi = lo[order], hi[order]
    items = [items[i] for i in order]
    pairs = []
    total = 0
    for i in range(len(items)):
        j_end = np.searchsorted(lo[:, 0], hi[i, 0], side="left")
        if j_end <= i + 1:
            continue
        sl = slice(i + 1, j_end)
        hit = np.all((lo[sl] < hi[i]) & (hi[sl] > lo[i]), axis=1)
        for j in np.nonzero(hit)[0] + i + 1:
            total += 1
            if len(pairs) < limit:
                ov = np.minimum(hi[i], hi[j]) - np.maximum(lo[i], lo[j])
                pairs.append({"a": {"id": items[i][0], "part": items[i][1]},
                              "b": {"id": items[j][0], "part": items[j][1]},
                              "overlap_ldu": [round(float(v) + 2 * tolerance, 2) for v in ov]})
    return {"checked": len(items), "overlap_count": total, "overlaps": pairs, **extra}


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


@tool
def add_parts(path: str, parts: list[PartSpec], submodel: str = "", step: int | None = None,
              new_step: bool = False) -> dict:
    """Add parts to a model.

    Parts go at the end of the model, at the end of building step 'step', or into a fresh step when
    new_step is true. Returns the ids given to the new placements; with 'step', the ids of all
    placements in later steps shift up.
    """
    if step is not None and new_step:
        raise ValueError("Give either step or new_step, not both")
    specs = [PartSpec.model_validate(p) for p in parts]  # plain dicts when called from Python
    m = Model.load(path)
    sub = m.sub(submodel)
    lines = []
    for spec in specs:
        ref = check_ref(m, spec.part, sub)
        default = 71 if m.sub_by_ref(ref) is None else 16
        color = valid_color(default if spec.color is None else spec.color)
        lines.append(fmt_line(color, spec.position(), spec.rotation(), ref))
    ps = sub.placements()
    if step is not None:
        ps = [p for p in ps if p.step == step]
        if not ps:
            raise ValueError(f"Step {step} has no parts; the model has {sub.step_count()} steps")
        at = ps[-1].line + 1
        sub.lines[at:at] = lines
    else:
        # Studio starts the first step with a STEP line too; never leave a step empty
        in_step = any(_is_step(ln) for ln in sub.lines[ps[-1].line + 1 if ps else 0:])
        if not in_step and (new_step or not ps):
            sub.lines.append("0 STEP")
        sub.lines.extend(lines)
        at = len(sub.lines) - len(lines)
    m.save()
    new = [p for p in sub.placements() if at <= p.line < at + len(lines)]
    return {"added": len(lines), "ids": [p.id for p in new], "step": new[0].step if new else None,
            "total_parts": m.total_parts()}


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
    return {"updated": len(sel), "placements": [after[i].as_dict() for i in ids[:50]]}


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
