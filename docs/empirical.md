# Real-feed assessment

Version 0.5 adds an empirical research path alongside the synthetic programmes.
The included public study uses Databento's public ESZ5 MBO and MBP-1 samples for
22 September 2025, covering approximately 00:00–16:00 UTC. This is one contract
on one date. It is not a representative ES/NQ dataset or an institutional model.

## Reproduce the sample study

The downloader makes read-only public requests. It does not open an account or
buy data. Raw files remain in ignored `data/raw/`; do not add them to Git. Public
endpoints can change. The pinned uncompressed hashes fail closed if that happens.
Review the new source, coverage and fold boundaries before running a new study.

```bash
uv sync --frozen --extra dev --extra plots
uv run python scripts/fetch_public_sample.py --schema mbo --expected-sha256 78583fb4f708f763b95f77cae4f84fdb9a9f823e6c46334b5332fb6828f450b4
uv run python scripts/fetch_public_sample.py --schema mbp-1 --expected-sha256 f004bc5d677837e05363fe294384d23723d82e505331325936c8b3144a34b252
uv run mmrl empirical \
  --mbo data/raw/databento_sample/mbo.csv.gz \
  --reference-bbo data/raw/databento_sample/mbp-1.csv.gz \
  --spec configs/feeds/es_sample.json \
  --train-end 2025-09-22T08:00:00Z \
  --validation-end 2025-09-22T12:00:00Z \
  --replay-end 2025-09-22T15:59:50Z \
  --output artifacts/empirical.json.gz
uv run python scripts/summarize_empirical.py artifacts/empirical.json.gz \
  --output artifacts/empirical.md --figure artifacts/empirical.svg
```

Expect several minutes for full-file passes in Python. Reports contain aggregate
statistics, source hashes and fitted parameters. The repository's MIT licence
does not grant rights to the provider's raw data. Preserve your download manifest
and comply with your source's licence when supplying other files.

A small offline example uses deliberately hand-designed synthetic events:

```bash
uv run python scripts/make_event_fixture.py --output artifacts/feed-fixture
uv run mmrl empirical --mbo artifacts/feed-fixture/mbo.csv \
  --reference-bbo artifacts/feed-fixture/reference.csv \
  --spec artifacts/feed-fixture/feed.json \
  --train-end 20000000000 --validation-end 40000000000 \
  --probe-stride 1 --generated-seconds 3 --output artifacts/fixture-report.json
```

The fixture checks wiring and accounting; its constant clock midpoint is not a
model of ES. Its report is always labelled `synthetic_fixture`.

The [recorded protocol](../studies/empirical_protocol.toml) retains inputs, folds,
references and falsification criteria. Folds were set after inspecting available
coverage and label counts. This is a chronological assessment, not an externally
preregistered independent holdout.

## Feed contract

`feed.py` accepts CSV or gzip CSV with `ts_recv`, `ts_event`, `instrument_id`,
`action`, `side`, `price`, `size`, `order_id`, `flags`, `sequence`; `channel_id`
is optional. Resolve one symbol through the `symbol` column or an explicit
`instrument_id` in `FeedSpec`. Prices use exact decimal strings or fixed 1e-9
integers according to `price_encoding`. Times are exact UTC ISO strings with up
to nine decimal places or nonnegative integer nanoseconds. Floats are rejected.

This adapter follows the Databento GLBX normalization, not every exchange's raw
protocol. A/M/C/R mutate the book. T/F do not remove volume again: the associated
C records do that. M price changes and quantity increases lose priority; quantity
reductions retain it. Snapshot record order establishes priority, even when
snapshot source sequence numbers are unordered. Only F_LAST completes an atomic
instrument update. The yielded `OrderBook` is a live view; copy state before
storing it. BookPoint values are immutable.

The integrity audit rejects unknown/duplicate orders, over-cancels, backwards
capture time, unannounced sequence resets, aggregated records in an MBO book and
publisher gap flags. Non-strict reconstruction discards invalid segments until
a new clear; the empirical programme refuses a report with invalid records or
an incomplete final event. A symbol-filtered file can legitimately skip channel
sequences; sequence jumps are counted, but only a declared full-channel source
turns every jump into a continuity failure. Locked/crossed pre-open books are
retained and excluded from continuous-market features. A 30-second silence
censors outstanding labels and prevents carrying stale clock observations across
that interval; it is a configurable research filter, not an exchange calendar.

The MBP-1 comparison joins exchange timestamp and sequence, checks instrument,
best prices and sizes, and retains unmatched counts. Reference keys must be
ordered. It compares the provider's direct visible BBO, not implied liquidity or
all depth levels. Matching the same provider's representations is a valuable
normalization test; it is not an independent exchange capture.

## What the heads predict

Every 50th eligible live Add is an observational landmark, using the completed
Add event's public book and FIFO volume ahead. The logistic head estimates whether
that observed order receives any F within 100 ms. Its owner can later cancel or
reprice it. The target therefore includes that owner's subsequent policy. It is
not a causal estimate of our own passive fill probability.

The conditional ridge head uses only filled landmarks and predicts signed
midpoint minus the first actual fill price, 100 ms after that first fill. The
first fill moves the maturity deadline. Overwritten heap deadlines are ignored;
end-of-file, gap and reset censoring never creates a negative execution label.
The unconditional ridge head separately predicts next-second midpoint changes
from uniform one-second clock observations. Labels require an exact covered
future clock point. All model standardization and fitting uses training rows
whose full label ends strictly before 08:00 UTC. Validation starts at 08:00;
test starts at 12:00. Boundary-crossing training labels are purged.

Brier score is compared with the training fill prior, unconditional MAE with
zero, and conditional markout MAE with the training conditional mean. Reliability
bins retain observation counts. Low prediction error is not proof of trading
value. In particular, observed participants are not randomly assigned to queue
positions and their cancellations are informative.

## Generator and fidelity

The calibrated generator is an interpretable baseline. Top-ten Add, non-trade
Cancel, Modify and Trade counts are conditioned on pre-event touch-depth bins.
Rates divide counts by time exposure, with one second of pooled prior exposure.
Order sizes, sides and add offsets use training histograms. Initial depth and
spread use training clock samples. Cancellation and modification identities are
uniform among visible orders on the sampled side; modifications change quantity
at the existing price. Aggressive flow consumes finite queues, emitting T/F/C
records consistently. Failed draws emit no-op records, so requested and realised
message rates need not match. Deeper queues, self-excitation, cross-asset news,
competitor learning and agent-dependent response are absent.

Three fixed generation seeds produce 60-second paths. Generated/test comparison
uses matched 59-point clock slices. Validation/test distances provide descriptive
within-day drift context. Spread, ten-level depth, imbalance, next-clock returns,
absolute returns and imbalance-conditioned spreads remain separate diagnostics.
Counts, exposure and size/side/offset histograms are retained for event-level
inspection. Wasserstein distances keep their own units; there is no composite
"percent realistic" score. This is not a certified LOB-Bench implementation.

Ordinary distribution agreement does not establish correct market response to
injected orders. The existing synthetic F01 interventions illustrate response
tests for specified kernels; they do not empirically validate this generator's
counterfactual response.

## Economic replay and own reports

The historical benchmark submits a unit bid and ask around a midpoint or bounded
forecast-adjusted centre, with an inventory skew. Gateway/report delays are
assumed 1 ms and quantized to the next complete observed event. This benchmark
uses the provider receive clock as its virtual market timeline. It does not merge
a separate exchange-event clock with delayed provider delivery; its cancel races
therefore do not validate actual venue transport. They are separate from measured
event-to-capture time. A quote joins behind currently observed
orders. A same-boundary historical trade executes before a due cancellation;
quotes joining at that boundary cannot receive the earlier trade.

`trade_through` fills only when opposite aggressive flow trades beyond our quote.
`visible_queue` additionally fills at the quote after tracked earlier volume is
removed and an observed later order executes. These are explicit FIFO/no-impact
scenarios. They are not true bounds, a validated CME allocation model or actual
own fills. The historical market cannot react to our displayed orders. No
coordinated simultaneous policy portfolios are claimed by this replay: each
candidate is a separate counterfactual account. The synthetic portfolio engine
continues to provide shared-account experiments.

The actual and delayed strategy accounts stay separate. Pending new/cancel orders
reserve risk until reports resolve, including adverse execution costs at the
current delivered mark. Position limit is two units; capital is $100,000, margin
$5,000/unit, and maker cost $1/unit, all **assumptions**, not broker or clearing
quotes. Replay stops new quotes five decision intervals before its declared end
and reports residual positions and unresolved order liability. Positions are
marked; no executable terminal exit is invented. P&L reconciles against an
independent signed-trade oracle and holding + execution edge - fees. Fee
sensitivity holds the simulated fills fixed; fee changes could alter decisions.
Forecast scales 0/.5/1 are selected on validation P&L within each scenario, with
all test rows retained. Training before the US open and testing through it makes
this a demanding within-day drift check, not independent-day validation.

`mmrl validate-execution --reports examples/own_reports.json --output artifacts/own.json`
checks a JSON list of explicitly supplied own reports, without routing orders.
Kinds are send, ack, fill, cancel_request, cancel_ack, cancel_reject and reject.
Receive times, quantities and tick prices are integers. Send includes order_id,
symbol, side ±1 and quantity; fill includes order_id, execution_id, quantity and
price. Duplicate execution identity ignores redelivery receive time but rejects
conflicting economics. Pending units survive cancel rejection and EOF. Output
includes acknowledgement/cancel round trips. The example is fabricated; no real
own telemetry or own-fill calibration is available.

## Performance and remaining acceptance gates

The profiler measures actual local parsing, decompression, book reconstruction
and fitted single-row inference. Snapshot cost, host/Python metadata and timing
percentiles are retained. A seeded reservoir also reports valid provider
event-to-capture differences; those include clock quality and provider transport,
and are not our own order round trips. This is research implementation throughput, not market
latency. An institution comparison requires its own unavailable production data.

| Aspect | Evidence delivered | Next acceptance evidence |
|---|---|---|
| Reconstruction | Matched direct visible BBO and invariant tests | Independent captures, deeper snapshots, session/roll/gap cases |
| Fill/markout prediction | Purged chronological observed-order models | Prospective own predictions with complete order lifecycles across days |
| Market generation | Fitted rates and held-out diagnostic gaps | Multi-day conditional and event-response fidelity, tail coverage |
| Quote economics | Costed no-impact replay and separate directional head | Actual executions, impact, exits, financing and capacity scaling |
| Portfolio | Existing synthetic multi-asset/shared-account studies | Joint observed feeds, empirical covariance/basis/margin and stress losses |
| Options/news | Existing tested synthetic mechanisms | Licensed option surfaces, contract events and announcement data |
| Operations | Measured local work and read-only report reconciliation | Venue transport/recovery, failover and independently reviewed controlled deployment |

There is no defensible percentage distance to Jane Street or Citadel from this
sample. The new layer makes the gaps measurable and rerunnable. It does not make
those missing observations exist.

Primary normalization references:
[order tracking](https://databento.com/docs/examples/order-book/order-tracking),
[GLBX conventions](https://databento.com/docs/datasets/glbx-mdp3),
[flags and types](https://databento.com/docs/conventions/common-fields-enums-types),
[public sample](https://databento.com/tick-data).
