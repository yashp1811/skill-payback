"""Check that the statistics can be trusted, using simulated costs with a known answer.

    python benchmarks/calibrate.py

Costs are drawn from skewed (lognormal) distributions, because a few agent runs
always cost far more than the rest. No API calls are made.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/payback/scripts"))

from payback.stats import cost_change

TASK_SIZES = (0.05, 0.10, 0.20, 0.40)


def trial(rng, runs, spread, true_change):
    def costs(scale):
        return [[size * scale * rng.lognormvariate(0, spread) for _ in range(runs)] for size in TASK_SIZES]

    return cost_change(costs(1), costs(1 + true_change))


def main(trials=2000):
    rng = random.Random(0)
    results = []
    for spread in (0.2, 0.4):
        for runs in (3, 5, 10):
            row = {"spread": spread, "runs": runs}
            for change in (0.0, -0.1, -0.2, -0.4):
                found = [trial(rng, runs, spread, change) for _ in range(trials)]
                row[f"{change:+.0%}"] = {
                    "says_saves": sum(c.high < 0 for c in found) / trials,
                    "says_costs_more": sum(c.low > 0 for c in found) / trials,
                    "interval_contains_truth": sum(c.low <= change <= c.high for c in found) / trials,
                }
            results.append(row)
            print(json.dumps(row))
    Path(__file__).with_name("calibration.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
