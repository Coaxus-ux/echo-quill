"""Dynamic time warping between two feature sequences (rows are frames)."""

from __future__ import annotations

import numpy as np

MAX_FRAMES = 12000  # 2 minutes at 10 ms: bounds the O(n*m) cost matrix


def local_cost(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Euclidean distance between every frame of `a` and of `b`, per feature dimension."""
    assert a.ndim == 2 and b.ndim == 2 and a.shape[1] == b.shape[1]
    assert 0 < len(a) <= MAX_FRAMES and 0 < len(b) <= MAX_FRAMES, "sequence length out of range"
    aa = (a**2).sum(1)[:, None]
    bb = (b**2).sum(1)[None, :]
    return np.sqrt(np.maximum(aa + bb - 2 * a @ b.T, 0)) / np.sqrt(a.shape[1])


def accumulate(local: np.ndarray) -> np.ndarray:
    """Accumulated cost, filled one anti-diagonal at a time (vectorised)."""
    n, m = local.shape
    acc = np.full((n + 1, m + 1), np.inf)
    acc[0, 0] = 0
    for k in range(2, n + m + 1):
        i = np.arange(max(1, k - m), min(n, k - 1) + 1)
        j = k - i
        best = np.minimum(np.minimum(acc[i - 1, j - 1], acc[i - 1, j]), acc[i, j - 1])
        acc[i, j] = local[i - 1, j - 1] + best
    return acc


def backtrack(acc: np.ndarray, i: int, j: int) -> np.ndarray:
    """Warping path (k x 2, 0-based) from cell (i, j) of `acc` back to the origin."""
    assert 1 <= i < acc.shape[0] and 1 <= j < acc.shape[1]
    path = [(i - 1, j - 1)]
    for _ in range(i + j):
        if i <= 1 and j <= 1:
            break
        step = int(np.argmin((acc[i - 1, j - 1], acc[i - 1, j], acc[i, j - 1])))
        if step == 0:
            i, j = i - 1, j - 1
        elif step == 1:
            i -= 1
        else:
            j -= 1
        path.append((i - 1, j - 1))
    assert path[-1] == (0, 0), "backtrack did not reach the origin"
    return np.array(path[::-1])


def dtw(a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Path-normalised cost, the path (k x 2) and the local cost of each path step."""
    local = local_cost(a, b)
    acc = accumulate(local)
    path = backtrack(acc, len(a), len(b))
    steps = local[path[:, 0], path[:, 1]]
    return float(acc[-1, -1] / len(path)), path, steps


def open_end(a: np.ndarray, b: np.ndarray) -> tuple[int, np.ndarray]:
    """Align all of `a` with a prefix of `b`: the prefix length and the path to it."""
    local = local_cost(a, b)
    acc = accumulate(local)
    js = np.arange(1, len(b) + 1)
    j_end = int(js[np.argmin(acc[-1, 1:] / (len(a) + js))])
    return j_end, backtrack(acc, len(a), j_end)
