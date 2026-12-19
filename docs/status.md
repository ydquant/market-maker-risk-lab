# Current status

Version 0.3 audits the simulator's economics and connects the remaining research
models to executable orders. The [blueprint](blueprint.md) is the research
specification; this matrix records the implementation. All evidence is synthetic.
No real ES/NQ event data, empirical calibration or live trading edge is claimed.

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

Historical adapters, measured transport, venue-specific queue inference, calibrated
margin/borrow/basis risk, strategic competitor learning and live routing require
new evidence and engineering. These remain outside the available synthetic scope.

Terminal exits drain against the finite terminal book after exogenous world events
stop. Continued-market unwind risk is outside that boundary; see [metrics](metrics.md).
