# Version 0.7 verification and evidence

The evaluated package source is commit
[`22380525f73a02aa177a54e5f71234f331681280`](https://github.com/ydquant/market-maker-risk-lab/commit/22380525f73a02aa177a54e5f71234f331681280).
Its package fingerprint is
`e74992cc2471ada053b2816656e14b43d8af12fb13908366a989ffe62b60de9d`.
The [freeze commit](https://github.com/ydquant/market-maker-risk-lab/commit/52dd86216fc9aac779e68e85189bf53fdc736da3)
commits all development models/results, the selected controller and the final
unopened holdout design. It does not change the fitted package source.

## Completed engineering checks

- [Corrected source CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50671154972):
  Python 3.12 and 3.13 both pass **452 tests**, with **97.23% branch-inclusive coverage**.
  Lint, formatting, strict typing, documentation links, notebook execution,
  distribution builds and installed-command smoke checks pass on both versions.
- The [136-case compatibility matrix](v07_validation_matrix.json.gz) passes all
  nominal policy/family/accounting combinations, retaining independent signed-trade,
  inventory and causal timestamp oracles.
- A clean installed v0.7 wheel passes the complete offline conditional-replay
  fixture: all 12 legacy policy/fold/scenario comparisons pass on eight declared
  money/activity/risk fields, and all 20 new test candidate/reference rows are evaluated. The wheel package fingerprint matches.
- Installed-wheel frozen R05/candidate/93000 and F08/joint/940000 replays reproduce
  every saved metric. The new selected-policy installed replay is recorded below.
- The [new numerical diagnostic](v07_new_numerics.json.gz) evaluates the frozen
  selection in 12 development sessions across four regimes and five CPU layouts.
  All 60 cases retain their quote decisions; scalar, reversed and float32-head
  inference produce no observed decision flips. This does not certify other
  seeds, hardware or GPU inference.

The first Python 3.12 preflight caught an overly strict scalar-versus-batch equality
assertion: the difference was approximately 3e-16 ticks. The corrected test uses
an absolute 1e-12 tolerance for that forecast-value comparison only. Serialization,
accounting and frozen replay checks remain exact. The package source and fitted
models did not change; both corrected CI jobs passed. The new numerical test
checks actual decisions separately from agreement of forecast decimals.

The first conditional historical job completed its replay but could not save into
an absent output directory. The frozen synthetic job used the same faulty CLI
output convention, so its [first run](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50661439497)
was cancelled before receiving any outcomes.
This was an I/O failure, not a performance-based stopping decision. The
[CLI repair](https://github.com/ydquant/market-maker-risk-lab/commit/bc1ab40c1a4253c4745db8c7f64c60f9c7707d24)
creates output parents before computing and adds three actual subprocess regression
tests with nested output paths. Workflow artifact uploads now run on failure too.
Both full jobs restarted with identical package source, frozen models, inputs,
seed banks and statistical gates. No financial results from the affected new
runs were printed or inspected before restarting.

The public `scripts/check_execution_numerics.py` runner reproduces every field in
all 60 original numerical rows. Its output also verifies the committed development
file's SHA-256. The [quote-compute profile](v07_quote_profile.json.gz) measures
5,000 warm-cache calls on nine declared states: p50 0.137537 ms and p99 0.414394 ms.
It excludes feed parsing, gateway/network transport, reports, matching and
production load; it does not establish an end-to-end execution latency.

## Development and holdout design

The [protocol](execution_value_protocol.toml) retains 36 development candidates
and four references. One training bank uses 24 original three-book probe
sessions; the other uses 48 deployment-book baseline/exploratory sessions on the
same training seed range. The linear references use each bank's exact observations;
the original fitted reference retains its historical training recipe.

All 3,840 development episodes remain in the [frozen record](v07_development.json.gz).
The selected controller is `deployment_aligned_w0.5_r0.03`: side-aligned fill and
conditional-markout heads with 0.5 markout shrinkage and 0.03 risk aversion. This
is a complete model/control choice, not causal attribution of every gain to one
feature. State-sensitive and zero-markout ablations remain in development.

Before inspecting any holdout result, the planned cohort was increased from 100
to 1,000 sessions per regime for more precise simultaneous comparisons. Fitted
weights, development selection, market conditions and acceptance thresholds stayed
fixed. The frozen record retains this planning change explicitly. Its SHA-256 is
`5b2f9b2f671edbc9e5f454688887cf43e4380500e7248d0894ae8fb2e21f7b27`.

The frozen evaluation runs the one selection and all four references over four
regimes and the complete 1,000-seed bank: 20,000 episodes. All losses, residuals and failed comparisons are
retained. The 20 simultaneous comparisons cover 16 paired gains and four absolute
profitability checks. No alternative holdout winner is selected after evaluation.
Approximate bootstrap bounds do not certify tail safety; drawdown and ES gates
are explicitly descriptive finite-sample checks.

## Unchanged market and legacy reruns

Thirty pre-existing package modules match v0.6 byte for byte. The changed existing
files are the package version and optional forecast feature map; two new modules
provide the new models and comparison logic.

The exchange, simulation, market generator, historical execution, feed, accounting,
risk and economic-oracle source files are unchanged from v0.6. Desired quoting
and forecasting change; the world is not made easier.

The [complete synthetic batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50660152760)
reruns every E/P/R study, F01–F09/N01 and the economic audit. The old public cohorts
remain compatibility reproductions, not newly untouched holdouts.

| Programme | Evidence | Preservation check |
|---|---|---|
| Models/portfolio | [Report](v07_results.md), [record](v07_results.json.gz) | All 45 original per-episode row collections match v0.6 exactly |
| Fundamentals/frontier | [Report](v07_frontier.md), [record](v07_frontier.json.gz) | 49,455 accounting/execution/quote fields match exactly |
| Economic audit | [Report](v07_audit.md), [record](v07_audit.json.gz) | Every non-provenance field matches v0.6 exactly |
| Earlier D02 controls | [Report](v07_improvement.md), [record](v07_improvement.json.gz) | All 36 validation/test rows match v0.6 exactly |
| Legacy ES | [Report](v07_empirical.md), [record](v07_empirical.json.gz) | Replay rows and provider-book comparisons match exactly |

Fitted coefficients and diagnostic floating-point quantities can retain tiny CPU
roundoff differences. These preservation checks do not claim byte-identical JSON
or universal numerical invariance. Old v0.1–v0.6 source-tagged records are unchanged.

The [historical batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50664769483)
reruns the legacy assessment, D02 controls and the new conditional-value diagnostic.
Its real feed remains the same pinned Databento ESZ5 sample of 22 September 2025.
No raw licensed feed or own-order telemetry is published.

The historical conditional-value target already includes fill-price edge; fees
are subtracted without adding edge a second time. Other participants' outcomes
are observational labels, not own-order causal execution. The inspected date
cannot establish independent empirical improvement even if a diagnostic becomes
profitable. Receive-clock no-impact assumptions and marked residuals remain.

## Strict summary serialization

The first eight-worker cloud-workspace attempt completed all 20,000 simulations
but failed to save its validation summary: NumPy returned a scalar boolean that
the strict JSON writer rejected. No synthetic holdout financial values were
printed, saved or inspected. The slower duplicate GitHub job used the same
writer, so [that run](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50664769494)
was cancelled for the known technical defect before receiving financial outcomes.

The [serialization repair](https://github.com/ydquant/market-maker-risk-lab/commit/5e0541fb2a675ffd45a016df29c9448984e9ddab)
normalizes NumPy scalar types only at the CLI's JSON boundary. It changes no
value, model, simulation setting or statistical calculation. Three new regression
cases serialize actual validation output and preserve rejection of nonfinite and
unsupported values. The runner now saves the complete episode cohort before computing
its validation summary. The exact same 20,000-episode cohort restarts from that
commit with the original development file, weights, recipes and acceptance gates.
The package fingerprint remains unchanged.

## Parallel execution integrity

The original two-worker GitHub run was progressing but had completed about 4,000
of 20,000 episodes after 35 minutes. An eight-worker run in the available cloud
workspace evaluates the identical complete cohort through the same episode
execution path, with the serialization repair above. It does
not change the model, risk gates, seeds, simulation steps or execution settings.
The workspace's dirty flag reflects release reporting and diagnostic-script edits;
`src/mmrl` matches the committed frozen package exactly. The completed rerun
uses the CLI from the serialization-repair commit above, with no economic changes.
Financial rows from neither run informed any model edits.
The final cohort must retain all 20,000 episodes before its outcomes are assessed.
Before receiving the complete results, the execution decision was to stop the
slower duplicate GitHub computation once the identical cloud-workspace cohort
finishes and passes integrity checks, regardless of its financial outcome. This
changes compute scheduling, not statistical stopping, sample size or model choice.
The released manual workflow is explicitly dispatched after a freeze and allows
six hours for the same fixed cohort on slower two-worker runners; this execution budget changes no economic or statistical gate.

## Final outcomes

The frozen candidate improves marked P&L over the original fitted model in all
four registered synthetic regimes, passing every declared check against that
reference and the original-probe linear reference. **Full promotion is rejected.**
It does not establish a positive gain over the competitive reference in ordinary,
stressed or thin conditions. Against the deployment-data linear reference, all
profit-gain bounds pass, but jump loss ES97.5 is 30.48 versus 29.20 cents: the
1.28-cent difference exceeds the predeclared one-cent allowance. That failed gate
is retained without changing its threshold.

| Regime | Frozen candidate | Competitive | Original fitted | Gain vs original, simultaneous interval |
|---|---:|---:|---:|---|
| ordinary | 34.609 | 34.392 | 23.320 | 11.289 [10.356, 12.217] |
| stressed | 41.566 | 41.959 | 32.806 | 8.759 [7.576, 9.953] |
| jump | 24.375 | 17.053 | 16.421 | 7.955 [6.386, 9.466] |
| thin | 51.029 | 50.920 | 47.639 | 3.389 [2.256, 4.497] |

All 20,000 source hashes, model recipes, seed lists, recorded configurations and
P&L identities pass the final integrity check. Recomputing every bootstrap interval
and gate from the retained rows reproduces the saved summary exactly. Every
non-summary field matches the complete pre-summary checkpoint. The aggregate's
SHA-256 is `0819acdd648efa6ccac87e4b499f98f9405721fec3481e6046d43b0b348a4b2a`.

A clean installed wheel restores the selected model in ordinary, stressed, jump
and thin regimes at seed 3100000. Every metric in all four saved episodes matches
exactly. These complement the earlier installed R05 and options replays. The new
synthetic and historical figures show all references and candidates, including
losses and residuals. Main retains the experimental candidate without promoting
it as the programme's default replacement.


The completed [conditional ES diagnostic](v07_conditional.md) retains all 40
validation/test rows and all 12 legacy comparisons. The common validation rule,
`value_w1.0_p1.0`, loses USD 1,344.50 under trade-through assumptions and
USD 2,636.75 under visible-queue assumptions, worse than the original selected
rules. Trade-through has −1,400 execution edge +287.50 holding −232 fees;
visible-queue has +2,568.75 edge −3,912.50 holding −1,293 fees and one marked
residual contract. No profitable alternative is selected after observing test P&L.

Observed-order test Brier improves from 0.076880 to 0.065567 versus the training
prior; markout MAE improves from 0.503099 to 0.490540 ticks versus zero. These
reused-date forecast diagnostics do not validate profitable own-order decisions.
Independent dates and own-order execution labels remain unavailable.


## Artifact integrity

Each downloaded artifact ZIP is checked against its advertised SHA-256 before
safe extraction. Cloud aggregate JSON bytes are preserved. Release reporting can
have presentation corrections; these do not change any evaluated row. Raw and
bulk replay data remain outside Git.

| Artifact | ID | ZIP SHA-256 |
|---|---|---|
| Models | 17380576897 | `f1522e9fdee14a89f8d1d0fda2ee9db960da173f48b5f163df69f4b4a1a911a7` |
| Frontier | 17379204358 | `e0946420873e61658b49eec9c74261db12bc966f6d46948716bec01ef6a58bbd` |
| Audit | 17379564076 | `31fb416e43ea65815a451102cf3223bafb440c9774eb8cd0aeccb40fe02e0483` |
| Empirical | 17380934478 | `6e5bfcffe1134be48de7e323e095596303d886b97042b1b0afeff9ed64ebe49b` |
| D02 comparison | 17381833829 | `06ffec427daa81367fd4f1e7ce26835c1ff892f730886e763caf7cf1357dc51e` |
| Conditional ES | 17382788496 | `d4ee563ff03bea6bd9e8f085cac41e6d0c987758af3780aa721c56daaebdf69a` |
