# Metrics and interpretation

Money is in cents, prices in ticks and event times in nanoseconds. Configuration
transport delays are in milliseconds. World intervals default to one millisecond and are configurable; options use five minutes.
`tick_cents` converts a price tick per unit into money.

| Metric | Definition |
|---|---|
| `net_pnl_cents` | Final marked equity minus starting capital; includes marked residual inventory |
| `holding_pnl_cents` | Exact sum of inventory held through changes in the external reference mark |
| `execution_edge_cents` | Signed quantity × (pre-match mark − execution price) × tick value |
| `maker_edge_cents` | Execution-edge component for maker-purpose orders |
| `hedge_edge_cents` | Execution-edge component for hedge-purpose orders |
| `exit_edge_cents` | Execution-edge component for terminal-exit orders |
| `fees_cents` | Actual per-unit fees paid; negative values represent explicitly configured rebates |
| `exit_fees_cents` | Fees on exit-purpose fills, already included in total fees |
| `maximum_drawdown_cents` | Maximum peak-to-trough drop on sampled world/final equity; not every intra-event excursion |
| `peak_inventory` | Largest absolute actual position in any one instrument; not the sum across instruments |
| `inventory_unit_seconds` | Event-time integral of the sum of absolute actual instrument positions |
| `quoted_notional_cent_seconds` | Event-time integral of exchange-live own price × remaining size × tick value |
| `filled_units`, `fills` | Own executed units and execution records, including hedges and exits |
| `hedged_units` | Executed units with hedge purpose |
| `messages` | Recorded own new/cancel intents; not a venue-measured message counter |
| `risk_rejections` | Proposed submissions rejected by shared risk/resource reservations |
| `research_rejections` | Research-control size/admission interventions; not submitted exchange rejections |
| `residual_inventory` | Sum of absolute positions remaining after executable exits and report drain |
| `stale_final_marks` | Nonflat instruments without a current two-sided external midpoint |
| `margin_calls` | Delivered-state synthetic maintenance breaches |
| `liquidity_shocks`, `liquidity_recoveries` | Causal delivered-book episode counts from the recovery detector |

Execution components sum to total execution edge. Holding P&L + execution edge −
fees − posted financing expense − block-impact cost equals net P&L exactly before
presentation conversion to floats. Fees and later
markouts must not be added again to realised account P&L. Quote notional-time counts
venue-live liquidity: pending-new orders have not supplied liquidity yet; a pending
cancel continues to count while the order remains exchange-live. Both still reserve risk.

## Episode boundaries

With zero unwind steps, the exogenous world stops at the quoting horizon and
pending messages/exits drain against the finite terminal book. With continued-world
unwind enabled, price, flow and replenishment events continue through the additional
declared horizon while executable exits retry. No new maker decisions are allowed
after quoting stops. Pending order liability remains until reports resolve.

The world eventually stops at the configured censoring horizon; report-only runoff
then drains. This is a finite synthetic exit study, not an infinite-horizon or
empirically calibrated liquidation guarantee. Both terminal assumptions remain
available for paired sensitivity tests.

If an exit cannot complete, the remaining position stays marked. A one-sided book
retains its last valid external midpoint and reports a stale-mark flag. Net P&L
must not be presented as fully realised cash when residual inventory is nonzero.

Configured net P&L includes actual trading/hedge/exit fees, posted funding/borrow/
operating expense, credited cash yield and block-impact cost. Defaults can set
these frictions to zero; the fundamentals studies specify them explicitly.
Economic profit additionally subtracts unposted net financial accrual and the
declared capital opportunity cost. Capital opportunity cost is not also debited
from the ledger. Rates use ACT/365.25 and rational accrual.

| Additional metric | Definition |
|---|---|
| financing_cost_cents | Net posted expense; can be negative after interest income |
| interest_income_cents | Posted positive-cash yield, already included in net financing |
| impact_cost_cents | Actual within-block adjustment on aggressive own fills |
| accrual_remainder_cents | Signed unposted expense minus unposted income |
| economic_pnl_cents | Account P&L minus net unposted accrual and capital opportunity cost |
| capital_cent_seconds | Actual gross cash inventory or fixed futures collateral integrated over the cost horizon |
| signed_inventory_unit_seconds | Signed actual inventory-time; useful for directional exposure matching |
| two_sided_service_fraction | Fraction of eligible time with actual bid and ask orders live |
| obligation_breached | Supplied service below the configured eligible-time requirement |
| exit_censored | Nonflat inventory remains after the declared exit/report horizon |
| time_to_flat_ms | Time after quoting stop until flat and own orders resolved; minus one when not reached |
| kill_switch_triggered | Scheduled emergency cancellation was activated |

Several-horizon fill markouts use world-sampled external marks, without extending
censored horizons. They report per-unit cents and delivered-imbalance bins. Prices
are never differenced across instruments. Markouts are diagnostics and do not enter
realised P&L a second time.

## Comparisons

Every primary interval resamples complete paired episodes with 2000 bootstrap
resamples. Episode-loss ES at 97.5% integrates the worst 2.5% of empirical losses,
including a fractional boundary observation. It can be negative when even that tail
is profitable. With 100 short episodes, this is a coarse generator diagnostic,
not an estimate of daily tail risk or a multiplicity-adjusted discovery claim.

Compare within paired designs: environments, starting inventories, tick values and
service levels can differ across experiments. Report filled volume, quote-time,
inventory-time and residuals with money/risk. A withdrawn policy can have zero
losses and zero service. E01's main comparison is bundled; the report also isolates
its adaptive inventory switch from the corresponding 2×2 cells.

The conditional price target is measured from the frozen observed submission mark
to the mark 20 ms after the first eligible fill. Fill eligibility is 20 ms from
submission. This includes the intervening price move; it is not the conventional
post-fill-midpoint-only markout. Independent forecast errors and controlled research
utility/calibration scores are separate from account P&L.

F01 spread/depth/imbalance summaries sample delivered book events, not uniform
clock time. Message intervals include equal-timestamp batched venue events.
Markout distributions normalise each execution record to one unit and then weight
records equally. They are not volume-weighted profit per traded unit. The raw
synthetic event/fill exports allow alternative clock/volume weighting.

Option residuals have separate underlying-share and option-contract counts.
The generic residual sum combines raw instrument units and is a nonflat flag,
not an aggregate Greek or economic exposure.
