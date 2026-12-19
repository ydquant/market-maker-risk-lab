# Metrics and interpretation

Money is in cents, prices in ticks and event times in nanoseconds. Configuration
transport delays are in milliseconds. One world step is one millisecond.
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
fees equals net P&L exactly before presentation conversion to floats. Fees and later
markouts must not be added again to realised account P&L. Quote notional-time counts
venue-live liquidity: pending-new orders have not supplied liquidity yet; a pending
cancel continues to count while the order remains exchange-live. Both still reserve risk.

## Episode boundaries

The declared exogenous world stops at the episode horizon. Pending exchange/feed/
report messages and executable terminal exits then drain against the terminal book;
hedge-capacity credits can continue during their bounded runoff. There are no new
exogenous price innovations or supplier replenishments after the world stops.
Consequently terminal execution measures finite-book/transport costs conditional
on that terminal state, not market-price risk during a continued real-world unwind.
The exit/recovery models and short-session tail statistics inherit this boundary.
This assumption is part of the synthetic model, not an empirical liquidation guarantee.

If an exit cannot complete, the remaining position stays marked. A one-sided book
retains its last valid external midpoint and reports a stale-mark flag. Net P&L
must not be presented as fully realised cash when residual inventory is nonzero.

Configured net P&L includes trading, hedge and exit fees. Funding, stock borrow and
operating expenses are zero in the current world. Capital/margin are constraints,
not an opportunity-cost expense. Broader economic profit requires separately
specified charges, as recorded in the [research map](research_frontier.md).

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
