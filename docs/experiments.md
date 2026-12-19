# Experiments and research questions

`mmrl research` runs the v0.2 programme. Frozen synthetic probes fit fill/markout
models; development episodes select the robust policy; the final cohort is evaluated
without retuning. Every trading comparison uses common exogenous seed streams, the
same capital and exchange semantics, and retains its whole paired cohort. Policy
changes can alter the subsequent book, so endogenous paths need not stay identical.

## Six experiments

| ID | Baseline → candidate | Mechanism being tested |
|---|---|---|
| E01 | Linear inventory skew → adaptive finite-action quoter | State-dependent soft limits, penalties and sizes |
| E02 | Nominal finite-action model → fitted fill/markout model | Whether learned execution forecasts help on a different generator |
| E03 | Fitted quoter → cancellation-risk allowance | Protection against observed cancellation/transport exposure |
| E04 | Fitted quoter → worst-development-scenario selected uncertainty penalty | Finite robust selection before unseen jump stress |
| E05 | Quote A, no hedge → quote A with cost-aware integer B hedge | Estimated covariance ratio versus actual spread/fee costs |
| E06 | Fitted refresh → queue-value keep/replace | Preserving priority when replacement has lower expected value |

E01 combines several adaptive mechanisms and does not identify their individual
causal contributions. E02's unit-probe fill labels are policy-conditioned. E03 uses
an explicit allowance, not a fully solved latency Bellman equation. E04 chooses
among three risk weights on clustered/thin development scenarios; it is not robust
to every conceivable model. E05 shares the same two books and quotes only A in both
variants. E06 uses a unit-Poisson queue approximation; actual matching is still FIFO.

All report net P&L, maximum drawdown, fees, fills, messages, inventory-time, quoted
notional-time and residuals. P&L differences have whole-episode paired bootstrap
intervals; ES is estimated from episode losses. The development frontier reports
activity mismatch explicitly. A candidate trading less is not automatically safer
at comparable service. No significance/novelty claim is inferred from fifteen
exploratory comparisons or an interval crossing zero.

## Shared portfolio

P01 compares independent versus cross-inventory quoting with the same fitted heads.
P02 adds finite scenario allocation to a coordinated three-instrument account.
P03 executes separate versus consolidated offsetting hedge targets in a common
finite book, holding the final hedge fixed. It is an accounting/execution fixture,
not a dynamic performance backtest. P04 repeats allocation under thin joint stress.
Pending-order factor and gross bounds, cash/futures margin and actual finite fills
are shared. The allocator's supplied common-factor scenarios are deliberately small;
no empirically accurate covariance-tail model or venue cross-margin is implied.

## Five exploratory ideas

| ID | Implemented study | Baseline and falsification |
|---|---|---|
| R01 escape time | Neighbour estimator with censored failure/loss bounds; matched admissions in controlled exit episodes | Inventory/liquidity score; reject if simpler score matches or dominates exit-loss ES |
| R02 joint infrastructure stress | Trading under coupled and circular-shifted depth/delay factors with matching marginals | Same controllers under shifted coupling; reject benefits that vanish across plausible generators |
| R03 typed disagreement | Bootstrap markout disagreement penalises edge, fill disagreement reduces size | Uniform uncertainty edge penalty; reject if type-specific controls add no value at comparable activity |
| R04 recovery | Censored proportional-hazard fit, recovery calibration and matched resumption errors | Constant hazard and a state threshold; reject when calibration or resume errors do not improve |
| R05 future hedge capacity | Finite-state DP with persistent signed flow and replenishing capacity | Static buffer; reject when its risk-adjusted utility matches the dynamic controller |

R01/R04 are controlled estimator experiments, not integrated exchange policies.
Their activity matching ranks the observed test-state cohort as a batch; it is
not an online admission algorithm or a future-label-based fit.
R01's loss bounds come from known capped synthetic mechanisms; they are not inferred
liquidation guarantees. R04 reports Brier and false-recovery scores rather than
trading P&L. R03 fits price/fill ensembles; separate latency/hedge error heads remain
a research extension despite a four-type mapping primitive being available. R05
optimises spread reward minus hedge cost, inventory penalty and terminal cost. Its
scores must not be labelled money earned. Its exact optimality is limited to the
specified finite-state Markov model, not an unrestricted market maker.

These questions overlap existing liquidation, resilience, robust control and
capacity research. Their combination can be useful original portfolio work without
claiming nobody has used it privately. The [related-work note](related_work.md) and [blueprint](blueprint.md) record related
primary sources and the stronger end-state experiments. The
[protocol registry](../studies/program_protocols.toml) freezes the current scope.

## Reproduction and archives

The [v0.2 report](../studies/v02_results.md) links machine-readable full cohorts,
model coefficients, fold schedules, source fingerprint and participation diagnostics.
These public test seeds are now inspected. A subsequent tuned study needs a new
evaluation cohort and a new protocol version.

`mmrl study` and [protocols.toml](../studies/protocols.toml) retain the v0.1 heuristic
pilots. Their archived outputs are not relabelled as fitted-model evidence. To
reproduce those exact historical values, use the historical revision specified in
the [archive](../studies/initial_results.md).
