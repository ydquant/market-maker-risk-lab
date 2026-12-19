# Project map

Start with [AGENTS.md](AGENTS.md), then [current status](docs/status.md).

Use the [architecture map](docs/architecture.md) to locate execution, ledgers,
forecasting, control, portfolio, research and reporting code. `program.py` runs
v0.3 studies; `experiments.py` retains the v0.1 heuristic pilot definitions.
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

Start an economic change with `economics.py` and the audit report. Keep analytical
expectations independent of the simulator under test. Reference-book features and
external marks must not include own quotes. Background agents have finite budgets;
all matched counterparties post the same fills. Recovery detection uses delivered
books, not latent shocks. Exit-model inputs include outstanding liabilities; actual
future outcomes belong only in matured labels. Capacity credits and fills have
separate broker/observed state and ordered delivery. Never net pending hedges as
though they were already filled.

`mmrl research` is serial. `scripts/run_full_program.py` partitions independent
cohorts into processes, checks identical frozen models, then pools every episode
and recomputes intervals/ES. It never averages confidence limits or selects shards.
Do not change package source during a recorded run; provenance checks reject it.
