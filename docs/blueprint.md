> Implementation note (v0.2): the [completion matrix](status.md) and
> [experiment notes](experiments.md) describe what runs today. This original
> specification also contains empirical and integrated-policy extensions that
> the current synthetic evidence does not establish.

---
title: "Market Maker Risk Lab"
subtitle: "Complete research and implementation blueprint"
date: "19 December 2026 | Version 1.0"
---

# 1. Project mandate and boundaries

Build a public, reproducible research platform for investigating how a market maker should quote, hold inventory, cancel orders and hedge under uncertain market and execution conditions. The project includes six established research directions, a coordinated multi-instrument portfolio, and five candidate original studies. Its deliverable is an auditable research system with documented results, including unsuccessful hypotheses.

The central question is: **How much inventory, execution and tail risk can we remove, at what cost in net profit and liquidity supplied?** The main comparison is a risk-return-participation frontier, rather than a single optimised Sharpe ratio.

This document is a design specification. Equations labelled proposed are engineering or research choices, not established optimal solutions. No strategies have been implemented or evaluated by preparing this blueprint. Originality, profitability and live execution quality remain unverified.

## 1.1 Complete scope

| Workstream | Required output |
|---|---|
| Shared foundation | Causal event engine, book reconstruction, exchange simulation, accounting, risk and reproducible experiments |
| Baselines | Fixed spread, linear inventory skew, approximate Avellaneda-Stoikov, inventory-constrained numerical controller |
| E01-E06 | Inventory, adverse selection, latency, model uncertainty, hedging and queue-aware control |
| P01-P04 | Independent versus coordinated market makers, portfolio budgets, shared hedging and stressed diversification |
| R01-R05 | Escape-time limits, joint infrastructure stress, typed model disagreement, recovery-aware quoting and hedge-capacity preservation |
| Public presentation | Installation, one-command synthetic example, replay visualisation, research notes, tests, limitations and reproducible report |

Start with one venue and one instrument. Introduce a second instrument only after the single-instrument execution/accounting contracts pass. Support spot/cash instruments first; futures use a separate accounting adapter. Options, DeFi automated market makers, live capital deployment and a production exchange gateway are outside the first release.

## 1.2 Recommended initial data path

Use a fully synthetic exchange for the public demonstration, plus one empirical adapter. Inspect any available Databento files before purchasing data: minute bars are insufficient for queue-aware market making. MBO or event-level market depth and trades are needed. Alternatively, collect a supported centralised exchange's spot order-book and trade feed prospectively. Do not mix both empirical routes in the first milestone.

Choose the empirical instrument after a schema audit. Prefer observable matching rules, reliable sequencing, affordable access, adequate depth/trades, and a permitted research workflow. A public repo must run without proprietary files or private credentials.

# 2. Research architecture and common interfaces

The processing path is raw events -> normalisation -> exchange book and delayed observation -> features and forecasts -> controller -> pre-trade risk -> order manager -> exchange -> execution reports -> accounting and metrics. The portfolio coordinator sits between per-instrument proposals and final order approval.

## 2.1 Environments with different evidential roles

**Analytical sandbox:** Brownian or jump prices with conditional Poisson fills. Use it to reproduce model behaviour and check numerical solutions. A fill-intensity model is not a realistic queue simulator.

**Historical replay:** reconstruct external events and place small hypothetical orders into the book. Simulate delayed observations, queues and fills. Historical participants do not react to our orders. Cap participation and report sensitivity to fill assumptions. This environment supports conditional empirical comparisons, not measured market impact.

**Interactive synthetic exchange:** all orders, including our own, enter a matching engine. Other agents generate liquidity, trade and optionally react to state. Use it for impact, competition, stress propagation and constrained adversarial scenarios. Its conclusions remain conditional on the chosen agent model.

HftBacktest documents the market-impact limitation of historical replay and the need to model queue position and partial fills [S09]. Keep a slow, transparent reference simulator; use an established replay engine as an optional adapter and differential check where semantics align.

## 2.2 Interface contracts

| Interface | Input and output contract |
|---|---|
| `DataSource` | Yields immutable normalised external events plus manifest and quality flags |
| `Book` | Applies venue events; exposes snapshots and depth available at a specified exchange time |
| `ObservationView` | Reveals only book events and own-order reports delivered to the strategy by local time |
| `FeaturePipeline` | Updates causal features; fitted transforms carry training cutoff metadata |
| `ForecastBundle` | Price-move distribution, fill distribution, volatility and confidence; all with horizons and units |
| `QuoteController` | Produces a joint bid/ask/size/refresh/hedge proposal from observed state |
| `PortfolioCoordinator` | Reconciles proposals against common exposures, orders, capital and execution capacity |
| `RiskManager` | Approves or modifies proposals; returns machine-readable reasons and reserved exposure |
| `OrderManager` | Tracks client intent, exchange state and asynchronous reports without inventing acknowledgements |
| `AccountingEngine` | Processes fills/funding/settlements exactly once and produces reconciled equity |
| `ExperimentRunner` | Freezes inputs, runs comparisons and emits complete artifacts |

Signals and estimators describe the state. Controllers choose actions. Hard limits validate actions. Avoid stacking several independent spread wideners and calling the result optimal: an ablation must identify their marginal effects.

Use immutable typed records for events, orders, fills, instrument definitions and configuration. Separate prices, tick counts, quantity lots, monetary values and timestamps. Fixed-point integers are authoritative for prices and quantities. Floating point is acceptable for forecasts and optimisation, with explicit rounding at the exchange boundary.

# 3. Mathematical conventions and exact accounting

## 3.1 State, signs and units

Let best bid and ask be $b_t$ and $a_t$, midpoint $m_t=(a_t+b_t)/2$, tick size $\epsilon$, cash $X_t$, and signed inventory $q_t$. A positive fill sign $\eta=+1$ means we buy; $\eta=-1$ means we sell. A fill has positive size $v$, price $p$ and signed monetary fee $F$: positive is a charge, negative is a rebate. Times are stored in UTC nanoseconds; model durations are explicitly converted to seconds.

Spot/cash accounting with unit multiplier one is:

$$q_{t+}=q_t+\eta v,\qquad X_{t+}=X_t-\eta vp-F.$$

$$V_t=X_t+q_tm_t,\qquad \Pi_t=V_t-V_0-\mathrm{net\ external\ deposits}_t.$$

Deposits are absent in ordinary experiments. For multiple currencies, value each cash balance and inventory in the reporting currency using causal FX marks, retaining venue-level cash constraints. Borrowing and shorting must be explicit; spot inventory cannot become negative unless a borrowing/margin model permits it.

**Worked fixture:** start with $X=1000$, $q=0$, midpoint 100. Buy two units at 99 with fee 0.20: $X=801.80$, $q=2$, equity 1001.80. Sell one at 101 with fee 0.10: $X=902.70$, $q=1$, equity 1002.70 at midpoint 100. A move to 98 changes equity to 1000.70. This fixture must pass exactly in integer money units.

For futures, do not subtract the full contract notional as if purchasing stock. Track contract multiplier, entry/basis, realised and unrealised variation P&L, commissions, collateral and settlement transfers separately. A same-contract position $n$ has price-move P&L $nM\Delta P$, where $M$ is currency per price point. Settlement moves P&L between balances without creating new total equity. Use raw tradable contracts; adjusted continuous prices cannot fill orders.

## 3.2 Valuation and loss metrics

Midpoint equity is a mark, not a promise of executable exit. Also report executable liquidation equity using bid-side depth for a long position, ask-side depth for a short position, fees, latency and any modelled impact. Insufficient observed depth produces a flagged bound or incomplete liquidation, never a free fill at the final visible price.

For a positive loss variable $L$, expected shortfall at level $\alpha$ can be estimated with the Rockafellar-Uryasev representation:

$$\mathrm{ES}_{\alpha}(L)=\min_z\left[z+\frac{\mathbb E[(L-z)_+]}{1-\alpha}\right].$$

Use daily or episode losses and state the horizon; 97.5% and 99% are planned reporting levels, subject to adequate sample size. Drawdown in money is $D_t=\max_{u\leq t}V_u-V_t$. Percentage drawdown is reported only with positive, explicitly allocated capital. Inventory exposure metrics include peak absolute inventory, time-weighted $|q|$, time near limits and the variance-time integral $\int q_t^2\sigma_t^2dt$.

## 3.3 Exact P&L attribution

With a declared event ordering and midpoint immediately before each fill, self-financing spot P&L decomposes into inventory revaluation, execution edge and fees:

$$\Delta V=\sum_j q_{j-1}(m_j-m_{j-1})+\sum_{k\in\mathrm{fills}}\eta_kv_k(m_k-p_k)-\sum_kF_k.$$

Split a simultaneous book update and fill into ordered subevents so that the identity is exact. Add funding, borrowing and FX attribution only when those adapters are enabled. Execution edge includes positive passive spread capture and negative aggressive crossing cost.

A fill's diagnostic markout at horizon $h$ is:

$$M_{k,h}=\eta_kv_k(m_{t_k+h}-m_{t_k}).$$

Negative markout indicates an unfavourable subsequent midpoint move. Spread edge plus markout is a hypothetical mark-to-market diagnostic; overlapping markouts must not be added to actual portfolio P&L. Realised exit costs are also not an additional charge if already included in fills.

# 4. Baseline models and numerical reference

## 4.1 B00-B02: transparent baselines

**B00, no quoting:** cash only. This exposes whether risk reductions merely stop trading.

**B01, fixed spread:** quote $m_t-d_0$ and $m_t+d_0$, fixed size, hard inventory limits, and a declared refresh policy. Sweep $d_0$ on validation data. **B02, linear skew:** replace midpoint by $r_t=m_t-c_qq_t$, then quote around $r_t$. Both include the same execution engine and costs as every extension.

## 4.2 B03: approximate Avellaneda-Stoikov

In a unit-order analytical sandbox, use $dm_t=\sigma dW_t$ and fill intensities $\lambda^{b,a}(\delta)=A\exp(-k\delta)$. The familiar approximate reservation price and full spread are [S01]:

$$r_t=m_t-\gamma q_t\sigma^2(T-t).$$

$$\Delta_t=\gamma\sigma^2(T-t)+\frac{2}{\gamma}\log(1+\gamma/k).$$

Quotes are $p_t^b=r_t-\Delta_t/2$ and $p_t^a=r_t+\Delta_t/2$. Here $\gamma>0$ is exponential-utility risk aversion and $k>0$ is distance sensitivity. Normalise instruments so one model unit is one tradable unit with price expressed in currency per model unit. Do not insert raw futures points into a currency-based utility formula without converting the multiplier.

This is an approximate benchmark under restrictive price/fill assumptions. Use `log1p` and the $\gamma\to0$ spread limit $2/k$. The finite-horizon formula reduces its inventory adjustment near $T$; it does not by itself enforce flattening. Add an explicit liquidation cost or terminal penalty and label the modification.

Calibrate volatility on a causal sampling grid. Estimate fill intensities from exposure-at-distance, including unfilled exposure; use actual queue-conditioned fills where available. Trade-arrival intensity alone is not our execution intensity. Report the identification assumptions when our own resting-order history is absent.

## 4.3 B04: inventory-constrained numerical control

Implement a separate mean-variance-style control problem, clearly distinguished from exact exponential-utility replication. Let unit order size be $v$, bounds $[-Q,Q]$, price drift $\mu$, running penalty $\phi q^2$, and terminal liquidation penalty $\ell(q)$. The reduced value function $\theta(t,q)$ satisfies the proposed sandbox HJB:

$$0=\partial_t\theta+q\mu-\phi q^2+H_b(t,q)+H_a(t,q).$$

$$H_b=\max_{\delta_b\in\mathcal D_b(q)}\lambda_b(\delta_b)\left[v\delta_b-c_b+\theta(t,q+v)-\theta(t,q)\right].$$

$$H_a=\max_{\delta_a\in\mathcal D_a(q)}\lambda_a(\delta_a)\left[v\delta_a-c_a+\theta(t,q-v)-\theta(t,q)\right].$$

$$\theta(T,q)=-\ell(q).$$

Here $c_b,c_a$ are per-fill monetary costs. Disable a side if its next fill breaches the inventory bound; an unavailable action contributes zero rather than taking a maximum over an empty set. Solve backward on a finite inventory grid and discrete quote distances. Check stability under time-step refinement, boundary behaviour, and direct policy enumeration on tiny problems. The running penalty can be $\phi_t=\lambda_q\sigma_t^2$ with units documented. This problem is not asserted equivalent to B03.

A first explicit backward step evaluates each Hamiltonian using the next time slice:

$$\theta_n(q)=\theta_{n+1}(q)+\Delta t\left[q\mu-\phi q^2+H_b(\theta_{n+1},q)+H_a(\theta_{n+1},q)\right].$$

Choose a bounded action grid and a time step such that the maximum allowed total fill intensity times $\Delta t$ is at most one for the discrete transition interpretation. Refine the time step to assess the approximation to continuous-time multiple fills. Retain the maximising legal bid/ask actions at each state; validate their realised utility by independent Monte Carlo, not just by reading the solver's value table.

Guéant, Lehalle and Fernandez-Tapia provide an inventory-constrained exponential-utility reference; Guéant develops broader and multi-asset frameworks [S02, S03]. Exact reproduction of their published formulations is an optional additional benchmark with separate derivation and tests.

## 4.4 Mapping continuous proposals onto an exchange

Round passive bids down and asks up to legal ticks; round size down to lots. Apply minimum notional, post-only, price bands, self-trade rules and outstanding exposure limits. A marketable post-only order follows venue rejection/repricing semantics. Never silently fill it passively. Retain the desired quote, executable quote and modification reason in the audit log.

# 5. Data requirements, schemas and quality gates

## 5.1 Data tiers

| Tier | Inputs | Supports | Does not establish |
|---|---|---|---|
| D0 | Generated prices and conditional arrivals | Analytical reproduction, stress and controller checks | Real market profitability |
| D1 | Trades and event-level best bid/ask | Spread/markout studies and coarse replay bounds | Reliable individual queue location |
| D2 | Trades and sequenced price-level depth | Queue-model sensitivity and depth-aware exits | Exact cancellation position or hidden liquidity |
| D3 | Order-level events and venue matching rules | Higher-fidelity visible queue reconstruction | Full hidden priority or certainty about hypothetical insertion |
| D4 | Own gateway/order reports with clock diagnostics | Empirical execution-latency and fill calibration | Available by default from a historical feed |

Databento distinguishes order-level MBO from top-ten-level MBP-10 [S10, S11]. Validate actual dataset and instrument coverage; provider schema names do not guarantee every event needed for a particular venue. Coinbase documents snapshot/update channels suitable for a prospective collector [S12]. Recheck feed access and terms at implementation time.

## 5.2 Canonical records

`MarketEvent`: source, dataset version, venue, instrument ID, contract ID, event type, exchange timestamp, provider receive timestamp if present, collector receive timestamp if present, sequence/channel sequence, event boundary flags, order ID if present, side, price ticks, quantity lots, aggressor side and its provenance, trading status, quality flags.

`InstrumentDefinition`: tick, lot, multiplier, price scale, base/quote/reporting currencies, minimum order, expiry, session calendar, matching rule, supported order types, fee schedule version, margin/borrow/funding assumptions.

`OrderEvent`: client/exchange IDs, causal parent ID, intent time, gateway send/receive, exchange arrival, acknowledgement/report time, action, remaining size, execution ID, rejection reason and exchange-state version. Simulated timestamps must be marked simulated.

`RunManifest`: git commit and dirty status, dependency lock hash, configuration hash, raw/normalised data hashes, instrument definition hash, data periods, seed streams, time units, execution assumptions, calibration cutoff and environment type.

## 5.3 Clock and sequence policy

Exchange timestamps order exchange events where valid, supplemented by venue sequence and event boundaries. Strategy access is controlled by local availability timestamps. Provider receive time is not the user's gateway latency. A cross-venue historical timestamp alignment is an estimate, with skew sensitivity tests.

Detect gaps, duplicated messages, stale snapshots, negative quantities, invalid sides, off-tick prices and missing instrument definitions. Snapshot reset invalidates previous queues until rebuild completion. Preserve raw events and all exclusions. Only suppress a duplicate using the feed's actual identity rules; repeated values can be legitimate events.

Do not treat every sequence field as globally consecutive: some are per channel and some feeds have different semantics. For dropped data, pause new risk and resynchronise; do not interpolate queue state. Markout labels crossing gaps or lacking their future horizon are censored with a reason.

## 5.4 Sampling plan and public data policy

Stage A: hand-built fixtures and at least 100 synthetic seed paths per principal scenario, increasing seeds only if uncertainty remains material. Stage B: several development sessions spanning ordinary and stressed conditions. Stage C: expand toward 60-120 independent trading sessions, if affordable, with a contiguous final holdout and regime coverage. These are planning targets, not sufficient-sample guarantees; rare-event ES may need substantially more data.

Use chronological training, validation and final test blocks, with walk-forward development inside the earlier blocks. Set actual dates after checking available data. Any period previously explored is development data, even if an older project called it a holdout. Reserve genuinely unseen later data or prospective collection when needed.

Publish synthetic fixtures and lawful derived summaries. Keep licensed raw data, private order reports and keys outside Git. Store acquisition instructions, manifests, checksums and data-card limitations in the repo. Store fees as versioned inputs; favourable institutional rebate tiers must be an explicit sensitivity scenario.

# 6. Execution engine and order lifecycle

## 6.1 Two states and asynchronous actions

The exchange maintains true book/order state; the strategy maintains a delayed observed state. Use an event scheduler ordered by simulated time, source sequence and documented tie-breaking. Separate market-data delivery, strategy computation, order transport, exchange matching and execution-report delivery.

An external event can change the exchange book and generate fills before the strategy learns about it. At a local decision time, only previously delivered information is available. If tie ordering is ambiguous, run alternative plausible orderings and include their effect in model uncertainty.

Track pending-new, live, partially-filled, pending-cancel, cancelled, filled, expired and rejected states. Local and exchange states may differ: pending-cancel orders remain fillable until the cancellation is effective. A full fill can race with a cancel, followed by a too-late rejection. Deduplicate execution IDs, not prices.

Cancel/replace must preserve old-order liability until effective cancellation. A replacement generally loses time priority; in-place reductions preserve priority only if the venue says so. Orders submitted before a halt or disconnect are not magically cancelled. A kill switch prevents new actions immediately, while already-live exposure resolves through actual event timing.

## 6.2 Matching and queues

Start with FIFO price-time priority and an explicit price-crossing rule. Pro-rata and hybrid markets require separate matching adapters. For MBO, reconstruct visible order ranks with modifications, resets and sequence boundaries. For MBP, initialise quantity ahead using visible depth and run at least two cancellation-location assumptions: cancellations entirely behind us, and a calibrated probabilistic allocation. Ground truth in synthetic data validates both.

At a price level, execute eligible orders in priority order, decrementing remaining trade volume and each remaining order size. One aggressive trade cannot independently fill multiple strategy clones at full volume. Reconcile trade summaries and order reductions so a single execution is not counted twice. Hidden/iceberg priority remains an explicit sensitivity parameter.

Marketable orders consume available depth and incur taker costs. In replay, maintain a shared consumption ledger to prevent our own hypothetical orders reusing the same displayed quantity; restrict size and quantify the residual impossibility of changing historical future events. Modelled impact belongs to the interactive simulator, or is a clearly labelled replay cost approximation.

## 6.3 Pre-trade exposure reservation

Reserve for every order that can still fill, including in-flight new orders and pending cancellations. With worst-case outstanding buy quantity $B$ and sell quantity $A$:

$$q_{\max}^{\mathrm{possible}}=q+B,\qquad q_{\min}^{\mathrm{possible}}=q-A.$$

Validate both extremes rather than assuming buys and sells offset. Apply the same logic to cash, borrowing, margin, hedge orders and portfolio factors. Reconciliation delays require conservative local reservations until reports resolve. Simulated risk control must never inspect hidden exchange truth that a real strategy would not know.

Emergency flattening uses executable orders, actual latency, depth and fees. A liquidation can be incomplete. Report overshoots caused by market jumps or unavoidable in-flight fills separately from preventable risk-engine bugs.

## 6.4 Interactive synthetic market specification

Keep a latent reference value $F_t$ distinct from the observable book midpoint. A proposed generator is a regime-switching diffusion with occasional jumps:

$$dF_t=\mu_{Z_t}dt+\sigma_{Z_t}dW_t+J_t dN_t^J.$$

The regime $Z_t$ follows a declared Markov transition model; jumps have a recorded distribution. Choose price levels and horizons that avoid invalid negative cash-asset prices, or use a log-price generator consistently. The strategy never observes latent value, regime or future jumps unless a particular information experiment explicitly changes that contract.

The first interactive exchange needs four environmental agent types. Background liquidity providers submit finite-size limit orders around a noisy estimate of $F_t$, with a discrete distance distribution and state-dependent cancellation clocks. Liquidity consumers submit signed marketable orders with a fixed or persistent sign process. Informed consumers react probabilistically to a discrepancy between their noisy estimate of $F_t$ and executable quotes. Stress agents withdraw liquidity or submit clustered one-way demand under the allowed scenario process. Every submission goes through the same matching rules; agent inventories, budgets and available quantities remain explicit.

Use a simple independent Poisson event generator first. Add clustered arrival processes, persistent signs, heterogeneous delays and reactive competitors only as controlled upgrades. A large uncalibrated agent ecosystem is not a prerequisite for the first experiment. Never label an environmental agent informed merely because it is programmed to fill our orders before every adverse move; information must have a defined access channel and feasible action timing.

Calibrate or at least compare spread distributions, depth profiles, interarrival times, signed-flow persistence, volatility clustering, short-horizon return distributions, cancellation ratios and book recovery to the chosen empirical dataset. Report mismatches. Validate on a second agent specification or parameter family so a controller cannot win solely by exploiting one generator's quirks.

## 6.5 Estimation and calibration contracts

At a fixed causal sampling interval $\Delta t$, an initial volatility-rate estimator is an EWMA of squared price changes divided by elapsed time:

$$\widehat\sigma_t^2=(1-\rho)\widehat\sigma_{t-\Delta t}^2+\rho\frac{(m_t-m_{t-\Delta t})^2}{\Delta t}.$$

This estimates a price-change variance rate under its assumptions, not a drift-free truth in every regime. Compare sampling intervals and robust alternatives because book-midpoint noise, trends and jumps affect the estimate. Fix any clipping and initialisation from development data.

For the sandbox exponential-fill model, let $N_j$ be fills observed over exposure $T_j$ at distance $\delta_j$. Up to terms constant in parameters, the Poisson log likelihood is:

$$\ell(A,k)=\sum_j\left[N_j(\log A-k\delta_j)-T_j A e^{-k\delta_j}\right].$$

Include bins with zero fills. Simulated placements with known parameters provide an estimator recovery test and confidence intervals. This likelihood assumes the specified conditional intensity; aggregated market trades or price touches do not satisfy that contract automatically. In empirical replay, condition on queue/state or report an assumption-driven fill model rather than treating the sandbox fit as verified execution probability.

Every estimator stores feature schema, target horizon, fitted parameters, training interval, sample count, censored/excluded count and calibration report. For online updates, record exactly which labels have matured at each update time. Model retraining cannot use the future markout of a fill that happened moments earlier.

# 7. E01: adaptive inventory control

**Hypothesis:** causal, state-dependent inventory controls improve the risk-return-participation frontier relative to fixed risk aversion and fixed position limits.

**Variants:** B01/B02/B03; volatility-adaptive skew; asymmetric quote sizes; dynamic limits; and joint optimisation. Change one mechanism at a time before combining them. A proposed bounded rule is:

$$\gamma_t=\operatorname{clip}\left(\gamma_0[1+c_\sigma\widetilde\sigma_t+c_q|q_t|/Q+c_UU_t],\gamma_{\min},\gamma_{\max}\right).$$

Here $\widetilde\sigma$ is a nonnegative dimensionless volatility score and $U$ is calibrated uncertainty, both available causally. Use training-only scales. This is a heuristic policy, not a derivation of an optimal stochastic-risk-aversion model.

To discourage accumulating a long position, one proposed size rule is:

$$v_t^b=v_0\operatorname{clip}(1-q_t/Q,0,2),\qquad v_t^a=v_0\operatorname{clip}(1+q_t/Q,0,2).$$

Apply integer lots, per-order caps, borrowing/cash constraints and outstanding-order reservations afterwards. For volatility-based limits, define a common risk horizon $H$ and budget $R$:

$$Q_t=\operatorname{clip}\left(\frac{R}{z\widehat\sigma_t\sqrt H+c_{\mathrm{exit},t}},Q_{\min},Q_{\max}\right).$$

The denominator is currency loss per model unit; $c_{\mathrm{exit}}$ is a per-unit liquidation-cost allowance. Normal approximation $z$ is only a benchmark; compare empirical scenario quantiles. Floors prevent division by zero. A shrinking limit does not instantaneously remove existing inventory: define soft-reduction, no-new-risk and executable emergency actions separately.

**Data/calibration:** event-level midprices, fills, fees, causal volatility, sessions and initial capital. Tune the adaptation coefficients on validation data using a fixed candidate budget. Report constant-risk-aversion and constant-limit frontiers so complexity does not win by getting a larger search.

**Experiments:** flat/noisy markets, persistent trends in each direction, sudden volatility increase, clustered same-side fills and session-end liquidation. Compare at matched capital, quoted notional and participation, as well as unconstrained frontier points.

**Required tests:** zero-inventory symmetry; long inventory moves the centre down; short inventory reverses the effect; no invalid negative sizes; limit shrink with live orders; all-buy and all-sell fill extremes; finite values at zero volatility; tick/lot changes; no new accumulation beyond bounds. A price trend can still cause losses; a test must not require every seed to be profitable.

**Outputs:** inventory distributions and trajectories, terminal liquidation costs, exposure/ES frontiers, limit utilisation and incremental effects of skew versus size versus limits. A negative result is valid if the simple controller dominates after costs.

# 8. E02: adverse-selection protection

**Hypothesis:** side-specific estimates of post-fill price moves improve net execution quality enough to justify lost fills and additional cancellations.

Start with observable features: top-level and multi-level depth imbalance, spread, recent signed trades, order additions/cancellations, short-horizon returns, causal volatility, queue state and event intensity. For best bid/ask sizes $B_t,A_t$:

$$I_t=\frac{B_t-A_t}{B_t+A_t},\qquad \widetilde m_t=\frac{a_tB_t+b_tA_t}{B_t+A_t}.$$

The second expression is a simple imbalance-weighted reference, not a complete fair-value estimator. Handle zero/invalid depth by suspending the feature and quoting conservatively. Order-book signals and their relationship to adverse selection have established precedents [S04].

Use two distinct prediction tasks. A market-state forecast estimates future price changes without conditioning on a hypothetical fill. An execution-quality forecast estimates signed markout conditional on side, quote distance, queue, size and fill. These targets differ because executions select particular market states.

$$\widehat M_s(x,a)=\mathbb E[\eta_s(m_{t+h}-m_t)\mid x,a,\mathrm{fill\ on\ side}\ s].$$

A proposed per-unit quote score combines edge, markout and fees:

$$G_s(a,x)=P_s(\mathrm{fill}\mid a,x)\left[e_s(a,x)+\widehat M_s(a,x)-f_s\right]-C_s(a,x).$$

$e_s=\eta_s(m_t-p_s)$ and $f_s$ is monetary fee per unit. $C_s$ contains inventory and update costs over the same decision horizon. Score joint actions so both sides do not independently spend the same risk budget. This is a finite-horizon approximation; it is not an exact lifetime order value.

**Models:** imbalance threshold, regularised linear/logistic model, then gradient boosting only if justified. Predict mean markout, adverse-move probability or selected quantiles. Use calibration plots, Brier/log loss for classifications and MAE/quantile loss for continuous targets. Signal AUC alone is insufficient evidence of profitable quoting.

**Data/calibration:** sequenced depth/trades, event-time features, delayed local availability, fill states and future midpoint labels. Purge training examples whose label windows overlap validation/test starts. For forecasts conditional on fills, document selection bias: historical market trades do not reveal every hypothetical order's fill. Use controlled synthetic placements or a frozen replay placement policy for initial labels. Refit/re-evaluate if the deployment policy changes substantially; shadow policy outcomes are simulator estimates, not observed counterfactuals.

**Experiments:** widen vulnerable side, reduce its size, skew both quotes, or temporarily withdraw that side. Hold latency and queue assumptions fixed in the initial comparison; then repeat under alternatives. Benchmark against a volatility-only filter at comparable participation.

**Required tests:** sign inversion under mirrored markets; future messages cannot change past features; incomplete future horizons are censored; side-specific labels are correct; spread edge and markout are not double-counted; training cutoff enforced; no optional threshold tuned on test results.

**Outputs:** side/horizon markout curves, probability calibration, retained versus rejected opportunity quality, net P&L per traded unit and protection-versus-participation frontiers.

# 9. E03: latency-aware quoting and cancellation

**Hypothesis:** a controller that accounts for observation and action delay improves performance relative to a latency-blind controller facing the same execution delays. Latency already has a formal market-making literature [S05]; the contribution here is realistic interaction with inventory, queues and hedge availability.

Represent data, computation, order transport, exchange processing and report delays separately. For an event at exchange time $t_e$:

$$t_{\mathrm{seen}}=t_e+L_{\mathrm{feed}},\qquad t_{\mathrm{arrival}}=t_{\mathrm{decision}}+L_{\mathrm{compute}}+L_{\mathrm{order}}.$$

Cancellation effectiveness has its own delay. Acknowledgement time does not necessarily equal matching time. Draw delays from measured distributions only when suitable records exist; otherwise use clearly labelled fixed/lognormal/mixture scenarios. A proposed initial grid is zero, 0.1, 1, 10 and 100 milliseconds, plus one-second congestion spikes. Adapt it to venue and infrastructure; these numbers are scenarios, not claims about achievable speed.

Let $h_s(a_t,x)$ be the estimated hazard of a harmful move while a quote remains exposed. A simplified exposure probability is:

$$P(\mathrm{harm\ before\ removal})=1-\exp\left(-\int_0^{L_{\mathrm{cancel}}}h_s(a_t,u,x)du\right).$$

This approximation informs a proposed cancellation threshold. Also compare a simple quote-age limit and a volatility-scaled stale-price threshold. Do not equate any price change with adverse selection; use signed exposure and fill-conditioned diagnostics.

**Policies:** blind refresh, fixed age, volatility-scaled age, predicted stale-loss trigger and a queue-aware order-value trigger. Every policy experiences identical delay draws where common random numbers remain valid. Include computation time as a budget or measured benchmark if a complex model needs materially more inference time.

**Data/calibration:** exchange and availability timestamps; own send/ack/fill/cancel logs for measured delay fits. Historical capture timestamps support feed-arrival diagnostics, not an empirical reconstruction of our order gateway. Synthetic environments provide exact delay ground truth.

**Required tests:** no fill before exchange arrival; no cancellation before its effective time; fill while cancel is pending; report after full fill; delayed/duplicate acknowledgements; same-timestamp ambiguity; zero-latency limit reproduces the reference; data delay and order delay remain distinct. Do not assert realised profit is monotonic in latency on every path; compare distributional effects with uncertainty.

**Outputs:** P&L/ES surfaces over delay, stale-fill losses, cancellation success rates, message counts, latency break-even regions and the marginal value of faster decisions versus better predictions.

# 10. E04: robustness to model uncertainty

**Hypothesis:** policies selected across plausible model errors suffer less degradation than policies optimised for one estimated market model. Robust treatment of order arrivals, fills and price dynamics is established [S06]. Adversarial reinforcement learning also has a published market-making precedent [S08]; it is optional rather than required for this workstream.

Let $\vartheta$ collect volatility, drift, jump, arrival, queue, latency and fee parameters. Distinguish stochastic variability within a model from uncertainty about which model applies. The proposed robust selection criterion is:

$$\pi^*=\arg\max_{\pi\in\mathcal P}\min_{\vartheta\in\mathcal U}\mathbb E_{\vartheta}[U(\Pi^{\pi})].$$

Start with a finite plausible scenario set $\mathcal U$, a fixed library of simple controllers and an interpretable utility or constrained objective. Compare nominal tuning, randomised training conditions, worst-case tuning and an uncertainty-triggered rule. A separate probabilistic scenario objective is:

$$\max_\pi\ \mathbb E[\Pi^\pi]-\lambda_{\mathrm{ES}}\mathrm{ES}_{\alpha}(-\Pi^\pi)-\lambda_{\mathrm{msg}}N_{\mathrm{msg}}.$$

Do not present the finite-scenario worst case as a guarantee against all market conditions. Constrain the uncertainty set using development data or defensible stress assumptions. Separate training scenarios, validation scenarios and genuinely unseen stress combinations.

**Perturbations:** volatility scale, jump intensity, directional drift, asymmetric flow, fill-distance decay, hidden depth, queue cancellation placement, fee tier, delay tails and correlation. Test both independent and dependent perturbations. An adversary may select only feasible environment parameters or agent actions; it cannot change historical prices while retaining an incompatible original book.

**Data/calibration:** the same replay data plus parameter uncertainty estimates and independent synthetic environments. Report uncertainty-set construction and sensitivity to its width. Avoid using the same fitted simulator for training and as the sole final evaluator.

**Required tests:** singleton uncertainty set reduces to nominal selection; scenario bounds respected; costs have correct signs; uncertainty scales are unit-consistent; separate seed streams; extreme valid parameters remain numerically finite; stress labels never appear in strategy observations unless actually observable.

**Outputs:** nominal-versus-stressed frontier, degradation curves, worst-case scenario narratives, profit retained in ordinary markets, and a table identifying which assumptions dominate outcomes.

# 11. E05: dynamic hedging

**Hypothesis:** a controller that considers hedge cost, basis risk, execution delay and capacity improves on quote skew alone and on mechanically hedging every fill. Dealer-market hedging models provide theoretical precedent [S07]; adapting a dealer model to a limit-order-book exchange requires explicit microstructure assumptions.

For quote-asset inventory $q$ and hedge position $h$, both in instrument units with cash-price sensitivities already applied, a variance-minimising one-step hedge under price-change covariance is:

$$h^*=-q\frac{\operatorname{Cov}(\Delta S,\Delta H)}{\operatorname{Var}(\Delta H)}.$$

Convert to contract quantities using multipliers and currency conversions before rounding. For example, matching raw ES and NQ contract counts is not a hedge ratio. Near-zero hedge variance requires a stable fallback. Estimate covariance on synchronised, causally available prices; stale/asynchronous observations and changing basis require sensitivity analysis.

The proposed discrete controller compares hold, skew and executable hedge actions:

$$J(u)=C_{\mathrm{hedge}}(u)+\lambda_R\operatorname{Var}(\Delta V\mid q,h+u)+\lambda_B R_{\mathrm{basis}}(q,h+u).$$

The variance horizon is the decision interval; convert it consistently to monetary risk and align the cost weights. $C_{\mathrm{hedge}}$ includes spread, fees, depth and impact assumptions exactly once. Optimise the joint quote/hedge decision where feasible; avoid adding two inventory penalties for the same exposure without explanation.

**Policies:** no hedge; every-fill hedge; periodic hedge; fixed no-trade band; volatility/cost-dependent band; shared portfolio hedge. Compare quoting-only reduction versus aggressive flattening. Test same-asset cross-venue and correlated-asset hedges separately: the former adds venue/cash fragmentation risk, the latter adds basis risk. Start with one same-venue two-instrument synthetic example.

**Data/calibration:** synchronised quote and hedge books/trades; fees, currencies, contract definitions, funding/borrowing or margin as applicable. Include hedge rejections, unavailable depth, venue halt and hedge delay. A requested hedge is not a filled hedge.

**Required tests:** zero transaction cost recovers the covariance hedge in the simple unconstrained model; perfect negative/positive covariance gives correct sign; rounding and residual exposure reconcile; fees charged on both legs; settlement does not change equity; capital cannot transfer instantly across venues; hedge failure leaves exposure visible.

**Outputs:** gross and residual risk, basis losses, hedge turnover and cost, hedge completion probability, P&L/ES frontier and conditions where hedging makes results worse.

# 12. E06: queue-aware quoting

**Hypothesis:** explicitly valuing queue priority improves the keep/cancel/replace decision after accounting for adverse selection and stale-order risk. Queue-dependent cancellation control has established academic precedent [S13].

Represent estimated quantity ahead $A_t$, our remaining size $v_t$, queue uncertainty, quote age and a side-specific future trade-volume distribution. Ignoring cancellations in a simple FIFO benchmark:

$$v_{\mathrm{filled}}=\min\left(v_t,\max(0,V_{\mathrm{aggressive}}-A_t)\right).$$

This is a horizon-level illustration; actual simulation updates the queue event by event. Probability of any fill uses $P(V>A_t)$, whereas full fill uses $P(V\geq A_t+v_t)$. Confusing these inflates fills.

Use a finite-state dynamic programme or Monte Carlo action evaluation. For observed state $x$ and legal action $a$:

$$Q(x,a)=\mathbb E[\Delta\Pi-C_{\mathrm{risk}}-C_{\mathrm{update}}+\beta V(x')\mid x,a].$$

Use one declared discount/decision horizon; $\beta=1$ is valid for a finite episode. Compare keeping the existing order with replacing it at the same or another price, joining a different level and cancelling without replacement. Queue option value is the estimated difference between an existing and a fresh order under matched prices and risks, not an unconditional rebate for old quotes.

**Data/calibration:** order-level data plus venue semantics preferred; MBP supports estimated queue distributions and sensitivity bands. Estimate fill probabilities with reliability plots by rank/depth/age. Cancellations and state-dependent survival create censoring: a cancelled order is not a confirmed future non-fill. Use synthetic ground truth or appropriate survival methods and document identification limitations.

**Required tests:** FIFO priority, new joins behind existing orders, order size reductions/increases follow venue rules, partial fills respect remaining volume, no queue below zero, cancellation allocation extremes, iceberg sensitivity and recovery after snapshot reset. A better rank should not be hard-coded as more profitable; it can also imply more exposure to toxic flow.

**Outputs:** keep/replace action map, calibrated fill probabilities, value by rank and age, cancellation/turnover cost, adverse markouts by queue position, and performance under alternate queue models.

# 13. Coordinated market-making portfolio

## 13.1 What is being combined

Support three modes explicitly. **Independent comparison** runs models in separate hypothetical worlds and compares them. **Signal/controller ensemble** produces one reconciled action for a common account. **Multi-instrument portfolio** runs market makers in different instruments with common risk coordination. A set of alternative policies for the same instrument is not automatically a diversified portfolio.

In combined execution, same-instrument proposals are merged or allocated to explicit subaccounts with genuine aggregate priority and volume constraints. Maintain one exchange book, capital ledger and risk reservation service. External fills enter master accounting once, then receive deterministic strategy attribution. Sum of virtual allocations must equal the master ledger. Internal inventory transfers are attribution entries, not external profit.

## 13.2 Factor and covariance risk

Let $x_i$ be signed currency notional, with futures multipliers and FX already included. Let $\Sigma_t$ be covariance of instrument returns over horizon $H$:

$$R_t^2=x_t^\top\Sigma_tx_t.$$

Use a causal regularised estimate, test positive semidefiniteness, and retain stressed correlation scenarios. For a factor loading matrix $B$, factor exposure is $f=B^\top x$. Limit gross notional, net notional, each factor, each instrument, venue, currency and unresolved order exposure. Cash, margin and borrowing constraints remain venue specific even when net economic exposure is small.

An initial inventory penalty is $P(x)=\lambda_Rx^\top\Sigma x/2$. For a candidate inventory change $\Delta x_i$, its exact quadratic increment is:

$$\Delta P=\lambda_R\Delta x_i(\Sigma x)_i+\frac{\lambda_R}{2}(\Delta x_i)^2\Sigma_{ii}.$$

Subtract this currency-scaled penalty from expected execution value when ranking fills/actions. Use consistent horizon and units. Do not equate return-covariance risk with all risks: add explicit basis, liquidity, operational, margin and joint-stress limits. Multi-asset market-making theory is already established [S03]; this implementation's research question is coordination under realistic execution constraints.

## 13.3 Allocation and scenario optimisation

At a slower risk-allocation interval, give each instrument a candidate menu of quote size, skew and hedge policies. Predict scenario P&L $\Pi_{i\omega}(a_i)$ including hedge and execution cost. A proposed portfolio selection is:

$$\max_{a\in\mathcal A}\sum_{\omega}p_\omega\Pi_\omega(a)-\lambda_{\mathrm{ES}}\mathrm{ES}_\alpha[-\Pi_\omega(a)]-C_{\mathrm{change}}(a).$$

Constraints include capital, worst-case outstanding exposure, factor bounds, message rates and hedge capacity. Scenario probabilities are assumptions and are recorded. Start with fixed budgets, then a small enumerated action menu; introduce a solver only when dimensionality requires it. Include a deterministic feasible fallback for timeout, infeasibility or invalid covariance.

Allocation cannot recall filled inventory. Budget reductions first block additional risk, then unwind or hedge through legal actions. Do not recalculate expensive portfolio optimisation on every book event. Fast local guards enforce limits between slower allocations.

## 13.4 P01-P04 studies

| Study | Comparison | Main outcome |
|---|---|---|
| P01 | Independent fixed instrument budgets versus central fixed budgets | Effect of shared limits and reduced duplicated hedging |
| P02 | Equal budgets versus causal covariance versus stressed-scenario budgets | Profit/ES frontier at common capital |
| P03 | Per-instrument hedges versus shared factor hedging | Net hedge turnover, cost and residual basis exposure |
| P04 | Ordinary versus simultaneous liquidity/latency/correlation shocks | Diversification failure, margin pressure and incomplete exits |

Use two or three instruments initially. Extend only after master/subledger reconciliation and simultaneous-order stress tests pass. Compare independent accounts at equal total capital with an actual jointly simulated combined account; do not infer combined execution by summing standalone backtests.

**Required portfolio tests:** offsetting positions reduce the appropriate factor risk without eliminating venue liquidity obligations; identical positions accumulate risk; currency conversion and multipliers are correct; submitted orders reserve shared budget atomically; one fill is allocated once; simultaneous hedges share depth; solver fallback is legal; margin shock can force a costly exit; reported diversification persists or fails under explicitly stressed covariance.

# 14. Candidate original research programme

The following are proposed contributions, not verified new inventions. Each overlaps broader existing topics. Before calling any result novel, perform a dedicated literature and public-implementation search, record closest precedents and identify the precise mathematical or empirical difference. Search absence cannot establish non-use by private firms.

For every study, write a preregistered experiment card before final testing: hypothesis, mechanism, primary endpoint, economic threshold, baselines, candidate budget, data splits, rejection criteria and limitations. A failed hypothesis still becomes a clear research note.

## 14.1 R01: escape-time-based inventory limits

**Question:** does controlling the distribution of time and cost to exit inventory outperform controlling inventory magnitude alone?

Define the stopping time to flatten under a specified legal exit policy $\pi_e$:

$$\tau_{\mathrm{exit}}^{\pi_e}=\inf\{u\geq0:q_{t+u}=0\}.$$

Cap evaluation at $\bar\tau=\min(\tau_{\mathrm{exit}},H_e)$. Define exit loss as the decline from current midpoint equity to strategy equity at $t+\bar\tau$, plus executable closing cost for any residual inventory. If closing cost cannot be identified from available liquidity, report a loss bound under declared stress assumptions and an incomplete-exit flag; do not evaluate equity at an infinite stopping time or invent an observed exit. Model the distribution conditional on book/flow state. Use censored survival estimates for exit time and scenario simulation for losses; a timeout is not a successful liquidation.

**Proposed rule:** admit inventory-increasing actions only when an estimated upper bound on $P(\tau_{\mathrm{exit}}>H_e)$ is below $\varepsilon$ and estimated exit-loss ES remains within budget $R_e$. Keep an independent absolute hard limit. Avoid claiming a formal guarantee unless estimation coverage assumptions are established.

**Baselines:** fixed position limit; volatility-scaled limit; current-depth limit; volatility plus estimated exit cost. The final baseline is essential to test whether an entire exit-time distribution adds value beyond obvious liquidity controls.

**Data/dependencies:** E01, E03, E06, depth/trades, executable unwind paths and independent simulator trajectories. Fitting targets must use only post-decision data as labels, not as inputs. Exit policy is fixed while training a given model; changing it changes the target.

**Primary endpoint:** episode exit-loss ES at matched quoted notional and net capital. Also report calibration of exit-time probabilities, turnover and profit retained. **Falsification:** the simpler liquidity-scaled limit matches or dominates results, or predictions are badly calibrated out of sample. **Specific tests:** zero inventory exits immediately; no liquidity gives a censored/infinite exit time; partial exits and lot rounding; horizon changes affect targets consistently.

**Potential contribution:** a calibrated exit-time/loss estimator coupled to a transparent admission rule, with proof or evidence limited to its actual assumptions. Neither liquidity risk nor liquidation-sensitive control is itself new.

## 14.2 R02: joint market and infrastructure stress

**Question:** does preserving realistic dependence between adverse flow, liquidity loss and infrastructure delays reveal failure modes missed by isolated stress tests?

Create a latent stress process $Z_t$ in the synthetic environment. One proposed family is:

$$\log L_t=\ell_0+\ell_1Z_t+\varepsilon_t^L,\qquad \log D_t=d_0-d_1Z_t+\varepsilon_t^D.$$

$L_t$ is order/cancel delay and $D_t$ is a liquidity-intensity or depth target. Also let adverse-flow probability and hedge availability depend on $Z$. Generate book events through the matching/agent model rather than editing snapshots into impossible states. $Z$ is hidden from the controller unless a public proxy is explicitly supplied.

Compare identical marginal delay, depth and flow distributions with independent versus dependent coupling. This isolates dependence from simply making scenarios harsher. Preserve temporal persistence and feasible agent resource constraints. Calibrate dependence only where timestamp/depth data support it; otherwise label it as a hypothetical stress family.

**Control variants:** ordinary tuning; isolated-stress tuning; joint-stress tuning; shared emergency controller. Mechanisms include smaller outstanding size, additional reserved capital and earlier risk reduction when observable congestion indicators rise.

**Primary endpoint:** tail loss and incomplete-liquidation frequency under unseen joint shocks, with ordinary-market profit cost. **Falsification:** benefits disappear under different plausible stress generators, or isolated stress controls perform equivalently. **Specific tests:** matched marginals; valid positive delays/depth; no omniscient stress flag; interruption of hedge execution leaves real exposure.

**Potential contribution:** a dependence-preserving stress benchmark and validated control interaction study. Robust and adversarial market-making research already exists [S06, S08]; a generic adversarial agent is not the novelty claim.

## 14.3 R03: typed model disagreement and selective intervention

**Question:** does distinguishing why models disagree lead to better actions than a single uncertainty score?

Maintain separately trained price/markout, fill, latency and hedge models. For forecast family $j$ and ensemble members $k$, define disagreement on a common target/horizon:

$$U_j(x)=\operatorname{Var}_k[\widehat y_{j,k}(x)].$$

Calibrate each score against out-of-sample forecast error. Standardise using training-only scales; model disagreement can miss shared bias and is not automatically a valid confidence interval. Compare bootstrap ensembles with simple residual/drift diagnostics.

**Proposed mapping:** price uncertainty changes skew/spread; fill uncertainty reduces resting size or reliance on an assumed queue benefit; latency uncertainty reduces outstanding liability/quote age; hedge uncertainty restricts inventory that depends on successful hedging. A joint controller resolves conflicting actions.

**Baselines:** constant risk aversion; single uncertainty score; uniform widening; equally parameterised state-dependent rules without ensemble disagreement. Allocate equal tuning budgets.

**Data/dependencies:** E02-E06, independent forecast validation and enough examples of each error mode. Initial synthetic perturbations change one mechanism at a time; final tests mix them without providing the perturbation label.

**Primary endpoint:** net execution value and ES at matched participation under mechanism-specific shifts. **Falsification:** uncertainty types do not predict distinct errors, or a scalar rule performs equally well with fewer parameters. **Specific tests:** unit rescaling leaves standardised decisions unchanged; correlated ensemble errors are exposed; disagreement is computed causally; every intervention passes common pre-trade limits.

**Potential contribution:** the error taxonomy, calibrated intervention map and ablation evidence. Uncertainty-aware quoting itself is established [S06].

## 14.4 R04: liquidity-recovery-aware quoting

**Question:** after a liquidity shock, can an estimated recovery distribution improve the timing and size of resumed quotes over a fixed cooldown?

Define a shock using information already observed: for example, a causal depth drop and spread expansion relative to trailing baselines. Define recovery as depth and spread returning within declared bands for a sustained interval. Future recovery defines the label, not a feature. Freeze thresholds on development data.

$$P(\tau_{\mathrm{rec}}\leq u\mid x_t)=1-\exp\left(-\int_0^u h_{\mathrm{rec}}(s\mid x_t)ds\right).$$

Fit a simple survival/hazard model before a complex sequence model. Features may include replenishment intensity, signed flow, cancel/add imbalance, price stabilisation and elapsed time since shock. Treat a further shock as a competing event or explicitly defined episode reset; do not silently discard repeated failures.

**Proposed policy:** choose a gradual quote-size/refresh schedule using recovery probability and downside risk. Compare both-side and side-specific recovery. Include liquidity supplied during recovery as an outcome so inactivity does not win by definition.

**Baselines:** fixed cooldown, volatility threshold, current-depth threshold and a simple replenishment-rate trigger. **Data/dependencies:** E01-E03/E06, shock episodes, depth/trades, censoring flags and public market status.

**Primary endpoint:** net P&L and adverse markout during fixed post-shock windows, with tail loss and quoted notional. **Falsification:** a current-depth/replenishment rule dominates or apparent recovery accuracy does not improve execution. **Specific tests:** right-censored sessions; false recoveries; overlapping shocks; no future-derived shock timestamps; baseline statistics update only causally.

**Potential contribution:** recovery estimates integrated into a quoting controller and tested against strong state-based alternatives. Liquidity replenishment and resilience are existing research subjects [S14].

## 14.5 R05: preserving future hedge capacity

**Question:** should a market maker sometimes decline an attractive fill because accepting it consumes scarce hedge liquidity, collateral or borrowing capacity needed for later adverse flow?

Let $K_t$ be remaining usable hedge/capital capacity, distinct from economic net exposure. A proposed dynamic value problem is:

$$V_t(q,K,x)=\max_{a\in\mathcal A(q,K,x)}\mathbb E[\Delta\Pi_t+V_{t+1}(q',K',x')\mid q,K,x,a].$$

$$K'=K-g(u,x)+r(K,x)\Delta t.$$

Here $g$ is capacity consumed by a hedge/reservation and $r$ is modelled replenishment. Enforce physical bounds and venue-specific collateral accounting. An approximate shadow price is $\psi_t=\partial V_t/\partial K$; subtract $\psi_t\Delta K_{\mathrm{used}}$ from immediate fill value. Use discrete finite differences in the small reference problem.

**Baselines:** current-inventory controller, fixed capital buffer, capacity-aware hard limit and a static shadow-price policy. These prevent attributing the benefit of a simple buffer to sophisticated dynamic foresight.

**Data/dependencies:** E05, portfolio accounting, hedge books, margin/borrow assumptions and simulated replenishment/outages. Start with a two-asset finite-state simulator. For historical replay, conclusions about future executable capacity require conservative assumptions and sensitivity bounds.

**Primary endpoint:** ES and hedge-failure losses during clusters of one-way fills at equal starting capital; report ordinary profit foregone and capacity utilisation. **Falsification:** a static buffer performs as well, or improvement depends on perfect knowledge of future flow. **Specific tests:** capacity cannot become negative; infinite capacity recovers the unconstrained case; zero capacity blocks dependent hedges; capital transfers obey delays; inventory does not disappear when an allocation is withdrawn.

**Potential contribution:** a tractable intertemporal capacity controller and empirical/synthetic demonstration of when it matters. Hedging costs, capital constraints and dynamic risk allocation have broad precedents; the exact proposed combination needs a dedicated novelty review.

# 15. Experimental design and statistical evaluation

## 15.1 Common protocol

Freeze a common baseline, fees, capital, risk horizon and session-end policy. Fit features, forecasts and controller parameters inside training/validation only. Keep an experiment registry of all tried configurations, including abandoned ideas and failed seeds. Reusing the final test to choose a model turns that period into development data.

Use expanding or rolling chronological walk-forward development. Purge label overlap at boundaries and embargo additional periods only when justified by information/label leakage. Causal feature warm-up may read earlier prices but never future labels or fitted transforms. State how inventory crosses session boundaries; flattening must incur actual costs.

For synthetic comparisons use common random numbers for exogenous shocks, separate stream keys for price, agents, latency and policy randomness. In an interactive exchange, policy changes alter subsequent states; sharing exogenous random streams does not make endogenous paths identical. Final robustness tests use new seeds and alternative generator families.

## 15.2 Outcomes and uncertainty

For session $d$, define paired improvement $\Delta_d=\Pi_d^{\mathrm{candidate}}-\Pi_d^{\mathrm{baseline}}$. Report its mean, median, distribution and confidence interval using session/episode block resampling. Preserve whole correlated multi-instrument sessions in portfolio resamples. Trade-level independent bootstrap is inappropriate for clustered fills and overlapping labels.

Report net P&L, return on declared capital, money/percentage drawdown, ES, inventory exposure, liquidation losses, traded/quoted notional, two-sided presence, fill probability, markouts, fees, hedge cost, cancellations and message count. Daily Sharpe uses an explicitly declared annualisation calendar and uncertainty estimate; per-fill Sharpe is not the headline metric.

A minimum quote participation constraint or matched-participation frontier accompanies risk comparisons. Also report net profit at matched risk and risk at matched profit. If no comparable operating point exists, show the full frontier rather than cherry-picking a convenient point.

Predeclare one primary endpoint per study and secondary diagnostics. For broad hypothesis families, use a declared multiple-testing procedure, such as Holm-adjusted exploratory significance comparisons, alongside effect sizes and untouched confirmation data. Dependent tail-risk estimates can remain unstable even after a bootstrap; show sample sizes and tail-event counts.

## 15.3 Ablations and interactions

Initially add E01-E06 individually to the frozen baseline. Then evaluate selected pairs: inventory/queue, adverse-selection/latency, inventory/hedging, robustness/latency and portfolio/hedging. A two-factor interaction diagnostic for an outcome $Y$ is:

$$I_{AB}=Y_{AB}-Y_A-Y_B+Y_0.$$

Estimate uncertainty across matched sessions/seeds. Full factorial evaluation of six binary modules has 64 combinations before hyperparameters; reserve it for a small synthetic benchmark if affordable. Use a predeclared fractional design or selected interactions for expensive replay. Never assume every module improves the combined controller.

## 15.4 Success criteria and valid negative results

Engineering release requires causality, reconciliation and execution invariants to pass. Scientific success requires a reproducible conclusion, not necessarily positive profit. A performance claim requires an economically meaningful out-of-sample effect, transparent uncertainty and survival under reasonable fee/queue/latency assumptions. Fix the economic threshold before final testing after a development pilot establishes realistic scales.

If the best model loses money after realistic costs, report the break-even fee, spread, latency and fill assumptions. If a complex controller fails, retain the result and explain which mechanism or estimation limit caused it. No CV bullet should claim a measured reduction before the relevant evidence exists.

# 16. Test strategy and mathematical verification

## 16.1 Test layers

| Layer | Required checks | Release expectation |
|---|---|---|
| Unit | Tick/lot rounding, fees, signs, timestamps, order transitions, formula limits | Every critical branch exercised |
| Property | Accounting conservation, bounded fills, causal visibility, legal states | Generated event sequences preserve invariants |
| Analytical | AS limits, tiny HJB enumeration, hedge covariance solution | Matches derivation within declared tolerance |
| Integration | Full replay, cancel/fill races, multi-asset capital and reporting | Deterministic fixtures reconcile end to end |
| Differential | Reference versus accelerated engine; optional external adapter | Differences explained by documented semantics |
| Metamorphic | Mirrored buy/sell markets, unit rescaling, no-trade case, fee perturbation | Symmetries/identities hold where assumptions permit |
| Stress | Gaps, halts, outages, jumps, thin books, margin calls, overload | Fails safely and reports unresolved exposures |
| Research | Walk-forward, holdout, ablations, bootstrap, model calibration | Supports only claims justified by evidence |

For a fixed sequence of fills, increasing charged fees must reduce P&L by exactly the fee difference. Once a controller changes its behaviour in response to fees, realised P&L need not be monotonic. Similarly, do not write pathwise tests asserting every risk-control addition improves profit or that more latency always loses on every sample.

## 16.2 Critical invariants

1. Inventory equals initial inventory plus signed fills; every execution ID posts once.
2. Cash and equity reconcile against an independently computed ledger and P&L decomposition.
3. Executed quantity never exceeds remaining order size or available matched volume.
4. A quote cannot fill before exchange arrival; a pending cancellation can still fill.
5. Strategy observations contain no event or own-order report before local delivery.
6. Market data, trade prints and order reductions do not duplicate the same economic execution.
7. All active/pending orders reserve worst-case exposure and required capital.
8. Master portfolio exposure equals subledger allocations plus unallocated residuals, which must be zero at final reconciliation.
9. Same-price priority obeys the selected venue rule, including modifications and resets.
10. Liquidation, hedges, funding, FX and settlement are valued once, with missing liquidity visible.
11. Dataset exclusions, missing labels and failed runs remain in the audit artifacts.
12. Identical run manifests and engine versions reproduce declared deterministic outputs.

## 16.3 Minimum fixture suite

Create hand-verifiable fixtures for: one buy/one sell; partial fill; cancel before fill; fill before cancel; duplicate fill report; rejection; amendment priority; two strategies sharing one aggressive trade; depleted hedge depth; zero-liquidity exit; stale feed/resnapshot; same timestamp alternatives; terminal liquidation; futures variation settlement; FX conversion; two instruments competing for one capital budget; cross-venue transfer delay; and a correlated adverse shock.

Use property-based generation for malformed events, legal event sequences, extreme prices/sizes, random order races and reset/reconnect sequences. Maintain a simple independent oracle for ledger and tiny matching problems so tests do not merely restate the implementation.

## 16.4 Numerical, performance and coverage standards

For numerical control, demonstrate convergence under finer time/inventory/action grids and track Bellman residuals where applicable. Use stable probabilities, bounded hazards, `log1p`, finite-value checks and PSD covariance repair with a visible repair diagnostic. Small denominators require a documented floor/fallback, never silent NaNs.

Set a proposed 95% branch-coverage gate for the core package once the foundation stabilises, with no uncovered critical accounting/causality/risk branch. Report exclusions and mutation-test selected core modules. Coverage alone does not establish mathematical correctness; retain analytical checks and invariant tests even at 100% measured coverage.

Benchmark events/second, peak memory, observation/quote evaluation time and replay scaling on a recorded machine. Establish an initial throughput target after profiling representative data rather than inventing a speed claim now. Reference and accelerated outputs must match before optimisation is accepted.

Every bug fix needs a focused regression reproducing the actual failure. Model performance tests are separate from CI correctness tests; statistical assertions should use sufficiently stable fixtures and declared tolerances.

# 17. Repository structure and technology choices

## 17.1 Proposed repository

Repository name: `market-maker-risk-lab`. Use a Python `src` layout and one installable package, `mmrl`. The following paths are a proposed structure, not files claimed to exist already.

```text
market-maker-risk-lab/
  README.md
  LICENSE
  CITATION.cff
  AGENTS.md
  AI_INSTRUCTIONS.md
  CONTRIBUTING.md
  pyproject.toml
  uv.lock
  .python-version
  .gitignore
  .env.example
  .github/
    workflows/ci.yml
    workflows/research-smoke.yml
    ISSUE_TEMPLATE/
    pull_request_template.md
  src/mmrl/
    core/           # types, units, clocks, events, instruments
    data/           # adapters, normalisation, manifests, quality
    book/           # price-level and visible order-level books
    execution/      # matching, queues, fees, latency, order lifecycle
    simulation/     # analytical sandbox and interactive agents
    accounting/     # spot, futures, FX, funding, ledger
    features/       # imbalance, flow, volatility, causal windows
    forecasts/      # price, fills, uncertainty, calibration
    controllers/    # baseline and E01-E06 action policies
    risk/           # limits, exposure reservations, kill controls
    portfolio/      # factors, budgets, netting, hedges, scenarios
    research/       # R01-R05 estimators and policy extensions
    experiments/    # runner, splits, registry, seed streams
    evaluation/     # metrics, attribution, bootstrap, ablations
    reporting/      # plots, report generation, replay exports
    cli.py
  configs/
    instruments/
    environments/
    baselines/
    experiments/e01_inventory.yaml
    experiments/e02_adverse_selection.yaml
    experiments/e03_latency.yaml
    experiments/e04_robustness.yaml
    experiments/e05_hedging.yaml
    experiments/e06_queue.yaml
    portfolio/
    research/r01_escape_time.yaml
    research/r02_joint_stress.yaml
    research/r03_disagreement.yaml
    research/r04_recovery.yaml
    research/r05_capacity.yaml
  tests/
    unit/
    property/
    analytical/
    integration/
    differential/
    regression/
    fixtures/
  docs/
    index.md
    quickstart.md
    architecture.md
    mathematical_conventions.md
    execution_assumptions.md
    data_contracts.md
    calibration.md
    validation_protocol.md
    results_interpretation.md
    limitations.md
    decisions/
  studies/
    e01_inventory/
    e02_adverse_selection/
    e03_latency/
    e04_robustness/
    e05_hedging/
    e06_queue/
    portfolio/
    r01_escape_time/
    r02_joint_stress/
    r03_disagreement/
    r04_recovery/
    r05_capacity/
  notebooks/        # explanations, not hidden production logic
  examples/         # tiny runnable synthetic examples
  scripts/          # data validation and artifact utilities
  data/
    README.md
    synthetic/     # small distributable fixtures only
    manifests/
  artifacts/        # ignored large outputs; release selected reports
```

Keep raw licensed data in a configurable external `MMRL_DATA_ROOT`. Avoid a second nested library or duplicated notebooks-as-engine. Each study directory contains `proposal.md`, `protocol.yaml`, `results.md` and `limitations.md` when populated. Code shared across studies belongs in the package.

## 17.2 Practical stack

**Core:** Python 3.12 as a proposed initial pin, NumPy, SciPy, pandas/PyArrow for tables, Pydantic for validated configuration and Typer for the CLI. Select compatible versions during the environment smoke test and commit the lockfile. Use one primary dataframe interface initially; introduce Polars only when measured ingestion bottlenecks justify it.

**Models:** scikit-learn for simple prediction/calibration, with gradient boosting supplied by an optional dependency only if needed. Implement tiny finite-state optimisers with NumPy/SciPy first. Portfolio convex optimisation and deep/RL methods are optional extras with clear fallback policies.

**Speed:** a readable Python reference first, followed by Numba or an external replay adapter on measured hotspots. Rust/C++ is a later engineering contribution only if profiling and project goals justify maintenance cost.

**Quality:** pytest, Hypothesis, coverage, Ruff and one static type checker. **Presentation:** Matplotlib for research plots, Plotly for replay exports, and a small Streamlit dashboard only after the experiment engine works. **Documentation:** Markdown plus a documentation builder if useful; notebooks remain short explanatory clients of the package.

Dependency names are design choices, not a version compatibility claim. Verify official documentation and licensing before implementation. Keep optional model/dashboard dependencies out of the minimal synthetic demo installation.

## 17.3 Configuration example

This is the target configuration shape; numerical values illustrate semantics rather than tuned parameters.

```yaml
experiment_id: e03_latency_v1
environment: interactive_synthetic
instrument: synthetic_cash_1
accounting: spot_cash
capital: 100000
allow_short: false
initial_inventory: 0
seed_manifest: configs/seeds/development.yaml
controller:
  baseline: linear_inventory_skew
  latency_protection: stale_loss_threshold
execution:
  matching: fifo
  queue_model: exact_synthetic
  partial_fills: true
  cancellation_effect: exchange_arrival
  delays:
    units: milliseconds
    feed: 1.0
    compute: 0.1
    order: 1.0
    cancel: 1.0
risk:
  reserve_pending_orders: true
  absolute_inventory_limit: 10
  flatten_at_end: true
evaluation:
  primary: net_pnl_at_matched_exposure
  markout_horizons_ms: [100, 1000, 10000]
  bootstrap_unit: session
```

A cash-only long-constrained example is valid but asymmetric; mirrored market tests use a separately declared symmetric borrowing or futures setup. Schema validation must reject incompatible choices, such as exact visible-queue claims with aggregate MBP data.

## 17.4 Documentation for people and AI assistants

README: project question, one accurate diagram, installation, synthetic quick start, representative results with environment labels, study index and limitations. `AGENTS.md`: commands, package boundaries, invariants, units, required checks and prohibited leakage shortcuts. `AI_INSTRUCTIONS.md`: compact navigation to those contracts, data restrictions and experiment registry; do not duplicate long rules in several files.

Add local instructions only for domains with distinct semantics, such as accounting and execution. Every change to a mathematical policy cites its derivation or marks it proposed. Every claim links to a run ID. Tests must not be weakened just to make a strategy appear successful. Changes to time, side, quantity or fee conventions require explicit migration notes and targeted regression checks.

Keep notebooks deterministic and restartable; no hidden fitted model state. Avoid speculative abstractions, multiple equivalent configuration systems and a separate class for each trivial formula. Reuse typed primitives and small composable functions until complexity creates a real boundary.

# 18. Build order, dependencies and release gates

Effort below is a provisional hands-on engineering/research estimate for one builder with AI assistance, excluding data procurement delays and extensive literature review. It is not a completion guarantee. Work on one milestone at a time; each stage produces a reviewable artifact before expanding scope.

| Stage | Work and dependencies | Exit gate | Estimated hours |
|---|---|---|---|
| M00 | Scope, one instrument, data audit, units and conventions | Signed-off data card, assumptions and minimal protocol | 12-20 |
| M01 | Types, clocks, ledger, matching reference and order lifecycle | Hand-worked accounting and causality fixtures pass | 28-45 |
| M02 | Synthetic exchange, agents, queue ground truth, risk reservations | Seeded end-to-end demo and invariant suite | 24-40 |
| M03 | B00-B04 baselines and numerical checks | Analytical limits and tiny control oracle agree | 20-35 |
| M04 | One empirical adapter, reconstruction and replay bounds | Data quality report and hand-inspected replay | 25-45 |
| M05 | E01 inventory and E03 latency | Independent studies, race tests and matched frontiers | 20-35 |
| M06 | E06 queues, then E02 adverse selection | Queue calibration, causal labels and execution-value report | 25-45 |
| M07 | E04 robustness, then E05 hedging | Unseen stress and two-leg accounting tests | 25-45 |
| M08 | Portfolio P01-P04 | Shared fill/capital reconciliation and stress report | 35-60 |
| M09 | Selected interactions and combined controller | Combined benefits and failure modes measured | 25-45 |
| M10 | R02 first; R01/R03/R04; R05 after capacity model | Five protocol cards and reproducible study reports | 60-110 |
| M11 | Dashboard, documentation, clean-install and release audit | Fresh-clone demo, CI and evidence-backed README | 16-28 |

Total planning range: **315-553 hours**, with data and estimator complexity creating substantial uncertainty. Publish staged versions rather than waiting for every research hypothesis to succeed. A polished foundation and honest first study can become public while later experiments remain clearly marked planned.

**Release 0.1:** synthetic environment, B00-B03, accounting/execution tests and an inventory study. **Release 0.2:** empirical adapter, latency/queue/adverse-selection studies. **Release 0.3:** robustness, hedging and coordinated portfolio. **Release 1.0:** validated combined controller, completed research reports, reproducible public demo and limitations. B04 can land as a numerical reference before its empirical performance is studied.

## 18.1 First implementation sprint

1. Initialise packaging, lockfile, CI, README and the core instruction files.
2. Freeze the sign/unit table and write the hand-calculated spot ledger fixture.
3. Implement `Instrument`, `MarketEvent`, `Order`, `Fill`, `Clock` and explicit event sequence ordering.
4. Implement a tiny FIFO matching engine and authoritative spot ledger.
5. Add delayed data delivery and separate exchange/local order states.
6. Implement new/cancel/fill races, partial fills, rejection and execution-ID deduplication.
7. Add pending-order risk reservations and cash-only funding checks.
8. Run one synthetic session with B01, marking equity and actual terminal liquidation.
9. Produce an event audit log, inventory plot and exact P&L reconciliation report.
10. Only after these pass, introduce B03 or a learned prediction model.

The first sprint is complete when a reviewer can trace every unit of inventory and money through a tiny session and verify no decision uses future information. A profitable curve is not the sprint acceptance criterion.

# 19. CLI, artifacts and presentation contract

The following are planned commands to implement, not commands currently available from this blueprint:

```bash
uv sync --extra dev
uv run mmrl demo --scenario inventory_trend --seed 42
uv run mmrl data validate --manifest data/manifests/study.yaml
uv run mmrl run --config configs/experiments/e01_inventory.yaml
uv run mmrl compare --study e01_inventory
uv run mmrl portfolio run --config configs/portfolio/base.yaml
uv run mmrl report --run-id RUN_ID
uv run pytest
```

Every run produces `manifest.json`, resolved configuration, data-quality summary, order/fill/ledger event tables, equity and exposure series, metric definitions, machine-readable metrics and a status/error record. A comparison adds paired effects, uncertainty intervals, frontiers and the full candidate registry. Failed runs are preserved and excluded only through a stated rule.

The dashboard should provide six useful views: (1) price/book replay with our quotes and fills; (2) inventory, outstanding liability and capital; (3) exact P&L attribution; (4) risk/profit/participation comparisons; (5) forecast calibration and markouts; (6) portfolio factors and stress episodes. Show whether results are synthetic, historical replay or observed own-order data. Use event zoom and a decision explanation panel based on recorded reasons, not invented narrative.

Research figures should include inventory histograms, mean/tail P&L by regime, latency break-even heatmaps, queue action maps, markouts by horizon, hedge costs and basis losses, portfolio risk concentration, sensitivity to fill assumptions and ablation confidence intervals. Every chart carries units, period, environment, fee assumptions and run ID.

A study report contains: question; closest prior work; model and assumptions; data quality; calibration and splits; simulator limitations; benchmarks; primary/secondary results; uncertainty; ablations; stress sensitivity; negative results; reproduction command and run IDs. Avoid claiming all losses are adverse selection or all improvements are alpha.

# 20. Public release checklist and evidence limits

- Clean clone installs in the documented environment and runs the small synthetic demo without secrets or paid data.
- Core execution, accounting, causal visibility and capital-reservation tests pass; coverage and exclusions are visible.
- Mathematical definitions match implementation and chart units; numerical approximations have convergence evidence.
- Data provenance, fees, contract/session rules, sample exclusions and timestamp assumptions are documented.
- Study registry contains all evaluated candidates; final holdout status is accurate and test-period tuning is absent.
- Portfolio results use joint execution and actual shared capital, not a sum of independently assumed fills.
- Synthetic agents are calibrated/varied sufficiently for the particular claim; replay does not claim measured impact.
- Licensed raw feeds, private logs, credentials and copied research PDFs are absent from Git/history.
- Dependency/code licenses are checked; original work is distinguished from reproductions and third-party adapters.
- Research hypotheses are labelled proposed, rejected, supported or inconclusive with links to evidence.
- README screenshots and CV wording match completed, reproducible results.

An honest eventual CV statement could read: "Built an event-driven market-making research platform with queue/latency simulation, inventory control, hedging and coordinated portfolio risk; evaluated six control mechanisms using reproducible out-of-sample and stress experiments." Add numeric improvements only after final validation, specifying market, period, costs and comparison.

# 21. Primary sources and reading order

Sources were checked on 19 December 2026. Model summaries are deliberately brief; implementation equations elsewhere are project definitions/proposals unless explicitly attributed. Link to papers rather than redistributing their PDF files. The list is a foundation, not an exhaustive novelty search.

**S01.** Avellaneda, M. and Stoikov, S. (2008), *High-frequency trading in a limit order book*. Baseline inventory-dependent quoting. [Paper](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf).

**S02.** Guéant, O., Lehalle, C.-A. and Fernandez-Tapia, J., *Dealing with the Inventory Risk: A solution to the market making problem*. Inventory constraints and stochastic control. [Author manuscript](https://arxiv.org/abs/1105.3115).

**S03.** Guéant, O., *Optimal market making*. Broader and multi-asset framework. [Author manuscript](https://arxiv.org/abs/1605.01862).

**S04.** Cartea, Á., Donnelly, R. and Jaimungal, S. (2018), *Enhancing trading strategies with order book signals*. Order-book features and execution selection. [DOI](https://doi.org/10.1080/1350486X.2018.1434009); [institutional record](https://ora.ox.ac.uk/objects/uuid%3A006addde-3a03-4d75-89c1-04b59026e1c0).

**S05.** Gao, X. and Wang, Y. (2020), *Optimal Market Making in the Presence of Latency*. Formal latency-aware control. [Author manuscript](https://arxiv.org/abs/1806.05849).

**S06.** Cartea, Á., Donnelly, R. and Jaimungal, S. (2017), *Algorithmic Trading with Model Uncertainty*. Robustness to misspecified market dynamics. [Publisher](https://epubs.siam.org/doi/10.1137/16M106282X).

**S07.** Barzykin, A., Bergault, P. and Guéant, O., *Algorithmic market making in dealer markets with hedging and market impact*. Hedging versus internalising inventory. [Author manuscript](https://arxiv.org/abs/2106.06974).

**S08.** Spooner, T. and Savani, R. (2020), *Robust Market Making via Adversarial Reinforcement Learning*. Prior work for adversarial training. [Proceedings](https://ijcai.org/proceedings/2020/0633.pdf).

**S09.** HftBacktest official documentation, *Order Fill*. Replay limitations and execution assumptions. [Documentation](https://hftbacktest.readthedocs.io/en/latest/order_fill.html).

**S10.** Databento official documentation, *Market by order (MBO)*. [Schema](https://databento.com/docs/schemas/mbo).

**S11.** Databento official documentation, *Market by price (MBP-10)*. [Schema](https://databento.com/docs/schemas/mbp-10).

**S12.** Coinbase Exchange official documentation, *WebSocket Channels*. Prospective feed collection. [Documentation](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels).

**S13.** Donnelly, R. and Gan, L. (2018), *Optimal Decisions in a Time Priority Queue*. Queue-dependent cancellation decisions. [Accepted manuscript](https://kclpure.kcl.ac.uk/ws/files/115267487/Optimal_Decisions_DONNELLY_Accepted_20_Jul_18_GREEN_AAM.pdf).

**S14.** Lo, D. K. and Hall, A. D. (2015), *Resiliency of the limit order book*. Liquidity replenishment and recovery. [Publisher](https://www.sciencedirect.com/science/article/pii/S0165188915001797).

Reading order: S01 -> S02 -> S09/S10/S11 -> S13 -> S04/S05 -> S06/S07 -> S03 -> S08/S14. Read source assumptions alongside the corresponding experiment, rather than delaying all implementation until every paper is finished.

# Appendix A. Experiment card template

```yaml
study_id: r02_joint_stress_v1
status: proposed
question: "Does dependence-aware stress control improve tail losses?"
closest_precedents: [S06, S08]
claimed_difference: "To be specified after dedicated literature review"
environment: interactive_synthetic
data_manifest: "Frozen at protocol approval"
train_validation_test: "Explicit contiguous periods or seed sets"
baseline: isolated_stress_controller
candidate: joint_stress_controller
primary_endpoint: episode_loss_es_975
economic_effect_threshold: "Set before final test"
participation_constraint: "Fixed before final test"
candidate_budget: "Count and parameter ranges fixed before final test"
statistical_unit: complete_session
uncertainty_method: paired_block_bootstrap
failure_cases: [hedge_outage, cancel_delay, depth_collapse]
required_ablations: [independent_coupling, matched_marginals]
final_holdout_accesses: 0
reproduction_run_ids: []
```

Text placeholders above belong to a planning template; a runnable registered study must replace each required field with machine-validated values. Freeze the protocol and record changes as new versions.

# Appendix B. Requirements-to-build traceability

| Requested scope | Specification | Implementation gate |
|---|---|---|
| Market-maker basis and mathematics | Sections 2-6 | M01-M04 |
| Inventory experiment | Section 7 | M05 |
| Adverse selection experiment | Section 8 | M06 |
| Latency experiment | Section 9 | M05 |
| Robustness experiment | Section 10 | M07 |
| Hedging experiment | Section 11 | M07 |
| Queue experiment | Section 12 | M06 |
| Portfolio layer | Section 13 | M08-M09 |
| Five candidate original ideas | Section 14 | M10 |
| Data and causal evaluation | Sections 5 and 15 | M00/M04 and every study |
| Testing and mathematical correctness | Section 16 | Every milestone |
| Repo and AI instructions | Section 17 | M00-M01, maintained thereafter |
| Build order and start tasks | Section 18 | First implementation sprint |
| Reports and CV presentation | Sections 19-21 | M11 |

# Appendix C. Decisions to resolve during M00

1. Empirical route: inspect existing Databento schemas first; choose order-level futures or a prospectively collected spot feed according to available granularity and budget.
2. Accounting route: spot/cash synthetic reference first; add the futures adapter before any empirical futures P&L claim.
3. Sessions and holdout: identify genuinely uninspected periods; preserve data already explored as development only.
4. Research emphasis: start original work with R02 after execution and stress primitives exist; complete all five in later milestones.
5. Publication: release a reproducible synthetic-first repository while empirical and original studies remain clearly labelled planned until evaluated.

These are implementation decisions, not blockers to building the verified synthetic foundation now.
