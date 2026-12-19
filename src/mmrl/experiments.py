"""Paired synthetic comparisons. These are pilot studies, not final holdouts."""

from dataclasses import replace
from typing import Any

from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.simulation import Config, Simulation

STUDIES = {
    "e01": ("fixed", "inventory"),
    "e02": ("inventory", "adverse"),
    "e03": ("inventory", "latency"),
    "e04": ("inventory", "robust"),
    "e05": ("inventory", "inventory"),
    "e06": ("inventory", "queue"),
    "portfolio": ("inventory", "inventory"),
}


def run_study(study: str, seeds: int = 5, steps: int = 1000) -> dict[str, Any]:
    if study not in STUDIES or seeds < 2:
        raise ValueError("Choose a known study and at least two seed sessions.")
    baseline, candidate = STUDIES[study]
    config = Config(
        steps=steps,
        stress=study == "e04",
        symbols=("A", "B") if study in {"e05", "portfolio"} else ("A",),
    )
    results: dict[str, list[dict[str, Any]]] = {"baseline": [], "candidate": []}
    for seed in range(seeds):
        for name, policy in [("baseline", baseline), ("candidate", candidate)]:
            run = replace(
                config,
                seed=seed,
                policy=policy,
                hedge=study == "e05" and name == "candidate",
                quote_secondary=study != "e05",
                coordinated=study == "portfolio" and name == "candidate",
            )
            result = Simulation(run).run()
            results[name].append({"seed": seed, **result.metrics})
    a = [row["net_pnl_cents"] for row in results["candidate"]]
    b = [row["net_pnl_cents"] for row in results["baseline"]]
    effect, low, high = paired_interval(a, b)
    return {
        "study": study,
        "environment": "interactive_synthetic",
        "status": "pilot",
        "sessions_per_policy": seeds,
        "steps_per_session": steps,
        "mean_pnl_difference_cents": effect,
        "paired_95_interval_cents": [low, high],
        "baseline_es_975_cents": expected_shortfall([-x for x in b]),
        "candidate_es_975_cents": expected_shortfall([-x for x in a]),
        "warning": "Small synthetic samples; tail estimates and intervals are exploratory. "
        "No empirical calibration, matched participation or untouched holdout yet.",
        "results": results,
    }
