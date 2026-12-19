# Synthetic data and empirical boundary

There is no ES/NQ order-book dataset for this project. All public runs use locally
generated events; no market feed, private executions or historical results are
implied. Reproduction requires the seed, configuration, source fingerprint and
locked dependencies recorded with each run.

## Generator families

`simple` retains the original Gaussian reference. `clustered` adds persistent
volatility, depth, delay and flow states; `jump` adds Student-t innovations and
rare jumps; `thin` increases liquidity scarcity and delay stress. Instruments share
a positive-semidefinite base-innovation correlation matrix. Independent jumps,
matching and stale marks change realised return correlation. Displayed quotes live for geometric
random lifetimes and aggressive orders consume finite visible depth.

These mechanisms produce harder tests than guaranteed price-touch fills, but their
parameters have not been estimated from a venue. They omit strategic competitor
capital, real order-entry throttles, hidden liquidity, auctions and actual queue
cancellation rank. Correlation is a generator parameter, not a historical estimate.
For dependence ablation, a circular depth shift preserves empirical marginals and
circular persistence; it does not prove statistical independence from delay.

## Fitting and labels

Probe policies randomise quote distances and use unit size. Each stored row freezes
features at submission: imbalance, spread, side, distance, visible ahead volume,
observed volatility and age. Fill labels include unfilled/rejected orders once the
full horizon matures. Conditional signed-markout labels use the first eligible fill
and a later as-of midpoint. Missing future horizons are excluded, never assigned zero.

Label availability is checked against an explicit training cutoff. Sessions are
separated by a gap; probe calibration currently uses fixed report delays. Training
and test seeds are disjoint. Standardisation is fitted on training rows only;
bootstrap ensembles resample complete training sessions. Forecast validation uses
separate jump-family episodes and reports Brier score, reliability bins and markout MAE.

A fill label means **filled before the horizon/cancellation under the probe policy**.
It is not a policy-independent intensity estimate. Different quoting/cancellation
policies create distribution shift. Unit probe labels are used with a block-fill
size approximation; calibration does not establish accuracy for larger sizes or
new venues. The independent Poisson intensity fitter is a tested reference API,
not an automatically estimated replacement for every simulator rate.

## Future historical adapter

An eventual adapter should preserve instrument/venue, exchange and receive times,
source sequence, event boundaries, order ID if present, side, integer price, quantity
and trading status. Audit gaps, duplicates, resets, stale books and off-tick records.
MBO can support visible FIFO reconstruction; aggregated depth requires queue bounds.
Minute bars cannot determine queue fills. Adjusted continuous futures prices cannot
fill orders: use tradable contracts, definitions, sessions and explicit roll rules.

Keep licensed data outside Git and commit lawful fixtures/manifests. Provider receive
time is not measured gateway latency. A future empirical study needs a new, declared
evaluation period; these public synthetic seeds are already inspected.
