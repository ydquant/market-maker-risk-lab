# The experiments in version 0.1

The commands run paired synthetic pilots with a common seed schedule and the same
fees, starting capital and execution semantics. They are small starting comparisons,
not completed versions of every research study in the blueprint.

| Study | Baseline and candidate | What is still needed |
|---|---|---|
| E01 | Fixed quotes versus inventory skew and asymmetric sizes | State-dependent limit calibration and matched frontiers |
| E02 | Inventory skew versus an imbalance-based quote adjustment | Fill-conditioned markout prediction and out-of-sample calibration |
| E03 | Inventory skew versus age/volatility spread protection | Measured delay distributions, cancellation-value model and delay sweeps |
| E04 | Inventory skew versus a conservative spread under a shared stress scenario | Select robust controllers on development scenarios, then test unseen combinations |
| E05 | Quote A without hedging versus quote A and hedge with B | Estimated hedge ratios, basis/margin models and hedge-capacity constraints |
| E06 | Reprice whenever desired price changes versus tolerate a two-tick change | Calibrated queue-value model and keep/cancel optimisation |
| Portfolio | Independent skews versus correlation-aware skews | Scenario allocation, factor limits, margin and broader instrument coverage |

Both E05 policies see the same two books; the baseline does not quote B. The hedge
policy uses the configured correlation as an assumed covariance ratio under equal
price-change variance. It crosses B's book when the estimated target differs from
delivered inventory by at least two units, paying costs on actual fills.

E06 preserves queue priority by refreshing less often. It does not claim that a
two-tick tolerance is an optimal queue-value policy. E04's wider-spread rule is a
stress baseline, not a solved robust control problem. Naming these gaps matters:
an implementable heuristic should not be mistaken for a stronger model.

Each study records profit, drawdown, inventory exposure, quote participation,
messages, fees, fills and residual inventory. The initial paired interval concerns
mean P&L difference only. A small ES number from a handful of one-second episodes
does not establish an economically useful tail-risk reduction.

The five proposed original studies currently have tested mathematical primitives
in `research.py`: an exit-risk admission check; a dependence-preserving stress
generator; typed uncertainty interventions; a constant-hazard recovery probability;
and a bounded capacity account with a proposed scarcity cost. They do not yet have
fitted estimators, complete dynamic controllers or evidence of novelty.

Study protocols under `studies/` and the [blueprint](blueprint.md) record the next
steps. Every eventual performance claim needs a stronger baseline, realistic costs,
matched activity/risk comparisons, independent evaluation and an honest holdout.
