# Mathematical conventions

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
convention. It predicts $E[\eta(m_{t+h}-m_t)\mid\text{fill},x]$ in ticks. Feature
scaling, coefficients, residual scale, label cutoff and ensemble members are saved.

The quoter enumerates integer price distances 0–4 and sizes 0–configured size on
each side. Size zero means withdrawal. It rejects crossed/post-only violations and
non-reducing actions beyond the soft limit. Within the assumed model it maximises

$$E\left[\sum_{s\in\{-1,1\}} I_s n_s
\{s(m-p_s)+\widehat{a}_s-f-c_s-w u_s\}
-\frac{\gamma\sigma^2h}{2}\{(q+I_b n_b-I_a n_a)^2-q^2\}\right].$$

Here $I_s$ is a Bernoulli block fill, $n_s$ is size, $\widehat a_s$ is signed
conditional markout, $u_s$ is markout ensemble disagreement and $f$ is fee in ticks
(`maker_fee_cents/tick_cents`). The sides are assumed independent. Consequently the
cross term $+\gamma\sigma^2h\,p_bp_a n_b n_a$ must be added to the sum of separate
side values. Omitting it overstates quadratic inventory cost when both sides fill.
This approximation does not model the full partial-fill joint distribution.

The effective penalty increases with current utilisation. Adaptive limits use

$$Q_{\rm soft}=\max\left(1,\min\left(Q_{\rm hard},
\left\lfloor\frac{B}{2.33\sqrt{\max(\sigma^2,1)h}+1}\right\rfloor\right)\right).$$

$B$ is a declared tick-risk budget. The number 2.33 is a Gaussian reference
multiplier, not a valid tail quantile for the jump generator. This is a transparent
risk heuristic, not a probabilistic guarantee. Existing excess inventory may be
reduced after the limit shrinks. Latency protection subtracts
$c_s=0.5\sqrt{\sigma^2\widehat L}$ per unit, where $\widehat L$ is an observed
cancel-report round trip. It is conservative transport-risk allowance, not an exact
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
cancellations do not magically reveal exact rank. The current simulator supplies
zero extra inventory cost and a declared hazard to this queue comparison; the main
quote action still prices inventory risk.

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
uses nine common-factor shocks and conservative incremental two-sided fill boxes;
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
uses separate bootstrap price/fill disagreements for edge penalties and size limits.
These are falsifiable controls; no statistical result here establishes originality.
