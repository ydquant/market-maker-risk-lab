# Research frontier and project implications

Primary-source check: 20 December 2026. This note responds to the research supplied
with the project. Publication status, numerical claims and implementation status
are separate. The current [status matrix](status.md) describes executable v0.3;
the [follow-on protocols](../studies/frontier_protocols.toml) below are proposals.
They do not silently become additional completed experiments.

## Checked reading list

| Source | Verification and useful result | Implication for this project |
|---|---|---|
| [Nagy et al., LOB-Bench, ICML 2025](https://proceedings.mlr.press/v267/nagy25a.html) | Proceedings metadata and primary abstract checked. Evaluates generated order-event data with conditional/unconditional book and flow statistics. | Add a distributional validation report; synthetic self-consistency cannot establish agreement with a real venue. |
| [Nigmatulin et al., LOB-Impact, ICAIF 2026](https://arxiv.org/html/2610.27100v1) | Full primary text checked. Distinguishes visible injections from a blind mechanical control and studies build-up/relaxation; the tested neural models did not produce credible relaxation. | Mechanical book depletion, endogenous response and realistic impact are different claims. Test each separately. |
| [Bodor and Carlier, MDQR, January 2025 preprint](https://arxiv.org/html/2501.08822v1) | Full primary text checked. Extends queue-reactive modelling with cross-queue dependence, state features and order sizes, with Bund-futures evidence. | A state-dependent event model is a useful next generator. Its parameters cannot be transferred to NQ without evidence. |
| [Wang and Ventre, DiffLOB, IJCAI 2026](https://ijcai.org/proceedings/2026/730) | Proceedings and paper checked. Conditions generated paths on regimes such as trend, volatility, liquidity and imbalance. | Useful scenario control; regime conditioning does not by itself validate response to an injected trading agent. Hidden future regimes must stay outside policy features. |
| [Aubert, Chevalier and Ly Vath, hedging-induced impact](https://doi.org/10.1080/1350486X.2026.2671725) | Publisher metadata/abstract checked: online 25 May 2026, Applied Mathematical Finance. Models coupled option quoting and hedges with permanent/transient impact. Full solver was not replicated. | Treat hedge-induced price effects jointly with quote economics; avoid merely adding a fixed slippage number. |
| [Chen et al., risk-sensitive options hedging, November 2026 preprint](https://arxiv.org/abs/2611.10956) | Primary abstract checked; full text was not retrieved in this pass. Authors report 3.1% CVaR improvement and a state-dependent short-delta tilt, with regime-dependent reversals and one test path. | A tail improvement needs exposure attribution and direction-matched controls. That percentage is their reported result, not ours. |
| [Cartea, Mathieu and Sánchez-Betancourt, information leakage, 11 December 2026 preprint](https://arxiv.org/html/2612.18365v1) | Full primary text checked. In a particular monopolist/informed-trader equilibrium, information revealed through quotes can offset a signal's benefit. | Add an explicitly specified learning competitor before testing quote-disclosure costs. This is not a universal result that information harms market makers. |
| [Fernández Vicente, García and Fernández, multi-objective MM, ESWA 295 (2026)](https://doi.org/10.1016/j.eswa.2025.128867) | Full publisher text checked. Uses profit/inventory Pareto comparisons; its experiment states zero transaction costs, no slippage and within-session stability assumptions. | Compare service, profit and risk frontiers under our own costs; an RL label does not remove assumptions. |
| [Optiver, Batch invariance in neural network backtests, 3 December 2026](https://www.optiver.com/in-exchange/batch-invariance-in-neural-network-backtests/) | Primary article checked. Its reported decision flips were about 2.5% of the batched run's trade count in one comparison, not 2.5% of all inputs universally. | Compare decisions and realised paths as well as output tolerances; record inference layout and precision. |
| [Chauhan, When Does Deep RL Beat Closed-Form Market Making?, December 2026 working paper](https://ssrn.com/abstract=7765341) | Primary SSRN abstract/metadata checked; full text not retrieved. Focuses on benchmark strength, misspecification, competition and replay. | First require a learned controller to match a known optimum in a matching controlled world. A full exchange and a closed-form model generally have different dynamics. |

The extra leads on contextual RL, reputation, competing agents and diffusion models
remain leads rather than implementations or replicated findings. For example,
[Barzykin's reputation-feedback preprint](https://arxiv.org/abs/2607.11328) has a
verified primary abstract, but its OTC client-flow model is not our exchange model.
No guarantee of previously unknown/private-practitioner originality is made.

## What the current simulator actually demonstrates

| Capability | Current evidence | Gap exposed by this reading |
|---|---|---|
| Matching and queues | Finite FIFO, partial fills, cancellation races, delayed state, reservations and conservation oracles | Other allocation rules and venue-specific queue inference |
| Synthetic distributions | Several controlled volatility/depth/delay families | No observed order-event reference, LOB-Bench score or independently calibrated generator |
| Response to our orders | Shared finite book, consumed depth, changed book state and funded counterparties | No calibrated permanent impact, strategic competitor learning or visible/blind response benchmark |
| Forecast economics | Fill probability plus conditional future value, latency and hedge-cost ensembles | No separate unconditional directional forecast/explicit target-inventory experiment |
| Risk and costs | Actual transaction/hedge/exit costs, shared capital constraints and synthetic margin | Financing, borrow, capital opportunity costs and operating expenses are not charged |
| Hedging | Actual cross-book fills and basis outcomes | No jointly solved impact-aware quote/hedge control or options surface |
| Reproducibility | Frozen models, source/config hashes, exact replay and prediction batch checks | Cross-layout quote-decision sensitivity is a bounded diagnostic, not universal hardware invariance |
| Service | Fill volume, quote-time and activity comparisons | No designated-market-maker quoting obligation model |
| End of episode | Delayed executable runoff against a finite terminal book | Continued-market unwind dynamics require a separate protocol; see [metrics](metrics.md) |

Different parameter families sharing the same structural rules are useful stress
tests, but not independent confirmation that the market model is correct. Without
real order-event data, we can establish accounting, causal visibility, controlled
response and assumption sensitivity. We cannot certify empirical realism or NQ/ES profitability.

## Follow-on experiments and acceptance tests

These are project proposals motivated by the reading, not paper replications.

**F01 — Distribution and response validation.** Export spread/depth/imbalance,
message intervals, sizes, signed-flow persistence, return tails, volatility
clustering and conditional fill/markout summaries. Compare to lawful observed data
when available. Separately run no-injection, buy/sell injection, and blind-response
controls on matched exogenous seeds. Keep all signed impacts, including zero/negative
values. Test simple mechanisms with known response before fitting any impact law.
Do not plant square-root impact and then call recovering it emergent realism.

**F02 — Live-world unwind and impact relaxation.** Continue external price/flow/
replenishment events after quoting stops, until flat or a declared censoring time.
Compare against the current finite-terminal-book contract. Measure residuals,
liquidation loss, time to exit and policy-rank reversals. Verify that observation
cutoffs, pending resources and fees still reconcile. This changes the model and
needs a new source version/cohort, not an edit to existing results.

**F03 — Direction versus liquidity provision.** Separate unconditional return
forecasts, fill forecasts and returns conditional on execution. Compare neutral,
forecast-shifted quotes and explicit inventory targets under the same service/capital
constraints. Attribute factor exposure and hedge turnover; use direction-matched
controls before interpreting a tail improvement as superior market making.

**F04 — Numerical and timing consistency.** Freeze weights and market inputs;
compare repeated identical runs, individual versus batched inference, input
permutations, precision and thread/layout settings. Report both numerical deviation
and quote/order/fill/P&L differences. Record denominators and near-boundary decision
margins. A tolerance on predictions alone is insufficient. Our
[small numerical diagnostic](../studies/v03_numerical_consistency.md) uses three
inference layouts plus an identical-run control; it does not certify every threshold
or GPU kernel.

**F05 — Profit/risk/service and balance-sheet costs.** Build development frontiers
for net profit, tail loss, inventory-time, capital-time and supplied liquidity.
Freeze reference points and operating-point selection before evaluation. Add
specified funding/borrow rates and quoting obligations; record infeasible obligations
instead of bypassing risk limits. Distinguish cash expenses from opportunity-cost
charges so capital is not charged twice in ledger P&L.

**F06 — Strategic competition and signal disclosure.** Give maker and competitor
specified noisy signals, not an omniscient counterparty and a claim it learns the
same truth from quotes. Compare fixed-belief and quote-updating counterparties with
and without the maker signal. A four-cell difference-in-differences can estimate a
model-dependent disclosure cost. Evaluate adaptive competitors on a frozen cohort;
no equilibrium or universal signal-value claim follows from a single agent rule.

**F07 — Joint quoting/hedging impact.** Model hedge costs, finite execution and
permanent/transient response together, with an explicit reference price. Check
zero-net-position round trips for artificial simulator profits, conservation and
response decay under known kernels. Compare to cost-free, fixed-cost and mechanical
book-only controls with identical flow. This is broader than today's integer
symmetric-cost hedge grid.

**F08 — Options and correlated quote risk.** Add contract multipliers, expiry,
exercise/settlement, arbitrage-consistent prices/surfaces and aggregate Greeks before
an options agent. Verify put-call parity, expiry payoffs and finite-difference
sensitivities. Stress simultaneous correlated fills and delayed hedges. Greek P&L
attribution needs a residual: Taylor expansion is not an exact accounting identity
under large moves. Reuse shared-account execution and reservations; do not relabel
linear futures positions as an options market maker.

**F09 — Generator transfer and known-optimum controls.** Use independent structural
generators, fit only on training data and freeze selection. Measure policy ranking
and regret across generators rather than choosing a favourable world. On a small
controlled MDP with the same objective, fees and terminal treatment, an approximate
learner should match the solved optimum within sampling error. Our capacity DP and
economic oracle provide starting reference fixtures; neither is the full exchange's
true optimal market-making policy.

Suggested order is F01/F04 → F02/F03/F05 → F06/F07 → F08, with F09 throughout.
Queue-reactive/event models are a sensible intermediate step before large neural
generators. Learned generators, RL and additional asset classes should earn their
complexity through these controls. Current published cohorts stay available as
reproductions; future selection/evaluation needs newly declared disjoint folds.
