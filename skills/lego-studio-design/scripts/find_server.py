"""Finds and imports the MCP server module (server.py of BrickLink-Studio-MCP) as `server`.

Looked up in the folder named by BRICKLINK_STUDIO_MCP_DIR, then in the folders above this file, which works
in the repository itself and when the skill folder is linked. A copied skill needs the variable.
"""
import os
import sys
from pathlib import Path


def _is_ours(folder: Path) -> bool:
    f = folder / "server.py"  # a project may well have an unrelated server.py
    return f.is_file() and '"bricklink-studio"' in f.read_text(encoding="utf-8", errors="replace")


def _find() -> Path:
    env = os.environ.get("BRICKLINK_STUDIO_MCP_DIR")
    folders = [Path(env).expanduser().resolve()] if env else list(Path(__file__).resolve().parents)
    for folder in folders:
        if _is_ours(folder):
            return folder
    where = f"in BRICKLINK_STUDIO_MCP_DIR ({env})" if env else "above the skill folder"
    sys.exit(f"BrickLink-Studio-MCP's server.py was not found {where}. "
             "Set BRICKLINK_STUDIO_MCP_DIR to the folder of the cloned repository.")


sys.path.insert(0, str(_find()))
import server  # noqa: E402,F401
