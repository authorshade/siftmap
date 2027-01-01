import logging
import os
import zlib
from collections import Counter
from pathlib import Path
from typing import Protocol

import numpy as np

from siftmap.config import data_dir, model_name
from siftmap.keywords import words

log = logging.getLogger(__name__)

CHUNK_CHARS = 700
MAX_CHUNKS = 6


class Embedder(Protocol):
    name: str
    # Scores from different embedders are not comparable, so each brings its own default.
    threshold: float
    floor: float

    def embed(self, texts: list[str]) -> np.ndarray: ...

    def finish(self, vectors: np.ndarray) -> np.ndarray:
        """Turn stored vectors into unit vectors, with the whole collection at hand."""
        ...


def split_chunks(text: str) -> list[str]:
    """Pick evenly spaced pieces, because the model only reads the first ~128 tokens."""
    if len(text) <= CHUNK_CHARS:
        return [text]
    count = min(MAX_CHUNKS, -(-len(text) // CHUNK_CHARS))
    starts = np.linspace(0, len(text) - CHUNK_CHARS, count).astype(int)
    return [text[s : s + CHUNK_CHARS] for s in starts]


def unit_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


def without_common_part(vectors: np.ndarray) -> np.ndarray:
    """Take out what all files of the folder share, such as the language or a formal tone.

    Otherwise any two reports in the same language look related. The average of a few
    files says little, so it counts less in small folders.
    """
    unit = unit_rows(vectors)
    share = len(unit) / (len(unit) + 30)
    return unit_rows(unit - share * unit.mean(axis=0)).astype(np.float32)


class SemanticEmbedder:
    threshold = 0.45
    floor = 0.25

    def __init__(self, download: bool = False):
        _quiet_downloads()
        from fastembed import TextEmbedding

        self.name = model_name()
        self._model = TextEmbedding(
            self.name,
            cache_dir=str(model_dir()),
            threads=max(1, (os.cpu_count() or 2) // 2),
            local_files_only=not download,
        )

    def embed(self, texts: list[str]) -> np.ndarray:
        chunks = [split_chunks(t) for t in texts]
        flat = [c for group in chunks for c in group]
        encoded = unit_rows(np.asarray(list(self._model.embed(flat, batch_size=16)), np.float32))
        rows, at = [], 0
        for group in chunks:
            rows.append(encoded[at : at + len(group)].mean(axis=0))
            at += len(group)
        return unit_rows(np.stack(rows)).astype(np.float32)

    def finish(self, vectors: np.ndarray) -> np.ndarray:
        return without_common_part(vectors)


class WordEmbedder:
    """Hashed word counts with TF-IDF weights. Used until the model is downloaded.

    It finds texts that share vocabulary, not texts that mean the same thing.
    """

    name = "words-v1"
    threshold = 0.30
    floor = 0.12
    dims = 2048

    def embed(self, texts: list[str]) -> np.ndarray:
        rows = np.zeros((len(texts), self.dims), np.float32)
        for row, text in zip(rows, texts, strict=True):
            for word, count in Counter(words(text)).items():
                # The first five letters are a fair stem for both Turkish and English.
                row[zlib.crc32(word[:5].encode()) % self.dims] += count
        return np.log1p(rows)

    def finish(self, vectors: np.ndarray) -> np.ndarray:
        seen_in = (vectors > 0).sum(axis=0)
        idf = np.log((1 + len(vectors)) / (1 + seen_in)) + 0.1
        return unit_rows(vectors * idf.astype(np.float32))


def _quiet_downloads() -> None:
    """The libraries suggest tokens and call a model that is not there yet an error."""
    from loguru import logger  # comes with fastembed

    logger.disable("fastembed")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)


def model_dir() -> Path:
    path = data_dir() / "models"
    path.mkdir(exist_ok=True)
    return path


def load_embedder() -> Embedder:
    """The semantic model if it is on disk, word matching otherwise. Never goes online."""
    try:
        return SemanticEmbedder()
    except ImportError:
        log.info("fastembed is not installed, comparing texts by words")
    except Exception as exc:
        # fastembed raises plain ValueError for a missing model
        log.info("Model not available (%s), comparing texts by words", exc)
    return WordEmbedder()


def download_model() -> None:
    SemanticEmbedder(download=True).embed(["ready"])
