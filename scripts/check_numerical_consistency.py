"""Compare quote decisions under three inference layouts with frozen model weights.

This is a numerical sensitivity diagnostic, not a new performance experiment or a
claim that every possible near-boundary decision is batch invariant.
"""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.control import OptimalQuoter
from mmrl.forecasting import Forecasts
from mmrl.integrated import ResearchControls
from mmrl.simulation import Config, Simulation


class InferenceLayout:
    def __init__(self, models, mode):
        self.models = models
        self.mode = mode

    def __getattr__(self, name):
        return getattr(self.models, name)

    def evaluate(self, features, method):
        x = np.atleast_2d(np.asarray(features, float))
        operation = getattr(self.models, method)
        if self.mode == "scalar":
            return np.vstack([operation(row)[0] for row in x])
        if self.mode == "reversed":
            return operation(x[::-1])[::-1]
        return operation(x)

    def predict_actions(self, features):
        return self.evaluate(features, "predict_actions")

    def auxiliary_errors(self, features):
        return self.evaluate(features, "auxiliary_errors")


class DecisionTrace(Simulation):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.decisions = {}

    def desired(self, symbol):
        choice = super().desired(symbol)
        bid, ask, buy, sell = (0, 0, 0, 0) if choice is None else choice
        # A price on a withdrawn side is not a supplied quote.
        self.decisions[(self.now, symbol)] = (
            bid if buy else None,
            ask if sell else None,
            buy,
            sell,
        )
        return choice


def compare_decisions(baseline, candidate):
    keys = sorted(set(baseline) | set(candidate))
    changes = [
        {
            "time": t,
            "symbol": s,
            "baseline": baseline.get((t, s)),
            "candidate": candidate.get((t, s)),
        }
        for t, s in keys
        if baseline.get((t, s)) != candidate.get((t, s))
    ]
    return {
        "decisions": len(keys),
        "changed": len(changes),
        "flip_rate": len(changes) / max(1, len(keys)),
        "differences": changes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--seeds", type=int, default=3)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.seeds <= 64:
        parser.error("Choose a new output and 1-64 diagnostic seeds.")
    example = read_json(args.example)
    provenance = source_metadata()
    if example["provenance"]["package_source_sha256"] != provenance["package_source_sha256"]:
        parser.error("Use frozen models from the current source revision.")
    forecasts = Forecasts.restore(example["models"]["forecasts"])
    options = dict(example["models"]["quoter"])
    options.update(
        adaptive=False, uncertainty_weight=1, typed_uncertainty=True, uniform_uncertainty=False
    )
    configs, rows = [], []
    for seed in range(810000, 810000 + args.seeds):
        config = replace(
            Config(**example["config"]),
            steps=args.steps,
            seed=seed,
            policy="robust_optimal",
            symbols=("A", "B"),
            order_size=2,
            hedge=True,
            hedge_ratio=0.8,
            quote_secondary=False,
        )
        outcomes = {}
        for mode in ["batch", "batch_repeat", "scalar", "reversed"]:
            sim = DecisionTrace(
                config,
                OptimalQuoter(InferenceLayout(forecasts, mode), **options),
                ResearchControls(),
            )
            result = sim.run()
            outcomes[mode] = (sim.decisions, result.metrics)
        from dataclasses import asdict

        configs.append(asdict(config))
        for mode in ["batch_repeat", "scalar", "reversed"]:
            comparison = compare_decisions(outcomes["batch"][0], outcomes[mode][0])
            if mode == "batch_repeat" and (
                comparison["changed"] or outcomes["batch"][1] != outcomes[mode][1]
            ):
                raise AssertionError("Identical inference runs must reproduce exactly.")
            rows.append(
                {
                    "seed": seed,
                    "layout": mode,
                    **comparison,
                    "baseline_metrics": outcomes["batch"][1],
                    "candidate_metrics": outcomes[mode][1],
                }
            )
            print(seed, mode, comparison["changed"], "/", comparison["decisions"], flush=True)
    if source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]:
        raise ValueError("Source changed during the numerical audit.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        args.output,
        {
            "provenance": provenance,
            "purpose": "numerical smoke, not inference",
            "frozen_models": forecasts.record(),
            "configs": configs,
            "quoter": options,
            "rows": rows,
            "denominator": "quote decisions at scheduled times, not trade count",
        },
    )


if __name__ == "__main__":
    main()
