import os
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def data_dir() -> Path:
    """Where the cache, the move journal and the model live."""
    override = os.environ.get("SIFTMAP_HOME")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "siftmap"
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support/siftmap"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "siftmap"
    base.mkdir(parents=True, exist_ok=True)
    return base


def model_name() -> str:
    return os.environ.get("SIFTMAP_MODEL", DEFAULT_MODEL)


@dataclass(frozen=True)
class ScanOptions:
    include_hidden: bool = False
    # Folders with a .git inside. Deleting "duplicate" sources there breaks builds.
    include_repos: bool = False


@dataclass(frozen=True)
class GraphOptions:
    text_threshold: float = 0.55
    image_threshold: float = 0.86
    show_singles: bool = False
    max_nodes: int = 1500
