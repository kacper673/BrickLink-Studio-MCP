"""Regression tests for server.py, run against a tiny generated Studio folder."""
import asyncio
import os
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

_studio = tempfile.TemporaryDirectory()
os.environ["STUDIO_DIR"] = _studio.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _make_studio(root: Path) -> None:
    (root / "data").mkdir()
    (root / "ldraw" / "parts").mkdir(parents=True)
    part = [""] * 16
    part[2], part[4], part[6] = "3005", "3005.dat", "Brick 1 x 1"
    color = [""] * 13
    color[1], color[2], color[4], color[8], color[12] = "86", "71", "Light Bluish Gray", "#A0A5A9", "o"
    for name, row in (("StudioPartDefinition2.txt", part), ("StudioColorDefinition.txt", color)):
        (root / "data" / name).write_text("header\n" + "\t".join(row) + "\n", encoding="utf-8")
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
    def test_tools_are_registered_with_their_parameters(self):
        tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
        self.assertEqual(len(tools), 16)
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
                self.assertEqual(self.bak(".prev", path), [0, 20])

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


if __name__ == "__main__":
    unittest.main()
