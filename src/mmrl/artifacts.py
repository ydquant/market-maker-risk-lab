"""A run should be inspectable without importing the simulator."""

import gzip
import hashlib
import json
import platform
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from mmrl import __version__
from mmrl.simulation import Result


def write_json(path: Path, value: Any) -> None:
    encoded = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()
    if path.suffix == ".gz":
        path.write_bytes(gzip.compress(encoded, mtime=0))
    else:
        path.write_bytes(encoded)


def read_json(path: Path) -> Any:
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def source_metadata() -> dict[str, Any]:
    package = Path(__file__).resolve().parent
    source_hash = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        source_hash.update(path.name.encode() + b"\0" + path.read_bytes())
    project = package.parent.parent
    try:
        if (project / "src" / "mmrl").resolve() != package or not (project / ".git").exists():
            raise FileNotFoundError("The installed package is not a source checkout.")
        commit = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "-C", str(project), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit, dirty = "unavailable", True
    import scipy

    return {
        "version": __version__,
        "git_commit": commit,
        "git_dirty": dirty,
        "package_source_sha256": source_hash.hexdigest(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def write_run(result: Result, directory: Path) -> None:
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"Output directory is not empty: {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    config = asdict(result.config)
    raw = json.dumps(config, sort_keys=True)
    provenance = source_metadata()
    files = {
        "config.json": config,
        "metrics.json": result.metrics,
        "equity.json": result.equity,
        "orders.json": result.orders,
        "fills.json": result.fills,
        "market_events.json": result.market_events,
        "market_marks.json": result.market_marks,
        "audit.json": result.audit,
        "models.json": result.models,
    }
    for name, value in files.items():
        write_json(directory / name, value)
    manifest = {
        "environment": "interactive_synthetic",
        **provenance,
        "config_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        "price_units": "ticks",
        "money_units": "cents",
        "time_units": "nanoseconds",
        "external_data": False,
        "accounting": result.config.accounting,
        "tick_cents": result.config.tick_cents,
        "margin_per_unit_cents": result.config.margin_per_unit,
        "empirically_calibrated": False,
        "borrowing": "synthetic, configured accrual rates, bounded by inventory and gross limits",
        "background_agents": "finite shared-book participants with cash/inventory reservations",
        "participant_capital_cents": result.config.participant_capital_cents,
        "external_valuation": result.config.external_valuation,
        "atomic_refresh": result.config.atomic_refresh,
        "fees": "constant per-unit cents; no institutional rebate assumed",
        "files": {
            name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in files
        },
    }
    write_json(directory / "manifest.json", manifest)
    rows = "\n".join(f"| {key} | {value} |" for key, value in result.metrics.items())
    (directory / "report.md").write_text(
        "# Synthetic run\n\n"
        "This is an execution demonstration, not evidence of live profitability.\n\n"
        "| Metric | Value |\n|---|---:|\n" + rows + "\n\n"
        "P&L is reconciled as holding P&L + execution edge - fees - financing - impact costs. "
        "An unfilled exit remains visible in residual inventory.\n",
        encoding="utf-8",
    )


def plot_run(result: Result, destination: Path) -> None:
    import matplotlib.pyplot as plt

    times = np.asarray([row["time"] for row in result.equity]) / 1e9
    equity = [(row["equity_cents"] - result.config.capital_cents) / 100 for row in result.equity]
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(10, 6), layout="constrained")
    axes[0].plot(times, equity, color="#c96632")
    axes[0].axhline(0, color="#7b8791", linewidth=0.7)
    axes[0].set_ylabel("Net P&L (currency units)")
    axes[0].set_title(
        f"Synthetic execution demo | {result.config.policy} | seed {result.config.seed}"
    )
    for symbol in result.config.symbols:
        axes[1].step(
            times,
            [row["positions"].get(symbol, 0) for row in result.equity],
            where="post",
            label=symbol,
        )
    axes[1].set_ylabel("Inventory (units)")
    axes[1].set_xlabel("Simulated seconds")
    axes[1].legend()
    fig.savefig(destination, dpi=160)
    plt.close(fig)
