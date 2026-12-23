"""Tests for the scripts of the lego-studio-design skill."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_server  # sets up the generated Studio folder
from test_server import server

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "lego-studio-design"


class SkillTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.installed = self.dir / ".claude" / "skills" / SKILL.name
        self.installed.parent.mkdir(parents=True)
        (self.dir / "server.py").write_text("raise RuntimeError('unrelated project file')\n", encoding="utf-8")

    def viz(self, skill, *args, repo=None):
        env = {k: v for k, v in os.environ.items() if k != "BRICKLINK_STUDIO_MCP_DIR"}
        if repo:
            env["BRICKLINK_STUDIO_MCP_DIR"] = str(repo)
        return subprocess.run([sys.executable, str(skill / "scripts" / "viz.py"), *map(str, args)],
                              capture_output=True, text=True, env=env, cwd=self.dir)

    def test_linked_skill_finds_the_server(self):
        try:
            self.installed.symlink_to(SKILL, target_is_directory=True)
        except OSError:
            self.skipTest("no permission to create symbolic links")
        r = self.viz(self.installed, "profile", "3005")
        self.assertIn("Brick 1 x 1", r.stdout, r.stderr)

    def test_copied_skill_needs_the_variable(self):
        shutil.copytree(SKILL, self.installed)
        r = self.viz(self.installed, "profile", "3005")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Set BRICKLINK_STUDIO_MCP_DIR", r.stderr)
        r = self.viz(self.installed, "profile", "3005", repo=REPO)
        self.assertIn("Brick 1 x 1", r.stdout, r.stderr)

    def test_viz_expands_submodels_in_every_format(self):
        io = self.dir / "m.io"
        server.create_model(str(io))
        server.add_parts(str(io), test_server.bricks(0, 20, 100))
        server.create_submodel(str(io), "g", [1, 2])
        server.convert_model(str(io), str(self.dir / "m.mpd"))
        images = []
        for name in ("m.io", "m.mpd"):
            out = self.dir / f"{name}.png"
            r = self.viz(SKILL, "render", self.dir / name, out, "0,8")
            self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)  # "!! no geometry" would be printed
            images.append(out.read_bytes())
        self.assertEqual(*images)

    def test_helmet_panels(self):
        """Height maps, seams and the choice of plates need no real part geometry."""
        code = """
import random, sys
sys.path.insert(0, sys.argv[1])
import helmet
cells = {(u, v) for u in range(-4, 4) for v in range(0, 4)}
def panel():
    return helmet.Panel("front", None, (-4, 4), (0, 4), None, {"studs": cells, "cover": cells}, 14)
p = panel().vault((2, 3, 4, 5), (0, 0, 1, 9), 0)
assert p.H[0].tolist() == [1, 1, 2, 2, 2, 2, 1, 1] and p.height(-3, 3) == p.height(2, 3) == 4
p = panel().set(-4, 4, 0, 4, 2).smooth()
helmet.seat_bounds = lambda part: ((0, 0, 0), (40, 8, 20))         # every tile is longest along x
sizes = {q: d for d, q in helmet.TILES.items()}
crossing = lambda: [c for c in p._caps(p.H - 1) if c[2] < 0 < c[2] + sizes[c[0]][c[5] == "-v"]]
assert crossing()
p.seam(0)
assert not crossing()
p = panel().set(-4, 4, 0, 4, 1)
used = lambda rare: {c[0] for c in p._try(p.H, random.Random(1), 71, rare)[2]}
big = used({})
assert not big & used({14: big}) and used({4: big}) == big
"""
        r = subprocess.run([sys.executable, "-c", code, str(SKILL / "scripts")], capture_output=True, text=True, cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_brickheadz_module(self):
        """What works without real part geometry: the pure helpers and the checks of the arguments."""
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import lego
before = dict(lego.SEAT)
import brickheadz as bh
assert all(lego.SEAT[k] == v for k, v in before.items())          # nothing helmets rely on is changed
assert bh.runs([4, 15, 15, 4]) == [(0, 1, 4), (1, 2, 15), (3, 1, 4)]
b = bh.BrickHead(lego.Model("x"))
assert b.LEGS + 4 == b.TORSO and b.TORSO + 7 == b.NECK and b.HEAD + 10 == b.CROWN
for size in (3, 4):                                               # sym=True mirrors about the middle of the cube
    p = bh._Panel("front", None, (-5, 5), (0, 3), None, {"studs": set(), "cover": set()}, 1)
    p.odd = size % 2
    p.set(-1, 0, 0, 1, 2, sym=True)
    assert p.height(-1, 0) == 2 and p.height(1 if size == 3 else 0, 0) == 2 and p.H.sum() == 4
for wrong in (lambda: bh.BrickHead(lego.Model("x"), size=5), lambda: b.legs([1, 2]), lambda: b.torso([[1, 2]])):
    try:
        wrong()
    except ValueError:
        continue
    raise AssertionError("bad arguments accepted")
"""
        r = subprocess.run([sys.executable, "-c", code, str(SKILL / "scripts")], capture_output=True, text=True, cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
