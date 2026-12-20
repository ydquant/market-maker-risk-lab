# How a run works

`execution_value.py` implements the optional side-aligned heads, delivered-volatility
risk quoter and historical total-markout controller. `policy_validation.py` ranks
complete development sessions and evaluates a frozen controller with simultaneous
paired-session intervals. These reuse the existing exchange and accounting.

The exchange sees the true book. The strategy receives immutable snapshots after
feed delay. New orders and cancellations arrive after separate transport delays;
fill and order reports reach the strategy later. All strategies share the same
matching book and cannot each claim the full size of an aggressive trade.

The scheduler orders events by nanosecond time, priority and insertion sequence.
At a tie, exchange actions run before feeds, own reports, then decisions. Own
reports are delivered in exchange order even with jitter. Feed snapshots can arrive
out of order; causal features discard older exchange timestamps. No feature reads
an undelivered snapshot, fill or hidden generator state.

Exchange and observed accounts post the same fills at different times. Both cash
and futures variation accounts are supported. Outstanding new and cancel orders
reserve risk until reports reconcile them. Portfolio factor bounds include every
corner of the pending-fill box. Synthetic futures margin uses worst outstanding
per-instrument position; maintenance checks use delivered equity and initiate
delayed cancellation/exits instead of inventing an instant liquidation.

The simulation refreshes its own quotes against delivered books. Fitted controls
receive frozen features and models. The queue controller starts with visible ahead
volume and reduces it from delivered same-price trade prints; hidden actual FIFO
rank is unavailable. New quote cancellation loses priority. Price, size and withdrawal
are finite actions; the HJB uses a separate unit-fill numerical grid.

Multi-instrument policies share cash, fills, gross and factor reservations. The
coordinator chooses sizes every 50 ms from a finite scenario menu. Its reference
scenario model uses common and idiosyncratic shock grids; it is deliberately small and conservative,
not an inferred joint market distribution. General callers can supply their own
scenario probabilities and factor matrix to `allocate_actions`.

At the end, quoting stops, outstanding messages resolve and IOC exits cross the
delivered book after transport delay. Finite liquidity can leave residual inventory.
A one-sided book retains its last valid midpoint with a stale-mark flag. Exact
holding P&L + execution edge − fees must equal the final account change, and the
strategy account must reconcile with the exchange account after reports drain.

Background liquidity refreshes at random geometric lifetimes in the expanded
families, around latent correlated prices. The simple legacy generator refreshes
every ten steps. Persistent volatility, flow, depth and delay factors create stress.
Background accounts have finite cash/collateral, inventory and pending reservations.
Their profitability does not drive their quoting rule. An optional noisy competitor
updates a declared belief from maker quotes; this is a bounded response model, not
an equilibrium or a recreation of a commercial desk.

## Module map

| Module | Responsibility |
|---|---|
| `core`, `exchange` | Typed records, matching and order life cycle |
| `accounting`, `risk` | Ledgers, observed reservations, factor/margin constraints |
| `markets`, `simulation` | Synthetic world and causal event scheduling |
| `models`, `control` | Analytical benchmarks and finite-action decisions |
| `forecasting`, `training` | Causal features, fitting, labels, serialised models |
| `portfolio` | Covariance, pending bounds, shared finite allocation and hedge consolidation |
| `research`, `research_models` | Small primitives, fitted censoring models and capacity DP |
| `economics`, `integrated` | Economic oracles/attribution, exit admission, causal recovery and capacity controls |
| `program`, `evaluation` | Registered comparisons, frozen folds and statistical summaries |
| `feed`, `empirical` | Recorded MBO reconstruction, chronological labels, calibrated event-rate baseline |
| `improvement` | Short-horizon forecasts, quote-control ablations and loss diagnostics |
| `execution`, `empirical_program` | Independent historical scenarios, own-report validation and empirical assessment |
| `artifacts`, `reporting`, `cli` | Reproducible files, offline replay and commands |
| `microstructure` | Monetary accrual, impact state, self-exciting flow and causal signal helpers |
| `derivatives` | Option valuation, Greeks, integer joint hedges and European cash-settlement lifecycle |
| `benchmarks`, `numerics` | Controlled exact/Q-learning reference and numerical decision sensitivity |
| `frontier` | F01–F09 and N01 comparisons with frozen training and full per-seed rows |
| `experiments` | Archived v0.1 pilot definitions |

The blueprint proposes conceptual layers; the package uses these direct modules
rather than empty subpackages or a generic strategy framework. Tests mirror the
domain contracts, with separate whole-programme and reporting checks.

The world batches a background refresh/customer event before publishing snapshots.
A separate delayed external-reference snapshot feeds features; matching and risk
still see actual orders. External midpoint accounting excludes our own quotes.
`atomic_refresh`, `reference_feed` and `external_valuation` expose structural
ablations explicitly rather than mixing valuation with execution.

R01 gates the worst outstanding inventory bound. R04 resumes quotes from observed
recovery probabilities. R05 maintains separate broker and delivered capacity,
reserves pending hedge units, charges actual fills and receives ordered delayed
credits. Terminal flatten retries are bounded in time; residual inventory is visible.
The exact DP reference and its approximate exchange deployment remain distinct.

Options use the same matcher, reservations and delayed observed ledger. Valuation
updates affect official marks without rewriting executed trades. Expiry cancels
quotes, rejects later arrivals and delivers settlement in report order. American
valuation and physical exercise helpers are independent building blocks; the
European cash-settled study does not claim their complete exchange lifecycle.

World event duration is configurable. The original programme uses one-millisecond
steps, while the options study uses five-minute steps. Flow probabilities and
calendar time are explicit model assumptions; fitted millisecond execution heads
are not silently transferred into the longer-clock option experiment.

The empirical path reads recorded external events rather than the synthetic world's
hidden state. Each historical quote candidate has its own counterfactual account;
it assumes no response from that historical market. This differs from the shared
finite synthetic portfolio exchange described above. See [empirical](empirical.md)
for timestamp, priority, quality, label and marked-residual conventions.
