"""Earlier versions of a model file, kept in the folder <file>.history next to it.

Every version is a complete model file that can be opened like any other. index.json says what made each version and
which one it was made from, so an edit after an undo starts a new branch and nothing is lost.
"""
import filecmp
import json
import os
import shutil
import time
from pathlib import Path

MAX_VERSIONS = 50
MAX_BYTES = 200_000_000
OUTSIDE = "saved outside the server"  # e.g. by the user, in Studio


class History:
    def __init__(self, path: Path):
        self.path = path
        self.folder = path.with_name(path.name + ".history")
        self.versions: dict[int, dict] = {}  # number -> {"parent", "time", "action"}
        self.current: int | None = None      # the version the model file is a copy of
        files = {int(p.stem): p for p in self.folder.glob("*" + path.suffix) if p.stem.isdigit()}
        self.next = max(files, default=0) + 1
        try:
            index = json.loads((self.folder / "index.json").read_text(encoding="utf-8"))
            self.versions = {v["version"]: {k: v[k] for k in ("parent", "time", "action")}
                             for v in index["versions"] if v["version"] in files}
            self.current = index["current"] if index["current"] in self.versions else None
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError):  # damaged: the versions themselves are still there
            parent = None
            for n in sorted(files):
                made = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(files[n].stat().st_mtime))
                self.versions[n] = {"parent": parent, "time": made, "action": "unknown"}
                parent = n

    def file(self, version: int) -> Path:
        return self.folder / f"{version:04d}{self.path.suffix}"

    def changed_outside(self) -> bool:
        """Whether the model file is not the current version, i.e. something else has written it."""
        return self.path.exists() and (
            self.current is None or not filecmp.cmp(self.path, self.file(self.current), shallow=False))

    def sync(self) -> None:
        """Make sure that the present contents of the model file are kept as a version."""
        if self.changed_outside():
            self.commit(self.store(self.path), OUTSIDE)
        elif not self.path.exists():
            self.current = None

    def store(self, source: Path) -> int:
        """Copy a file into the folder; it only becomes a version with commit()."""
        self.folder.mkdir(exist_ok=True)
        version = self.next
        try:
            shutil.copyfile(source, self.file(version))
        except OSError:
            self.discard(version)
            raise
        self.next += 1
        return version

    def discard(self, version: int) -> None:
        self.file(version).unlink(missing_ok=True)

    def commit(self, version: int, action: str) -> None:
        """Add a stored file as a version made from the current one, and make it the current one."""
        self.versions[version] = {"parent": self.current, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "action": action}
        self.current = version
        self._prune()
        self.save()

    def _prune(self) -> None:
        size = {n: self.file(n).stat().st_size for n in self.versions}
        keep = {self.current, self.versions[self.current]["parent"]}
        for n in sorted(self.versions):
            if len(self.versions) <= MAX_VERSIONS and sum(size.values()) <= MAX_BYTES:
                break
            if n not in keep:
                self.discard(n)
                del self.versions[n], size[n]

    def save(self) -> None:
        index = {"current": self.current, "versions": [{"version": n, **v} for n, v in sorted(self.versions.items())]}
        tmp = self.folder / "index.json.tmp"
        tmp.write_text(json.dumps(index, indent=1), encoding="utf-8")
        os.replace(tmp, self.folder / "index.json")

    # ---- where to go --------------------------------------------------------
    def earlier(self, steps: int) -> list[int]:
        """The versions to go back through, nearest first."""
        out, at = [], self.current
        for _ in range(steps):
            if self.versions[at]["action"] == OUTSIDE:
                raise ValueError(
                    f"Version {at} was saved outside the server, e.g. by the user in Studio; undo does not go back past "
                    f"it. Ask the user before dropping that work; restore_version can do it (see list_versions).")
            at = self.versions[at]["parent"]
            if at not in self.versions:
                raise ValueError(f"Only {len(out)} edits can be undone" if out else "Nothing to undo")
            out.append(at)
        return out

    def later(self, steps: int) -> list[int]:
        """The versions to go forward through: always the newest one that was made from the present one."""
        out, at = [], self.current
        for _ in range(steps):
            at = max((n for n, v in self.versions.items() if v["parent"] == at), default=None)
            if at is None:
                raise ValueError(f"Only {len(out)} edits can be redone" if out else "Nothing to redo")
            out.append(at)
        return out
