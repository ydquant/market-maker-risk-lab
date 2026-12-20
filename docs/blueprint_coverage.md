# Blueprint to implementation

The original blueprint is an end-state research specification. The public v0.4
build implements its synthetic computational layers; real-market calibration and
production infrastructure require evidence that is not available here.

| Blueprint layer | Runnable implementation | Verification / boundary |
|---|---|---|
| Matching and event state | `exchange.py`, `simulation.py` | FIFO/pro-rata, finite fills, delayed truth/observations, coherent snapshots, cancel/fill races |
| Money, instruments, resources | `accounting.py`, `risk.py` | Cash/futures oracles, margin, finite counterparty budgets, shared pending boxes |
| Analytical basis | `models.py`, `economics.py` | AS approximation, finite HJB and independent known-profit/loss oracle |
| Synthetic data | `markets.py`, world scheduler | Multiple stress families, common random opportunities, disjoint cohorts; no empirical fit |
| Calibration | `training.py`, `forecasting.py` | Frozen unit probes, mature labels, four fitted ensembles, carried exits, interval recovery |
| Six controls | `control.py`, `program.py` E01–E06 | Actual order runs, all paired metrics, covariance/queue/latency tests |
| Portfolio | `portfolio.py`, P01–P04 | One account/exchange, exact finite allocation, shared hedge fixture, joint stress |
| Research | `integrated.py`, `research_models.py`, R01–R05 | Executable gates/resumption/capacity plus separate controlled references |
| Ablations and interactions | `economics.py`, `program.py` | All five-friction combinations; selected 2×2 model interactions; full regime matrix |
| Reports and presentation | CLI, scripts, offline dashboards, notebook | Source hashes, exact frozen-model replay, P&L sources, participation and forecast diagnostics |
| Distribution and maintenance | `pyproject.toml`, `uv.lock`, CI, instruction files | Python 3.12/3.13, strict types/lint, coverage, wheel/sdist, clean install |

## Deliberate implementation choices

The package keeps direct modules rather than filling the blueprint's proposed tree
with empty subpackages. Frozen dataclasses and argparse provide configuration/CLI;
NumPy/SciPy cover the current models without dataframe, deep-learning or optimiser
services. Finite allocation is enumerated exactly; this is practical only for the
small declared menus. A self-contained HTML replay/research dashboard replaces a
server dependency. The notebook imports package functions instead of maintaining
another engine. These are engineering choices, not missing alternative stacks.

The full exponential-utility GLFT model, a general asynchronous optimal market-maker
solver and a universally robust inventory policy are not claimed. The AS/HJB and
finite-state capacity references have their precise objectives documented. Selected
interactions replace an unrestricted six-module 64-cell factorial; the separate
simulator-friction audit exhausts its five declared mechanisms.

## Evidence still needed

- Lawful MBO/event-depth data, venue sequence/session/contract rules and measured latency.
- Empirical spread/depth/arrival/cancellation/basis distributions and queue uncertainty bounds.
- Longer independent sessions, transfer beyond the three declared structures, tighter service matching and power analysis.
- Re-estimated venue fees, borrowing, impact, strategic competitor responses and margin methodology.
- Production gateways, measured own-order telemetry and operational recovery.

These are research extensions, not capabilities silently supplied by synthetic
results. No public novelty guarantee can exclude undisclosed practitioner methods.


The broader fundamentals mechanisms are implemented in v0.4 and mapped in the
[fundamentals guide](fundamentals.md): explicit direction/news controls, funded
economics, service obligations, continuing-world exit, noisy responsive competition,
specified impact, shared-book options, numerical layouts and structural transfer.
These are bounded synthetic mechanisms, not replications of every referenced paper
or production adapters for every asset class.
