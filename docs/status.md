# Current status

Version 0.7 adds [execution-conditioned models](execution_value.md) and a
[complete frozen comparison](../studies/v07_validation.md): 36 development choices,
one frozen candidate and 20,000 complete evaluation episodes. It passes all
reference-specific checks against the original fitted model and the original-probe
linear model in all four declared synthetic regimes. Full promotion is rejected:
competitive-baseline gain is not established in three regimes, and jump tail loss
fails the deployment-data linear reference's limit. No replacement is selected
from the holdout.

The [new ES diagnostic](../studies/v07_conditional.md) also fails: its common
validation choice loses USD 1,344.50 and USD 2,636.75 under the two unchanged
execution assumptions. Better observed-order forecasts do not validate better own
quoting decisions. The [v0.7 run log](../studies/v07_run_log.md) records 452 passing
tests on both supported Python versions, 97.23% branch-inclusive coverage, exact
installed-wheel replays and every completed legacy rerun. The model comparison
covers a bounded synthetic cash scenario; independent-day/NQ execution validation
and institutional parity remain unestablished.

Version 0.6 adds the [loss investigation](loss_improvement.md), causal short-clock
forecasts, quote/control ablations and constrained validation rankings. The tested
software and modest forecast MSE gain do not establish economic improvement:
the selected common policy still loses, and no new controller is promoted as a
validated trading replacement. The original source-tagged records stay unchanged.
All three synthetic programmes, the legacy ES assessment and the challenger
comparison completed in the cloud. The [v0.6 run log](../studies/v06_run_log.md)
records 434 passing tests on both supported Python versions, 97.12% branch-inclusive
coverage and the installed-wheel checks.

Version 0.5 adds the [empirical path](empirical.md): real normalized MBO,
visible-BBO reconstruction checks, purged chronological heads, an event-rate
generator, fidelity diagnostics, historical fill scenarios and measured local
performance. Public sample coverage is one ESZ5 date; own execution telemetry,
independent-day/NQ validation and institutional parity remain unavailable.
The [v0.5 run log](../studies/v05_run_log.md) records completed checks and all cloud
cohorts. Earlier v0.4 evidence below remains synthetic and unchanged.

Version 0.4 implements the project mechanisms from Market Maker Fundamentals:
continued-market exits, directional/news controls, financing, responsive competitors,
impact-aware hedging, options, numerical sensitivity and structural transfer.
The source is tested; completed cohorts and cloud checks are linked in the
[run log](../studies/v04_run_log.md). The [blueprint](blueprint.md) is the research
specification; this matrix records the implementation. Its recorded programme
evidence is synthetic. The separate v0.5 empirical assessment does not establish
a live trading edge.

| Area / ID | Implementation | Evidence and limits |
|---|---|---|
| Exchange | `exchange.py`, `simulation.py` | FIFO, finite matching, cancellation races, delayed state, coherent refresh snapshots and an external reference feed |
| Accounting | `accounting.py`, `risk.py` | Exact cash/futures variation, shared margin, funded counterparties, per-match wealth conservation and terminal reconciliation |
| Economic baseline | `economics.py` | Independent random-walk profit oracle; full friction factorial, exact Shapley attribution and structural ablations |
| Analytical basis | `models.py` | Approximate AS; finite-grid quadratic-penalty expected-P&L HJB with withdrawal; not an exact GLFT solver |
| E01 inventory | `control.OptimalQuoter` | Competitive unit quotes versus adaptive finite price/size/withdrawal decisions; separate inventory and markout horizons |
| E02 adverse selection | `forecasting.py`, `training.py` | Frozen logistic fill and conditional signed-markout heads; independent distribution-shift validation |
| E03 latency | `simulation.py`, `control.py` | Variable transport delays, observed cancel round trip and stale-risk allowance; 0–100 ms development sweep |
| E04 model uncertainty | `program.py` | Worst-scenario development selection and frozen unseen jump tests; finite scenario coverage |
| E05 hedging | `control.choose_hedge`, `program.py` | Horizon-estimated covariance, carried exposure, integer cost-aware hedges, actual B-book fills and fees |
| E06 queue | `control.py`, `forecasting.TradeIntensity` | Clock-decayed volume, Poisson fill moments and inventory-aware keep/replace value; cancellation rank uncertainty remains |
| P01 coordination | `simulation.py` | Same fitted models independently versus cross-inventory risk in one shared account |
| P02 allocation | `portfolio.py`, `simulation.coordinate` | Exact finite-menu sizing under pending bounds/capital/factors; joint and idiosyncratic supplied scenarios |
| P03 shared hedge | `program.shared_hedge_study` | Consolidated versus separate targets clear the same finite FIFO book/account; controlled fixture |
| P04 joint stress | `program.py` | Coordinated portfolios with/without scenario allocation under thin, delayed joint stress |
| R01 escape time | `integrated.py`, `research_models.py` | Censored exit-time/failure/loss estimates trained from actual exits; admission gates outstanding exposure; controlled estimator reference also retained |
| R02 dependence | `markets.py`, `program.py` | Coupled versus circular-shifted depth/delay stress, preserved marginal checks and trading runs |
| R03 disagreement | `forecasting.py`, `control.py` | Four fitted ensemble families: price, fills, latency and conditional hedge costs; scalar versus typed control on identical information |
| R04 recovery | `integrated.RecoveryTracker` | Delivered-book shock episodes, interval hazard fit and executable resumption versus fixed cooldown; reference calibration retained |
| R05 future capacity | `research_models.py`, `simulation.py` | Exact finite-state DP reference; dynamic/static policies trade through delayed shared exchange with finite replenishing capacity and pending reservations |
| Combined controls | `program.py` | Selected 2×2 interactions, quiet/ordinary/jump/thin matrix, activity frontier and forecast validation |
| Replay | `artifacts.py`, CLI, scripts | Frozen model/control records, source/config hashes, deterministic compressed results, offline dashboard and installable wheel |

All fifteen IDs run with `mmrl research`; the registry is
[program_protocols.toml](../studies/program_protocols.toml). The old `mmrl study`
command retains the simpler v0.1 pilot definitions. Historical v0.1/v0.2 reports
are unchanged; their numbers require their recorded historical source revision.

The ideas are falsifiable hypotheses, not certified inventions. We cannot rule
out private practitioner use. An exact finite-menu/finite-state optimum is only
optimal within its specified model. Capacity DP deployment is a receding policy
approximation, not a proof of optimality for the full exchange.

The historical CSV adapter and local profiler are now implemented in v0.5.
Measured venue transport, own queue inference, empirical margin/borrow/basis
calibration and live routing still require new evidence and engineering.

Terminal-book exits remain available for reproducing the earlier experiment.
A configurable continued-world unwind now replenishes liquidity and evolves prices
through a declared censoring horizon. Report-only runoff follows that horizon;
open residuals remain marked and censored. See [fundamentals](fundamentals.md).

## Fundamentals and frontier mechanisms

| ID | Runnable implementation | Boundary |
|---|---|---|
| F01 | Full synthetic order-event export, distribution/conditional markout diagnostics, visible/blind injections | Specified impact kernel, no empirical LOB-Bench score |
| F02 | Continuing price/flow/replenishment during executable unwind | Finite declared horizon and retained censoring |
| F03 | Causal unconditional trend, target inventory, training-exposure-selected aggressive control | Unmatched evaluation exposure is explicit |
| F04 | Actual float32 heads, batch/scalar/permuted inference, action margins and path comparisons | Separate fresh-process CPU thread check; no GPU guarantee |
| F05 | Borrow/funding, cash yield, operations, economic capital cost, service and descriptive Pareto grid | Assumed rates; actual inventory/collateral capital, not regulatory capital |
| F06 | Noisy competitor with quote-derived belief updates; four-cell disclosure comparison | Specified learning rule, not an equilibrium theorem |
| F07 | Linear permanent/exponential transient response, block cost and finite joint quote/hedge control | Local-model optimum; independent kernel round-trip tests |
| F08 | European options share the exchange/account; Greeks, integer hedges and settlement | American CRR and physical exercise are separately tested building blocks |
| F09 | Diffusion, queue-conditioned Poisson and self-exciting transfer; exact MDP/Q-learning benchmark | Synthetic transfer and controlled utility, not empirical policy validation |
| N01 | Known announcement times, hidden jump realisation, size/spread/hedge alternatives | No universal flattening rule or measured event calibration |

Operational scenarios include stale feeds, gateway outages, trading halts and a
kill switch. Pending orders retain liability until exchange reports resolve.
The [fundamentals guide](fundamentals.md) maps the broader discussion to these
implementations and their data/contract boundaries.
