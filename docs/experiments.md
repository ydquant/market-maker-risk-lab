# Experiments and research questions

`mmrl audit` checks economic mechanics; `mmrl research` runs the original E/P/R programme.
Training probes and carried exit episodes are frozen before policy selection or
evaluation. Every comparison uses the same exogenous seed streams, shared finite
exchange semantics and capital. Policies can change endogenous books and future fills.

## Six experiments

| ID | Baseline → candidate | Question |
|---|---|---|
| E01 | Competitive unit quotes → adaptive finite-action quoter | Does state-dependent price/size/withdrawal improve the risk/service frontier? |
| E02 | Nominal finite-action model → fitted fill/markout | Do probe-conditioned execution forecasts transfer? |
| E03 | Fitted quoter → cancellation-risk allowance | Does observed transport protection justify lost activity? |
| E04 | Fitted quoter → worst-development-scenario risk selection | Does frozen robust selection survive unseen jump stress? |
| E05 | Carried A exposure plus A quoting → cost-aware integer B hedge | Is variance reduction worth actual hedge spreads, fees and basis risk? |
| E06 | Fitted refresh → queue-value keep/replace | Is preserving queue priority better after inventory and stale-risk costs? |

The competitive reference uses a one-tick half-spread and centre $m-0.15q$, rounded
outward to integer ticks. This mild inventory skew is a declared heuristic.
E01 combines a fitted controller with adaptive mechanisms; it does not identify a
unique cause of improvement. The report additionally contrasts the isolated adaptive
inventory switch from the 2×2 cells while holding forecasts/architecture fixed. E02 labels are conditional on unit probes and their cancellation policy.
E03 is an explicit risk allowance, not a solved latency Bellman equation. E04 selects
among three risk weights on clustered/thin development scenarios. E05 starts both
policies with six A units and zero B units, quotes only A, uses a training covariance
ratio and charges real B executions. E06 assumes unit-Poisson volume for value;
actual matching remains FIFO with partial fills and finite depth.

Every row reports money, drawdown, fees, fills, messages, inventory-time, quote
notional-time, hedge activity, incomplete exits and marked residuals. Intervals
resample whole paired episodes. ES describes episode losses, not daily tail risk.
A policy trading less is not automatically better at comparable service; development
activity mismatch is explicit. No hypothesis-adjusted significance claim is made.

## Portfolio layer

P01 compares independent and cross-inventory quoting with identical fitted heads.
P02 adds finite joint scenario size allocation to a coordinated three-asset account.
P03 executes separate and consolidated offsetting targets with the same final hedge;
it is an execution/accounting fixture. P04 repeats P02 under thin joint stress.
All share cash/collateral, finite fills, outstanding factor/gross reservations and
synthetic margin. Supplied common and idiosyncratic shocks are assumptions; they
are not inferred real-world ES forecasts. No venue cross-margin is implied.

## Five exploratory ideas

| ID | Executable study | Falsification |
|---|---|---|
| R01 escape time | Neighbour estimator from actual censored exit episodes gates additional pending exposure; risk reduction remains possible | A simpler inventory/liquidity score or no gate matches its risk/service frontier |
| R02 joint infrastructure stress | Both controllers trade under coupled and marginal-preserving shifted depth/delay | Claimed protection disappears under alternate dependence |
| R03 typed disagreement | Same four fitted ensemble families enter scalar edge penalty versus type-specific price/size/lifetime/inventory controls | Scalar control matches typed control at comparable activity |
| R04 recovery | Delivered-book depth/spread shocks create censored intervals; hazard estimates drive quote resumption versus fixed cooldown | Calibration or risk/service outcomes fail to improve |
| R05 future capacity | Static buffer versus finite-state policy with broker capacity, delayed credits, pending hedge reservations and actual fees | Static policy matches or dominates; DP utility does not predict exchange results |

R01/R04/R05 retain independent controlled reference studies alongside executable
trading rows. Their controlled units stay separate from account cents. R01's
unfinished exits use a conservative bound from the declared bounded price universe;
it is not a real liquidation guarantee. R04 fits piecewise exponential interval
likelihood, an approximation to state-dependent recovery. R03's hedge uncertainty
uses a crossing-order feature projection of the quoting state; the hedge action
itself uses its own delivered B book. Unit hedge probes do not validate larger
orders. R05's DP is exact for its finite Markov problem; deployment on a richer
exchange is a receding approximation with asynchronous observations. In-flight
orders continue to consume capacity and inventory bounds until terminal reports.

These questions overlap liquidation, resilience, robust control and capacity
research. Their combination can be useful original portfolio work without claiming
that nobody uses them privately. See [related work](related_work.md), the
[blueprint](blueprint.md) and [protocol registry](../studies/program_protocols.toml).

## Combined models and cohorts

The programme retains three 2×2 interactions: inventory × queue, forecasts × latency,
and inventory × hedging. Per-seed interaction is
$Y_{11}-Y_{10}-Y_{01}+Y_{00}$, with paired whole-episode intervals. It is not the
sum of isolated improvements. Quiet, ordinary, jump and thin-liquidity regimes
compare competitive quotes with the fitted quoter over the complete evaluation cohort.

Training: 30000 onward; carried-exit training: those seeds +100000. Selection:
40000–40001. Forecast validation: 70000–70001. Historical v0.3 evaluation: 90000–90099. The v0.4 rerun uses 93000–93099.
Development tests use 50000 onward. Audits use 60000–60031 and analytical oracles
80000–80999. All inspected public seeds are reproductions on subsequent runs.

The [v0.3 report](../studies/v03_results.md) retains complete cohorts and frozen
parameters. [v0.2](../studies/v02_results.md) and the [initial pilot archive](../studies/initial_results.md)
remain unchanged. Use historical source to reproduce their exact values.

## Fundamentals studies

`mmrl frontier` runs F01–F09 and N01. The [fundamentals guide](fundamentals.md),
[protocol registry](../studies/frontier_protocols.toml) and
[full report](../studies/v04_frontier.md) cover each comparison, frozen selection
and interpretation. The final cohort uses 920000–920099; the options cohort uses
940000–940099. Training uses 910000–910003. Numerical path checks use the fixed
960000–960002 controls. These folds are public reproductions once published.
