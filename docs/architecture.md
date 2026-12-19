# How a run works

The exchange sees the true book. The strategy receives immutable snapshots after
the configured feed delay. New orders and cancellations arrive at the exchange
after their own delays; fill and order reports reach the strategy later.

The scheduler orders events by nanosecond time, priority and insertion sequence.
At a tied time, exchange actions run before feed deliveries, then own-order reports,
then decisions. Within a priority, insertion order is stable. This is one explicit
tie convention, not a claim about a real exchange's unknowable event order.

`CashLedger` is used twice: the exchange posts fills immediately, and the strategy
posts the same fills when their reports arrive. `RiskBook` reserves outstanding
quantity and cash against the strategy's ledger. Cancellation intent does not
release these reservations. The two ledgers must agree after reports drain.

The FIFO exchange emits both sides of each match. Each participant has its own
execution ID; only fills owned by `mm` reach our account. A market order consumes
finite size across levels. Two strategies cannot each claim the full aggressive
trade volume. Self-trades cancel the incoming remainder.

At the end, quoting stops, outstanding arrivals and cancellations resolve, and
the strategy sends IOC exits from its delivered inventory and book. These exits
pay taker fees and have transport delay. Missing liquidity leaves an explicit
residual. A one-sided final book retains its last valid midpoint with a stale-mark
flag, rather than inventing an executable valuation.

The two-instrument simulation shares the same scheduler, cash account, order
reservations and gross limit. Coordinated skew uses the assumed correlation to
discourage common exposure. This is an initial controller, not the full scenario
allocator in the blueprint.

Background liquidity refreshes around a latent random reference value every ten
world steps. Consumers favour the side suggested by a noisy price discrepancy.
Their funding is exogenous. The public demo deliberately makes that limitation
visible in its manifest rather than presenting a calibrated market population.

The package is kept as a small set of modules for now. Split a module into a
subpackage when a second real implementation makes that boundary useful; empty
folders and layers would make this first version harder to read.
