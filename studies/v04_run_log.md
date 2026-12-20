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
- The frozen source passed 349 tests with 97.26% branch-inclusive coverage, strict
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
two additional reporting/thread tests and installed-wheel options replay.
