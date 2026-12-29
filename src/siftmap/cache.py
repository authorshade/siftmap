import json
import sqlite3
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# Bump when extraction or hashing changes, old rows are dropped.
SCHEMA = 1


@dataclass
class Features:
    keywords: list[str] = field(default_factory=list)
    snippet: str = ""
    has_text: bool = False
    width: int = 0
    height: int = 0
    bits: bytes | None = None
    error: str = ""


class Cache:
    """Results per file, valid while its size and modification time stay the same."""

    def __init__(self, path: Path | str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        if self._db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA:
            for table in ("features", "digests", "vectors"):
                self._db.execute(f"DROP TABLE IF EXISTS {table}")
        self._db.executescript(
            f"""
            PRAGMA user_version = {SCHEMA};
            CREATE TABLE IF NOT EXISTS features (
                path TEXT PRIMARY KEY, size INT, mtime INT, data TEXT, bits BLOB);
            CREATE TABLE IF NOT EXISTS digests (
                path TEXT PRIMARY KEY, size INT, mtime INT, sha256 TEXT);
            CREATE TABLE IF NOT EXISTS vectors (
                path TEXT, model TEXT, size INT, mtime INT, vector BLOB,
                PRIMARY KEY (path, model));
            """
        )

    def _get(self, sql: str, args: tuple):
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _put(self, sql: str, args: tuple) -> None:
        with self._lock:
            self._db.execute(sql, args)

    def get_features(self, path: Path, size: int, mtime: int) -> Features | None:
        row = self._get(
            "SELECT data, bits FROM features WHERE path=? AND size=? AND mtime=?",
            (str(path), size, mtime),
        )
        return Features(**json.loads(row[0]), bits=row[1]) if row else None

    def put_features(self, path: Path, size: int, mtime: int, features: Features) -> None:
        data = dict(features.__dict__)
        bits = data.pop("bits")
        self._put(
            "INSERT OR REPLACE INTO features VALUES (?,?,?,?,?)",
            (str(path), size, mtime, json.dumps(data), bits),
        )

    def get_digest(self, path: Path, size: int, mtime: int) -> str | None:
        row = self._get(
            "SELECT sha256 FROM digests WHERE path=? AND size=? AND mtime=?",
            (str(path), size, mtime),
        )
        return row[0] if row else None

    def put_digest(self, path: Path, size: int, mtime: int, digest: str) -> None:
        self._put(
            "INSERT OR REPLACE INTO digests VALUES (?,?,?,?)", (str(path), size, mtime, digest)
        )

    def get_vector(self, path: Path, model: str, size: int, mtime: int) -> np.ndarray | None:
        row = self._get(
            "SELECT vector FROM vectors WHERE path=? AND model=? AND size=? AND mtime=?",
            (str(path), model, size, mtime),
        )
        return np.frombuffer(row[0], np.float32) if row else None

    def put_vector(self, path: Path, model: str, size: int, mtime: int, vector: np.ndarray) -> None:
        self._put(
            "INSERT OR REPLACE INTO vectors VALUES (?,?,?,?,?)",
            (str(path), model, size, mtime, vector.astype(np.float32).tobytes()),
        )

    def move(self, old: Path, new: Path) -> None:
        for table in ("features", "digests", "vectors"):
            self._put(f"UPDATE OR REPLACE {table} SET path=? WHERE path=?", (str(new), str(old)))

    def commit(self) -> None:
        with self._lock:
            self._db.commit()

    def clear(self) -> None:
        with self._lock:
            for table in ("features", "digests", "vectors"):
                self._db.execute(f"DELETE FROM {table}")
            self._db.commit()
            self._db.execute("VACUUM")

    def close(self) -> None:
        with self._lock:
            self._db.commit()
            self._db.close()
