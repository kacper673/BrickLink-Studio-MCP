"""Regression tests for server.py, run against a tiny generated Studio folder."""
import asyncio
import functools
import io
import json
import math
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from PIL import Image

_studio = tempfile.TemporaryDirectory()
os.environ["STUDIO_DIR"] = _studio.name
os.environ["STUDIO_USER_DIR"] = str(Path(_studio.name) / "user")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _walls(x0, x1, z0, z1, y0, y1) -> str:
    """The four sides of a box, as LDraw lines."""
    c = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    return "".join(f"4 16 {a} {y0} {b} {c_} {y0} {d} {c_} {y1} {d} {a} {y1} {b}\n"
                   for (a, b), (c_, d) in zip(c, c[1:] + c[:1]))


def _rim(x0, x1, z0, z1, y, color=16) -> str:
    """A horizontal face."""
    return f"4 {color} {x0} {y} {z0} {x1} {y} {z0} {x1} {y} {z1} {x0} {y} {z1}\n"


IDENTITY = "1 0 0 0 1 0 0 0 1"
# a box that is open below, with walls 4 thick
CAP = (_walls(-10, 10, -10, 10, 0, 24) + _walls(-6, 6, -6, 6, 4, 24) + _rim(-10, 10, -10, 10, 0) + _rim(-6, 6, -6, 6, 4)
       + _rim(-10, 10, 6, 10, 24) + _rim(-10, 10, -10, -6, 24) + _rim(-10, -6, -6, 6, 24) + _rim(6, 10, -6, 6, 24))
GEOMETRY = {
    "p/stud.dat": "0 Stud\n" + "".join(
        "4 16 " + " ".join(f"{6 * math.cos(a):.4f} {y} {6 * math.sin(a):.4f}" for a, y in ((a, 0), (b, 0), (b, -4), (a, -4))) + "\n"
        for a, b in ((math.pi * i / 8, math.pi * (i + 1) / 8) for i in range(16))) + "".join(
        f"3 16 0 -4 0 {6 * math.cos(a):.4f} -4 {6 * math.sin(a):.4f} {6 * math.cos(b):.4f} -4 {6 * math.sin(b):.4f}\n"
        for a, b in ((math.pi * i / 8, math.pi * (i + 1) / 8) for i in range(16))),
    "LDConfig.ldr": "0 !COLOUR Trans_Red CODE 36 VALUE #FF0000 EDGE #000000 ALPHA 128\n",
    # a square facing the viewer, and one that leans: its top is near and its bottom far away
    "parts/card.dat": "0 Card\n4 16 -50 -50 0 50 -50 0 50 50 0 -50 50 0\n",
    "parts/ramp.dat": "0 Ramp\n4 16 -50 -50 -50 50 -50 -50 50 50 50 -50 50 50\n",
    "p/clip1.dat": "0 Clip\n" + _walls(-6, 6, -6, 6, 0, 8),
    # a 1 x 1 brick: hollow below, one stud
    "parts/cup.dat": f"0 Cup\n1 16 0 0 0 {IDENTITY} stud.dat\n" + CAP,
    # the same without a stud
    "parts/cap.dat": "0 Cap\n" + CAP,
    # a 1 x 2 brick
    "parts/duo.dat": "0 Duo\n" + "".join(f"1 16 {x} 0 0 {IDENTITY} stud.dat\n" + _walls(x - 6, x + 6, -6, 6, 4, 24)
                                         for x in (-10, 10)) + _walls(-20, 20, -10, 10, 0, 24) + _rim(-20, 20, 6, 10, 24),
    # a 1 x 1 brick with a second stud on its front
    "parts/side.dat": f"0 Side\n1 16 0 0 0 {IDENTITY} stud.dat\n1 16 0 10 -10 1 0 0 0 0 -1 0 1 0 stud.dat\n" + CAP,
    # a cap with a bump on the front, near one corner, and its mirror image; and a cap with a print like that
    "parts/nose_l.dat": "0 Nose Left\n" + CAP + _walls(-10, -5, -14, -10, 0, 8),
    "parts/nose_r.dat": "0 Nose Right\n" + CAP + _walls(5, 10, -14, -10, 0, 8),
    "parts/print.dat": "0 Print\n" + CAP + _rim(-10, -5, -10, 0, 0, 4),
    # two studs wide, a middle bar and one long wall: each stud is touched on two adjacent sides only
    "parts/bridge.dat": "0 Bridge\n" + _walls(-4, 4, -6, 6, 0, 8) + _walls(-20, 20, 6, 10, 0, 8),
    "parts/clipper.dat": f"0 Clipper\n1 16 20 0 0 {IDENTITY} clip1.dat\n" + _walls(-10, 10, -10, 10, 0, 8),
    "parts/bar.dat": "0 Bar\n" + _walls(-4, 4, -4, 4, -40, 40),
    "parts/wheel.dat": "0 Wheel\n" + _walls(-10, 10, -10, 10, 0, 24) + _rim(-10, 10, -10, 10, 0) + _rim(-10, 10, -10, 10, 24),
    "parts/tyre.dat": "0 Tyre\n" + _walls(-10, 10, -10, 10, 0, 24) + _rim(-10, 10, -10, 10, 0) + _rim(-10, 10, -10, 10, 24),
}


def _make_studio(root: Path) -> None:
    (root / "data").mkdir()
    (root / "ldraw" / "parts").mkdir(parents=True)
    (root / "ldraw" / "p").mkdir()
    for name, text in GEOMETRY.items():
        (root / "ldraw" / name).write_text(text, encoding="utf-8")
    parts = []
    for number, name in ("3005", "Brick 1 x 1"), ("nose_l", "Nose Left"), ("nose_r", "Nose Right"):
        part = [""] * 16
        part[2], part[4], part[6] = number, f"{number}.dat", name
        parts.append("\t".join(part))
    color = [""] * 13
    color[1], color[2], color[4], color[8], color[12] = "86", "71", "Light Bluish Gray", "#A0A5A9", "o"
    for name, rows in (("StudioPartDefinition2.txt", parts), ("StudioColorDefinition.txt", ["\t".join(color)])):
        (root / "data" / name).write_text("\n".join(["header", *rows, ""]), encoding="utf-8")
    (root / "ldraw" / "parts" / "3005.dat").write_text(
        "4 16 -10 0 -10 10 0 -10 10 0 10 -10 0 10\n4 16 -10 24 -10 10 24 -10 10 24 10 -10 24 10\n", encoding="utf-8")


_make_studio(Path(_studio.name))
import server  # noqa: E402


def bricks(*xs):
    return [{"part": "3005", "x": x} for x in xs]


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "m.io"

    def model(self, *xs, path=None):
        path = str(path or self.path)
        server.create_model(path)
        if xs:
            server.add_parts(path, bricks(*xs))
        return path

    def xs(self, path=None, submodel=""):
        got = server.list_placements(str(path or self.path), submodel=submodel)["placements"]
        return [p["pos"][0] for p in got]

    def bak(self, suffix=".bak", path=None):
        """Positions in a backup file (copied so that it has a model extension)."""
        path = path or self.path
        copy = self.dir / f"restored{path.suffix}"
        copy.write_bytes(path.with_name(path.name + suffix).read_bytes())
        return self.xs(copy)

    # ---- mcp SDK ----------------------------------------------------------
    def test_design_guide_serves_whole_files_and_single_sections(self):
        self.assertIn("## 4. The chassis", server.get_design_guide())
        self.assertIn("8x8", server.get_design_guide("helmets", 4))
        figures = server.get_design_guide("brickheadz")
        self.assertIn("## 4. The chassis", figures)
        self.assertNotIn("<skill>", figures)
        self.assertEqual(server.get_design_guide("brickheadz", 16).count("\n## "), 1)
        section = server.get_design_guide("general", 4)
        self.assertEqual(section.count("\n## "), 1)
        self.assertNotIn("<skill>", section)
        for bad in (("nope", 0), ("helmets", 99)):
            with self.assertRaises(ValueError):
                server.get_design_guide(*bad)

    def test_tools_are_registered_with_their_parameters(self):
        tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
        self.assertEqual(len(tools), 28)
        schema = tools["add_parts"].model_dump(by_alias=True)["inputSchema"]
        self.assertEqual(set(schema["properties"]), {"path", "parts", "submodel", "step", "new_step"})
        self.assertEqual(set(schema["required"]), {"path", "parts"})

    def test_parallel_edits_are_all_kept(self):
        path = self.model()
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda x: server.add_parts(path, bricks(x)), range(16)))
        self.assertEqual(sorted(self.xs()), list(range(16)))

    # ---- line endings -----------------------------------------------------
    def test_ldr_does_not_grow_with_windows_newline_translation(self):
        real = Path.write_text

        def windows(self, data, encoding=None, errors=None, newline=None):
            return real(self, data, encoding=encoding, errors=errors, newline=newline or "\r\n")

        path = self.dir / "m.ldr"
        with mock.patch.object(Path, "write_text", windows):
            self.model(0, path=path)
            lines = path.read_bytes().count(b"\n")
            for _ in range(3):
                server.update_parts(str(path), [1], move=[20, 0, 0])
        self.assertNotIn(b"\r\r\n", path.read_bytes())
        self.assertEqual(path.read_bytes().count(b"\n"), lines)

    def test_ldr_bloated_by_old_version_is_repaired(self):
        path = self.dir / "m.ldr"
        line = b"1 71 %d 0 0 1 0 0 0 1 0 0 0 1 3005.dat\r\r\n\r\r\n\r\r\n"
        path.write_bytes(b"0 x\r\r\n\r\r\n" + line % 0 + line % 20)
        server.update_parts(str(path), [1], move=[5, 0, 0])
        self.assertEqual(self.xs(path), [5, 20])
        self.assertNotIn(b"\n\r\n", path.read_bytes())

    # ---- repeated ids -----------------------------------------------------
    def test_remove_parts_with_repeated_id_removes_one_part(self):
        path = self.model(0, 20, 40)
        self.assertEqual(server.remove_parts(path, [1, 1])["removed"], 1)
        self.assertEqual(self.xs(), [20, 40])

    def test_create_submodel_with_repeated_id_moves_one_part(self):
        path = self.model(0, 20, 40)
        self.assertEqual(server.create_submodel(path, "g", [2, 2])["moved"], 1)
        self.assertEqual(len(self.xs(submodel="g")), 1)
        self.assertEqual(server.get_model_info(path)["total_parts"], 3)

    # ---- backups ----------------------------------------------------------
    def test_previous_version_is_kept_for_every_format(self):
        for ext in (".io", ".ldr", ".mpd"):
            with self.subTest(ext):
                path = self.dir / f"p{ext}"
                self.model(0, 20, path=path)
                server.remove_parts(str(path), [1, 2])
                server.undo(str(path))
                self.assertEqual(self.xs(path), [0, 20])

    def test_versions_saved_outside_the_server_are_kept(self):
        path = self.model(0)
        self.assertFalse(self.path.with_name("m.io.bak").exists())  # only the server's own work so far
        for n, x in enumerate((100, 200), 1):
            other = self.dir / f"studio{n}.io"
            self.model(x, path=other)
            self.path.write_bytes(other.read_bytes())  # the user saves the model in Studio
            server.add_parts(path, bricks(1))
            server.add_parts(path, bricks(2))
        self.assertEqual(self.bak(".bak"), [100])
        self.assertEqual(self.bak(".bak2"), [200])

    def test_number_of_backups_is_limited_and_first_one_survives(self):
        path = self.dir / "m.ldr"
        for x in range(server.MAX_BACKUPS + 5):
            path.write_text(f"0 x\n1 71 {x} 0 0 1 0 0 0 1 0 0 0 1 3005.dat\n", encoding="utf-8")
            os.utime(path, (1000 + x, 1000 + x))
            server.update_parts(str(path), [1], move=[0, 8, 0])
        self.assertEqual(len(list(self.dir.glob("m.ldr.bak*"))), server.MAX_BACKUPS)
        self.assertEqual(self.bak(".bak", path), [0])
        self.assertEqual(self.bak(".bak2", path), [10])  # versions 1..5 made room for 10..14

    def test_overwriting_keeps_a_backup_and_drops_old_contents(self):
        src = self.dir / "src.ldr"
        self.model(7, path=src)
        src_io = self.dir / "src.io"
        self.model(8, path=src_io)
        for name, overwrite in (
            ("create", lambda p: server.create_model(p, overwrite=True)),
            ("from ldr", lambda p: server.convert_model(str(src), p, overwrite=True)),
            ("from io", lambda p: server.convert_model(str(src_io), p, overwrite=True)),
        ):
            with self.subTest(name):
                path = self.model(0, 20, path=self.dir / f"{name}.io")
                with zipfile.ZipFile(path, "a") as z:
                    z.writestr("CustomParts/x.dat", "0 x")
                overwrite(path)
                self.assertEqual(self.bak(".bak", Path(path)), [0, 20])
                with zipfile.ZipFile(path) as z:
                    self.assertNotIn("CustomParts/x.dat", z.namelist())

    def test_custom_parts_survive_an_edit(self):
        path = self.model(0)
        with zipfile.ZipFile(path, "a") as z:
            z.writestr("CustomParts/x.dat", "0 x")
        server.add_parts(path, bricks(20))
        with zipfile.ZipFile(path) as z:
            self.assertIn("CustomParts/x.dat", z.namelist())

    def test_failed_write_leaves_the_model_untouched(self):
        path = self.model(0)
        before = self.path.read_bytes()
        with mock.patch.object(server.Model, "_write_io", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                server.add_parts(path, bricks(20))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    # ---- versions ---------------------------------------------------------
    def save_outside(self, *xs):
        """What happens when the user saves the model in Studio."""
        other = self.dir / f"studio.{self.path.name}"
        self.model(*xs, path=other)
        self.path.write_bytes(other.read_bytes())
        other.unlink()

    def test_undo_and_redo_several_edits(self):
        for ext in (".io", ".ldr"):
            with self.subTest(ext):
                self.path = self.dir / f"u{ext}"
                path = self.model(0)
                server.add_parts(path, bricks(20))
                saved = self.path.read_bytes()
                server.update_parts(path, [1], color=36)
                r = server.undo(path)
                self.assertEqual((r["undone"], r["changes"], r["total_parts"]), (["update_parts"], "1 recolored", 2))
                self.assertEqual(self.path.read_bytes(), saved)
                r = server.undo(path, steps=2)
                self.assertEqual((r["undone"], r["changes"], self.xs()), (["add_parts"] * 2, "2 removed", []))
                before = self.path.read_bytes()
                with self.assertRaisesRegex(ValueError, "Nothing to undo"):
                    server.undo(path)
                with self.assertRaisesRegex(ValueError, "Only 3 edits can be redone"):
                    server.redo(path, steps=4)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(server.redo(path, steps=3)["redone"], ["add_parts", "add_parts", "update_parts"])
                self.assertEqual(server.list_placements(path)["placements"][0]["color"], 36)
                with self.assertRaisesRegex(ValueError, "Nothing to redo"):
                    server.redo(path)

    def test_an_edit_after_an_undo_keeps_the_undone_version(self):
        path = self.model(0)
        server.add_parts(path, bricks(20))
        server.undo(path)
        server.add_parts(path, bricks(40))
        self.assertEqual(self.xs(), [0, 40])
        with self.assertRaises(ValueError):
            server.redo(path)
        r = server.list_versions(path)
        self.assertEqual([(v["version"], v.get("made_from"), v.get("changes"), v["total_parts"]) for v in r["versions"]],
                         [(4, 2, "1 added", 2), (3, 2, "1 added", 2), (2, 1, "1 added", 1), (1, None, None, 0)])
        self.assertEqual((r["current"], r["changed_outside_since"]), (4, False))
        server.restore_version(path, 3)
        self.assertEqual(self.xs(), [0, 20])
        self.assertEqual(self.xs(r["versions"][0]["file"]), [0, 40])  # versions can be read like any model
        with self.assertRaisesRegex(ValueError, "No version 9"):
            server.restore_version(path, 9)

    def test_undo_does_not_drop_what_the_user_saved(self):
        path = self.model(0)
        self.save_outside(0, 100)
        self.assertTrue(server.list_versions(path)["changed_outside_since"])
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "saved outside the server"):
                server.undo(path)
            self.assertEqual(self.xs(), [0, 100])
        server.add_parts(path, bricks(200))
        with self.assertRaisesRegex(ValueError, "saved outside the server"):
            server.undo(path, steps=2)
        self.assertEqual(server.undo(path)["undone"], ["add_parts"])
        self.assertEqual(self.xs(), [0, 100])
        server.restore_version(path, 2)  # on purpose it is possible, and the user's version is kept
        self.assertEqual(self.xs(), [0])
        user = next(v for v in server.list_versions(path)["versions"] if v["action"] == "saved outside the server")
        self.assertEqual(self.xs(user["file"]), [0, 100])

    def test_versions_made_before_a_restart_or_without_a_history(self):
        self.path = self.dir / "m.ldr"
        self.path.write_text(f"0 x\n1 71 5 0 0 {IDENTITY} 3005.dat\n", encoding="utf-8")
        path = str(self.path)
        with self.assertRaisesRegex(ValueError, "No earlier version"):
            server.compare_models(path)
        server.add_parts(path, bricks(20))
        with mock.patch.object(server, "_written", {}):  # a new process
            server.undo(path)
        self.assertEqual(self.xs(), [5])
        index = self.dir / "m.ldr.history" / "index.json"
        index.write_text("damaged", encoding="utf-8")
        server.add_parts(path, bricks(40))
        self.assertEqual(server.undo(path) and self.xs(), [5])
        self.assertEqual({len(self.xs(v["file"])) for v in server.list_versions(path)["versions"]}, {1, 2})

    def test_history_is_limited(self):
        with mock.patch("studio_history.MAX_VERSIONS", 4):
            path = self.model(0, path=self.dir / "m.ldr")
            for _ in range(6):
                server.update_parts(path, [1], move=[1, 0, 0])
            self.assertEqual([v["version"] for v in server.list_versions(path)["versions"]], [8, 7, 6, 5])
            self.assertEqual(len(list((self.dir / "m.ldr.history").glob("*.ldr"))), 4)
            with self.assertRaisesRegex(ValueError, "Only 3 edits"):
                server.undo(path, steps=4)
            server.undo(path, steps=3)
        with mock.patch("studio_history.MAX_BYTES", 1):
            server.update_parts(path, [1], move=[1, 0, 0])
        self.assertEqual(server.list_versions(path)["version_count"], 2)  # undo always works
        server.undo(path)

    def test_versions_cannot_be_edited(self):
        path = self.model(0)
        file = server.list_versions(path)["versions"][0]["file"]
        with self.assertRaisesRegex(ValueError, "must not be changed"):
            server.add_parts(file, bricks(20))
        self.assertEqual(self.xs(file), [0])

    def test_edit_that_cannot_replace_the_file_leaves_no_version(self):
        path = self.model(0)
        with mock.patch.object(server.os, "replace", side_effect=PermissionError("open in another program")):
            with self.assertRaises(PermissionError):
                server.add_parts(path, bricks(20))
        self.assertEqual((self.xs(), server.list_versions(path)["version_count"]), ([0], 2))
        self.assertEqual(len(list((self.dir / "m.io.history").glob("*.io"))), 2)

    def test_compare_models(self):
        path = self.model(0, 20, 40, 60, 60)
        server.create_submodel(path, "g")
        server.add_parts(path, bricks(0), submodel="g")
        old = server.list_versions(path)["current"]
        server.update_parts(path, [1], color=36)
        server.update_parts(path, [2], move=[0, 8, 0], rotate=[0, 90, 0])
        server.update_parts(path, [3], part="cup")
        server.remove_parts(path, [5])
        server.add_parts(path, [{"part": "3005", "x": 500, "color": 36}], new_step=True)
        server.add_parts(path, bricks(20), submodel="g")
        server.create_submodel(path, "h")
        r = server.compare_models(path, version=old)
        self.assertEqual(r["counts"], {"recolored": 1, "moved": 1, "replaced": 1, "removed": 1, "added": 2})
        main, g = r["changes"]
        self.assertEqual((main["submodel"], g["submodel"], r["submodels_added"]), ("", "g", ["h"]))
        self.assertEqual(main["moved"], [{"id": 2, "old_id": 2, "part": "3005.dat", "from": [20, 0, 0], "to": [20, 8, 0],
                                          "rotated": True}])
        self.assertEqual([(main["recolored"][0][k]) for k in ("id", "from")], [1, "Light Bluish Gray"])
        self.assertEqual([(main["replaced"][0][k]) for k in ("id", "from", "to")], [3, "3005.dat", "cup.dat"])
        self.assertEqual((main["removed"][0]["id"], main["added"][0]["id"]), (5, 5))
        self.assertFalse(r["same_parts"])
        self.assertEqual(server.compare_models(path)["submodels_added"], ["h"])  # the latest edit only
        self.assertTrue(server.compare_models(path, other=path)["same_parts"])

    def test_compare_pairs_moved_parts_with_the_nearest(self):
        a, b = str(self.dir / "a.ldr"), str(self.dir / "b.ldr")
        self.model(0, 100, 200, path=a)
        self.model(108, 208, path=b)
        r = server.compare_models(b, other=a)
        self.assertEqual(r["counts"], {"removed": 1, "moved": 2})
        self.assertEqual([(m["from"][0], m["to"][0]) for m in r["changes"][0]["moved"]], [(100, 108), (200, 208)])
        self.assertEqual(r["changes"][0]["removed"][0]["pos"][0], 0)
        server.add_parts(b, bricks(208))  # one of two parts in the same place
        self.assertEqual(server.compare_models(b)["counts"], {"added": 1})

    def test_compare_shows_what_the_user_changed(self):
        path = self.model(0, 20)
        self.save_outside(0, 20, 40)
        r = server.compare_models(path)
        self.assertEqual((r["counts"], r["changes"][0]["added"][0]["pos"]), ({"added": 1}, [40, 0, 0]))
        with self.assertRaisesRegex(ValueError, "not both"):
            server.compare_models(path, version=1, other=path)

    # ---- parts lists for shops --------------------------------------------
    def export(self, *parts, name="list.xml", **kwargs):
        """Export a model with parts (LDraw id, colour code), whether or not the tools would accept them."""
        self.path = self.dir / "e.ldr"
        self.path.write_text("0 x\n" + "".join(f"1 {c} 0 0 0 {IDENTITY} {p}.dat\n" for p, c in parts), encoding="utf-8")
        r = server.export_parts_list(str(self.path), str(self.dir / name), overwrite=True, **kwargs)
        return r, (self.dir / name).read_text(encoding="utf-8")

    def test_bricklink_wanted_list(self):
        r, text = self.export(("3005", 71), ("3005", 71), ("nose_l", 71))
        self.assertTrue(text.startswith("<INVENTORY>"))  # BrickLink rejects an XML declaration
        items = [{e.tag: e.text for e in item} for item in ET.fromstring(text)]
        self.assertEqual(items, [{"ITEMTYPE": "P", "ITEMID": "3005", "COLOR": "86", "MINQTY": "2"},
                                 {"ITEMTYPE": "P", "ITEMID": "nose_l", "COLOR": "86", "MINQTY": "1"}])
        self.assertEqual((r["format"], r["lots"], r["total_parts"], r["not_exported"]), ("bricklink", 2, 3, []))
        for condition, code in ("new", "N"), ("used", "U"):
            _, text = self.export(("3005", 71), condition=condition)
            self.assertEqual(ET.fromstring(text).findtext("ITEM/CONDITION"), code)

    def test_parts_that_cannot_be_ordered_are_reported(self):
        r, text = self.export(("3005", 71), ("cup", 71), ("cup", 71), ("3005", 36))
        self.assertEqual((r["total_parts"], r["not_exported_parts"], len(ET.fromstring(text))), (1, 3, 1))
        self.assertEqual({(s["part"], s["quantity"], s["reason"]) for s in r["not_exported"]},
                         {("cup.dat", 2, "not in Studio's part catalogue"), ("3005.dat", 1, "no BrickLink colour")})
        before = (self.dir / "list.xml").read_bytes()
        with self.assertRaisesRegex(ValueError, "no parts to export; not exported: .*cup.dat"):
            self.export(("cup", 71))
        self.assertEqual((self.dir / "list.xml").read_bytes(), before)

    def test_one_shop_part_for_several_ldraw_parts(self):
        server.load_parts()
        with mock.patch.dict(server._parts_by_ldraw["nose_l.dat"], bl="3005"):
            r, text = self.export(("3005", 71), ("nose_l", 71))
        self.assertEqual((r["lots"], ET.fromstring(text).findtext("ITEM/MINQTY")), (1, "2"))

    def test_rebrickable_list_uses_its_color_ids(self):
        r, text = self.export(("3005", 71), ("3005", 71), ("nose_l", 71), name="list.csv")
        self.assertEqual((r["format"], text), ("rebrickable", "Part,Color,Quantity\n3005,71,2\nnose_l,71,1\n"))
        for code, name, want in (
            (326, "Yellowish Green", 158), (330, "Olive Green", 326), (41, "Trans-Medium Blue", 143),
            (43, "Trans_Light_Blue", 41), (353, "Coral", 1050), (256, "Rubber_Black", 0), (89, "Blue-Violet", 89),
            (360, "Satin Trans-Clear", 1055), (72, "Dark_Bluish_Grey", 72), (493, "Magnet", None),
        ):
            with self.subTest(name):
                self.assertEqual(server.rebrickable.color_id(code, "", name), want)
        self.assertEqual([server.rebrickable.part_number(p) for p in ("2436b", "3069b", "3001")], ["2436", "3069b", "3001"])

    def test_renamed_parts_are_exported_under_the_new_number(self):
        file = Path(_studio.name) / "ldraw" / "parts" / "old1.dat"
        file.write_text(f"0 ~Moved to 3005\n1 16 0 0 0 {IDENTITY} 3005.dat\n", encoding="utf-8")
        self.addCleanup(file.unlink)
        with mock.patch.object(server, "_lib_index", None), mock.patch.object(server, "_lib_geo", server.Geo()):
            r, text = self.export(("old1", 71), ("3005", 71))
        self.assertEqual((r["lots"], r["not_exported"], ET.fromstring(text).findtext("ITEM/MINQTY")), (1, [], "2"))

    def test_export_does_not_overwrite_by_accident(self):
        path = self.model(0)
        for name, message, kwargs in (("m.io", "must end in", {"overwrite": True}), ("a.csv", "condition", {"condition": "new"})):
            with self.subTest(name), self.assertRaisesRegex(ValueError, message):
                server.export_parts_list(path, str(self.dir / name), **kwargs)
        server.export_parts_list(path, str(self.dir / "new" / "a.xml"))
        with self.assertRaises(FileExistsError):
            server.export_parts_list(path, str(self.dir / "new" / "a.xml"))

    # ---- colours ----------------------------------------------------------
    def colors(self, *rows, elements=(), known=()):
        """Give Studio these colours (BrickLink id, LDraw code, name, rgb, alpha) and colours of the part 3005."""
        table = Path(_studio.name) / "data" / "StudioColorDefinition.txt"
        files = {table: table.read_text(encoding="utf-8"),
                 Path(_studio.name) / "data" / "elementInfoList.json": None,
                 Path(_studio.name) / "user" / "BLBrickMetaInfoV2" / "3005": None}
        lines = []
        for bl, code, name, rgb, alpha in rows:
            c = [""] * 13
            c[1], c[2], c[4], c[8], c[9], c[12] = str(bl), str(code), name, rgb, str(alpha), "o"
            lines.append("\t".join(c) + "\n")
        texts = [files[table] + "".join(lines),
                 json.dumps([{"elementId": "1", "blItemNo": "3005", "blColorCode": str(c)} for c in elements]),
                 json.dumps({"AvailableColors": [{"ColorId": c, "PriceInfo": None} for c in known]})]
        for (file, old), text in zip(files.items(), texts):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
            self.addCleanup(file.unlink if old is None else functools.partial(file.write_text, old, encoding="utf-8"))
        for name, value in (("_colors", None), ("_color_by_ldraw", {}), ("_ldconfig", None), ("_elements", None),
                            ("_known_colors", {})):
            patch = mock.patch.object(server, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    PALETTE = ((5, 4, "Red", "#B30006", 1), (59, 320, "Dark Red", "#6A0E15", 1), (7, 1, "Blue", "#0057A6", 1),
               (17, 36, "Trans-Red", "#C81908", 0.5019608))

    def test_parts_that_do_not_exist_in_their_color_are_found(self):
        self.colors(*self.PALETTE, elements=[5], known=[7, 17])
        path = self.model()
        r = server.add_parts(path, [{"part": "3005", "x": 40 * i, "color": c} for i, c in enumerate((4, 1, 320, 320, 71))])
        self.assertEqual([w.split(";")[0] for w in r["warnings"]],
                         ["3005 is not known to exist in Dark Red", "3005 is not known to exist in Light Bluish Gray"])
        r = server.check_colors(path)
        self.assertEqual((r["total_parts"], r["unavailable_parts"], r["unknown"]), (5, 3, []))
        worst = r["unavailable"][0]
        self.assertEqual((worst["part"], worst["color"], worst["quantity"]), ("3005.dat", 320, 2))
        self.assertEqual([c["name"] for c in worst["closest_colors"]], ["Red", "Blue"])  # not the transparent red
        self.assertEqual(server.update_parts(path, [3, 4, 5], color="Red")["warnings"], [])
        self.assertEqual(server.check_colors(path)["unavailable"], [])
        self.assertEqual(server.get_part_info("3005")["colors"], ["Blue", "Red", "Trans-Red"])

    def test_place_parts_warns_about_colors_that_do_not_exist(self):
        self.colors(*self.PALETTE, elements=[5])
        path = self.model()
        self.assertEqual(server.place_parts(path, [{"part": "3005", "color": "Red"}])["warnings"], [])
        self.assertEqual(server.place_parts(path, [{"part": "3005", "color": "Blue", "at": [2, 0]}])["warnings"],
                         ["3005 is not known to exist in Blue; closest: Red"])

    def test_parts_without_color_data_are_unknown_not_wrong(self):
        path = self.model(0)
        r = server.check_colors(path)
        self.assertEqual((r["unavailable"], [u["reason"] for u in r["unknown"]]),
                         ([], ["Studio has no colour data for this part"]))
        server.add_parts(path, [{"part": "cup", "x": 40}])
        self.assertEqual({u["reason"] for u in server.check_colors(path)["unknown"]},
                         {"Studio has no colour data for this part", "not in Studio's part catalogue"})

    def test_studio_colors_go_before_ldraw_colors(self):
        self.colors(*self.PALETTE)
        self.assertEqual(server.color_rgba(36), (200, 25, 8, 128))  # LDConfig.ldr of the test says FF0000
        with mock.patch.object(server, "_colors", []), mock.patch.object(server, "_ldconfig", None):
            self.assertEqual(server.color_rgba(36), (255, 0, 0, 128))

    # ---- add_parts input --------------------------------------------------
    def assertRejected(self, message, fn, *args, **kwargs):
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, message):
            fn(str(self.path), *args, **kwargs)
        self.assertEqual(self.path.read_bytes(), before)

    def test_listed_placement_can_be_added_again(self):
        path = self.model()
        server.add_parts(path, [{"part": "3005", "pos": [100, -24, 40], "ry": 90}])
        old = server.list_placements(path)["placements"][0]
        server.add_parts(path, [{k: old[k] for k in ("part", "color", "pos", "rot")}])
        new = server.list_placements(path)["placements"][1]
        self.assertEqual(new["pos"], [100, -24, 40])
        self.assertEqual({**new, "id": 1}, old)

    def test_bad_part_specs_are_rejected(self):
        self.model(0)
        identity = [1, 0, 0, 0, 1, 0, 0, 0, 1]
        for message, spec in (
            ("colour", {"colour": "Red"}),
            ("finite", {"x": float("nan")}),
            ("pos", {"pos": [1, 2]}),
            ("not both", {"pos": [1, 2, 3], "x": 5}),
            ("not both", {"rot": identity, "ry": 90}),
            ("pure rotation", {"rot": [5 * v for v in identity]}),
            ("pure rotation", {"rot": [-1] + identity[1:]}),
            ("Unknown colour code 99999", {"color": 99999}),
        ):
            with self.subTest(spec=spec):
                self.assertRejected(message, server.add_parts, [{"part": "3005", **spec}])

    def test_nulls_numbers_and_special_colors_are_accepted(self):
        path = self.model()
        server.add_parts(path, [{"part": 3005, "x": None, "rot": None, "color": None},
                                {"part": "3005", "color": 16}, {"part": "3005", "color": 0x2FF0000}])
        self.assertEqual([p["color"] for p in server.list_placements(path)["placements"]], [71, 16, 0x2FF0000])

    def test_bad_updates_are_rejected(self):
        self.model(0, 20)
        for message, kwargs in (
            ("position", {"ids": [1], "position": [5]}),
            ("move", {"ids": [1], "move": [5]}),
            ("same spot", {"ids": [1, 2], "position": [0, 0, 0]}),
            ("pivot", {"ids": [1], "pivot": [0, 0, 0]}),
            ("Unknown colour", {"ids": [1], "color": 99999}),
        ):
            with self.subTest(kwargs=kwargs):
                self.assertRejected(message, server.update_parts, **kwargs)

    # ---- submodels --------------------------------------------------------
    def test_submodel_cycles_are_rejected(self):
        path = self.model(0)
        server.create_submodel(path, "a")
        server.create_submodel(path, "b")
        server.add_parts(path, [{"part": "b"}, {"part": "3005"}], submodel="a")
        self.assertRejected("contain itself", server.add_parts, [{"part": "a"}], submodel="a")
        self.assertRejected("contain itself", server.add_parts, [{"part": "a"}], submodel="b")
        self.assertRejected("contain itself", server.update_parts, [2], submodel="a", part="a")

    def test_existing_cycle_is_reported_and_can_be_repaired(self):
        path = self.dir / "m.ldr"
        ref = "1 16 0 0 0 1 0 0 0 1 0 0 0 1 "
        path.write_text(f"0 FILE m\n{ref}a\n0 FILE a\n{ref}b\n{ref}3005.dat\n0 FILE b\n{ref}a\n{ref}a\n", encoding="utf-8")
        info = server.get_model_info(str(path))
        self.assertEqual(info["total_parts"], 1)
        self.assertIn("['a', 'b']", info["warning"])
        server.remove_parts(str(path), [1, 2], submodel="b")
        self.assertNotIn("warning", server.get_model_info(str(path)))

    def test_submodel_keeps_parts_in_place_and_on_the_grid(self):
        path = self.model(0, 20, 60)
        server.create_submodel(path, "g", [3, 1, 2])
        self.assertEqual(self.xs(submodel="g"), [0, 20, 60])
        m = server.Model.load(path)
        self.assertEqual([float(f[1][0]) for f in m.flat()], [0, 20, 60])

    # ---- missing parts ----------------------------------------------------
    def test_parts_without_geometry_are_reported(self):
        path = self.dir / "m.ldr"
        line = "1 71 0 0 0 1 0 0 0 1 0 0 0 1 "
        path.write_text(f"0 x\n{line}nope.dat\n{line}nope.dat\n{line}3005.dat\n", encoding="utf-8")
        self.assertEqual(server.check_collisions(str(path))["missing_geometry"], {"nope.dat": 2})
        self.assertEqual(server.get_model_info(str(path))["missing_geometry"], {"nope.dat": 2})
        with mock.patch.object(server, "render_views", wraps=server.render_views) as render:
            server.render_model(str(path), width=200, height=200)
        self.assertIn("2 x nope.dat", render.call_args.args[6])

    # ---- rendering --------------------------------------------------------
    RED, BLUE, TRANS_RED = 0x2FF0000, 0x20000FF, 36

    def picture(self, *parts, size=(120, 120), **kwargs):
        path = self.model()
        if parts:
            server.add_parts(path, [dict(zip(("part", "color", "z", "x"), p)) for p in parts])
        kwargs = {"azimuth": 0, "elevation": 0, **kwargs}
        data = server.render_model(path, width=size[0], height=size[1], **kwargs).data
        self.path.unlink()
        return Image.open(io.BytesIO(data))

    def assertHue(self, pixel, name):
        r, g, b = pixel
        self.assertTrue({"red": r > 2 * max(b, g, 1), "blue": b > 2 * max(r, g, 1), "purple": min(r, b) > 60 > g,
                         "magenta": min(r, b) > 2 * g, "background": min(r, g, b) > 230}[name], (pixel, name))

    def test_near_parts_hide_far_ones(self):
        parts = ("card", self.RED, -10), ("card", self.BLUE, 10)
        self.assertHue(self.picture(*parts).getpixel((60, 60)), "red")
        self.assertHue(self.picture(*parts, azimuth=180).getpixel((60, 60)), "blue")

    def test_large_intersecting_faces_are_cut_correctly(self):
        img = self.picture(("ramp", self.RED), ("card", self.BLUE))
        for x in (20, 60, 100):
            self.assertHue(img.getpixel((x, 30)), "red")
            self.assertHue(img.getpixel((x, 90)), "blue")

    def test_transparent_parts_show_what_is_behind(self):
        self.assertHue(self.picture(("card", self.TRANS_RED, -10), ("card", self.BLUE, 10)).getpixel((60, 60)), "purple")
        self.assertHue(self.picture(("card", self.BLUE, -10), ("card", self.TRANS_RED, 10)).getpixel((60, 60)), "blue")

    def test_parts_of_one_color_are_separated_by_an_outline(self):
        img = self.picture(("card", self.RED, 0, -50), ("card", self.RED, 0, 50), size=(200, 100))
        row = [img.getpixel((x, 50))[0] for x in range(20, 180)]
        self.assertLess(min(row), 0.7 * max(row))
        self.assertEqual(min(row), min(row[75:85]))

    def test_highlight_and_empty_model(self):
        self.assertHue(self.picture(("card", self.BLUE), highlight_ids=[1]).getpixel((60, 60)), "magenta")
        self.assertHue(self.picture().getpixel((60, 60)), "background")

    def test_several_views_in_one_picture(self):
        parts = ("card", self.RED, -10), ("card", self.BLUE, 10)
        img = self.picture(*parts, views=[[0, 0], [180, 0], [0, 0], [180, 0]])
        self.assertEqual(img.size, (240, 240))
        self.assertHue(img.getpixel((60, 60)), "red")
        self.assertHue(img.getpixel((180, 60)), "blue")
        self.assertLessEqual(max(self.picture(*parts, size=(2000, 2000), views=[[0, 0]] * 3).size), 2000)
        for views in ([], [[0, 0]] * 7, [[0]], [[0, float("nan")]]):
            with self.subTest(views=views), self.assertRaisesRegex(ValueError, "views must be"):
                self.picture(*parts, views=views)
            self.path.unlink()

    # ---- connections ------------------------------------------------------
    def check(self, *parts, **kwargs):
        path = self.model()
        server.add_parts(path, [dict(zip(("part", "x", "y", "z"), p)) for p in parts], **kwargs)
        r = server.check_connections(path)
        return r, [(g["status"], [p["id"] for p in g["parts"]]) for g in r["loose_groups"]]

    def test_stacked_parts_are_connected(self):
        r, loose = self.check(("cup",), ("cup", 0, -24), ("cap", 0, -48))
        self.assertTrue(r["connected"])
        self.assertEqual((r["checked"], loose, r["blocked_studs"]), (3, [], []))

    def test_loose_parts_are_reported(self):
        cup = ("cup",)
        for name, other, status in (
            ("side by side", ("cup", 20), "touching"),
            ("gap of 1 LDU", ("cup", 0, -25), "touching"),
            ("no stud below", ("cap", 0, 24), "touching"),
            ("far away", ("cup", 500), "floating"),
        ):
            with self.subTest(name):
                r, loose = self.check(cup, other)
                self.path.unlink()
                self.assertEqual(loose, [(status, [2])])

    def test_floating_group_is_reported_as_one(self):
        _, loose = self.check(("cup",), ("cup", 0, -24), ("cup", 0, -48), ("cup", 200), ("cup", 200, -24))
        self.assertEqual(loose, [("floating", [4, 5])])

    def test_stud_running_into_a_wall_is_blocked(self):
        r, loose = self.check(("cup",), ("cup", 10, -24))
        self.assertEqual(loose, [("touching", [2])])
        self.assertEqual([(b["stud_of"]["id"], b["runs_into"]["id"]) for b in r["blocked_studs"]], [(1, 2)])

    def test_studs_of_two_parts_can_hold_a_part_together(self):
        self.assertFalse(self.check(("cup", 10), ("bridge", 0, -8))[0]["connected"])
        self.path.unlink()
        self.assertTrue(self.check(("cup", -10), ("cup", 10), ("bridge", 0, -8))[0]["connected"])

    def test_connections_work_in_any_orientation_and_across_submodels(self):
        path = self.model()
        server.create_submodel(path, "g")
        server.add_parts(path, [{"part": "cup"}, {"part": "cup", "y": -24}], submodel="g")
        turned = {"rx": 30, "ry": 50, "rz": 70}
        top = server.rot_xyz(30, 50, 70) @ [0, -48, 0]
        server.add_parts(path, [{"part": "g", **turned}, {"part": "cap", "pos": list(top), **turned}])
        r = server.check_connections(path)
        self.assertEqual((r["checked"], r["connected"], r["blocked_studs"]), (3, True, []))

    def test_clips_and_wheels_are_assumed_to_hold(self):
        for name, parts, links in (
            ("bar in clip", (("clipper",), ("bar", 20)), 1),
            ("bar next to clip", (("clipper",), ("bar", 32)), 0),
            ("wheel on part", (("cup",), ("wheel", 15)), 1),
            ("wheel next to part", (("cup",), ("wheel", 20)), 0),
        ):
            with self.subTest(name):
                r, _ = self.check(*parts)
                self.path.unlink()
                self.assertEqual((r["assumed_links"], r["connected"]), (links, bool(links)))

    def test_connections_of_empty_and_unknown_parts(self):
        self.assertTrue(server.check_connections(self.model())["connected"])
        path = self.dir / "m.ldr"
        path.write_text(f"0 x\n1 71 0 0 0 {IDENTITY} nope.dat\n", encoding="utf-8")
        r = server.check_connections(str(path))
        self.assertEqual((r["checked"], r["missing_geometry"]), (0, {"nope.dat": 1}))

    # ---- placing on studs -------------------------------------------------
    def place(self, *parts, **kwargs):
        if not self.path.exists():
            self.model()
        r = server.place_parts(str(self.path), list(parts), **kwargs)
        return r, [p["pos"] for p in r["placements"]]

    def test_parts_are_placed_on_studs(self):
        r, pos = self.place({"part": "duo"}, {"part": "cup", "on_new": 1, "at": [1, 0]}, {"part": "cap", "on_new": 2})
        self.assertEqual(pos, [[20, -24, 10], [30, -48, 10], [30, -72, 10]])
        self.assertEqual([p["attached_to"] for p in r["placements"]], [[2], [1, 3], [2]])
        self.assertEqual((r["warnings"], r["total_parts"]), ([], 3))
        r, pos = self.place({"part": "cap", "on": 1})  # a later call, on a part that is in the file
        self.assertEqual((pos, r["ids"], r["placements"][0]["attached_to"]), ([[10, -48, 10]], [4], [1]))
        self.assertTrue(server.check_connections(str(self.path))["connected"])

    def test_facing_turns_the_part_but_keeps_its_corner(self):
        front = {"front": (0, 0, -1), "back": (0, 0, 1), "left": (-1, 0, 0), "right": (1, 0, 0)}
        for facing, pos in (("front", [20, -24, 10]), ("back", [20, -24, 10]), ("left", [10, -24, 20]), ("right", [10, -24, 20])):
            with self.subTest(facing):
                _, got = self.place({"part": "duo", "facing": facing})
                self.assertEqual(got, [pos])
                rot = server.Model.load(str(self.path)).subs[0].placements()[0].rot
                self.assertEqual(tuple(rot @ [0, 0, -1]), front[facing])
                self.assertAlmostEqual(server.np.linalg.det(rot), 1)
                self.path.unlink()

    def test_placing_on_side_studs(self):
        r, pos = self.place({"part": "side"}, {"part": "cap", "on_new": 1, "side": "front"}, {"part": "cap", "on_new": 1})
        self.assertEqual(pos, [[10, -24, 10], [10, -14, -24], [10, -48, 10]])
        self.assertEqual((r["placements"][0]["attached_to"], r["warnings"]), ([2, 3], []))

    def test_placing_follows_a_rotated_part_and_works_on_submodels(self):
        path = self.model()
        server.add_parts(path, [{"part": "duo", "pos": [100, 0, 0], "ry": 30}])
        r, pos = self.place({"part": "cap", "on": 1, "at": [1, 0]})
        want = server.rot_xyz(0, 30, 0) @ [10, -24, 0] + [100, 0, 0]
        for a, b in zip(pos[0], want):
            self.assertAlmostEqual(a, b, places=3)
        self.assertEqual(r["placements"][0]["attached_to"], [1])
        server.create_submodel(path, "g")
        server.add_parts(path, [{"part": "cup"}], submodel="g")
        server.add_parts(path, [{"part": "g", "pos": [300, 0, 0]}])
        r, pos = self.place({"part": "cap", "on": 3})
        self.assertEqual((pos, r["placements"][0]["attached_to"]), ([[300, -24, 0]], [3]))

    def test_bad_positions_are_reported(self):
        r, _ = self.place({"part": "cup"}, {"part": "cap", "on_new": 1, "at": [5, 0]})
        self.assertIn("not attached to anything: [2]", r["warnings"])
        r, _ = self.place({"part": "cap", "on": 1, "at": [0.5, 0]})
        self.assertIn("3: a stud of 1 runs into its wall", r["warnings"])
        r, _ = self.place({"part": "cap", "on": 1, "level": -1})
        self.assertTrue(any("overlap" in w and "1 and 4" in w for w in r["warnings"]), r["warnings"])

    def test_bad_place_requests_change_nothing(self):
        path = self.model()
        server.create_submodel(path, "g")
        self.place({"part": "side"}, {"part": "cap", "at": [3, 0]})
        before = self.path.read_bytes()
        for message, spec in (
            ("No placement with id", {"part": "cap", "on": 9}),
            ("no studs to build on", {"part": "cap", "on": 2}),
            ("no studs on its 'left' side", {"part": "cap", "on": 1, "side": "left"}),
            ("points into or away", {"part": "cap", "on": 1, "facing": "up"}),
            ("either on or on_new", {"part": "cap", "on": 1, "on_new": 1}),
            ("on_new must be", {"part": "cap", "on_new": 2}),
            ("side needs", {"part": "cap", "side": "front"}),
            ("Unknown part", {"part": "zzz"}),
            ("is a submodel", {"part": "g"}),
            ("at", {"part": "cap", "at": [1]}),
        ):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.place({"part": "cup"}, spec)
            self.assertEqual(self.path.read_bytes(), before)

    def test_placing_into_an_earlier_step(self):
        self.place({"part": "cup"})
        self.place({"part": "cup", "at": [3, 0]}, new_step=True)
        r, _ = self.place({"part": "cap", "on": 2}, {"part": "cap", "on": 1}, step=1)
        self.assertEqual((r["ids"], r["step"]), ([2, 3], 1))
        self.assertEqual([p["attached_to"] for p in r["placements"]], [[4], [1]])

    def test_copies_in_a_row_and_in_a_circle(self):
        path = self.model()
        self.place({"part": "cup"})
        r = server.copy_parts(path, [1], count=2, move=[0, -24, 0])
        self.assertEqual([p["pos"] for p in r["placements"]], [[10, -48, 10], [10, -72, 10]])
        self.assertEqual([p["attached_to"] for p in r["placements"]], [[1, 3], [2]])
        r = server.copy_parts(path, [1], count=3, rotate=[0, 90, 0], pivot=[50, 0, 50])
        self.assertEqual({tuple(p["pos"]) for p in r["placements"]}, {(10, -24, 90), (90, -24, 90), (90, -24, 10)})
        for kwargs in ({}, {"count": 0, "move": [1, 0, 0]}, {"move": [1, 0, 0], "pivot": [0, 0, 0]}):
            with self.subTest(kwargs), self.assertRaises(ValueError):
                server.copy_parts(path, [1], **kwargs)

    def test_mirror_swaps_left_and_right_parts(self):
        path = self.model()
        self.place({"part": "cup", "at": [1, 0]}, {"part": "nose_l", "on_new": 1})
        r = server.mirror_parts(path, [1, 2])
        self.assertEqual([(p["part"], p["pos"], p["attached_to"]) for p in r["placements"]],
                         [("cup.dat", [-30, -24, 10], [4]), ("nose_r.dat", [-30, -48, 10], [3])])
        for axis in "xz":  # the geometry really is the mirror image, for any rotation
            with self.subTest(axis):
                server.update_parts(path, [2], rotate=[20, 30, 40])
                new = server.mirror_parts(path, [2], axis=axis, at=7)["ids"][0]
                a, b = (server.np.array(server.world_aabb(server._lib_geo, p.ref, p.pos, p.rot, True))
                        for p in server.Model.load(path).subs[0].placements() if p.id in (2, new))
                k = "xyz".index(axis)
                a[:, k] = 14 - a[::-1, k]
                server.np.testing.assert_allclose(a, b, atol=0.01)

    def test_mirror_skips_what_is_already_there(self):
        path = self.model()
        self.place({"part": "duo", "at": [-1, 0]}, {"part": "cap", "on_new": 1})
        r = server.mirror_parts(path, [1, 2])
        self.assertEqual((r["skipped"], [p["pos"] for p in r["placements"]]), ([1], [[10, -48, 10]]))
        r = server.mirror_parts(path, [1, 2, 3])
        self.assertEqual((r["skipped"], r["ids"], r["total_parts"]), ([1, 2, 3], [], 3))

    def test_mirror_refuses_parts_without_a_mirror_image(self):
        path = self.model()
        self.place({"part": "cup"}, {"part": "print", "on_new": 1})
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, r"No mirror image exists for 2 \(print.dat\)"):
            server.mirror_parts(path, [1, 2])
        self.assertEqual(self.path.read_bytes(), before)

    # ---- collisions -------------------------------------------------------
    def overlaps(self, *parts):
        path = self.dir / "m.ldr"  # quicker than .io, which gets a thumbnail
        server.create_model(str(path))
        server.add_parts(str(path), [dict(zip(("part", "x", "y", "z", "ry"), p)) for p in parts])
        r = server.check_collisions(str(path))
        path.unlink()
        self.assertEqual(r["overlap_count"], len(r["overlaps"]))
        return [(o["a"]["id"], o["b"]["id"]) for o in r["overlaps"]]

    def test_parts_that_fit_do_not_collide(self):
        for name, other in (
            ("side by side", ("cup", 20)),
            ("stacked", ("cup", 0, -24)),
            ("overlap within the tolerance", ("cup", 19.2)),
            ("bar in a hollow part", ("bar", 0, 50)),
            ("only the bounding boxes overlap", ("cup", 21, 0, 21, 45)),
        ):
            with self.subTest(name):
                self.assertEqual(self.overlaps(("cup",), other), [])

    def test_overlapping_parts_collide(self):
        for name, other in (
            ("same place", ("cup",)),
            ("same place, another part", ("cap",)),
            ("half a stud", ("cup", 10)),
            ("walls exactly inside each other", ("cup", 16)),
            ("a little more than touching", ("cup", 18)),
            ("sunk in", ("cup", 0, -20)),
            ("stud in a wall", ("cup", 10, -24)),
            ("bar through the wall", ("bar", 10, 20)),
            ("turned", ("cup", 12, 0, 12, 45)),
        ):
            with self.subTest(name):
                self.assertEqual(self.overlaps(("cup",), other), [(1, 2)])
                self.assertEqual(self.overlaps(other, ("cup",)), [(1, 2)])
                part, x, y, z, ry = (*other, *(0,) * 4)[:5]  # and in another place
                self.assertEqual(self.overlaps(("cup", 500, 7, 3), (part, x + 500, y + 7, z + 3, ry)), [(1, 2)])

    def test_collision_report(self):
        path = self.model()
        server.add_parts(path, [{"part": "cup"}, {"part": "cup", "x": 18}, {"part": "cap", "y": 100}, {"part": "cap", "y": 90}])
        r = server.check_collisions(path)
        self.assertEqual([(o["a"]["id"], o["b"]["id"]) for o in r["overlaps"]], [(3, 4), (1, 2)])  # deepest first
        x, y, z = r["overlaps"][1]["at"]
        self.assertTrue(8 <= x <= 10 and -4 <= y <= 24 and -10 <= z <= 10, (x, y, z))
        r = server.check_collisions(path, limit=1)
        self.assertEqual((r["checked"], r["overlap_count"], len(r["overlaps"])), (4, 2, 1))
        self.assertEqual(server.check_collisions(path, tolerance=30)["overlap_count"], 0)
        for tolerance in (-1, float("nan")):
            with self.assertRaisesRegex(ValueError, "tolerance"):
                server.check_collisions(path, tolerance=tolerance)

    def test_collisions_with_submodels(self):
        path = self.model()
        server.create_submodel(path, "g")
        server.add_parts(path, [{"part": "cup", "x": 40}], submodel="g")
        server.add_parts(path, [{"part": "g", "ry": 90}, {"part": "cup", "z": -40}, {"part": "cup", "z": 40}])
        r = server.check_collisions(path)
        self.assertEqual([(o["a"]["id"], o["b"]["id"]) for o in r["overlaps"]], [(1, 2)])

    def test_fitted_parts_may_overlap_a_little(self):
        self.assertEqual(self.overlaps(("wheel",), ("tyre", 17)), [])
        self.assertEqual(self.overlaps(("wheel",), ("tyre", 10)), [(1, 2)])
        self.assertEqual(self.overlaps(("wheel",), ("wheel", 17)), [(1, 2)])
        self.assertEqual(self.overlaps(("wheel",), ("cup", 17)), [(1, 2)])

    # ---- steps and names --------------------------------------------------
    def steps(self, path):
        return [p["step"] for p in server.list_placements(str(path))["placements"]]

    def test_adding_to_a_file_without_steps_stays_in_its_step(self):
        path = self.dir / "m.ldr"
        path.write_text("0 x\n1 71 0 0 0 1 0 0 0 1 0 0 0 1 3005.dat\n", encoding="utf-8")
        server.add_parts(str(path), bricks(20))
        self.assertEqual(self.steps(path), [1, 1])
        server.add_parts(str(path), bricks(40), new_step=True)
        self.assertEqual(self.steps(path), [1, 1, 2])

    def test_new_step_never_leaves_an_empty_step(self):
        path = self.dir / "m.ldr"
        path.write_text("0 x\n1 71 0 0 0 1 0 0 0 1 0 0 0 1 3005.dat\n0 STEP\n", encoding="utf-8")
        server.add_parts(str(path), bricks(20), new_step=True)
        self.assertEqual(self.steps(path), [1, 2])
        new = self.model()
        server.add_parts(new, bricks(0), new_step=True)
        self.assertEqual(self.steps(new), [1])

    def test_model_name_with_a_dot_is_kept(self):
        self.assertEqual(Path(server.create_model(str(self.dir / "Falcon v1.2"))["path"]).name, "Falcon v1.2.io")

    # ---- what the client sees ---------------------------------------------
    def test_error_messages_reach_the_client(self):
        self.model()
        for message, args in (
            ("Unknown part 'zzz'", {"parts": [{"part": "zzz"}]}),
            ("colour", {"parts": [{"part": "3005", "colour": 4}]}),
        ):
            with self.subTest(message), self.assertRaisesRegex(server.ToolError, message):
                asyncio.run(server.mcp.call_tool("add_parts", {"path": str(self.path), **args}))


if __name__ == "__main__":
    unittest.main()
