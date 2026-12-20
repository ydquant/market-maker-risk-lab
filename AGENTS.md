# Working on this repository

Read `docs/status.md` before changing scope. The blueprint describes the destination;
the status page describes what actually works today.

Use Python 3.12 and the locked environment:

```bash
uv sync --frozen --extra dev --extra plots
uv run ruff check .
uv run ruff format --check .
uv run mypy src/mmrl
uv run pytest --cov=mmrl --cov-report=term-missing
```

Keep these contracts intact:

- Prices are integer ticks, quantities are whole units, money is integer cents,
  and event times are integer nanoseconds. Midpoint valuations retain fractions.
- The exchange and the strategy have separate ledgers and order state. A strategy
  cannot use a fill or book update before its delivery time.
- Pending new and pending cancel orders still reserve risk. Never release a
  reservation merely because the strategy requested cancellation.
- All portfolio policies share one exchange, one cash account and finite fill volume.
- Every run must reconcile P&L as holding gains + execution edge - fees.
- Terminal liquidation uses delayed, executable orders and may leave residual inventory.
- Do not remove a losing seed or rewrite a test to make a strategy look successful.

Use short functions and clear domain names. Comments should explain a decision or
an assumption. Avoid decorative comments, generic framework layers and duplicate
versions of the same model. Keep notebooks as clients of the package.

For a maths change, update `docs/mathematics.md` and an independent analytical test.
For an execution bug, add a small regression showing the exact event ordering.
Run the relevant checks, then the full suite before publishing. Report coverage
honestly; a green coverage number is not a proof of model correctness.

Do not commit credentials, private order reports, licensed market data, virtual
environments or bulk generated output. Public examples must work from synthetic data.

For economic changes, run the independent reference in `economics.py` before
comparing controls. External marks exclude our quotes. Counterparties have finite
resource reservations, and matching must conserve combined wealth after fees.
Causal recovery detection uses delivered books. Exit admission includes pending
exposure; capacity credits and fills have separate actual and observed balances.
Do not change package source during a recorded rerun. Use the source fingerprint
and frozen model records to reproduce an evaluated row, then check every metric.


For fundamentals changes, run the F01-F09/N01 programme as well as the original
studies and audit. Preserve older source-tagged results. Costs and quantity hedges
must use per-instrument monetary tick values. Keep cash expenses, fractional accrual
and economic capital cost separate. Options reuse exchange/ledger/risk machinery;
Greeks are pretrade sensitivity bounds, not guarantees under jumps. Never rename a
controlled MDP's utility or a specified impact kernel as empirical account profit.

Seeded paths and finite scenario menus require a fixed covariance root. Equal
covariance does not imply equal paths when an eigensolver rotates repeated
eigenvalues' subspaces. Preserve the analytic equicorrelation root and its
independent common/contrast-mode and covariance checks.

For empirical work, preserve provider row order and atomic F_LAST boundaries.
T/F reports do not mutate a Databento MBO book; do not double-charge volume.
Use strictly matured training labels and retain censoring and unmatched rows.
Observed participant fills are not own-order causal labels. Historical replay
assumes no market response and must not be reported as actual execution P&L.
Keep raw market data and own reports private. Report only identified aggregate
results and source hashes; sample diagnostics cannot establish firm parity.
