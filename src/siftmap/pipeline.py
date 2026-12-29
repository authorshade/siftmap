import logging
import os
import threading
from collections.abc import Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from siftmap import extractors, images
from siftmap.cache import Cache, Features
from siftmap.config import ScanOptions
from siftmap.embeddings import Embedder
from siftmap.hashing import find_duplicates, sha256_file
from siftmap.keywords import top_words
from siftmap.scanner import walk
from siftmap.similarity import nearest_images, nearest_pairs

log = logging.getLogger(__name__)

WORKERS = max(2, min(4, (os.cpu_count() or 2) // 2))
EMBED_BATCH = 16
MIN_TEXT = 40
SNIPPET = 1500
IMAGE_FLOOR = 0.75


class ScanCancelled(Exception):
    pass


@dataclass
class FileRecord:
    id: int
    path: Path
    size: int
    mtime_ns: int
    kind: str
    features: Features = field(default_factory=Features)
    digest: str | None = None  # only set for files that have an exact copy


@dataclass
class Link:
    a: int
    b: int
    kind: str  # "text" or "image"
    score: float


@dataclass
class ScanResult:
    root: Path
    embedder: str
    text_threshold: float
    text_floor: float
    files: dict[int, FileRecord] = field(default_factory=dict)
    links: list[Link] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    def duplicates(self) -> dict[str, list[FileRecord]]:
        groups: dict[str, list[FileRecord]] = {}
        for record in self.files.values():
            if record.digest:
                groups.setdefault(record.digest, []).append(record)
        return {d: g for d, g in groups.items() if len(g) > 1}

    def remove(self, file_id: int) -> None:
        gone = self.files.pop(file_id)
        if gone.digest is None:
            return
        # Links are stored on one copy only. If that one left, hand them to another.
        heir = next((r.id for r in self.files.values() if r.digest == gone.digest), None)
        if heir is None:
            return
        for link in self.links:
            if link.a == file_id:
                link.a = heir
            if link.b == file_id:
                link.b = heir


class Progress:
    """Shared between the scan thread and the request handlers."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state = {"phase": "listing", "done": 0, "total": 0}
        self.cancelled = threading.Event()

    def start(self, phase: str, total: int = 0) -> None:
        self.check()
        with self._lock:
            self._state = {"phase": phase, "done": 0, "total": total}

    def step(self, amount: int = 1) -> None:
        self.check()
        with self._lock:
            self._state["done"] += amount

    def check(self) -> None:
        if self.cancelled.is_set():
            raise ScanCancelled

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)


def scan(
    root: Path, options: ScanOptions, cache: Cache, embedder: Embedder, progress: Progress
) -> ScanResult:
    result = ScanResult(root, embedder.name, embedder.threshold, embedder.floor)

    def skip(path, reason) -> None:
        result.skipped.append((str(path), str(reason)))

    progress.start("listing")
    for found in walk(root, options, skip):
        file_id = len(result.files)
        kind = extractors.kind_of(found.path)
        result.files[file_id] = FileRecord(file_id, found.path, found.size, found.mtime_ns, kind)
        progress.step()

    try:
        _mark_duplicates(result, cache, progress, skip)
        # Copies share the analysis of the first one.
        copies: dict[str, list[FileRecord]] = {}
        unique: list[FileRecord] = []
        for record in result.files.values():
            if record.digest is None:
                unique.append(record)
            else:
                group = copies.setdefault(record.digest, [])
                if not group:
                    unique.append(record)
                group.append(record)

        vectors = _analyse(unique, cache, embedder, progress)
        for first, *rest in copies.values():
            for record in rest:
                record.features = first.features
    finally:
        cache.commit()

    progress.start("comparing")
    text_ids = sorted(vectors)
    if text_ids:
        matrix = embedder.finish(np.stack([vectors[i] for i in text_ids]))
        for a, b, score in nearest_pairs(matrix, embedder.floor):
            result.links.append(Link(text_ids[a], text_ids[b], "text", score))
    pictures = [r for r in unique if r.features.bits]
    for a, b, score in nearest_images([r.features.bits for r in pictures], IMAGE_FLOOR):
        result.links.append(Link(pictures[a].id, pictures[b].id, "image", score))
    return result


def _mark_duplicates(result: ScanResult, cache: Cache, progress: Progress, skip) -> None:
    progress.start("hashing")

    def full_hash(file_id: int, path: Path) -> str:
        progress.step()
        record = result.files[file_id]
        digest = cache.get_digest(path, record.size, record.mtime_ns)
        if digest is None:
            digest = sha256_file(path)
            cache.put_digest(path, record.size, record.mtime_ns, digest)
        return digest

    entries = ((r.id, r.path, r.size) for r in result.files.values())
    for digest, ids in find_duplicates(entries, full_hash, skip).items():
        for file_id in ids:
            result.files[file_id].digest = digest


def _analyse(
    records: list[FileRecord], cache: Cache, embedder: Embedder, progress: Progress
) -> dict[int, np.ndarray]:
    """Fill in record.features and return one vector per file that has enough text."""
    progress.start("reading", len(records))
    vectors: dict[int, np.ndarray] = {}
    todo: list[FileRecord] = []
    for record in records:
        key = (record.path, record.size, record.mtime_ns)
        cached = cache.get_features(*key)
        if cached is not None:
            record.features = cached
            if cached.has_text:
                vector = cache.get_vector(record.path, embedder.name, record.size, record.mtime_ns)
                if vector is None:
                    todo.append(record)
                    continue
                vectors[record.id] = vector
            progress.step()
        else:
            todo.append(record)

    waiting: list[tuple[FileRecord, str]] = []

    def flush() -> None:
        if not waiting:
            return
        encoded = embedder.embed([text for _, text in waiting])
        for (record, _), vector in zip(waiting, encoded, strict=True):
            vectors[record.id] = vector
            cache.put_vector(record.path, embedder.name, record.size, record.mtime_ns, vector)
        waiting.clear()

    for record, features, text in _read_all(todo):
        record.features = features
        if not features.error:
            # Failures are tried again next time, the file may only have been locked.
            cache.put_features(record.path, record.size, record.mtime_ns, features)
        if features.has_text:
            waiting.append((record, text))
            if len(waiting) >= EMBED_BATCH:
                flush()
                cache.commit()
        progress.step()
    flush()
    return vectors


def _read_all(records: Iterable[FileRecord]) -> Iterator[tuple[FileRecord, Features, str]]:
    """read_file over a small thread pool, without queueing every text in memory."""
    source = iter(records)
    pool = ThreadPoolExecutor(WORKERS)
    running = {}
    try:
        while True:
            while len(running) < WORKERS * 2 and (record := next(source, None)) is not None:
                running[pool.submit(read_file, record)] = record
            if not running:
                return
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                yield running.pop(future), *future.result()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def read_file(record: FileRecord) -> tuple[Features, str]:
    try:
        if record.kind == "image":
            info = images.describe_image(record.path)
            return Features(width=info.width, height=info.height, bits=info.bits), ""
        if record.kind in {"document", "code"}:
            text = extractors.extract_text(record.path, record.size)
            features = Features(
                keywords=top_words(text), snippet=text[:SNIPPET], has_text=len(text) >= MIN_TEXT
            )
            return features, text
    except Exception as exc:
        # Parsers fail in every way imaginable on damaged files. One of them must not
        # stop the scan, the file just ends up without content links.
        log.debug("Could not read %s", record.path, exc_info=True)
        return Features(error=f"{type(exc).__name__}: {exc}"[:200]), ""
    return Features(), ""
