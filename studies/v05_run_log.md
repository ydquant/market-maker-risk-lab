# Version 0.5 verification and evidence

The evaluated source is commit
[`55eeb6d1ae1257e71d636a1bfd42d35387cde61b`](https://github.com/ydquant/market-maker-risk-lab/commit/55eeb6d1ae1257e71d636a1bfd42d35387cde61b).
Its Python package fingerprint is
`738e31f7df4a2000614255643847d34a1b704c78495842c18886fd3da1a577fe`.
The release adds documentation and frozen results without changing that package source.

## Completed checks

- [Cloud CI](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50648914414):
  Python 3.12 and 3.13 both passed **419 tests** at **97.27% branch-inclusive coverage**.
  Covered statements: 4,912/4,995; covered branch exits: 1,752/1,856.
- Lint, formatting, strict typing, documentation links, fresh-namespace notebook,
  wheel/source distribution builds and installed-command smoke checks passed on both.
- A separate clean local checkout passed the same 419 tests and coverage gate.
- The [136-case compatibility matrix](v05_validation_matrix.json.gz) passed every
  nominal policy across four synthetic families and cash/futures accounting,
  with independent signed-trade, causal timestamp and fill-path inventory checks.
- The installed v0.5 wheel completed the offline empirical fixture, including BBO
  comparison, fitting, generation and all historical scenarios. Its package
  fingerprint matches the cloud source.
- Installed-wheel frozen replays reproduced **every metric** of R05/candidate/93000
  and F08/joint/940000. The [fresh-process thread report](v05_threads.json.gz)
  retained all 15 comparisons, with matching quote and fill paths under both
  tested CPU thread settings. These are CPU checks, not GPU guarantees.

## Cloud reruns

The [complete synthetic research batch](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50648914404)
passed all three jobs:

| Job | Evidence | Cohort |
|---|---|---|
| Models | [Report](v05_results.md), [full record](v05_results.json.gz) | Six E experiments, four P portfolio studies and five R hypotheses; 16 training episodes and 100 evaluation episodes per ordinary trading policy |
| Frontier | [Report](v05_frontier.md), [full record](v05_frontier.json.gz) | F01–F09/N01; 100 ordinary-policy episodes and a separate 100-episode options cohort |
| Economic audit | [Report](v05_audit.md), [full record](v05_audit.json.gz) | All 32 friction combinations on 32 paired seeds, structural ablations and independent 1,000-seed tractable oracles |

These rerun the previously declared public cohorts. They are **compatibility
reproductions, not new untouched holdouts**. Comparing every non-provenance/version
field with the v0.4 records found exact agreement across all three programmes,
including fitted models, configuration/seed folds, complete per-episode metrics,
interactions and statistical summaries. Older v0.1–v0.4 files remain unchanged.

## Public ES assessment

The [separate cloud assessment](https://github.com/ydquant/market-maker-risk-lab/actions/runs/50648914378)
passed. Its [report](v05_empirical.md), [aggregate record](v05_empirical.json.gz),
[protocol](empirical_protocol.toml) and [download manifests](v05_data_sources.json)
identify the data, assumptions, folds and failure criteria. No raw licensed rows
or independent own-order reports are included in Git or the uploaded artifacts.

- Source: Databento's public ESZ5 MBO and direct MBP-1 samples, approximately
  00:00–16:00 UTC on 22 September 2025.
- Reconstruction: 3,667,804 records, 2,930,048 complete events, no invalid records.
  All 2,031,476 matched provider BBO rows agree in best prices and sizes. There are
  898,572 unmatched reconstructed updates and no unmatched eligible reference rows.
- Training ends 08:00 UTC; validation ends 12:00; historical quoting ends 15:59:50.
  Folds were set after inspecting coverage and label counts. They are chronological
  within-day folds, not an externally preregistered independent-day holdout.
- Observed-order execution Brier improves from the training-prior reference
  0.0764813 to 0.0670549 on 21,826 test landmarks. Reliability bins still show
  material distribution shift. These are other participants' outcomes, not our fills.
- Return MAE is 0.298973 ticks versus the zero reference's 0.268421; conditional
  markout MAE is 0.504091 versus the training-mean reference's 0.493778. The fitted
  heads underperform these MAE references; the report retains the failures.
- Generated spreads are close on the short tested slices, while depth, imbalance
  and return diagnostics retain gaps. Three 60-second paths and one real date
  cannot establish tail, news or agent-impact fidelity.
- The policies chosen on validation lose **$969.50** (trade-through) and **$529.50**
  (visible queue) in test marked P&L, each retaining two contracts. Other positive
  test candidates remain visible but were not selected retrospectively. Signed-trade
  accounting and edge + holding - fees reconcile in every row.

The historical scenarios use provider receive time as a virtual market clock,
assumed fees/margin/delays and no market response. They do not reconstruct a
separate exchange-event and delayed-public-delivery timeline. Their cancel races
therefore do not validate actual venue latency. Terminal positions are marked,
not executable final exits. These results establish neither actual executions nor
live profitability, near-1:1 counterfactual data or parity with proprietary firms.

The independent own-report validator is tested on fabricated examples only.
Real own predictions, order acknowledgements, fills and cancels remain unavailable.
The [empirical guide](../docs/empirical.md) records the remaining acceptance evidence.

## Artifact integrity

Each downloaded GitHub artifact ZIP was checked against its advertised SHA-256
before extraction; source fingerprints and input hashes were checked before the
aggregate records were copied into the repository.

| Artifact | ID | ZIP SHA-256 |
|---|---|---|
| Models | 17375229886 | `d316893f5a7ee61aa489893bdb5955cd53c15e7d113859446c57e1487e954cb7` |
| Frontier | 17375961021 | `bc92ba17e1db3b54e1642dc61e354ff4a087a8c646fdb40615dd4e672d6f5b93` |
| Audit | 17375128132 | `1f4415db4a0732cfa98adcac5a47e34e9c60cdfb34168439e62d0676122e429c` |
| Empirical | 17374888850 | `72372c5db365cfd01c270a1404fc6a568281675e5fdd99f200b0c3e684ea5698` |

The committed JSON records preserve their cloud bytes. Release summaries add loss
attribution and use the recorded version in their headings; those presentation
changes do not alter any evaluated row. Raw/replay bulk remains outside Git;
aggregate source-tagged records and figures are retained permanently here.
