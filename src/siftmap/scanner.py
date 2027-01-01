import os
import stat
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from siftmap.config import ScanOptions

SKIP_DIRS = {
    "$recycle.bin",
    "system volume information",
    "node_modules",
    "__pycache__",
    "venv",
    ".venv",
    "site-packages",
}
SKIP_FILES = {"thumbs.db", "desktop.ini", ".ds_store"}

# Reading a OneDrive placeholder makes Windows download the file.
_CLOUD_ONLY = 0x00001000 | 0x00040000 | 0x00400000  # OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS
_HIDDEN_OR_SYSTEM = 0x2 | 0x4


class UnsafeRootError(ValueError):
    pass


@dataclass(frozen=True)
class FoundFile:
    path: Path
    size: int
    mtime_ns: int


def check_root(raw: str | Path) -> Path:
    """Resolve the folder to scan and refuse the ones nobody should clean up with a tool."""
    text = str(raw).strip().strip('"')
    if not text:
        raise UnsafeRootError("No folder given")
    root = Path(text).expanduser()
    if not root.is_absolute():
        raise UnsafeRootError("Use a full path")
    try:
        root = root.resolve(strict=True)
    except OSError as exc:
        raise UnsafeRootError(f"Folder not found: {text}") from exc
    if not root.is_dir():
        raise UnsafeRootError(f"Not a folder: {root}")

    if sys.platform == "win32":
        env = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
        blocked = [Path(os.environ[name]).resolve() for name in env if os.environ.get(name)]
        system_drive = Path(os.environ.get("SystemDrive", "C:") + "\\")
        exact = [system_drive]
    else:
        names = ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr")
        # On macOS /etc is a link to /private/etc, and root is already resolved.
        blocked = [Path(p).resolve() for p in (*names, "/System", "/Library", "/Applications")]
        exact = [Path("/")]
    if root in exact or any(root == b or b in root.parents for b in blocked):
        raise UnsafeRootError(f"{root} is a system folder")
    return root


def is_hidden(entry: os.DirEntry) -> bool:
    attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return entry.name.startswith(".") or bool(attrs & _HIDDEN_OR_SYSTEM)


def _is_link(entry: os.DirEntry) -> bool:
    if entry.is_symlink():
        return True
    is_junction = getattr(entry, "is_junction", None)
    if is_junction is not None:
        return is_junction()
    # Python 3.11 has no is_junction
    attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return entry.is_dir(follow_symlinks=False) and bool(attrs & 0x400)


def walk(
    root: Path,
    options: ScanOptions,
    on_skip: Callable[[str, str], None] = lambda path, reason: None,
) -> Iterator[FoundFile]:
    """Yield regular files under root. Links are never followed."""
    pending = [root]
    while pending:
        folder = pending.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
        except OSError as exc:
            on_skip(str(folder), exc.strerror or "unreadable")
            continue

        if folder != root and not options.include_repos:
            if any(e.name == ".git" for e in entries):
                on_skip(str(folder), "git repository")
                continue

        for entry in entries:
            try:
                if _is_link(entry):
                    continue
                info = entry.stat(follow_symlinks=False)
                attrs = getattr(info, "st_file_attributes", 0)
                if is_hidden(entry) and not options.include_hidden:
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() not in SKIP_DIRS and entry.name != ".git":
                        pending.append(Path(entry.path))
                elif stat.S_ISREG(info.st_mode):
                    if entry.name.lower() in SKIP_FILES:
                        continue
                    if attrs & _CLOUD_ONLY:
                        on_skip(entry.path, "cloud-only file")
                        continue
                    yield FoundFile(Path(entry.path), info.st_size, info.st_mtime_ns)
            except OSError as exc:
                on_skip(entry.path, exc.strerror or "unreadable")
