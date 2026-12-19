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
The demonstration has one cent per tick; its variance rate is per second and it
uses a fixed rolling 0.05-second horizon. This is not a calibrated finite-day optimum.

The inventory HJB is a separate expected-P&L model with quadratic running and
terminal penalties. It uses a finite inventory grid, unit-size fills and a finite
quote-distance grid. The backward step is

$$\theta_n(q)=\theta_{n+1}(q)+\Delta t\left[q\mu-\phi q^2+H_b+H_a\right].$$

The Hamiltonians use conditional Poisson fill rates times spread edge, fees and
the next-state value difference. At an inventory boundary the prohibited side has
zero intensity. The provided finite quote grid requires quoting on each permitted
side; a voluntary no-quote action is not yet included. The solver rejects a time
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
liquidity risk. The full constrained portfolio allocator remains planned.

## Evaluation

Expected shortfall integrates the worst fraction of empirical losses. A fractional
boundary observation is weighted, rather than rounding the tail sample size up.
Paired intervals resample complete synthetic sessions. These sessions are too short
and stylised to estimate live daily Sharpe or establish tail safety.

Tests verify formula limits, signs, accounting conservation, covariance increments,
queue-volume bounds, label purging and invariance under variation settlement.
See the [blueprint](blueprint.md) for derivations, research extensions and sources.
