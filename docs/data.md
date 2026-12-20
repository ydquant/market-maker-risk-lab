# Data and empirical boundaries

The original programmes use locally generated events. Version 0.5 separately
assesses a public ESZ5 order-event sample from one date; no multi-day ES/NQ data
or actual own executions are available. See the [empirical guide](empirical.md)
for input hashes, reconstruction, chronological fitting and no-impact replay.
Reproduction requires the source fingerprint, configuration, input hashes or seeds,
and locked dependencies recorded with each run.

## Generator families

`simple` retains the original Gaussian reference. `clustered` adds persistent
volatility, depth, delay and flow states; `jump` adds Student-t innovations and
rare jumps; `thin` increases liquidity scarcity and delay stress. Instruments share
a positive-semidefinite base-innovation correlation matrix. Independent jumps,
matching and stale marks change realised return correlation. Displayed quotes live for geometric
random lifetimes and aggressive orders consume finite visible depth.

These mechanisms produce harder tests than guaranteed price-touch fills, but their
parameters have not been estimated from a venue. These base families omit real
order-entry throttles, hidden liquidity, auctions and actual queue cancellation
rank. The optional v0.4 noisy competitor is a specified quote-response rule; it
does not supply an empirically estimated strategic equilibrium. Correlation is a generator parameter, not a historical estimate.
For dependence ablation, a circular depth shift preserves empirical marginals and
circular persistence; it does not prove statistical independence from delay.

## Fitting and labels

Probe policies randomise quote distances and use unit size. Each stored row freezes
features at submission: imbalance, spread, side, distance, visible ahead volume,
observed volatility and age. Fill labels include unfilled/rejected orders once the
full horizon matures. Conditional signed-markout labels use the first eligible fill
and a later as-of midpoint, referenced to the frozen submission-time observed
midpoint. The target includes price movement while waiting and after filling. Fill
eligibility is 20 ms from submission; its target mark is 20 ms after the first fill.
Missing future horizons are excluded, never assigned zero.

Label availability is checked against an explicit training cutoff. Sessions are
separated by a gap; probe calibration uses variable transport and ordered reliable own reports. Training
and test seeds are disjoint. Standardisation is fitted on training rows only;
bootstrap ensembles resample complete training sessions. Forecast validation uses
separate jump-family episodes and reports Brier score, reliability bins and markout, latency and conditional hedge-cost MAE.

A fill label means **filled before the horizon/cancellation under the probe policy**.
It is not a policy-independent intensity estimate. Different quoting/cancellation
policies create distribution shift. Unit probe labels are used with a block-fill
size approximation; calibration does not establish accuracy for larger sizes or
new venues. The independent Poisson intensity fitter is a tested reference API,
not an automatically estimated replacement for every simulator rate.

## Historical adapter

The v0.5 Databento-style MBO adapter preserves instrument/venue, exchange and receive times,
source sequence, event boundaries, order ID if present, side, integer price, quantity
and available status/quality flags. It audits gaps, duplicates, resets, stale books
and off-tick records. Full venue session/trading-status interpretation remains external.
MBO can support visible FIFO reconstruction; aggregated depth requires queue bounds.
Minute bars cannot determine queue fills. Adjusted continuous futures prices cannot
fill orders: use tradable contracts, definitions, sessions and explicit roll rules.

Keep licensed data outside Git and commit lawful fixtures/manifests. Provider receive
time is not measured gateway latency. New empirical studies need declared evaluation
periods; both the public sample assessment and these synthetic seeds are inspected.

## Economic and observation assumptions in v0.3

The competitive baseline has a one-tick half-spread at unit size around the delayed
external midpoint minus 0.15 ticks per inventory unit. Integer prices round outward. The background supplier is post-only by default; `background_takes` explicitly
tests aggressive stale-quote consumption. `informed_fraction` mixes independent
customer signs with signs related to hidden fair-value displacement. Customer
opportunities are drawn even without a tradable book, so policy changes do not
shift the exogenous random stream. Fair values are bounded to [100, 1000000] ticks.

Background refreshes form coherent market-event snapshots. Features use a delayed
reference book excluding our own orders; this assumes venue/order-ID information
sufficient to remove our visible contribution. Execution uses the full book.
P&L uses the external book midpoint, retaining its last valid mark if one-sided.
Own quotes cannot manufacture mark-to-market gains. Ablations disable each convention.

Each external participant has finite starting cash/collateral, an inventory limit
and reservations. The same matching event posts both sides and conserves combined
marked wealth after our fees. Exogenous liquidity supply is still a stylised rule,
not an equilibrium of profit-maximising competing firms. Initial carried positions
have balanced synthetic counterparties; no position is silently donated to the ledger.

Latency targets are log(1 + observed order/report round trip in milliseconds).
Hedge targets are conditional filled crossing cost per unit, including fees;
unfilled orders are not labelled as zero-cost hedges. Whole training sessions are
bootstrapped for all four heads. Label availability conservatively waits until each
session drains. Training returns use non-overlapping 100 ms marks for covariance
(or a shorter declared horizon in smoke tests), scaled to a per-second rate.

Exit models additionally use actual carried-position unwind episodes, alternating
ordinary and scarce depth. Input states contain only delivered inventory/book,
volatility, age, cancellation estimate and pending quantity. Actual inventory,
future fills and stop marks enter labels only. Recovery labels come from causal
delivered-book shock detection and interval censoring at the trading stop. Neither
estimator reads the latent stress flag at decision time.

Opening futures positions carry a known synthetic transfer mark of 10000 ticks in
both actual and observed state. That initial condition is available before the
first delayed market feed; it does not reveal a future price.

## Fundamentals exports and heterogeneous units

Each ordinary run now exports all synthetic venue submissions/cancellations/trades
and sampled external marks. These are generated data, not reconstructed historical
messages. Counterparty rejections before venue entry are private audit events.

Config.tick_values and Config.fee_values override the default tick/fee for each
symbol in configuration order. The manifest's tick_cents is the default, not an
option contract multiplier for every book. For the options example, underlying
prices use one-cent ticks worth one ledger cent per share; option premium ticks
are one cent per share, worth 100 ledger cents for a multiplier-100 contract.

Config.world_interval_ms sets the market clock spacing. All event timestamps remain
integer nanoseconds. Options examples use five-minute world steps while feed/order/
report delays remain milliseconds. Contract expiry is in seconds from session
start. Calibration of generic execution heads requires millisecond world events.

F01 reports both unconditional summaries and fill markouts conditioned on delivered
imbalance. Future marks are world-sampled and horizons that do not mature remain
censored. Distribution similarity between synthetic models is not agreement with
real order-event data. A real-data comparison needs lawful raw events, sequencing,
session/contract definitions, timestamp conventions and matching-rule metadata.

Per-book background_sizes distinguishes underlying shares from option contracts;
the options example supplies finite share depth and smaller contract depth.
Unwind duration and retry spacing use world steps, so the five-minute options
clock does not silently interpret a step count as milliseconds. Scheduled option
expiry rejects arrivals at/after maturity, cancels remaining quotes and sends
settlement through the ordered own-report stream. Unexpired contracts remain
tradable and are not exercised early by terminal liquidation.

The covariance transform has a fixed symmetric PSD root, including singular
equicorrelation boundaries. Seeded paths no longer depend on arbitrary LAPACK
eigenvector signs or rotations. This change also fixes the finite portfolio
scenario orientation. It does not certify bitwise invariance on every hardware
stack; cross-environment replay and the recorded numerical controls remain required.

The legacy simple two-asset world retains its explicit conditional-normal mapping.
Expanded families and larger simple books use the symmetric root above; both
constructions fix their orientation instead of requesting numerical eigenvectors.
