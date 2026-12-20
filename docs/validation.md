# Validation

The v0.7 source checks pass **452 tests with 97.23% branch-inclusive coverage**
on Python 3.12 and 3.13 in [cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50671154972).
New independent checks cover side/reflection symmetry, known signed-signal
recovery versus a linear reference, target conventions, four-outcome inventory
utility, strict label maturity, paired session integrity and promotion rejection.
End-to-end CLI tests use new nested output paths, including a complete 40-row
historical fixture and a 320-episode development smoke run. Actual validation
statistics round-trip through strict JSON; nonfinite and unsupported values
remain rejected. Software verification and economic acceptance remain separate; the
[execution-value guide](execution_value.md) defines the registered validation scope.

The v0.6 source check passed **434 tests with 97.12% branch-inclusive coverage**
on Python 3.12 and 3.13 in [cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50653624104).
New checks cover independently calculated quote and inventory adjustments, matured
forecast labels, calibration boundaries, clock-tie information availability,
forecast expiry, legacy replay parity, activity-constrained selection and exact
price-event attribution. All 136 compatibility cases passed. Installed-wheel
fixture and frozen R05/options replays passed; every metric in those two saved
episodes matched. The [v0.6 run log](../studies/v06_run_log.md) links all completed
cloud programmes. Passing software checks does not make the failed trading-policy
comparison an economic success.

The v0.5 source check passed **419 tests with 97.27% branch-inclusive coverage**
on Python 3.12 and 3.13 in [cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50648914414).
New independent checks cover exact provider timestamps/prices, dictionary-book
agreement, FIFO modifications, atomic boundaries, gaps/resets, chronological
maturity, censoring, seeded generation, historical cancel races, signed-trade
accounting and own-report duplicate identities. An installed wheel also runs the
complete offline empirical fixture. The [empirical guide](empirical.md) separates
single-sample reconstruction, observational prediction and no-impact replay claims.

The earlier releases below retain their original source-specific evidence.

The final v0.4 suite passed **360 tests with 97.32% branch-inclusive coverage**.
The [CI workflow](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml)
checks Python 3.12 and 3.13. The earlier source preflight passed all 359 tests on
both versions in [cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50641314338);
the final suite adds the portable-replay comparator regression.
New checks cover option parity/Greeks/settlement, cash/futures financing, multiplier
hedges, linear impact round trips, pro-rata conservation, causal operational guards,
every frontier protocol and pooled-cohort aggregation. Full cloud evidence and
remote checks are recorded alongside the release.


The [v0.4 compatibility matrix](../studies/v04_validation_matrix.json.gz) passed
all 136 existing policy/family/accounting combinations, including independent
signed-trade equity, causal timestamp and fill-by-fill inventory oracles. This
short matrix is a compatibility check rather than a performance cohort. A separate
installed wheel reproduced all option-example metrics outside the source tree.
The [run log](../studies/v04_run_log.md) records the source freeze and cohorts.
The complete [cloud research batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50641314295)
passed. Installed-wheel replay matches all metrics for three options policies,
capacity and portfolio examples. Options/capacity models, equity, market and
execution fields match the cloud bundles; only diagnostic feature roundoff has
an explicit 1e-12 tolerance. Full-row accounting, source/fold/count and archive
hash checks accompany the committed evidence. The
[reproducibility investigation](../studies/v04_reproducibility.md) records the
rejected eigenbasis-dependent candidate and its analytic-root correction.


The archived v0.3 release check on Python 3.12.16 passed **226 tests** with **96.84%
branch-inclusive coverage** (2,626/2,681 statements and 904/964 branch exits).
Strict typing, lint, formatting, documentation links, a fresh-namespace notebook,
wheel/source builds and installed-wheel frozen replay also passed. GitHub CI runs
the same release checks on Python 3.12 and 3.13; its linked badge reports the current
remote result. These are engineering checks, not evidence of real-market returns.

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
| Queue value | Explicit Poisson first/second moments, clock decay and quadratic inventory increments |
| Hedging | Zero-cost minimum-variance target and costly no-trade case |
| Portfolio | Factor-box corner enumeration, binding shared budgets, weighted scenario ES and no-feasible-action errors |
| Recovery | Known exponential-hazard calibration, censoring and monotone horizon probabilities |
| Capacity DP | Independent Monte Carlo policy value versus Bellman initial value; zero capacity and state feasibility |
| Generators | PSD correlation, alternative families, marginal-preserving stress shift and end-to-end reconciliation |
| Economic baseline | Exact lazy random-walk distribution, pathwise spread/exit identity, expected gain/adverse/fee loss and per-seed Shapley sum |
| Integrated research | Real exit admissions with pending risk, one-unit recovery resumption, separate broker/observed capacity and frozen-control replay |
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
participation match remain marked unmatched. The legacy programmes have no adjusted
hypothesis test; v0.7 separately adds approximate simultaneous bootstrap intervals
for its registered comparison family. Neither provides a universal causal
decomposition, empirical Sharpe, certified novelty or live risk guarantee.
ES from one-second episodes is a diagnostic of this generator,
not a daily tail-risk forecast. R01/R04/R05 now have executable trading rows and separate controlled references.
The DP reference uses utility units; its asynchronous deployment reports actual
account cents. Reporting these boundaries is part of reproducibility.

Regression tests should show the shortest revealing event sequence with explicit
expected units and money. Keep losing seeds. Do not remove assertions, suppress
uncovered branches or write tests that just repeat a stored implementation value
to manufacture a coverage score.

## Historical v0.3 rerun

v0.3 evaluates 100 public seeds per trading policy, 32 paired economic-audit seeds,
all 32 friction cells, structural ablations and three 1000-seed analytical-oracle
cohorts. Selected control interactions and every regime retain complete rows.
All seven legacy pilot definitions also run on the new engine, separately labelled
as current-engine checks. Parallel execution pools episode rows and recomputes
statistics; it does not average shard intervals. Source fingerprints are checked
at start/end to catch edits during a run. Replaying a saved row restores every
forecast/control without training and checks every metric before writing output.

Synthetic baseline profit is a necessary sanity check under favourable assumptions,
not a unit-test mandate that every strategy or stressed market must make money.
The ordinary baseline's direction is checked on a development cohort; the final
cohort is retained regardless of outcome. Negative returns and incomplete exits
remain in all reports. Future tuning requires a newly declared cohort.

The [release matrix](../studies/v03_validation_matrix.json.gz) additionally runs all
17 public nominal policies across four market families and cash/futures accounting
(136 cases). An independent signed-trade equity oracle, fill-by-fill inventory bound
and causal timestamp checks apply to every path. These 100-step smoke cases are
compatibility checks, not a performance cohort. Reproduce with
`uv run python scripts/validate_smoke_matrix.py --output artifacts/matrix.json.gz`.

A wheel installed into a separate environment outside the source tree restored all
four fitted forecast families, reproduced every saved futures metric and generated
its replay using the packaged HTML template. The standard lockfile installation
also completed successfully. These checks complement editable-source tests.

Audit sharding is checked against an independent known additive value function with
an explicit pair interaction. Pooling preserves all episode rows, exact Shapley
contributions and the unreplicated analytical-oracle cohort, and recomputes intervals
from the complete cohort. Overlaps, configuration mismatch and broken attribution
are rejected. Capacity-policy unit recommendations have direct execution regressions;
they do not inherit the unrelated heuristic hedge deadband.

The [numerical diagnostic](../studies/v03_numerical_consistency.md) compares actual
quote decisions and complete metrics under repeated, scalar and reversed-batch
inference using frozen weights. Its bounded result is separate from the broader
v0.4 precision/thread protocol, which additionally compares actual float32 heads
and fresh CPU processes. Neither establishes universal GPU or hardware invariance.
