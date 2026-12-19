# Market Maker Risk Lab

[![Tests](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml)

How much market-maker risk can we remove, and what does that protection cost in
profit and liquidity supplied?

This project starts with a small exchange whose behaviour can be checked directly:
orders queue, cancellations take time, fills consume finite liquidity, and every
unit of inventory and money has to reconcile. The aim is to build useful research
on that foundation rather than rely on optimistic fill assumptions.

**Version 0.1 is a working synthetic foundation.** It includes six pilot experiment
families and a shared two-instrument account. Historical calibration and the full
research programme remain in development. [Current status](docs/status.md) lists
the distinction explicitly.

![Seed-42 synthetic P&L and inventory](docs/figures/synthetic_inventory.svg)

The reference run loses 12 cents after fees. It is included to show the accounting
and execution path, not to advertise a trading edge. The [initial pilot results](studies/initial_results.md)
include every evaluated seed and the comparisons that performed worse.

## Run it

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --seed 42 --output artifacts/seed42 --plot
uv run mmrl study e01 --seeds 10 --output artifacts/e01.json
```

Python 3.12+ is required. No keys, exchange account or paid data are needed.
See the [quick start](docs/quickstart.md) for pip installation and direct Python use.

## What is here

- FIFO matching, partial fills, post-only rejection and self-trade prevention.
- Separate exchange and delayed strategy state; new and pending-cancel orders reserve risk.
- Exact cash accounting, a standalone futures ledger, and P&L attribution checked on every run.
- Cash-only, fixed and inventory-based quotes, approximate Avellaneda-Stoikov, and an independently tested HJB reference.
- Inventory, order-book signal, latency, conservative stress, hedging and queue-preserving refresh pilots.
- Shared two-instrument execution, cash and gross limits, plus a basic correlation-aware controller.
- Seeded runs with manifests, event logs, checksums, participation metrics and optional plots.

The [experiment notes](docs/experiments.md) explain where a pilot is still a simple
heuristic. The five proposed original studies have protocols and tested primitives;
they do not yet have evidence of novelty or profitable performance.

## Check it

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/mmrl
uv run pytest --cov=mmrl --cov-report=term-missing
```

Tests include hand-worked accounting, conservation properties, order races,
analytical limits, independent action enumeration and seeded end-to-end sessions.
The coverage gate includes branches. A green test suite does not establish a
trading edge; research validation is described separately in the [validation notes](docs/validation.md).

## Read and extend

[Documentation](docs/index.md) · [Mathematics](docs/mathematics.md) ·
[Full blueprint](docs/blueprint.md) · [Roadmap](docs/roadmap.md) ·
[Contributing](CONTRIBUTING.md)

The synthetic environment uses exogenous replenished liquidity and assumed delays.
Its short sessions are intended for inspecting mechanisms, not estimating live
daily risk. All money in machine-readable outputs is in cents. Data licences and
execution assumptions need another audit before empirical claims or deployment.

Code is released under the [MIT licence](LICENSE). Research sources are credited in
the blueprint; their papers and any future licensed feeds are not redistributed here.
