# Project map

Start with [AGENTS.md](AGENTS.md), then [current status](docs/status.md).

Use the [architecture map](docs/architecture.md) to locate execution, ledgers,
forecasting, control, portfolio, research and reporting code. `program.py` runs
v0.2 studies; `experiments.py` retains the v0.1 heuristic pilot definitions.
`tests/` contains independent oracles, generated cases and actual whole-programme
checks. The [blueprint](docs/blueprint.md) is a specification, not a claim that every
empirical or live-trading extension has been implemented.

Keep exchange truth separate from strategy observations. Never inspect hidden
latency, true queue rank, future marks or generator stress in a decision. Labels
may use future outcomes only after their availability cutoff. Keep shared pending
risk until terminal reports. Follow the units and exact P&L contracts in AGENTS.md.

Update mathematics, tests, protocol and limitations with model changes. Preserve
old result files and run new protocol versions on declared cohorts. Do not call
controlled estimator scores trading P&L, synthetic parameters empirical calibration,
finite-menu choices universal optima or research hypotheses unique inventions.
