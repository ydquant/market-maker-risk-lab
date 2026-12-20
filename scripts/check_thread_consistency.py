"""Re-run the same numerical study in fresh BLAS processes with 1 and 2 threads."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.forecasting import Forecasts
from mmrl.numerics import run_numerics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new numerical output.")
    source = read_json(args.input)
    if source["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
        parser.error("Package source differs from the frozen study.")
    study = source["studies"]["f04"]
    if args.worker:
        models = Forecasts.restore(study["frozen_models"])
        report = run_numerics(models, study["steps"], tuple(study["seeds"]))
        write_json(args.output, report)
        return
    results = {}
    with tempfile.TemporaryDirectory() as temporary:
        for threads in [1, 2]:
            target = Path(temporary) / f"threads-{threads}.json.gz"
            environment = {
                **os.environ,
                "OPENBLAS_NUM_THREADS": str(threads),
                "OMP_NUM_THREADS": str(threads),
            }
            subprocess.run(
                [sys.executable, __file__, str(args.input), "--output", str(target), "--worker"],
                check=True,
                env=environment,
            )
            results[str(threads)] = read_json(target)
    comparisons = []
    for baseline, candidate in zip(results["1"]["rows"], results["2"]["rows"], strict=True):
        comparisons.append(
            {
                "seed": baseline["seed"],
                "mode": baseline["mode"],
                "metric_equal": baseline["metrics"] == candidate["metrics"],
                "quote_path_equal": baseline["quote_path"] == candidate["quote_path"],
                "fill_path_equal": baseline["fill_path_sha256"] == candidate["fill_path_sha256"],
                "order_path_equal": baseline["order_path_sha256"] == candidate["order_path_sha256"],
                "changed_quotes_1_thread": baseline["changed"],
                "changed_quotes_2_threads": candidate["changed"],
                "same_difference_records": baseline["differences"] == candidate["differences"],
            }
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        args.output,
        {
            "provenance": source_metadata(),
            "threads": results,
            "comparisons": comparisons,
            "scope": "CPU BLAS on this locked environment; not GPU certification",
        },
    )
    print(args.output)


if __name__ == "__main__":
    main()
