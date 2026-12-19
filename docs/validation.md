# Validation

Run `uv run pytest --cov=mmrl --cov-report=term-missing`. The 95% gate includes
branches and never substitutes for mathematical or economic validation.

## Independent correctness checks

| Contract | Independent check |
|---|---|
| Cash and futures money | Signed-trade cash oracle, partial closes/flips, settlement invariance and randomized ledger paths |
| Execution | Hand-built FIFO, shared finite liquidity, partials, post-only, self-trade rules and cancel/fill races |
| Delayed risk | No future snapshots, reordered-feed handling, pending/cancel reservations, final account reconciliation |
| AS/HJB | Analytical limits, one-step independent action enumeration, time-grid refinement and optional withdrawal |
| Fitted models | Known linear signal recovery, cutoffs, training-only scaling, label/schema rejection and prediction-preserving serialization |
| Quoting | Independent four-outcome Bernoulli expected-value enumeration, sizes and hard limits |
| Queue value | Explicit Poisson probability sum versus gamma identity; bounded consumption |
| Hedging | Zero-cost minimum-variance target and costly no-trade case |
| Portfolio | Factor-box corner enumeration, binding shared budgets, weighted scenario ES and no-feasible-action errors |
| Recovery | Known exponential-hazard calibration, censoring and monotone horizon probabilities |
| Capacity DP | Independent Monte Carlo policy value versus Bellman initial value; zero capacity and state feasibility |
| Generators | PSD correlation, alternative families, marginal-preserving stress shift and end-to-end reconciliation |
| Programme | Actual complete runner, every study ID, disjoint cohorts, paired seed retention and finite serialisable output |
| Artifacts/replay | Checksums/units, overwrite refusal, safe embedded JSON, offline script syntax where Node is available |

CI checks Python 3.12 and 3.13, strict typing, formatting, documentation links,
coverage, distribution build and a CLI smoke run. Wheel package data includes the
replay template so an installed package works without a source tree.

Drawdown uses world-step equity samples plus the final mark; it does not claim
to capture every intra-step excursion. Inventory-time and outstanding quote
notional-time are integrated over event intervals.

## Research evidence

The final synthetic study retains all declared test seeds, including losses and
withdrawals. Training, selection and test folds are disjoint. A separate probe
forecast check reports reliability/Brier/MAE without refitting. Confidence intervals
resample complete paired sessions; they do not resample dependent fills as if those
were independent observations. Generator parameters are assumptions, not estimated
market facts.

The report includes a development activity frontier. Comparisons without a nearby
participation match remain marked unmatched. There is no adjusted hypothesis test,
claimed causal decomposition of E01, empirical Sharpe, certified novelty or live
risk guarantee. ES from one-second episodes is a diagnostic of this generator,
not a daily tail-risk forecast. R01/R04 are controlled estimator studies and R05
uses utility units. Reporting these boundaries is part of reproducibility.

Regression tests should show the shortest revealing event sequence with explicit
expected units and money. Keep losing seeds. Do not remove assertions, suppress
uncovered branches or write tests that just repeat a stored implementation value
to manufacture a coverage score.
