# Project map

Start with [AGENTS.md](AGENTS.md), then [current status](docs/status.md).

Use the [architecture map](docs/architecture.md) to locate execution, ledgers,
forecasting, control, portfolio, research and reporting code. `program.py` runs
the original E/P/R studies; `frontier.py` runs F01–F09/N01; `experiments.py` retains the v0.1 heuristic pilot definitions.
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
The full frontier runner pools every row too. Restore option contracts and settings
when replaying F08; do not reconstruct a nominal option model from its seed alone.
Keep aggregate Greek diagnostics separate from actual ledger P&L. Preserve expiry
ordering and reject trading in expired contracts.

The symmetric equicorrelation root fixes scenario orientation. Do not replace it
with arbitrary eigenvectors merely because covariance tests still pass. Preserve
the cross-environment replay diagnostic and rerun source-tagged cohorts after
changes to generated paths.

The empirical path is `feed.py` (normalized events/FIFO reconstruction),
`empirical.py` (chronological labels/calibration/generation), `execution.py`
(no-impact historical scenarios and read-only own reports), and
`empirical_program.py` (the assessment). See `docs/empirical.md` before using it.
Do not treat observed participant fills as own-order causal labels. Real-feed
normalization agreement is separate from simulator response and trading value.
Preserve provider order/atomic boundaries, maturity, censoring and input hashes.
Freeze source and inputs for recorded runs; use a clean checkout for full checks.

`execution_value.py` adds side-aligned execution heads and optional quoting controls.
Synthetic probe targets exclude decision-time quote edge; historical observed-order
targets already include fill-price edge. Preserve that distinction and subtract
fees once. `Forecasts` applies its registered feature map internally to seven public
inputs. Its serialised feature map must survive restoration.
`policy_validation.py` selects on complete development sessions and evaluates one
precommitted choice. Keep the full holdout bank and all comparator outcomes; an
unsuccessful gate does not authorize choosing a different test winner. Synthetic
validation and a reused real date support different claims.
