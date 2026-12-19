"""Commands deliberately mirror the small runnable examples in the README."""

import argparse
import json
from pathlib import Path

from mmrl.artifacts import plot_run, write_json, write_run
from mmrl.experiments import STUDIES, run_study
from mmrl.simulation import Config, Simulation


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Market Maker Risk Lab: synthetic research tools")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run a small synthetic exchange session")
    demo.add_argument(
        "--policy",
        choices=[
            "none",
            "fixed",
            "linear",
            "inventory",
            "as",
            "adverse",
            "latency",
            "robust",
            "queue",
        ],
        default="inventory",
    )
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--steps", type=int, default=1000)
    demo.add_argument("--output", type=Path, default=Path("artifacts/demo"))
    demo.add_argument("--plot", action="store_true", help="Requires the plots extra")
    study = commands.add_parser("study", help="Compare two policies on paired synthetic sessions")
    study.add_argument("name", choices=list(STUDIES))
    study.add_argument("--seeds", type=int, default=5)
    study.add_argument("--steps", type=int, default=1000)
    study.add_argument("--output", type=Path, default=Path("artifacts/study.json"))
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            result = Simulation(Config(seed=args.seed, steps=args.steps, policy=args.policy)).run()
            write_run(result, args.output)
            if args.plot:
                plot_run(result, args.output / "equity.png")
            print(json.dumps(result.metrics, indent=2))
        else:
            if args.output.exists():
                raise ValueError(f"Output already exists: {args.output}")
            result_study = run_study(args.name, args.seeds, args.steps)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, result_study)
            print(json.dumps({k: v for k, v in result_study.items() if k != "results"}, indent=2))
    except (ValueError, ImportError) as error:
        parser.exit(2, f"mmrl: {error}\n")


if __name__ == "__main__":
    main()
