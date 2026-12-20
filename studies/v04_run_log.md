# Version 0.4 execution record

The Market Maker Fundamentals implementation is a new synthetic source version.
Historical v0.1–v0.3 files remain unchanged.

Before the full cloud cohort:

- Restored the published personal repository; the community repository was not used.
- Added independent option parity/Greek, exercise, impact-kernel and financing tests.
- A financing regression exposed backdated charge reports that could repeat accrual.
  Charges now post at the interval end. The annual cash/futures oracles and monotone
  event-clock checks pass.
- A directional test exposed repeated rounding of a shifted inventory centre.
  Target/forecast adjustments now precede heuristic quote rounding.
- Per-book tick/fee definitions and money-valued covariance make hedge units explicit.
- Development smoke studies used 970000-series seeds, separately from final evaluation.
  Intermediate failures and source-change/provenance rejections were not published
  as performance evidence.
- The frozen source passed 351 tests with 97.26% branch-inclusive coverage, strict
  typing, lint/format, documentation links, notebook execution and distribution build.

Frozen package Python-source SHA-256:
ed3b410c93ebbc8697b994f329f0ef015e02ccaed924390e90e9834115b00852

Declared cloud evaluation:

| Programme | Training / selection | Evaluation |
|---|---|---|
| Original models and portfolio | 30000-series; selection 40000/40001 | 93000–93099, 1000 steps |
| Fundamentals / frontier | 910000–910003 | 920000–920099, 500 steps |
| Options | Same four training seeds; fixed candidate budget | 940000–940099, 100 five-minute steps |
| Numerical layout | Frozen frontier models | 960000–960002, up to 300 steps |
| Economic audit | No evaluation-selected policy | Full 32-seed friction/structure audit and analytical oracles |

The original programme also retains its separate forecast/development diagnostics.
Option hedge selection is training-only. Frontier operating-point grids are
descriptive; evaluation does not select a deployed winner. Source hashes are checked
at run boundaries. Worker rows are pooled before recomputing intervals and ES.

Cloud jobs upload complete reports, figures and exact replay examples. Their result
status is recorded after completion; starting a job does not establish a successful
experiment or a profitable strategy.

The first cloud batch (50634905802) was cancelled after a lifecycle check exposed
option trading against stale quotes after expiry. Its outputs are excluded. The
corrected lifecycle cancels and settles at expiry, rejects later arrivals and
preserves ordered fill/settlement reports. New regression tests cover expiry inside
and outside the quoting horizon. Background depth, two option maturities and
finite exit retries are explicit synthetic assumptions. No evaluation outcome was
used to choose these changes. The replacement source passed the full suite above,
reporting/thread tests and installed-wheel options replay.

Replacement source commit:
[a3cebe0](https://github.com/ydquant/market-maker-risk-lab/commit/a3cebe0dda36a4ac86df9390e955a16e6cb2d641).
[Source CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50638731944)
passed all 351 tests and the release checks on Python 3.12 and 3.13.
[Research run](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50638731955)
runs the frozen model, frontier and audit cohorts in three independent jobs.

The 136-case nominal policy/family/accounting matrix passed locally on the same
source. Its full output is retained as v04_validation_matrix.json.gz. The audit
artifact was downloaded with its Actions SHA-256 verified; its source fingerprint
and all 32 paired rows in every factorial cell were checked before publication.
The audit report title now reads the recorded version instead of a historical
hard-coded label. This presentation fix does not alter any simulation output.

The full frontier job completed successfully, including all 100 ordinary and 100
options evaluation episodes, 400 signed visible/blind interventions, all nine
source/target transfer cells and the separate CPU thread matrix. Its Actions ZIP
SHA-256 was verified before extraction; source/fold/count assertions passed. The
cloud frozen f08/joint/940000 replay reproduced every metric. Human-readable
tables were expanded from the unchanged evidence to expose service/capital costs,
options tails, diagnostic means and every transfer cell.

Retained findings include failed exposure matching, losses under explicit operating
expense and costly hedging, and option direction/tail trade-offs. N01's reduction
policy hits the one-unit minimum and therefore equals its reference here; larger
size reduction is covered separately by mechanism tests. The finite Q learner has
positive exact regret rather than silently being described as the exact optimum.

The completed a3cebe0 candidate was then rejected as final release evidence: a
separate installed-package replay differed from the cloud from its first external
price. The [reproducibility note](v04_reproducibility.md) records the eigenbasis
cause and retained diagnostic. A new analytic symmetric correlation root fixes
seeded market and portfolio scenario orientation. All three programmes will rerun
without policy retuning. Earlier candidate counts and outcomes above are historical
preflight records; final release provenance is recorded below after replacement.

Replacement analytic-root package fingerprint:
`4b339d8407ea1389d843353f50aa7ebaa7b591fc145f8958df5f71298ecfcfa6`.
The covariance/mode, singular-endpoint and no-eigenbasis regressions pass. The
source is frozen for replacement cohort execution. Policy rules, hyperparameter
menus, seed ranges, episode counts and declared cost assumptions are unchanged.
