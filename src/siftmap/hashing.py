import hashlib
from collections import defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

CHUNK = 1024 * 1024
HEAD = 64 * 1024
# Equal files this small are mostly defaults like "{}", deleting them frees nothing.
MIN_SIZE = 100


def sha256_file(path: Path, limit: int | None = None) -> str:
    digest = hashlib.sha256()
    left = limit
    with open(path, "rb") as handle:
        while left is None or left > 0:
            block = handle.read(CHUNK if left is None else min(CHUNK, left))
            if not block:
                break
            digest.update(block)
            if left is not None:
                left -= len(block)
    return digest.hexdigest()


def find_duplicates(
    files: Iterable[tuple[int, Path, int]],
    full_hash: Callable[[int, Path], str] = lambda _id, path: sha256_file(path),
    on_error: Callable[[Path, OSError], None] = lambda path, exc: None,
) -> dict[str, list[int]]:
    """Group (id, path, size) entries by content.

    Most files have a unique size and are never opened. The rest are compared on
    their first 64 KB, and only what still collides is read to the end.
    """
    by_size: dict[int, list[tuple[int, Path]]] = defaultdict(list)
    for file_id, path, size in files:
        if size >= MIN_SIZE:
            by_size[size].append((file_id, path))

    groups: dict[str, list[int]] = {}
    for size, same_size in by_size.items():
        if len(same_size) < 2:
            continue
        by_head: dict[str, list[tuple[int, Path]]] = defaultdict(list)
        seen_inodes = set()
        for file_id, path in same_size:
            try:
                info = path.stat()
                inode = (info.st_dev, info.st_ino)
                # Two hard links share the same bytes on disk, removing one frees nothing.
                if info.st_ino and inode in seen_inodes:
                    continue
                seen_inodes.add(inode)
                by_head[sha256_file(path, HEAD)].append((file_id, path))
            except OSError as exc:
                on_error(path, exc)

        for head, same_head in by_head.items():
            if len(same_head) < 2:
                continue
            by_full: dict[str, list[int]] = defaultdict(list)
            for file_id, path in same_head:
                try:
                    digest = head if size <= HEAD else full_hash(file_id, path)
                except OSError as exc:
                    on_error(path, exc)
                    continue
                by_full[digest].append(file_id)
            groups.update({d: ids for d, ids in by_full.items() if len(ids) > 1})
    return groups
