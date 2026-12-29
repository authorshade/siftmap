import json
import os
import re
import shutil
import time
from pathlib import Path

from siftmap.cache import Cache
from siftmap.pipeline import FileRecord, ScanResult
from siftmap.trash import TrashError, move_to_trash

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


class ActionError(ValueError):
    pass


class LastCopyError(ActionError):
    """The request would remove every copy of some files."""

    def __init__(self, names: list[str]):
        super().__init__("This would remove every copy of: " + ", ".join(names[:5]))
        self.names = names


def _pick(result: ScanResult, ids: list[int]) -> list[FileRecord]:
    records = [result.files[i] for i in dict.fromkeys(ids) if i in result.files]
    if not records:
        raise ActionError("None of these files are in the current scan")
    return records


def _unchanged(record: FileRecord) -> bool:
    try:
        info = record.path.stat()
    except OSError:
        return False
    return info.st_size == record.size and info.st_mtime_ns == record.mtime_ns


def _problem(result: ScanResult, record: FileRecord) -> str | None:
    """Things may have moved since the scan, so look again right before touching a file."""
    if not record.path.exists():
        return "No longer there"
    if not record.path.resolve().is_relative_to(result.root):
        return "Outside the scanned folder"
    if not _unchanged(record):
        return "Changed since the scan"
    return None


def trash_files(result: ScanResult, ids: list[int], allow_last_copy: bool = False) -> dict:
    records = _pick(result, ids)
    if not allow_last_copy:
        chosen = {r.id for r in records}
        lost = [
            group[0].path.name
            for group in result.duplicates().values()
            if any(r.id in chosen for r in group)
            and not any(r.id not in chosen and _unchanged(r) for r in group)
        ]
        if lost:
            raise LastCopyError(lost)

    done, failed = [], []
    for record in records:
        problem = _problem(result, record)
        if problem is None:
            try:
                move_to_trash(record.path)
            except TrashError as exc:
                problem = str(exc)
        if problem:
            failed.append({"name": record.path.name, "reason": problem})
        else:
            done.append(record.id)
            result.remove(record.id)
    return {"done": done, "failed": failed}


def clean_folder_name(raw: str) -> str:
    name = raw.strip().rstrip(". ")
    if not name or len(name) > 120 or _BAD_CHARS.search(name) or _RESERVED.fullmatch(name):
        raise ActionError("Not a valid folder name")
    return name


def free_path(path: Path) -> Path:
    """path itself, or the same name with (2), (3)... if it is taken."""
    candidate, number = path, 2
    while os.path.lexists(candidate):
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


class MoveJournal:
    """Remembers moves so they can be undone, also after a restart."""

    KEEP = 50

    def __init__(self, path: Path):
        self._path = path

    def _load(self) -> list[dict]:
        try:
            return json.loads(self._path.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, batches: list[dict]) -> None:
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(batches[-self.KEEP :], ensure_ascii=False), "utf-8")
        temporary.replace(self._path)

    def last(self) -> dict | None:
        batches = self._load()
        return batches[-1] if batches else None

    def add(self, folder: Path, moves: list[tuple[Path, Path]]) -> None:
        batch = {
            "time": int(time.time()),
            "folder": str(folder),
            "moves": [[str(a), str(b)] for a, b in moves],
        }
        self._save([*self._load(), batch])

    def replace_last(self, moves: list[list[str]]) -> None:
        batches = self._load()
        if moves:
            batches[-1]["moves"] = moves
        else:
            batches.pop()
        self._save(batches)


def collect_files(
    result: ScanResult, ids: list[int], name: str, journal: MoveJournal, cache: Cache
) -> dict:
    """Move files into a new folder directly under the scanned root."""
    records = _pick(result, ids)
    folder = free_path(result.root / clean_folder_name(name))

    failed, ready = [], []
    taken: set[str] = set()
    for record in records:
        problem = _problem(result, record)
        if problem:
            failed.append({"name": record.path.name, "reason": problem})
            continue
        target, number = folder / record.path.name, 2
        while target.name.casefold() in taken:
            target = folder / f"{record.path.stem} ({number}){record.path.suffix}"
            number += 1
        taken.add(target.name.casefold())
        ready.append((record, target))
    if not ready:
        return {"folder": None, "done": [], "failed": failed}

    folder.mkdir()
    # Written before the first move: a crash half way still leaves something to undo.
    journal.add(folder, [(record.path, target) for record, target in ready])
    done = []
    for record, target in ready:
        try:
            shutil.move(record.path, target)
        except OSError as exc:
            failed.append({"name": record.path.name, "reason": exc.strerror or str(exc)})
            continue
        cache.move(record.path, target)
        record.path = target
        done.append(record.id)
    cache.commit()
    if not done:
        journal.replace_last([])
        folder.rmdir()
    return {"folder": str(folder) if done else None, "done": done, "failed": failed}


def undo_last_move(result: ScanResult | None, journal: MoveJournal, cache: Cache) -> dict:
    batch = journal.last()
    if batch is None:
        raise ActionError("Nothing to undo")
    by_path = {r.path: r for r in result.files.values()} if result else {}
    done, failed, remaining = [], [], []
    for old, new in batch["moves"]:
        source, target = Path(new), Path(old)
        if not source.exists():
            # Never moved, or deleted by hand since. Nothing left to put back.
            if not target.exists():
                failed.append({"name": source.name, "reason": "No longer there"})
            continue
        if os.path.lexists(target):
            failed.append({"name": source.name, "reason": "The old place is taken"})
            remaining.append([old, new])
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(source, target)
        except OSError as exc:
            failed.append({"name": source.name, "reason": exc.strerror or str(exc)})
            remaining.append([old, new])
            continue
        cache.move(source, target)
        if source in by_path:
            by_path[source].path = target
        done.append(target.name)
    cache.commit()
    journal.replace_last(remaining)
    try:
        Path(batch["folder"]).rmdir()  # only succeeds when empty
    except OSError:
        pass
    return {"done": done, "failed": failed}
