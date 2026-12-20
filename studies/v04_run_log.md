# Version 0.4 run record

The release uses the analytic-root source at
[f1750cf](https://github.com/ydquant/market-maker-risk-lab/commit/f1750cf284d955955c65da8b7110726ba735acae),
package Python-source SHA-256
`4b339d8407ea1389d843353f50aa7ebaa7b591fc145f8958df5f71298ecfcfa6`.
Historical v0.1–v0.3 files remain unchanged. This is the personal repository;
the community repository was not used.

## Declared cohorts

| Programme | Training / selection | Evaluation |
|---|---|---|
| Original models and portfolio | 30000-series, 16 episodes; selection 40000/40001 | 93000–93099, 1000 steps |
| Fundamentals / frontier | 910000–910003 | 920000–920099, 500 steps |
| Options | Same four training seeds; fixed candidate budget | 940000–940099, 100 five-minute steps |
| Numerical layout | Frozen frontier models | 960000–960002, up to 300 steps |
| Economic audit | No evaluation-selected policy | 32 paired friction/structure seeds; three 1000-seed analytical cohorts |

Development smoke studies used 970000-series seeds. The original programme also
retains separate forecast/development diagnostics. Option hedge selection is
training-only. Frontier operating-point grids are descriptive; evaluation does
not select a deployed winner. Source hashes are checked at run boundaries.
Workers pool every episode before recomputing intervals and ES. Published or
inspected seeds are reproductions, not newly untouched holdouts.

## Verification

[Source CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50641314338)
passed all **359 tests**, with **97.32% branch-inclusive coverage**, on Python 3.12
and 3.13. Lint, formatting, strict typing, documentation links, notebook execution,
wheel/source builds and command smoke checks passed on both versions.
The 136-case nominal policy/family/accounting matrix passed locally on the same
package source. Its dirty checkout provenance records ongoing documentation edits.

The [replacement research run](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50641314295)
executes all three programmes independently. The final audit archive was verified
against its Actions SHA-256 before extraction; its package fingerprint, clean source
commit and all 32 paired rows in every factorial cell match the release protocol.
All three jobs completed successfully. Artifact hashes, clean source commits and
complete seed counts were checked before the reports were copied into the repo.
All 5,036 saved model-row accounting identities and 4,529 frontier-row cash/economic
identities passed; option Taylor components reconcile through their residuals.
All 400 signed interventions and nine full transfer cells remain in the data.

A separately installed wheel outside the source tree reproduced every metric for
F08 none/delta/joint, R05 capacity and P02 portfolio rows. Configurations, models,
equity, external market paths and all order/fill execution fields match the cloud
bundles for joint options and capacity. Options feature vectors differ by at most
2.23e-16; their declared diagnostic tolerance is 1e-12. Price, quantity, time and
P&L comparisons have no tolerance. The [options comparison](v04_options_portability.json)
and [capacity comparison](v04_capacity_portability.json) retain the checks.
A regression rejects execution changes and excessive feature errors.

The fresh one/two-thread CPU comparison matches all 15 metric/quote/fill/order
records. These checks cover recorded environments, not every hardware or GPU.
Human reports were regenerated from unchanged compressed evidence to correct
version/seed recipes and expose tails, capital/service costs and censored exits.

The final release suite adds the portable-comparator regression: **360 tests pass**
with **97.32% branch-inclusive coverage**. The notebook executes using current
v0.4 evidence, the final wheel/source distributions build, and all lint/format,
strict typing and documentation-link checks pass. The main-branch
[CI workflow](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml)
checks the complete published tree on Python 3.12 and 3.13.

## Corrections and rejected candidates

- Financing tests exposed backdated charge reports that could repeat accrual.
  Charges now post at the interval end; annual cash/futures and monotone-clock
  oracles check the result.
- Directional tests exposed repeated rounding of a shifted quote centre. Target
  and forecast adjustments now precede heuristic rounding. Quantity hedge risk
  also uses per-book monetary ticks, fees and covariance.
- The first cloud batch, 50634905802, was cancelled after a lifecycle check exposed
  trading against stale quotes after option expiry. Expiry now cancels, settles
  and rejects later arrivals while preserving ordered fill/settlement reports.
- The completed a3cebe0 batch, 50638731955, passed its cloud replay but failed a
  separate installed-wheel replay from the first external price. The
  [reproducibility note](v04_reproducibility.md) preserves the diagnostic. A unique
  analytic PSD root replaces arbitrary numerical eigenvectors in seeded shocks
  and portfolio scenarios. All cohorts rerun without policy retuning.
- Two option maturities, finite background depths and bounded exit retries are
  declared synthetic assumptions, not empirically calibrated market parameters.

Rejected candidates are not final performance evidence. Their discovery and
correction do not justify hiding losing seeds, censored exits, failed matching,
finite-learning regret or unsupported hypotheses in the replacement reports.
