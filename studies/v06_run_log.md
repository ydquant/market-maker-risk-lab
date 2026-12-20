# Version 0.6 verification and evidence

The evaluated source is commit
[`86d173cdbcfc83d1caae0b7cd47ee67bf942217c`](https://github.com/ydquant/market-maker-risk-lab/commit/86d173cdbcfc83d1caae0b7cd47ee67bf942217c).
Its Python package fingerprint is
`6f53409c5d699d4e14c079499a7e8fc2bebefc2e1d06afbfd1921925d314232b`.
Release documentation and reporting changes do not change that evaluated package.

## Completed checks

- [Cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50653624104):
  Python 3.12 and 3.13 both passed **434 tests**, with **97.12% branch-inclusive coverage**.
  Lint, formatting, strict typing, documentation links, notebook execution,
  distribution builds and installed-command smoke checks passed on both.
- The [136-case compatibility matrix](v06_validation_matrix.json.gz) passed all
  nominal policy/family/accounting combinations with independent signed-trade,
  fill-path inventory and causal timestamp checks.
- A separate installed v0.6 wheel passed the offline improvement fixture,
  reproducing all 12 legacy validation/test rows and evaluating all 18 candidate
  test rows. Frozen R05/candidate/93000 and F08/joint/940000 replays reproduced
  every saved metric outside the source tree.
- The [CPU thread comparisons](v06_threads.json.gz) retain the existing numerical
  checks. They do not establish GPU or universal hardware invariance.
- New independent tests cover quote/inventory calculations, matured forecast
  labels, chronological calibration, service-constrained ranking, quote expiry,
  price-event attribution and tied-event information availability.

The new clock guard prevents a grid forecast from becoming available before all
historical groups at that timestamp have been processed. The earlier candidate
source was rejected, and every final programme was restarted after this correction,
before accepting challenger test outcomes. The model/control menu stayed fixed.
The actual ES sample has zero such clock ties, so this guard does not explain the
original losses or provide an economic gain in this comparison.

## Full cloud reruns

The [synthetic research batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50653624099)
passed all three jobs:

| Programme | Evidence | Retained cohort |
|---|---|---|
| Models and portfolio | [Report](v06_results.md), [record](v06_results.json.gz) | Six E experiments, four P studies, five R hypotheses; existing 16 training and 100 ordinary-policy evaluation episodes |
| Fundamentals/frontier | [Report](v06_frontier.md), [record](v06_frontier.json.gz) | F01–F09/N01, 100 ordinary-policy episodes and the separate 100-episode options cohort |
| Economic audit | [Report](v06_audit.md), [record](v06_audit.json.gz) | All 32 friction cells on 32 paired seeds, structural ablations and independent 1,000-seed oracles |

The [empirical batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50653624071)
also passed both jobs: the [legacy assessment](v06_empirical.md) and the
[new comparison](v06_improvement.md). All records carry the final package fingerprint.

Legacy ES policy results and all 12 comparison validation/test rows reproduce
exactly. Non-provenance economic-audit fields agree exactly with v0.5. Every
original models-programme episode row agrees exactly. Its fitted coefficients
and forecast diagnostics retain CPU floating-point differences up to about
7.2e-14. Frontier monetary/execution fields and F04 quote paths agree; diagnostic
correlations, action margins and Greeks attribution can have floating-point
roundoff. This is not a claim of byte-identical JSON or universal numerics.

These are reruns of declared public cohorts and an inspected ES date, **not new
untouched holdouts**. All earlier source-tagged records remain unchanged.

## What changed, and what failed

The [loss investigation](../docs/loss_improvement.md) and
[price-event record](v06_loss_diagnosis.json.gz) reconcile the original losses:

| Original validation choice | Pre-event pricing edge | Fill-event mark change | Holding P&L | Fees | Net marked P&L |
|---|---:|---:|---:|---:|---:|
| Trade-through | -$750.00 | -$325.00 | $287.50 | $182.00 | -$969.50 |
| Visible queue | $2,500.00 | -$1,862.50 | -$775.00 | $392.00 | -$529.50 |

Pre-event and event-change columns sum to execution edge. They are observational
diagnostics, not additional P&L charges or causal identification of informed flow.
Both policies still lose with all fees removed, and both retain two contracts.

The [fixed protocol](improvement_protocol.toml) compares six new controls and three
legacy controls on the identical public ESZ5 tape of 22 September 2025. Matching,
finite flow, post-only behavior, fees, transport, risk bounds and pending liability
remain unchanged. Replacement loses queue priority; no free terminal exit is added.
All 36 validation/test scenario-policy rows reconcile edge + holding - fees.

The stationary-feature 100 ms model fits before 06:00 UTC, calibrates shrinkage
on 06:00–08:00, selects policies on 08:00–12:00 and reports test through 15:59:50.
Strict label maturity and expiry apply. Test MSE improves by a descriptive 1.53%
versus zero at the same horizon; MAE worsens. This is not established trading alpha.

The common activity-constrained validation ranking selects `legacy_1.0`, losing
**$969.50 and $809.50** in the two test scenarios. All common validation risk
scores are negative. Separate selections are also unsuccessful: fitted inventory
loses $1,311 in trade-through; legacy 0.5 loses $529.50 in visible queue.
**No new controller is promoted or described as a validated economic improvement.**

The cadence-only ablation earns $93.75 and $787 on test, mostly through holding
gains, but loses on validation and increases absolute inventory exposure in both
scenarios. It is not selected retrospectively. Touch quoting increases activity
without adequate compensation. Lower residence time alone does not ensure better
conditional inventory risk. Every losing candidate remains in the report.

Further tuning this inspected date would not supply independent validation.
Execution-conditioned quote value and independent periods are the next research
requirements. Historical receive-clock, no-impact replay is not actual own-order
execution, a live return record, near-1:1 counterfactual data or institutional parity.

## Artifact integrity

Each cloud ZIP was checked against its advertised SHA-256 before extraction.
Cloud aggregate JSON bytes are retained; summaries and figures can have separate
presentation corrections. Raw feeds and bulk replay exports remain outside Git.

| Artifact | ID | ZIP SHA-256 |
|---|---|---|
| Models | 17378421186 | `6d416a750198f1b78715e2ad56399b532de05da5b7ccd09e613b8cd943461011` |
| Frontier | 17377995432 | `84c4d4d9fb58eed619fc5c8bb467f70807abd45f1eb2f4e264d1067f31fc46cd` |
| Audit | 17377775595 | `4bb513828c80b003c78a3f62f852bf21424cc74ac5a83d20354197b894db37aa` |
| Empirical | 17377377429 | `3805120da95125c8be24f5259bb5bf18aec53e4590c5650b1a5b059b6ffae7c7` |
| Improvement | 17377656850 | `bd09321154637117736dfa7b801aa3c19164739a8b161d82955942e7f829a519` |
