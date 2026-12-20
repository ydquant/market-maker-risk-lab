"""Compare quote decisions under five CPU inference layouts on frozen development rows."""

import argparse
from pathlib import Path
from typing import cast

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.control import OptimalQuoter
from mmrl.execution_value import VolatilityRiskQuoter
from mmrl.feed import file_digest
from mmrl.forecasting import Forecasts
from mmrl.numerics import DecisionTrace, InferenceLayout, compare_decisions
from mmrl.simulation import Config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    before = source_metadata()
    digest = file_digest(args.frozen)
    frozen = read_json(args.frozen)
    if frozen["provenance"]["package_source_sha256"] != before["package_source_sha256"]:
        parser.error("Restore the exact frozen package source.")
    selected = frozen["selection"]["selected"]
    if selected is None:
        parser.error("No development controller was selected.")
    spec = frozen["models"][selected]
    forecast = Forecasts.restore(spec["forecasts"])
    actor = VolatilityRiskQuoter if spec.get("quoter_kind") == "volatility" else OptimalQuoter
    rows = []
    for regime, policies in frozen["rows"].items():
        for saved in policies[selected][:3]:
            base, metrics = None, None
            for mode in ["batch", "batch_repeat", "scalar", "reversed", "float32"]:
                model = cast(Forecasts, InferenceLayout(forecast, mode))
                sim = DecisionTrace(Config(**saved["config"]), actor(model, **spec["quoter"]))
                result = sim.run()
                if base is None:
                    base, metrics = sim, result.metrics
                comparison = compare_decisions(base.decisions, sim.decisions)
                if mode == "batch_repeat" and (
                    comparison["changed"] != 0 or result.metrics != metrics
                ):
                    raise AssertionError("Repeating the same inference changed the path.")
                rows.append(
                    dict(
                        regime=regime,
                        seed=saved["seed"],
                        mode=mode,
                        **comparison,
                        minimum_action_margin=min(sim.margins, default=0),
                        metrics_equal=result.metrics == metrics,
                        net_pnl_difference_cents=result.metrics["net_pnl_cents"]
                        - metrics["net_pnl_cents"],
                    )
                )
    if (
        source_metadata()["package_source_sha256"] != before["package_source_sha256"]
        or file_digest(args.frozen) != digest
    ):
        raise ValueError("Package source or frozen input changed during the check.")
    write_json(
        args.output,
        dict(
            provenance=before,
            frozen_development_sha256=digest,
            selected=selected,
            rows=rows,
            scope=(
                f"{len(rows) // 5} development sessions, five CPU layouts; "
                "no hardware/GPU guarantee."
            ),
        ),
    )
    print(f"Numerical cases: {len(rows)}; decision flips: {sum(r['changed'] for r in rows)}")


if __name__ == "__main__":
    main()
