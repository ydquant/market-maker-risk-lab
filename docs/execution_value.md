# Execution-conditioned quote value

The v0.6 audit found a conditional-selection problem: better unconditional price
prediction did not improve the subset of trades the controller actually received.
The next models address that distinction. Their
[protocol](../studies/execution_value_protocol.toml) separates development, one
frozen synthetic holdout and a regression diagnostic on the inspected ES date.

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

## Historical ES diagnostic

The ES model learns from other participants' observed orders, not independent
own-order labels. Its new price menu is evaluated with the existing historical
engine under both fill assumptions. It retains actual delayed inventory reports,
post-only rejects, pending liability, queue loss after replacement, the original
fees and marked terminal residuals. Every legacy validation/test row must reproduce.

The same ES date was inspected during earlier work. These results remain
development diagnostics even if they become positive. Independent dates and own
execution reports are still needed before an empirical trading-improvement claim.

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
