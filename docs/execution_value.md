# Execution-conditioned quote value

The v0.6 audit found a conditional-selection problem: better unconditional price
prediction did not improve the subset of trades the controller actually received.
The next models address that distinction. Their
[protocol](../studies/execution_value_protocol.toml) separates development, one
frozen synthetic holdout and a regression diagnostic on the inspected ES date.

The [completed comparison](../studies/v07_validation.md) supports improvement over
the original fitted controller in all four declared synthetic regimes. Full
promotion remains rejected against the complete comparator set. The result is a
model/control combination, not a causal attribution to individual new features.

## Features and targets

For side s in {−1,+1} and public imbalance I, the relevant interaction is sI.
A linear model of separate side and imbalance inputs cannot represent this
interaction. The new map adds side-aligned imbalance, nonlinear imbalance,
distance/queue interactions, volatility and quote age. Reflecting the book and
the order side leaves these features unchanged. Feature scaling and model
coefficients use training rows only. Bid/ask symmetry is an inductive assumption,
not evidence that a particular real venue is perfectly symmetric.

The synthetic probe markout is signed future midpoint change from the original
decision midpoint, conditional on a fill. Quote edge is then added exactly once.
The observed-order ES target instead measures the signed later midpoint relative
to the fill price. It already includes edge; the ES controller subtracts fees
without adding spread income again. The package rejects an incompatible target
convention rather than silently mixing these models.

The state-sensitive synthetic quoter changes risk aversion between 0.01 and 0.1
using delivered variance and a volatility anchor estimated from training features.
It uses no hidden generator regime, true future volatility or future inventory.
The exchange, matching, market paths, fees, transport and risk reservations stay
unchanged. The control alters desired quotes only.

Markout shrinkage scales the predicted signal and its fallback disagreement
proxy. That proxy is not a recalibrated outcome RMSE or a bound on future price
movement. Zero signal weight does not mean zero market risk: the inventory
objective still uses delivered price variance. The registered candidate recipes
use zero additional disagreement penalty; reported trading gains therefore cannot
come from reducing that penalty through shrinkage.

## Selection and validation

Twenty-four training sessions cover the existing clustered, jump and thin
families. The original fitted reference retains its historical training recipe;
two linear references use the exact same training observations as each
side-aligned model bank. One bank uses the original three-book probes; the other
adds deployment-book baseline and exploratory episodes on the same training seeds. The competitive baseline remains a stronger independent
comparison. Every development candidate is retained.

One controller is selected on 24 development sessions per regime, requiring at
least 75% of competitive filled units and 50% of quote notional-time in every
regime. The objective penalizes the worst regime's paired P&L variability and
drawdown. A selection is a research ranking, not deployment approval.

The controller and models are frozen before opening the 1,000-session holdout.
Four fixed regimes run the selected candidate and all four references on the
same complete seed list. Bonferroni-adjusted paired session bootstrap intervals
cover all 16 gain comparisons and four profitability comparisons. Failed regimes,
losses, residuals and activity remain in the record. A failed test does not permit
switching to another candidate on that test set.

Full promotion also requires the declared activity, drawdown and empirical-tail
checks. These tail checks are descriptive, not confidence guarantees about rare
losses. Approximate bootstrap intervals and 1,000 short synthetic sessions cannot
establish real-market profitability, daily tail safety or institutional parity.
Comparator-specific results are reported separately: improving an older fitted
model is not the same claim as beating the competitive reference.

This registered cohort preserves the original single-instrument cash baseline,
one-cent tick value, zero maker
fee, one-cent taker fee and zero financing/operating/capital rates. These are
explicit scenario assumptions, unchanged during the comparison. The separate F05
programme retains financing and operating-cost stress; passing this synthetic
cohort would not establish a profitable business after every real desk expense.
The new historical quote-value controller currently requires nonnegative fees;
exchange rebate schedules are outside its accepted input domain.

The E/P/R and fundamentals reruns preserve their original controller recipes;
they check compatibility and retain the earlier negative cases. The new frozen
candidate has a separate registered comparison. Its jump/self-exciting and
thin/queue-reactive scenarios do not establish improvement in every other
generator combination or every portfolio experiment. An experimental controller
does not replace the programme's defaults without passing its promotion checks.

## Historical ES diagnostic

The ES model learns from other participants' observed orders, not independent
own-order labels. Its new price menu is evaluated with the existing historical
engine under both fill assumptions. It retains actual delayed inventory reports,
post-only rejects, pending liability, queue loss after replacement, the original
fees and marked terminal residuals. Every legacy validation/test row must reproduce.

The same ES date was inspected during earlier work. These results remain
development diagnostics even if they become positive. Independent dates and own
execution reports are still needed before an empirical trading-improvement claim.

The completed [v0.7 ES comparison](../studies/v07_conditional.md) rejects the
common validation choice, `value_w1.0_p1.0`. In trade-through replay it loses
$1,344.50: −$1,400 execution edge + $287.50 inventory gains − $232 fees.
In visible-queue replay it loses $2,636.75: $2,568.75 execution edge − $3,912.50
inventory losses − $1,293 fees. The latter ends with one marked residual contract.
Both outcomes are worse than the corresponding original selected policies.

On the observational test labels, Brier score improves from 0.076880 to 0.065567
and conditional-markout MAE from 0.503099 to 0.490540 ticks. Better average
predictions have not produced better own quoting decisions here. The label
population, chosen quote prices, subsequent inventory path and trading costs
remain distinct parts of that problem. This comparison does not isolate a causal
contribution from each feature or establish that a forecasting gain transfers.

Several low-weight alternatives earn positive marked P&L on this tape. Most
receive very few fills; the full report retains their activity and validation
eligibility. Selecting one after observing its test profit would invalidate the
comparison. No replacement is chosen from this test window.

```bash
uv run python scripts/run_execution_research.py develop --workers 4 \
  --output artifacts/execution_development.json.gz
# Freeze and commit the development record before the following command.
uv run python scripts/run_execution_research.py test \
  --frozen artifacts/execution_development.json.gz --workers 4 \
  --output artifacts/execution_test.json.gz
uv run python scripts/run_conditional_replay.py \
  --mbo data/raw/databento_sample/mbo.csv.gz --spec configs/feeds/es_sample.json \
  --legacy-record studies/v05_empirical.json.gz --output artifacts/conditional_es.json.gz
```

The full holdout contains 20,000 simulated episodes. Choose the worker count for
the available CPU capacity; this changes execution time, not the cohort. The
manually runnable GitHub workflow has a six-hour computation budget for slower
two-worker runners.

The saved controller can also be restored through Python. Pass public seven-column
features to `Forecasts`; it applies the side-aligned map internally. The frozen
record keeps the model weights and complete quoter recipe together:

```python
from pathlib import Path
from mmrl.artifacts import read_json
from mmrl.control import OptimalQuoter
from mmrl.execution_value import VolatilityRiskQuoter
from mmrl.forecasting import Forecasts

record = read_json(Path("studies/v07_development.json.gz"))
name = record["selection"]["selected"]
recipe = record["models"][name]
forecasts = Forecasts.restore(recipe["forecasts"])
actor = VolatilityRiskQuoter if recipe["quoter_kind"] == "volatility" else OptimalQuoter
quoter = actor(forecasts, **recipe["quoter"])
```

Restoring a development selection is not promotion approval. The separate
holdout record reports whether the declared comparisons passed.

After the full record is available, reproduce a saved episode without refitting:

```bash
uv run python scripts/replay_execution_policy.py studies/v07_validation.json.gz \
  --regime ordinary --output artifacts/selected-replay
uv run mmrl dashboard --run artifacts/selected-replay --output artifacts/selected.html
uv run python scripts/profile_execution_policy.py --repeats 5000 \
  --output artifacts/quote-compute.json.gz
uv run python scripts/check_execution_numerics.py \
  --frozen studies/v07_development.json.gz --output artifacts/execution-numerics.json.gz
```

The profiler measures warm-cache quote computation on nine declared static states.
It excludes feed parsing, network/gateway transport, order reports, matching and
production load. A quote-compute percentile is not an end-to-end execution-latency
guarantee.
