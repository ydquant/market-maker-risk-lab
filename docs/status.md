# Current status

Version 0.2 provides runnable synthetic models across all fifteen workstreams. The original
[blueprint](blueprint.md) is the research specification; the matrix below is the
implementation record. Empirical validation requires data that is not available
for this project. A runnable synthetic study does not establish a trading edge.

| Area / ID | Implementation | Evidence and limits |
|---|---|---|
| Exchange | `exchange.py`, `simulation.py` | FIFO, finite matching, cancellation races, delayed state; tested against accounting and active-order oracles |
| Accounting | `accounting.py`, `risk.py` | Cash and integrated futures variation, tick value, initial/maintenance margin; fixed synthetic margin, no exchange SPAN model |
| Analytical basis | `models.py` | Approximate AS; finite-grid expected-P&L HJB with optional withdrawal; not an exact exponential-utility GLFT solver |
| E01 inventory | `control.OptimalQuoter`, `program.run_program` | Volatility-sensitive soft limits and finite size/price actions versus linear skew |
| E02 adverse selection | `forecasting.py`, `training.py` | Frozen logistic fill and conditional signed-markout regression; separate forecast validation seeds |
| E03 latency | `simulation.py`, `control.py` | Variable transport delays, observed cancellation-delay estimate and stale-risk allowance; 0–100 ms development sweep |
| E04 model uncertainty | `program.py`, `portfolio.robust_choice` | Worst-scenario development selection and frozen unseen jump tests; finite scenario coverage only |
| E05 hedging | `control.choose_hedge`, `program.py` | Synthetic estimated covariance ratio, integer cost-aware hedges, actual shared B-book fills and fees |
| E06 queue | `control.keep_order_value`, `simulation.py` | Poisson queue value; conservative delivered trade-volume estimate, keep/replace comparison; cancellation rank uncertainty remains |
| P01 coordination | `simulation.py` | Same fitted models independently versus cross-inventory risk in one shared account |
| P02 allocation | `portfolio.allocate_actions`, `simulation.coordinate` | Exact finite-menu size allocation with pending bounds and capital/factors; conservative common-factor scenarios |
| P03 shared hedge | `program.shared_hedge_study` | Consolidated versus separate targets clear the same finite FIFO book and account; controlled fixture |
| P04 joint stress | `program.py` | Coordinated portfolios with/without scenario allocation under thin, delayed joint stress |
| R01 escape time | `research_models.ExitRiskModel` | Censored exit-time neighbours, failure bound and bounded-loss admission; controlled exit episodes, not integrated trading P&L |
| R02 dependence | `markets.py`, `program.py` | Coupled versus circular-shifted depth/delay stress, preserved marginal checks and trading runs |
| R03 disagreement | `forecasting.py`, `control.py` | Fitted price/fill ensembles drive different controls; four-type mathematical primitive also supplied, hedge/latency ensembles not fitted |
| R04 recovery | `research_models.fit_recovery` | Censored exponential proportional-hazard fit and matched resumption calibration; not order-book P&L |
| R05 future capacity | `research_models.solve_capacity` | Exact finite-state inventory/capacity/regime DP, static-buffer comparison and Monte Carlo verification; risk-adjusted utility units |
| Replay and reproducibility | `artifacts.py`, `reporting.py`, CLI | Frozen model records, source/config hashes, offline dashboard and installable wheel |

All fifteen IDs run with `mmrl research`; the registry is
[program_protocols.toml](../studies/program_protocols.toml). The old `mmrl study`
command remains available to reproduce the simpler v0.1 pilot definitions.

The research ideas are hypotheses, not certified inventions. No claim is made
that practitioners have never used them. Private methods cannot be ruled out by
a literature search. See [experiments](experiments.md) for falsification tests.

Historical adapters, measured latency, venue-specific queue inference, calibrated
margin/borrow/basis risk and live order routing are future work. They are outside
the available synthetic evidence; they are not silently replaced by real-market claims.
