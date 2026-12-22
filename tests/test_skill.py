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


if __name__ == "__main__":
    unittest.main()
