# Mathematical conventions

## Side-aligned execution value

The v0.7 feature map includes sI, where s is order side and I is public queue
imbalance. Separate linear terms in s and I cannot express their interaction.
Book reflection maps (s,I) to (−s,−I), preserving sI and the model's other
side-aligned inputs. All standardisation uses training observations only.

For independent Bernoulli buy/sell indicators B and S with probabilities p_b and
p_s, the exact expected quadratic inventory increment is

$$
E[(q+B-S)^2-q^2]
=p_b(2q+1)+p_s(1-2q)-2p_bp_s.
$$

If each conditional signed markout μ already includes fill-price edge, expected
one-unit quote utility in ticks is

$$
U=p_b(\mu_b-f)+p_s(\mu_s-f)
-\frac{\gamma}{2}\{p_b(2q+1)+p_s(1-2q)-2p_bp_s\}.
$$

This equality is independently checked by enumerating the four fill outcomes.
Actual buy/sell fills need not be independent; the product p_b p_s is a modelling
assumption, not a measured fact. The historical controller uses this convention.
Synthetic probe targets instead exclude quote edge, so their quoter adds the
edge once. The two target conventions are explicitly separated.

The optional state-sensitive synthetic risk coefficient is

$$
\gamma(v)=0.01+0.09\frac{v}{v+a^2},
$$

where v is delivered variance and a is a positive training-derived volatility
anchor. It stays between 0.01 and 0.1 and never uses latent future volatility.
The declared holdout intervals resample complete paired sessions and apply a
Bonferroni correction across every predeclared comparison. They are approximate
bootstrap intervals, not a proof of empirical trading profitability or tail safety.

## Units and accounting

Prices are integer ticks and each instrument has a positive integer `tick_cents`.
Quantities are whole units. A fill sign is +1 for our buy and -1 for our sell.
Positive fees cost money; negative fees are rebates. Midpoint equity uses exact
rational numbers so half-tick marks do not disappear through rounding.

For a cash instrument:

$$q' = q + \eta v,\qquad X' = X-\eta vp\,c-F,$$

where $c$ is cents per tick. Equity is $X+\sum_i q_i m_i c_i$.
The futures ledger instead tracks cost basis and variation P&L. It never subtracts
the purchase notional from collateral. Settlement transfers unrealised gains to
cash without changing total equity at the settlement mark.

Every simulation reconciles an exact decomposition:

$$\Delta V=\sum_j q_{j-1}(m_j-m_{j-1})c+
\sum_k\eta_kv_k(m_k-p_k)c-\sum_kF_k.$$

The chosen pre-match midpoint values all fills in one matching event, followed by
a mark update at the new inventory. This event convention makes the identity exact.
Spread edge and later markouts must not be added again to realised P&L.

## Analytical quoting

`avellaneda_stoikov` returns an approximate reservation price and full spread:

$$r=m-\gamma q\sigma^2\tau,\qquad
\Delta=\gamma\sigma^2\tau+\frac{2}{\gamma}\log(1+\gamma/k).$$

The function accepts a variance **rate**, not standard deviation. Horizon and rate
must use the same time unit. Price, risk aversion and fill-distance decay must use
one consistent monetary scale. At zero risk aversion the full spread is $2/k$.
The default demonstration has one cent per tick; its variance rate is per second and it
uses a fixed rolling 0.05-second horizon. This is not a calibrated finite-day optimum.

The inventory HJB is a separate expected-P&L model with quadratic running and
terminal penalties. It uses a finite inventory grid, unit-size fills and a finite
quote-distance grid. The backward step is

$$\theta_n(q)=\theta_{n+1}(q)+\Delta t\left[q\mu-\phi q^2+H_b+H_a\right].$$

The Hamiltonians use conditional Poisson fill rates times spread edge, fees and
the next-state value difference. At an inventory boundary the prohibited side has
zero intensity. The default reference requires quoting on each permitted side. With
`allow_withdrawal=True`, each side also has a zero-intensity no-quote action;
the simulator HJB policy uses that option. The solver rejects a time
step whose maximum combined fill probability exceeds one. Tests compare it with
independent one-step action enumeration and time-grid refinement.

## Hedging and portfolio risk

For price changes in compatible currency units, the one-step minimum-variance hedge is

$$h^*=-q\frac{\operatorname{Cov}(\Delta S,\Delta H)}{\operatorname{Var}(\Delta H)}.$$

For currency notionals $x$ and horizon-matched return covariance $\Sigma$, variance
is $x^\top\Sigma x$. The exact change in quadratic risk penalty from a vector
inventory change $d$ is

$$\Delta P=\lambda\left[d^\top\Sigma x+\frac12d^\top\Sigma d\right].$$

Covariance inputs must be finite, symmetric and positive semidefinite within a
small numerical tolerance. This calculation does not measure margin, basis or
liquidity risk. The finite constrained allocator below handles supplied scenarios and pending bounds.

## Evaluation

Expected shortfall integrates the worst fraction of empirical losses. A fractional
boundary observation is weighted, rather than rounding the tail sample size up.
Paired intervals resample complete synthetic sessions. These sessions are too short
and stylised to estimate live daily Sharpe or establish tail safety.

Tests verify formula limits, signs, accounting conservation, covariance increments,
queue-volume bounds, label purging and invariance under variation settlement.
See the [blueprint](blueprint.md) for derivations, research extensions and sources.


## Fitted decisions and finite-action value

For standardised submission-time features $z=(x-\bar x)/s$, the fill model is
$p(x)=\operatorname{logit}^{-1}(\beta_0+z^\top\beta)$. It minimises summed binomial
negative log likelihood plus $\lambda\|\beta\|^2/2$; the intercept is unpenalised.
The conditional signed markout model minimises squared error with the same ridge
convention. It predicts $E[\eta(m_{T+h}-m_{\mathrm{obs}})\mid\text{fill},x]$ in ticks,
where $T$ is the first eligible fill time and $m_{\mathrm{obs}}$ is the frozen
submission-time observed midpoint. Thus observed entry edge plus this forecast equals
expected value at the future mark relative to the actual fill price. Using the fill-time
midpoint here would omit the decision-to-fill price move. Feature
scaling, coefficients, residual scale, label cutoff and ensemble members are saved.

The quoter enumerates integer price distances 0–4 and sizes 0–configured size on
each side. Size zero means withdrawal. It rejects crossed/post-only violations and
non-reducing actions beyond the soft limit. Within the assumed model it maximises

$$E\left[\sum_{s\in\{-1,1\}} I_s n_s
\{s(m-p_s)+\widehat{a}_s-f-c_s-w u_s\}
-\frac{\gamma\sigma^2h_I}{2}\{(q+I_b n_b-I_a n_a)^2-q^2\}\right].$$

Here $I_s$ is a Bernoulli block fill, $n_s$ is size, $\widehat a_s$ is signed
conditional markout, $u_s$ is markout ensemble disagreement and $f$ is fee in ticks
(`maker_fee_cents/tick_cents`). The sides are assumed independent. Consequently the
cross term $+\gamma\sigma^2h_I\,p_bp_a n_b n_a$ must be added to the sum of separate
side values. Omitting it overstates quadratic inventory cost when both sides fill.
This approximation does not model the full partial-fill joint distribution.
Arrival eligibility is $h=0.02$ seconds from submission; the target mark is $h$
after the eligible fill (up to 0.04 seconds from submission). The separate quadratic
inventory horizon is $h_I=0.2$ seconds. The soft-limit heuristic below still uses $h$.
Neither horizon is estimated from real inventory holding times.

The effective penalty increases with current utilisation. Adaptive limits use

$$Q_{\rm soft}=\max\left(1,\min\left(Q_{\rm hard},
\left\lfloor\frac{B}{2.33\sqrt{\max(\sigma^2,1)h}+1}\right\rfloor\right)\right).$$

$B$ is a declared tick-risk budget. The number 2.33 is a Gaussian reference
multiplier, not a valid tail quantile for the jump generator. This is a transparent
risk heuristic, not a probabilistic guarantee. Existing excess inventory may be
reduced after the limit shrinks. Latency protection subtracts
$c_s=0.5\sqrt{\sigma^2\widehat L}$ per unit, where $\widehat L$ is an observed
cancel-report round trip. It is a declared transport-risk allowance, not an exact
optimal stale-quote valuation.

For correlated quoting, the scalar risk position is $q_i+\rho\sum_{j\ne i}q_j$.
This is the marginal direction under equal variance/equicorrelation assumptions;
it is not an estimated general factor covariance. Portfolio constraints still act
on the complete outstanding-order box.

The tested intensity reference assumes independent count bins
$N_j\sim\mathrm{Poisson}(T_j A e^{-k\delta_j})$. Profiling $A$ gives

$$\widehat A(k)=\frac{\sum_jN_j}{\sum_jT_j e^{-k\delta_j}}.$$

A bounded one-dimensional likelihood search estimates $k$. Zero-fill bins retain
positive exposure; all-zero counts are rejected as unidentifiable. This reference
is separate from the logistic probe-policy fill model used in the programme.

## Queue keep/replace value

With $a$ units ahead, size $v$, and $N\sim\mathrm{Poisson}(\lambda h)$ unit-volume
consumption, expected fill is

$$E[\min(v,(N-a)^+)]=\sum_{j=1}^{v}P(N\ge a+j).$$

The implementation evaluates Poisson survival probabilities through the regularised
gamma identity; tests compare an explicit probability sum. Approximate queue value
is expected fill times edge, minus supplied inventory cost and
$v(1-e^{-\nu L})$ harmful-move cost during cancellation. Keep and replace values use
their different ahead volumes. Actual execution remains FIFO and finite, regardless
of this estimator. Same-price trade prints reduce estimated ahead volume; uncertain
cancellations do not magically reveal exact rank. In v0.3 the queue comparison
also prices the quadratic increment using both capped-fill moments. If $Y$ is
the capped queue fill, $E[Y^2]=\sum_{j=1}^v(2j-1)P(N\ge a+j)$, so the inventory
cost is $\kappa(2q\eta E[Y]+E[Y^2])/2$. Tests compare an explicit Poisson sum.
The delivered-volume rate is clock-decayed: $\widehat\lambda(t)=\sum_{t_j\le t}
v_j\exp(-(t-t_j)/\tau)/\tau$, with $\tau=0.05$ seconds. This is a causal
rate estimate, not the hidden arrival intensity; it assumes zero volume before start.

## Integer hedging and shared allocation

`choose_hedge` enumerates bounded integer changes $u$ to current hedge $H$:

$$\min_u\ c|u|+\frac{\lambda}{2}
\{\sigma_H^2(H+u)^2+2q(H+u)\sigma_{SH}\}.$$

The omitted $q^2\sigma_S^2$ term is constant in $u$. At zero costs and without
integer/bound effects, $H+u=-q\sigma_{SH}/\sigma_H^2$. The trading experiment uses a
training-only covariance ratio and actual B-book executions; spreads, fees and
unfilled residuals remain in the account. Current reference forecasts use price
changes in ticks; convert units before applying the API to different instruments.

For pending fill bounds $l_i\le x_i\le u_i$ and loadings $F_{if}$, the exact maximum
absolute linear factor exposure is

$$\max\left(\left|\sum_i\min(l_iF_{if},u_iF_{if})\right|,
\left|\sum_i\max(l_iF_{if},u_iF_{if})\right|\right).$$

This is tested against every box corner. Gross exposure uses
$\sum_i\max(|l_i|,|u_i|)$. No cancellation request releases an outstanding bound.
The allocator enumerates joint action menus (at most 100,000 combinations), rejects
capital/factor/gross/hedge-capacity violations, and maximises

$$\sum_s p_s\Pi_s(a)-\lambda\operatorname{ES}_\alpha(-\Pi(a)),\qquad
\operatorname{ES}_\alpha(L)=\min_z\left[z+
\frac{1}{1-\alpha}\sum_s p_s(L_s-z)^+\right].$$

It checks scenario loss values as candidate $z$; a piecewise-linear convex objective
has a minimum at such a value. P&L is additive under the supplied scenario model,
then selected orders must clear the shared exchange. The reference coordinator
uses 24 Gaussian factor vectors, their negatives, signed idiosyncratic basis shocks,
two common extreme shocks, and conservative incremental two-sided fill boxes;
its scenarios are an explicit assumption, not calibrated ES forecasts.

Synthetic futures initial margin reserves the worst absolute outstanding quantity
per instrument times a configured per-unit amount. Maintenance compares delivered
equity with actual delivered positions times margin and a maintenance fraction.
A breach stops quoting and schedules executable delayed exits. No guaranteed
bankruptcy prevention, exchange margin methodology or cross-margin offset is claimed.

## The exploratory estimators

R01 standardises exit-episode states and uses nearest-neighbour observations.
Noncompleted exits count as failures; completed exits after the query horizon also
count as failures. A Wilson upper interval summarises binomial failure uncertainty,
while empirical ES uses declared upper loss bounds for censored records. Sampling
intervals do not cover misspecification. The controlled dataset caps its loss
horizon and noise so the admission-time upper bound is known without future labels.

R04 fits an exponential proportional hazard $\lambda(x)=e^{\beta_0+z^\top\beta}$.
For observed duration $t$ and event indicator $d$, the negative log likelihood is
$t\lambda-d\log\lambda$, plus ridge on slopes. Log hazards are explicitly clipped
to $[-30,30]$ in fitting/prediction for numerical bounds. Recovery probability by
$h$ is $1-e^{-\lambda h}$. Conditional noninformative censoring and exponential
hazards are model assumptions; Brier score and matched resumption errors are
calibration outcomes, not trading money.

R05 solves backward on finite inventory $q$, remaining hedge capacity $k$ and
observable flow regime $r$:

$$V_t(q,k,r)=\max_{u,b,a}E\left[
-c|u|+s\,A-\phi(q+u+A\epsilon)^2+
V_{t+1}(q+u+A\epsilon,\min(K,k-|u|+B),r')\right].$$

Hedge $u$ is chosen before the signed customer opportunity $\epsilon$; $A$ is the
chosen bid/ask activation for that sign. $B$ is a Bernoulli replenishment with
probability 0.2; regime persistence is 0.85. Bounds require feasible inventory and
$|u|\le\min(k,Q)$. Terminal value is $-c_T|q|$. The full transition expectation is enumerated;
Monte Carlo policy evaluation independently agrees with its initial Bellman value.
Reported scores are spread reward minus hedge cost, running risk and terminal exit
cost, hence **risk-adjusted utility**, not cash P&L.

R02 changes stress dependence while holding empirical factor marginals fixed. R03
uses four bootstrap disagreement families for edge penalties, size, quote lifetime
and hedge-related inventory limits.
These are falsifiable controls; no statistical result here establishes originality.


## Independent economic baseline

The oracle in `economics.py` uses a different, deliberately tractable environment.
At each of $n$ opportunities a customer arrives with probability $p$ and buys or
sells one unit with equal probability. Our bid/ask are $m-d,m+d$. Just before an
informed execution, the reference moves $a$ ticks in the customer's direction.
Old inventory has zero expected holding gain because the next sign is independent.
Each new fill therefore earns $d-a-f_m$ in expected cents when a tick is one cent.
At the end, we cancel quotes and flatten against finite external liquidity at
$m\pm d$, paying taker fee $f_t$ per unit. Then

$$E[\Pi_n]=(d-a-f_m)np-(d+f_t)E|q_n|.$$

We compute the lazy random-walk distribution exactly:

$$P_{t+1}(q)=(1-p)P_t(q)+\tfrac p2P_t(q-1)+\tfrac p2P_t(q+1),\quad P_0(0)=1.$$

Pathwise for $a=0$, $\Pi_n=(d-f_m)N-(d+f_t)|q_n|$. Tests compare this identity
with actual exchange fills and independently verify expected gain, adverse-flow
loss and fee-induced loss. The oracle proves those model mechanics, not the
profitability of a realistic market. The full event simulator is checked separately.

## Friction attribution

The audit evaluates all $2^5$ combinations of informed customer flow, transport,
taker fees, aggressive background liquidity and terminal liquidation, on the same
paired seeds. For each factor $i$, exact Shapley contribution is

$$\phi_i=\sum_{S\subseteq N\setminus\{i\}}
\frac{|S|!(|N|-|S|-1)!}{|N|!}[v(S\cup\{i\})-v(S)].$$

This averages over every interaction ordering; $\sum_i\phi_i=v(N)-v(\varnothing)$
is asserted per seed. Paired bootstrap intervals use whole episodes. A contribution
is relative to this finite counterfactual world and parameter setting, not a
universal attribution of market-maker profits. No-exit cells carry marked residuals;
the exit factor compares an executable unwind with holding them. Structural cases
separately vary quote competitiveness, atomic snapshots, own-book features, volatility
and valuation. Their combination emulates old assumptions, not an exact replay of v0.2.

## Four forecast families and executable research

All families use frozen training-only scaling and whole-session bootstrap ensembles.
Fill is logistic; conditional markout is ridge regression; latency predicts
$\log(1+L_{\mathrm{ms}})$; conditional hedge cost predicts actual filled VWAP
crossing cost plus fees in ticks. Failed hedge attempts never become zero-cost labels.
Normalised latency/hedge disagreement is ensemble standard deviation divided by
training residual RMS (floor $10^{-3}$). Uniform R03 converts these plus fill error
to one tick-scaled edge penalty. Typed R03 keeps price error in edge, caps size by
fill error, limits inventory by hedge error and shortens lifetime by latency error.
These mappings are explicit heuristics, not an optimal uncertainty decomposition.
Hedge-error inputs project a hypothetical opposite-side crossing ten ticks beyond
the touch with no resting queue. Actual hedge decisions use their own delivered book.

The integer hedge objective uses covariance rates times a separate 0.5-second risk
horizon. Rates are estimated from non-overlapping training returns, normally 100 ms,
then scaled to seconds with a small positive diagonal ridge. E05 starts with a
carried A position to test active hedges. Unit probe costs used at sizes up to three
are an approximation; actual execution still pays finite-depth VWAP and all fees.

Executable R01's nearest-neighbour states include the worst pending inventory bound,
depth, spread, observed volatility, book age, cancel-delay estimate and pending size.
Unfinished exit labels use a conservative bound from the declared positive bounded
price universe; this pessimism can reject useful activity. R04 detects depth below
55% of its historical EWMA or spread above twice its EWMA, freezes pre-shock levels,
and requires three observations at depth >=80% and spread <=120% to label recovery.
During an active episode it fits the hazard on observed intervals with only the
last interval marked as an event. Fixed cooldown is 20 ms; learned resumption uses
predicted 20 ms recovery probability with a 0.5 admission threshold. A positive
single-unit quote remains tradable above that threshold. Shutdown right-censors
active episodes before late reports drain.

Executable R05 applies the first-stage finite-state policy repeatedly to delivered
net inventory, observed flow sign and free hedge units. The broker separately tracks
actual capacity; delayed ordered reports reconcile fills and credits. Pending orders
reserve units and both extremes of net inventory until terminal status. It is an
approximate mapping of a synchronous Markov policy to an asynchronous exchange.
Its actual account P&L is reported separately from the exact DP's utility score.


The full simulator's competitive baseline differs deliberately from the tractable
oracle: its quote centre is $m_{\mathrm{external}}-0.15q$ and its half-spread is
$\max(1,d)$, with bid rounded down and ask rounded up. This mild inventory skew
is a transparent heuristic. The independent random-walk oracle has no skew and its
closed-form expectation must not be assigned to the richer baseline unchanged.

# Version 0.4: fundamentals extensions

## Financing and economic profit

For an event interval \(\Delta t\) in seconds, borrow expense is
\(r_b N_{\mathrm{short}}\Delta t/31557600\). Funding applies to the specified
cash loan or synthetic futures collateral; cash yield applies to positive posted
cash. Operating expense is a declared cents/second input. Rational accrual
is posted cumulatively in whole cents. Remaining signed expense/income is retained
as an economic accrual rather than discarded per interval.

Posted P&L reconciles as holding gains plus execution edge minus fees, net financing
expense and within-block impact expense. Economic P&L also subtracts unposted net
accrual and capital opportunity cost. Only posted cash flows change the ledger.

Quantity hedge covariance is money-valued:
\(C_{ij}=\operatorname{Cov}(\Delta P_i v_i,\Delta P_j v_j)/\Delta t\),
where \(v_i\) is cents per price tick. The minimum-variance quantity ratio is
\(C_{AB}/C_{BB}\). Raw index-point covariance is insufficient for different tick values.

## Impact and the within-block term

The specified reference response is
\(S_t=S_t^0+\gamma X_t+Y_t\), with
\(dY_t=-\rho Y_t\,dt+\eta\,dX_t\). A signed block \(u\) sees its existing impact
plus half its new linear impact. Its additional within-block cost is

$$
c_{\mathrm{block}}(u)=\tfrac12(\gamma+\eta)u^2.
$$

The book already includes earlier response; adding it again as a fee would double
count it. Only the new block adjustment is debited, rounded up in cents.
Our passive side is not charged as an aggressive hedge.

For a zero-net round trip in the controlled kernel, the permanent contribution
vanishes; the transient term is
\(\frac{\eta}{2}\sum_{ij}u_i u_j e^{-\rho|t_i-t_j|}\ge0\).
The exponential kernel is positive semidefinite. Tests check independent signed
round trips and exact decay. This concerns the kernel, not every full exchange
agent interaction or empirical market impact.

The local joint controller evaluates four independent bid/ask fill outcomes and
an integer hedge grid. It includes crossing, fees, block impact and covariance-based
inventory risk. Its optimum is relative to that finite local problem. Actual
delayed fills still pass through common reservations and exchange execution.

## Option prices, Greeks and exercise

For continuous dividend yield \(q\), rate \(r\), volatility \(\sigma\), remaining
years \(\tau\), spot \(S\) and strike \(K\),

$$
d_1=\frac{\log(S/K)+(r-q+\sigma^2/2)\tau}{\sigma\sqrt{\tau}},\qquad
d_2=d_1-\sigma\sqrt{\tau},
$$
$$
C=Se^{-q\tau}\Phi(d_1)-Ke^{-r\tau}\Phi(d_2),\qquad
C-P=Se^{-q\tau}-Ke^{-r\tau}.
$$

Zero time/volatility avoid division by zero. Delta, gamma, vega, theta, rho, vanna
and charm have independent finite-difference checks. Expiry uses exact payoff
flows. A short physical call receives the opposite stock/strike transfer from a
long call; puts reverse the stock direction. Fractional settlement cents are
retained exactly in the analytical ledger rather than silently rounded.

American valuation uses a CRR tree:
\(u=e^{\sigma\sqrt{\Delta t}}\), \(d=1/u\),
\(p=(e^{(r-q)\Delta t}-d)/(u-d)\).
Value at each node is the larger of exercise and discounted continuation.
Invalid probabilities require a finer tree. Zero volatility uses a deterministic
exercise grid.

Observed per-unit Greek vectors and independent pending buy/sell quantities form
a rectangular exposure set. Each Greek's lower/upper endpoint adds the negative/
positive pending contributions. The larger absolute endpoint is checked against
its cap. Independent corner enumeration tests this bound. It is a pretrade
sensitivity bound, not a pathwise guarantee under jumps or changing volatility.

## Objective-matched learning and numerical consistency

The small quote MDP uses unit Bernoulli fills, explicit per-fill costs, inventory
bounds, running quadratic penalty and a terminal penalty. Backward dynamic
programming solves that model. Tabular Q learning queries the same training
model in backward time stages; learned-policy value and regret are then evaluated
exactly under that MDP. These utility units are not exchange account profit.

Inference diagnostics compare quote choices, their best/runner-up value gap,
messages, fills and P&L. Float32 is used in each head's actual arithmetic.
A threshold example demonstrates that close predictions can produce different
actions. Separate processes set BLAS threads before NumPy import. These bounded
checks do not certify every hardware/kernel/layout.

For options diagnostics, model Greeks and actual pre-world positions give

$$
G=100\left[
(q_U+\sum_i n_iM_i\Delta_i)\Delta S
+\frac12\sum_i n_iM_i\Gamma_i(\Delta S)^2
+\sum_i n_iM_i\nu_i\Delta\sigma
+\sum_i n_iM_i\Theta_i\Delta t
+\sum_i n_iM_i\mathrm{Vanna}_i\Delta S\Delta\sigma
+\sum_i n_iM_i\mathrm{Charm}_i\Delta S\Delta t
\right].
$$

The factor 100 converts dollars into ledger cents. Time is years. Rate is constant
in the cohort, so rho P&L is zero even though rho sensitivity is available.
The reported residual is exact holding P&L minus these Taylor terms. It includes
settlement, discrete book marks, intervening fills, higher-order terms and jumps.
Sampled actual Greek exposures are diagnostic output for every policy; they are
never fed back to the strategy's delivered-state risk checks.

## A fixed correlation root

For the equicorrelation matrix $C=(1-\rho)I+\rho\mathbf1\mathbf1^T$, let
$P=\mathbf1\mathbf1^T/n$. Its unique symmetric positive-semidefinite root is

$$C^{1/2}=\sqrt{1-\rho}(I-P)+\sqrt{1+(n-1)\rho}P.$$

This covers both singular correlation boundaries. Independent mean-zero unit-variance
noise transformed by this root has covariance $C$. It fixes the orientation of
seeded shocks and finite portfolio scenarios. A numerical eigensolver may choose
different bases inside the repeated-eigenvalue subspace, even for the same matrix.
Those bases have equal covariance but different seeded paths. For independent
Student-t inputs, rotation can also change higher joint moments, so the fixed root
is part of the stated generator model. Historical paths require historical source.
Analytical common/contrast-mode and exhaustive Rademacher-noise oracles check the
root without calling the eigensolver under test.

## Empirical assessment (v0.5)

These models are separate from the synthetic exchange's price and fill laws.
Let an observed Add complete at capture time $t$, with order side $s\in\{-1,1\}$,
price $p$, midpoint $m$, FIFO quantity ahead $A$, and touch imbalance $I$.
The seven inputs are

$$x_t=(I_t,\;a_t-b_t,\;s,\;s(m_t-p),\;\log(1+A_t),\;\sqrt{v_t},\;0).$$

The last input is zero because every landmark is a new post-event observation.
The variance-rate proxy updates causally using $\Delta t$ in seconds:

$$w=1-e^{-\Delta t/0.05},\qquad
v_t=(1-w)v_{t-1}+w\frac{(m_t-m_{t-1})^2}{\Delta t}.$$

A logistic model estimates any reported execution by $t+H$, with $H=100$ ms.
Observed cancellations and repricing remain part of that participant's outcome.
After the first execution at $\tau\le t+H$, the conditional markout label matures
at $\tau+H$ and equals $s(m_{\tau+H}-p_\tau)$. Right-censored labels are not zeroes.
Marks are as of the deadline, rather than a later event's future move. An
unconditional ridge head separately estimates $m_{t+1s}-m_t$ on the clock grid.
Training includes only labels with end strictly less than the training cutoff.
Standardization and constant-reference means use training data alone.

For depth state $b$ and message class $k$, the fitted rate is

$$\widehat\lambda_{bk}=\frac{N_{bk}+\tau_0\bar\lambda_k}{T_b+\tau_0},
\qquad \bar\lambda_k=\frac{\sum_bN_{bk}}{\sum_bT_b},\quad\tau_0=1\text{ second}.$$

$T_b$ measures observed time in the pre-event state, split exactly at fold
boundaries. F-associated Cancel quantity is excluded from independent cancellation
counts. Exponential waits use the current state's total fitted rate. Generated
cancellations use uniform visible identities; no conditional independence,
priority distribution or agent-impact realism follows from fitting these rates.

For a replay quote centre with forecast weight $\eta\in\{0,.5,1\}$,

$$c_t=m_t+\eta\operatorname{clip}(m_g+\widehat r_g-m_t,-2,2)
       -0.15q_t^{\rm observed},$$

where $g$ is the latest available clock forecast, still within its horizon.
Bid and ask are $\lfloor c_t-1\rfloor$ and $\lceil c_t+1\rceil$. Forecasts before
the fitted model's cutoff are never made available. This is a fixed research
benchmark, not an optimal-control or calibrated spread formula.

For actual replay fills $(s_i,p_i,u_i)$, monetary tick value $K$, and final mark
$m_T$, the independent futures-account oracle is

$$\Pi_T=K\sum_i s_i u_i(m_T-p_i)-\sum_i f_i.$$

The implementation checks this against its futures variation account. Splitting
$m_T-p_i=(m_{t_i}-p_i)+(m_T-m_{t_i})$ gives execution edge plus holding P&L minus
fees exactly. Adverse selection is diagnosed through these moves, not charged
again. Open $q_T$ is marked and explicitly retained, so $\Pi_T$ is not a realised
liquidation return. Fixed-fill fee sensitivity is $\Pi_T(f)=G_T-f\sum_i u_i$;
it does not predict policy changes under different fees.

Delayed risk uses observed position plus every locally unresolved buy/sell
quantity. A pending cancel cannot reduce those bounds. Margin admission also
reserves adverse pending execution loss at the current delivered mark, including
fees. This is a current-mark admission check, not a bound on future jump losses.

One-dimensional Wasserstein distances compare individual clock distributions.
Their units differ (ticks, contracts, imbalance), so no summed score or percentage
realism is defined. Comparing validation/test distance provides drift context,
not an acceptance threshold learned from the test set. Independent analytical,
FIFO-priority, maturity, cancellation-race and signed-trade tests accompany the
[empirical implementation](empirical.md).

## Loss-model/control revision (v0.6)

The 100 ms unconditional head uses ridge with penalty 10 on standardized inputs
$(I,I^3,I\Delta,D_5,\log(1+Q_5),\Delta)$, where $D_5$ is signed five-level depth
imbalance. Shrinkage $w\in\{0,.25,.5,1\}$ minimizes calibration MSE after fitting
only fully matured earlier labels. Zero is a valid, first tie-breaking forecast.
No observed-order execution head is substituted for unconditional price movement.

The touch-aware quote centre is $c=m+\alpha-\gamma q^{observed}$, with microprice
contribution $I\Delta/2$ and/or an expiring clipped short-horizon forecast. New
bid/ask prices are $\min(a-1,\lfloor c-\Delta/2\rfloor)$ and
$\max(b+1,\lceil c+\Delta/2\rceil)$ in integer ticks. The inventory term is the
marginal reservation shift associated with a quadratic inventory preference;
it is a declared control coefficient, not a fitted theorem about future risk.
Clipping preserves post-only intent. Actual arrival still uses the shared reject,
queue, cancellation, report, accounting and risk machinery.

For validation hour-attributed marked changes $P_h$, the fixed objective is
$S=\operatorname{mean}(P_h)-\operatorname{sd}_{population}(P_h)-0.1DD$.
Activity constraints require at least ten validation fills and 25% of the menu's
maximum quoted unit-time within each fill scenario. The primary common policy
maximizes $\min_{scenario} S$. No test result enters fitting, shrinkage or policy
selection. This is a risk preference over one inspected date, not a confidence
bound or an institutional return objective.

Clock-timestamp forecasts are available at $t+1$ ns, after equal-timestamp
market groups, and expire at $t+H$. Their availability-based TTL is $H-1$ ns.
This prevents using a later atomic group at the same timestamp as an earlier
decision. Legacy rows remain frozen comparators; new controls obey this guard.
