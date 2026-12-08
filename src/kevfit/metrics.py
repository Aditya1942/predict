"""Per-Match losses and their aggregation; the paired bootstrap.

Every metric is a per-Match loss vector plus an aggregator (mean, or root of the mean for RMSE), so the same
resampled Match indices score both sides of a paired difference.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

RESULT_ORDER = ("home", "draw", "away")  # the Ranked Probability Score's order
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 0
_EPS = 1e-15


def one_hot(outcome: np.ndarray) -> np.ndarray:
    """Outcome indices (0 home, 1 draw, 2 away) -> n×3 one-hot."""
    return np.eye(3)[outcome]


def rps(probs: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Ranked Probability Score per Match: Σ_{k=1..2} (cumF_k − cumO_k)² / 2, order home → draw → away."""
    cum_f = np.cumsum(probs, axis=1)[:, :2]
    cum_o = np.cumsum(one_hot(outcome), axis=1)[:, :2]
    return ((cum_f - cum_o) ** 2).sum(axis=1) / 2


def brier3(probs: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Multi-class Brier per Match, summed over the 3 classes (0–2)."""
    return ((probs - one_hot(outcome)) ** 2).sum(axis=1)


def logloss3(probs: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(probs[np.arange(len(outcome)), outcome], _EPS, 1.0))


def brier2(p: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Binary Brier per Match: (p − o)²."""
    return (p - outcome) ** 2


def logloss2(p: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    p = np.clip(p, _EPS, 1 - _EPS)
    return -(outcome * np.log(p) + (1 - outcome) * np.log(1 - p))


def squared_error(pred: np.ndarray, actual: np.ndarray) -> np.ndarray:
    return (pred - actual) ** 2


def absolute_error(pred: np.ndarray, actual: np.ndarray) -> np.ndarray:
    return np.abs(pred - actual)


Aggregate = Callable[[np.ndarray], float]


def mean(losses: np.ndarray) -> float:
    return float(np.mean(losses))


def root_mean(losses: np.ndarray) -> float:
    return float(np.sqrt(np.mean(losses)))


@dataclass(frozen=True)
class Difference:
    """A − B on the same Matches: point estimate and percentile CI from the paired bootstrap."""

    point: float
    low: float
    high: float

    @property
    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0


def paired_bootstrap(
    losses_a: np.ndarray,
    losses_b: np.ndarray,
    aggregate: Aggregate = mean,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    level: float = 0.95,
) -> Difference:
    """Resample Matches with replacement; both sides use the same indices. Percentile interval."""
    if losses_a.shape != losses_b.shape or losses_a.ndim != 1:
        raise ValueError("paired losses must be 1-D and the same length")
    n = len(losses_a)
    rng = np.random.default_rng(seed)
    diffs = np.empty(resamples)
    for i in range(resamples):
        idx = rng.integers(0, n, size=n)
        diffs[i] = aggregate(losses_a[idx]) - aggregate(losses_b[idx])
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(diffs, [tail, 100 - tail])
    return Difference(aggregate(losses_a) - aggregate(losses_b), float(low), float(high))


def reliability(p: np.ndarray, outcome: np.ndarray, bins: int = 10) -> list[tuple[float, float, float, int]]:
    """Equal-width bins on [0, 1]: (bin low, mean prediction, observed frequency, n); empty bins skipped."""
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    rows = []
    for b in range(bins):
        mask = which == b
        if mask.any():
            rows.append((float(edges[b]), float(p[mask].mean()), float(outcome[mask].mean()), int(mask.sum())))
    return rows


def classwise_ece(p: np.ndarray, label: np.ndarray, bins: int = 10) -> float:
    """Classwise expected calibration error: for each class k, Σ_bins (n_b / n) |mean p_k − freq(label = k)| over
    10 equal-width bins of p_k; averaged over classes. p is [n, K], label the class index."""
    n, k = p.shape
    out = []
    for c in range(k):
        rows = reliability(p[:, c], (label == c).astype(float), bins)
        out.append(sum(cnt / n * abs(pred - obs) for _, pred, obs, cnt in rows))
    return float(np.mean(out))
