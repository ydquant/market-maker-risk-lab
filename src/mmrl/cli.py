"""Commands deliberately mirror the small runnable examples in the README."""

import argparse
import json
from pathlib import Path

from mmrl.artifacts import plot_run, write_json, write_run
from mmrl.control import OptimalQuoter
from mmrl.experiments import STUDIES, run_study
from mmrl.program import run_program
from mmrl.reporting import dashboard
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate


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
            "probe",
            "adaptive",
            "optimal",
            "latency_optimal",
            "robust_optimal",
            "queue_optimal",
            "hjb",
        ],
        default="inventory",
    )
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--steps", type=int, default=1000)
    demo.add_argument("--output", type=Path, default=Path("artifacts/demo"))
    demo.add_argument("--plot", action="store_true", help="Requires the plots extra")
    demo.add_argument(
        "--fit", action="store_true", help="Fit forecasts on separate synthetic probe episodes"
    )
    demo.add_argument("--market", choices=["simple", "clustered", "jump", "thin"], default="simple")
    configured = commands.add_parser("run", help="Run a saved simulation configuration")
    configured.add_argument("--config", type=Path, required=True)
    configured.add_argument("--output", type=Path, required=True)
    configured.add_argument("--fit", action="store_true")
    suite = commands.add_parser("research", help="Run the complete synthetic study programme")
    suite.add_argument("--steps", type=int, default=500)
    suite.add_argument("--train-episodes", type=int, default=8)
    suite.add_argument("--test-episodes", type=int, default=6)
    suite.add_argument("--output", type=Path, default=Path("artifacts/research.json"))
    replay = commands.add_parser("dashboard", help="Create a self-contained offline replay")
    replay.add_argument("--run", type=Path, required=True)
    replay.add_argument("--output", type=Path, required=True)
    study = commands.add_parser("study", help="Compare two policies on paired synthetic sessions")
    study.add_argument("name", choices=list(STUDIES))
    study.add_argument("--seeds", type=int, default=5)
    study.add_argument("--steps", type=int, default=1000)
    study.add_argument("--output", type=Path, default=Path("artifacts/study.json"))
    args = parser.parse_args(argv)
    try:
        if args.command in {"demo", "run"}:
            if args.command == "run":
                settings = json.loads(args.config.read_text())
                if "symbols" in settings:
                    settings["symbols"] = tuple(settings["symbols"])
                config = Config(**settings)
            else:
                config = Config(
                    seed=args.seed, steps=args.steps, policy=args.policy, market_family=args.market
                )
            quoter = None
            if args.fit:
                training = calibrate()
                if config.seed in training.seeds:
                    raise ValueError(
                        "The demonstration seed must be separate from calibration seeds."
                    )
                quoter = OptimalQuoter(
                    training.forecasts,
                    risk_aversion=config.risk_aversion,
                    adaptive=config.policy == "adaptive",
                    latency_aware=config.policy == "latency_optimal",
                    uncertainty_weight=1 if config.policy == "robust_optimal" else 0,
                )
            result = Simulation(config, quoter).run()
            write_run(result, args.output)
            if args.command == "demo" and args.plot:
                plot_run(result, args.output / "equity.png")
            print(json.dumps(result.metrics, indent=2))
        elif args.command == "dashboard":
            dashboard(args.run, args.output)
            print(str(args.output))
        elif args.command == "research":
            if args.output.exists():
                raise ValueError("Research output already exists.")
            programme = run_program(args.steps, args.train_episodes, args.test_episodes)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, programme)
            print(
                json.dumps(
                    {"studies": list(programme["studies"]), "output": str(args.output)}, indent=2
                )
            )
        else:
            if args.output.exists():
                raise ValueError(f"Output already exists: {args.output}")
            result_study = run_study(args.name, args.seeds, args.steps)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, result_study)
            print(json.dumps({k: v for k, v in result_study.items() if k != "results"}, indent=2))
    except (ValueError, ImportError, OSError, TypeError) as error:
        parser.exit(2, f"mmrl: {error}\n")


if __name__ == "__main__":
    main()
