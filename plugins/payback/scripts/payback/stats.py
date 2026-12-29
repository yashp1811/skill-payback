"""Compare the cost of two setups from repeated runs."""
from __future__ import annotations

import math
from dataclasses import dataclass


def _t_cdf(x, df):
    """Student's t CDF for x >= 0, by Simpson's rule after x = sqrt(df) * tan(u)."""
    upper = math.atan(x / math.sqrt(df))
    n = 400
    h = upper / n
    total = sum(
        (1 if i in (0, n) else 4 if i % 2 else 2) * math.cos(i * h) ** (df - 1) for i in range(n + 1)
    )
    scale = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(math.pi)
    return 0.5 + scale * total * h / 3


def t_quantile(p, df):
    low, high = 0.0, 1.0
    while _t_cdf(high, df) < p and high < 1e6:
        high *= 2
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if _t_cdf(middle, df) < p else (low, middle)
    return (low + high) / 2


@dataclass(frozen=True)
class Change:
    """Relative cost change, such as -0.2 for 20% cheaper, with a 95% interval."""

    value: float
    low: float
    high: float


def _total(groups):
    """Sum of task means, its variance, and each task's part of that variance."""
    parts, total = [], 0.0
    for costs in groups:
        mean = sum(costs) / len(costs)
        variance = sum((c - mean) ** 2 for c in costs) / (len(costs) - 1)
        parts.append((variance / len(costs), len(costs) - 1))
        total += mean
    return total, parts


def cost_change(baseline, changed, confidence=0.95):
    """Compare lists of costs per task. Every task needs at least two runs per setup.

    Uses the log of the ratio of total costs with a Welch-style t interval, so
    tasks can differ in size and the two setups can differ in spread.
    """
    base_total, base_parts = _total(baseline)
    new_total, new_parts = _total(changed)
    ratio = math.log(new_total / base_total)
    parts = [(v / base_total**2, df) for v, df in base_parts]
    parts += [(v / new_total**2, df) for v, df in new_parts]
    variance = sum(v for v, _ in parts)
    if variance == 0:
        return Change(math.expm1(ratio), math.expm1(ratio), math.expm1(ratio))
    df = variance**2 / sum(v**2 / d for v, d in parts)
    margin = t_quantile((1 + confidence) / 2, df) * math.sqrt(variance)
    return Change(math.expm1(ratio), math.expm1(ratio - margin), math.expm1(ratio + margin))
