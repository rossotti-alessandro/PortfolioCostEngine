"""Statistics for comparing extraction pipelines on clustered data (figures nested in documents).

Figures on one page are not independent (one bad OCR pass loses a whole table), so intervals and
paired comparisons resample documents, not figures. Exact tests use integers only; rates are floats
because they are statistics about the benchmark, never money.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n trials (good at 0% and 100%, unlike k/n ± z·se)."""
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def cluster_bootstrap(
    clusters: Sequence[tuple[int, int]], reps: int = 2000, seed: int = 17
) -> tuple[float, float] | None:
    """95% percentile interval of sum(k)/sum(n), resampling clusters (documents) with replacement."""
    if not clusters or sum(n for _, n in clusters) == 0:
        return None
    rnd = random.Random(seed)  # noqa: S311  (statistics, not cryptography)
    m, stats = len(clusters), []
    for _ in range(reps):
        k = n = 0
        for _ in range(m):
            a, b = clusters[rnd.randrange(m)]
            k, n = k + a, n + b
        if n:
            stats.append(k / n)
    stats.sort()
    return stats[int(0.025 * len(stats))], stats[min(len(stats) - 1, int(0.975 * len(stats)))]


def paired_bootstrap(
    clusters: Sequence[tuple[int, int, int]], reps: int = 2000, seed: int = 17
) -> tuple[float, float, float] | None:
    """Difference in rate between pipeline B and reference A on the same gold figures.

    ``clusters``: per document (k_a, k_b, n). Returns (difference, low, high), 95% percentile interval.
    """
    n_all = sum(n for *_, n in clusters)
    if not clusters or n_all == 0:
        return None
    diff = (sum(b for _, b, _ in clusters) - sum(a for a, _, _ in clusters)) / n_all
    rnd = random.Random(seed)  # noqa: S311
    m, stats = len(clusters), []
    for _ in range(reps):
        a = b = n = 0
        for _ in range(m):
            x, y, z = clusters[rnd.randrange(m)]
            a, b, n = a + x, b + y, n + z
        if n:
            stats.append((b - a) / n)
    stats.sort()
    return diff, stats[int(0.025 * len(stats))], stats[min(len(stats) - 1, int(0.975 * len(stats)))]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value: b = figures only the candidate got right, c = only the reference.

    Under "no difference" each discordant figure is a fair coin: p = 2·P(X ≤ min(b, c)), X ~ Bin(b+c, ½).
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values (many pipelines compared with one reference)."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adj, running = [0.0] * len(pvalues), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adj[i] = running
    return adj
