"""Small-sample statistics used in the evaluation report (stdlib only)."""

from __future__ import annotations

import math
import random
from collections import Counter


def binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def upper_bound_one_sided(k: int, n: int, conf: float = 0.95) -> float:
    """Exact (Clopper-Pearson) one-sided upper bound on an error rate.

    For k = 0 this is 1 - 0.05**(1/n), which the spec's rule of thumb 3/n
    approximates (150 passages: exact 1.98%, 3/n = 2.00%).
    """
    if n == 0:
        return float("nan")
    if k >= n:
        return 1.0
    alpha = 1 - conf
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def rule_of_three(n: int) -> float:
    return 3 / n if n else float("nan")


def wilson_interval(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def cluster_bootstrap_rate(flags_by_cluster: dict, reps: int = 5000, seed: int = 0,
                           conf: float = 0.95) -> tuple[float, float]:
    """Percentile interval for an error rate when passages from one source may
    be correlated: resample whole sources (clusters), not single passages."""
    clusters = list(flags_by_cluster.values())
    if not clusters:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    rates = []
    for _ in range(reps):
        sample = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        n = sum(len(c) for c in sample)
        k = sum(sum(c) for c in sample)
        rates.append(k / n if n else 0.0)
    rates.sort()
    a = (1 - conf) / 2
    return rates[int(a * reps)], rates[min(reps - 1, int((1 - a) * reps))]


def effective_word_count(counts: Counter) -> float:
    """Kish effective sample size of a passage's word draws: (sum c)^2 / sum c^2.

    Every occurrence of a word shares one colour, so a passage with N words
    behaves like n_eff independent coin flips. Under a random key the score's
    standard deviation is roughly 0.5 / sqrt(n_eff); repetition lowers n_eff
    and widens the spread of unmarked scores.
    """
    tot = sum(counts.values())
    sq = sum(c * c for c in counts.values())
    return tot * tot / sq if sq else 0.0


def normal_tail_above(threshold: float, n_eff: float) -> float:
    """Approximate P(score > threshold) for unmarked text with n_eff draws."""
    if n_eff <= 0:
        return float("nan")
    sd = 0.5 / math.sqrt(n_eff)
    z = (threshold - 0.5) / sd
    return 0.5 * math.erfc(z / math.sqrt(2))
