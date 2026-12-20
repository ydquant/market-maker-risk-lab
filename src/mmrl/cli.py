"""Commands deliberately mirror the small runnable examples in the README."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from mmrl.artifacts import plot_run, write_json, write_run
from mmrl.control import OptimalQuoter
from mmrl.derivatives import options_example
from mmrl.economics import baseline_config, run_economic_audit
from mmrl.empirical_program import run_empirical
from mmrl.execution import validate_own_reports
from mmrl.experiments import STUDIES, run_study
from mmrl.feed import FeedSpec, timestamp_ns
from mmrl.frontier import run_frontier
from mmrl.improvement import run_improvement
from mmrl.program import run_program
from mmrl.reporting import dashboard
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Market Maker Risk Lab: auditable research tools")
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
            "baseline",
        ],
        default="baseline",
    )
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--steps", type=int, default=1000)
    demo.add_argument("--output", type=Path, default=Path("artifacts/demo"))
    demo.add_argument("--plot", action="store_true", help="Requires the plots extra")
    demo.add_argument(
        "--fit", action="store_true", help="Fit forecasts on separate synthetic probe episodes"
    )
    demo.add_argument(
        "--market", choices=["simple", "clustered", "jump", "thin"], default="clustered"
    )
    configured = commands.add_parser("run", help="Run a saved simulation configuration")
    configured.add_argument("--config", type=Path, required=True)
    configured.add_argument("--output", type=Path, required=True)
    configured.add_argument("--fit", action="store_true")
    suite = commands.add_parser("research", help="Run the complete synthetic study programme")
    suite.add_argument("--steps", type=int, default=500)
    suite.add_argument("--train-episodes", type=int, default=8)
    suite.add_argument("--test-episodes", type=int, default=6)
    suite.add_argument("--output", type=Path, default=Path("artifacts/research.json"))
    audit = commands.add_parser("audit", help="Run the complete paired economic friction audit")
    audit.add_argument("--steps", type=int, default=1000)
    audit.add_argument("--seeds", type=int, default=32)
    audit.add_argument("--output", type=Path, default=Path("artifacts/economic-audit.json"))
    frontier = commands.add_parser("frontier", help="Run fundamentals and frontier experiments")
    frontier.add_argument("--steps", type=int, default=500)
    frontier.add_argument("--episodes", type=int, default=20)
    frontier.add_argument("--seed-start", type=int, default=920000)
    frontier.add_argument("--output", type=Path, required=True)
    options = commands.add_parser("options", help="Run the shared-book options example")
    options.add_argument("--steps", type=int, default=120)
    options.add_argument("--seed", type=int, default=940000)
    options.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("dashboard", help="Create a self-contained offline replay")
    replay.add_argument("--run", type=Path, required=True)
    replay.add_argument("--output", type=Path, required=True)
    study = commands.add_parser("study", help="Compare two policies on paired synthetic sessions")
    study.add_argument("name", choices=list(STUDIES))
    study.add_argument("--seeds", type=int, default=5)
    study.add_argument("--steps", type=int, default=1000)
    study.add_argument("--output", type=Path, default=Path("artifacts/study.json"))
    empirical = commands.add_parser("empirical", help="Calibrate and assess a normalized MBO file")
    empirical.add_argument("--mbo", type=Path, required=True)
    empirical.add_argument("--spec", type=Path, required=True)
    empirical.add_argument("--reference-bbo", type=Path)
    empirical.add_argument("--train-end", type=timestamp_ns, required=True)
    empirical.add_argument("--validation-end", type=timestamp_ns, required=True)
    empirical.add_argument("--replay-end", type=timestamp_ns)
    empirical.add_argument("--probe-stride", type=int, default=50)
    empirical.add_argument("--generated-seconds", type=int, default=60)
    empirical.add_argument("--output", type=Path, required=True)
    reports = commands.add_parser(
        "validate-execution", help="Validate supplied own reports, read only"
    )
    reports.add_argument("--reports", type=Path, required=True)
    reports.add_argument("--inventory-limit", type=int, default=2)
    reports.add_argument("--output", type=Path, required=True)
    improve = commands.add_parser(
        "improve", help="Diagnose and compare controls on an unchanged tape"
    )
    improve.add_argument("--mbo", type=Path, required=True)
    improve.add_argument("--spec", type=Path, required=True)
    improve.add_argument("--legacy-record", type=Path, required=True)
    improve.add_argument("--fit-end", type=timestamp_ns, required=True)
    improve.add_argument("--calibration-end", type=timestamp_ns, required=True)
    improve.add_argument("--validation-end", type=timestamp_ns, required=True)
    improve.add_argument("--replay-end", type=timestamp_ns, required=True)
    improve.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "improve":
            if args.output.exists():
                raise ValueError("Choose a new report output.")
            improved = run_improvement(
                args.mbo,
                FeedSpec(**json.loads(args.spec.read_text())),
                args.fit_end,
                args.calibration_end,
                args.validation_end,
                args.replay_end,
                legacy_record=args.legacy_record,
                progress=lambda text: print(text, file=sys.stderr, flush=True),
            )
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, improved)
            print(str(args.output))
        elif args.command in {"empirical", "validate-execution"}:
            if args.output.exists():
                raise ValueError("Choose a new report output.")
            if args.command == "empirical":
                report_empirical = run_empirical(
                    args.mbo,
                    FeedSpec(**json.loads(args.spec.read_text())),
                    args.train_end,
                    args.validation_end,
                    reference_bbo=args.reference_bbo,
                    replay_end=args.replay_end,
                    probe_stride=args.probe_stride,
                    generated_seconds=args.generated_seconds,
                    progress=lambda text: print(text, file=sys.stderr, flush=True),
                )
            else:
                report_empirical = validate_own_reports(
                    json.loads(args.reports.read_text()), inventory_limit=args.inventory_limit
                )
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, report_empirical)
            print(str(args.output))
        elif args.command in {"demo", "run"}:
            if args.command == "run":
                settings = json.loads(args.config.read_text())
                if "initial_inventory" in settings:
                    settings["initial_inventory"] = tuple(settings["initial_inventory"])
                if "symbols" in settings:
                    settings["symbols"] = tuple(settings["symbols"])
                config = Config(**settings)
            else:
                config = replace(
                    baseline_config(args.steps),
                    seed=args.seed,
                    policy=args.policy,
                    market_family=args.market,
                )
            quoter = None
            if args.fit:
                training = calibrate(template=config)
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
        elif args.command == "options":
            result = options_example(args.seed, args.steps).run()
            write_run(result, args.output)
            print(json.dumps(result.metrics, indent=2))
        elif args.command == "frontier":
            if args.output.exists():
                raise ValueError("Frontier output already exists.")
            report = run_frontier(
                args.steps,
                args.episodes,
                args.seed_start,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
            )
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, report)
            print(str(args.output))
        elif args.command == "dashboard":
            dashboard(args.run, args.output)
            print(str(args.output))
        elif args.command == "audit":
            if args.output.exists() or not 2 <= args.seeds <= 256:
                raise ValueError("Choose a new audit output and 2-256 seeds.")
            result_audit = run_economic_audit(
                tuple(range(60000, 60000 + args.seeds)),
                args.steps,
                lambda message: print(message, file=sys.stderr, flush=True),
            )
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, result_audit)
        elif args.command == "research":
            if args.output.exists():
                raise ValueError("Research output already exists.")
            programme = run_program(
                args.steps,
                args.train_episodes,
                args.test_episodes,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
            )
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
