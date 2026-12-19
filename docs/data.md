# Data contract and next adapter

Version 0.1 generates all market events locally. A seed is reproducible with its
configuration, source version and locked dependencies. Background order flow is
exogenous, not fitted to a real venue.

The first historical adapter should preserve instrument ID, venue, event type,
exchange time, receive time where present, source sequence/channel, event boundaries,
order ID where present, side, integer price, quantity and trading status.

Order-level MBO is preferred for visible FIFO reconstruction. Aggregated depth can
support a queue model with sensitivity bands; it cannot reveal exact cancellation
rank. Minute bars cannot support this experiment. Do not turn price touches into
guaranteed fills.

Before replay, validate sequence semantics, gaps, resets, duplicates, off-tick prices,
nonpositive quantities and stale books. A broken sequence pauses trading and forces
resynchronisation. Provider receive time is not a measured order-gateway latency.
Fit forecasts only on labels that have matured at the training cutoff.

Keep licensed raw files outside Git, preferably in a configurable data root. Commit
data manifests and lawful fixtures rather than copying feeds. A futures adapter
must use raw tradable contracts, contract definitions, sessions and explicit roll
decisions; adjusted continuous prices cannot fill orders.

No real data has been inspected for this repository yet. The initial empirical
instrument and genuinely unseen evaluation period remain to be selected after a
schema and licence audit.
