import numpy as np

NEIGHBOURS = 12
BLOCK = 512


def nearest_pairs(
    unit: np.ndarray, floor: float, neighbours: int = NEIGHBOURS
) -> list[tuple[int, int, float]]:
    """Pairs of rows whose cosine is at least floor, at most `neighbours` per row.

    Works block by block, so memory grows with the number of files and not its square.
    """
    count = len(unit)
    if count < 2:
        return []
    keep = min(neighbours, count - 1)
    best: dict[tuple[int, int], float] = {}
    for start in range(0, count, BLOCK):
        scores = unit[start : start + BLOCK] @ unit.T
        rows = np.arange(len(scores))
        scores[rows, rows + start] = -2.0
        top = np.argpartition(scores, -keep, axis=1)[:, -keep:]
        for row in rows:
            a = int(row + start)
            for b in top[row]:
                score = float(scores[row, b])
                if score >= floor:
                    best[(min(a, int(b)), max(a, int(b)))] = min(score, 1.0)
    return [(a, b, score) for (a, b), score in best.items()]


def nearest_images(bits: list[bytes], floor: float) -> list[tuple[int, int, float]]:
    """Same, for perceptual hashes. The score is the share of matching bits."""
    if len(bits) < 2:
        return []
    raw = np.frombuffer(b"".join(bits), np.uint8).reshape(len(bits), -1)
    # With bits as -1/+1 the cosine is 1 - 2 * distance / length.
    signs = np.unpackbits(raw, axis=1).astype(np.float32) * 2 - 1
    signs /= np.sqrt(signs.shape[1])
    return [(a, b, (score + 1) / 2) for a, b, score in nearest_pairs(signs, 2 * floor - 1)]
