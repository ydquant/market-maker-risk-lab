"""Check every public nominal policy across market families and both accounting modes.

This is a release smoke matrix, not a performance cohort. Its independent signed
trade oracle values futures and cash economically without reusing either ledger.
"""

import argparse
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

from mmrl.artifacts import source_metadata, write_json
from mmrl.economics import baseline_config
from mmrl.simulation import Simulation

POLICIES = [
    "none",
    "fixed",
    "linear",
    "inventory",
    "as",
    "adverse",
    "latency",
    "robust",
    "queue",
    "probe",
    "adaptive",
    "optimal",
    "latency_optimal",
    "robust_optimal",
    "queue_optimal",
    "hjb",
    "baseline",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new validation output.")
    provenance = source_metadata()
    rows = []
    for accounting in ["cash", "futures"]:
        for family in ["simple", "clustered", "jump", "thin"]:
            for policy in POLICIES:
                config = replace(
                    baseline_config(100),
                    seed=45000 + len(rows),
                    policy=policy,
                    market_family=family,
                    accounting=accounting,
                    tick_cents=500 if accounting == "futures" else 1,
                    margin_per_unit=250_000 if accounting == "futures" else 1000,
                    capital_cents=10_000_000,
                    gross_limit_cents=100_000_000,
                    maker_fee_cents=100 if accounting == "futures" else 0,
                    taker_fee_cents=125 if accounting == "futures" else 1,
                )
                sim = Simulation(config)
                result = sim.run()
                cash = Fraction(config.capital_cents)
                positions = {}
                for fill in result.fills:
                    cash -= fill["side"] * fill["quantity"] * fill["price"] * config.tick_cents
                    cash -= fill["fee_cents"]
                    symbol = fill["symbol"]
                    positions[symbol] = positions.get(symbol, 0) + fill["side"] * fill["quantity"]
                    if abs(positions[symbol]) > config.inventory_limit:
                        raise AssertionError("Independent fill path exceeded the inventory bound.")
                marks = sim.marks()
                equity = cash + sum(q * marks[s] * config.tick_cents for s, q in positions.items())
                if equity - config.capital_cents != result.metrics["net_pnl_cents"]:
                    raise AssertionError("Signed-trade equity disagrees with the simulator.")
                if any(r.get("source_time", r["time"]) > r["time"] for r in result.audit):
                    raise AssertionError("An undelivered future observation entered the audit.")
                rows.append({"config": asdict(config), "metrics": result.metrics})
            print(accounting, family, "passed", flush=True)
    if source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]:
        raise ValueError("Source changed during validation.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        args.output,
        {"provenance": provenance, "purpose": "release smoke, not inference", "cases": rows},
    )
    print(len(rows), "cases passed", flush=True)


if __name__ == "__main__":
    main()
