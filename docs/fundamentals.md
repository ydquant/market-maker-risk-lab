# Market Maker Fundamentals: implementation guide

The project studies pricing, execution and balance-sheet risk together. A profitable
quote needs compensation for the executions it actually receives and the resulting
exposure. A narrow displayed spread is not a profit estimate.

Version 0.4 adds executable synthetic versions of the mechanisms identified in the
fundamentals discussion. Public papers are research sources, not claimed replications.
Synthetic order flow is not calibrated to ES/NQ. Different market-making businesses
also need their own contract and venue rules.

## What to run

```bash
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --steps 1000 --output artifacts/baseline
uv run mmrl frontier --steps 500 --episodes 20 --output artifacts/frontier.json.gz
uv run python scripts/summarize_frontier.py artifacts/frontier.json.gz --output artifacts/frontier.md
uv run mmrl options --steps 120 --output artifacts/options
uv run mmrl dashboard --run artifacts/options --output artifacts/options.html
```

The full cloud workflow runs all original studies, the fundamentals programme and
the economic audit in separate GitHub Actions jobs. Compressed complete cohorts,
summaries, figures and exact replay examples become downloadable artifacts.
Normal CI checks both Python versions, the notebook and distribution.

## Coverage of the discussion

| Topic | Executable implementation | Evidence / boundary |
|---|---|---|
| Revenue and loss attribution | Holding gains, maker/hedge/exit edge, fees and financing; separate economic profit | Exact reconciliation; no second adverse-selection charge |
| Fair value and inventory | Delivered-state trend, neutral quotes, targets and aggressive directional reference | F03; exposure matching selected on training and checked on evaluation |
| Queues and allocation | FIFO and integer pro-rata with price priority and deterministic remainders | Finite-volume oracles; Poisson queue-value policy requires FIFO |
| Latency and stale quotes | Separate clocks, stale-feed guards and delayed cancellation | Gateway/feed outages retain order liability until reports resolve |
| News | Public calendar, hidden realised jump, widening, smaller size and risk-reducing hedges | N01; no universal pre-news flattening rule |
| Cross-instrument hedging | Real second-book trades, multipliers, basis outcomes, crossing and block-impact cost | E05 and F07; quantity beta uses money-valued covariance |
| Internal netting | Shared account, portfolio coordination, consolidated hedge execution | P01–P04; internal transfers are not external profit |
| Capital and financing | Borrow/funding accrual, cash yield, operating expense and capital opportunity cost | F05; explicit one-year accounting reference alongside short sessions |
| Quoting obligations | Eligible-time two-sided service, exemptions and breach flags | Limits are never bypassed to manufacture compliance |
| Market response | Finite depletion plus specified permanent/transient response | F01 visible/blind injections; specified impact is not empirical realism |
| Responsive competition | Noisy competitor valuation with optional maker-quote belief updates | F06 four-cell disclosure comparison; not an equilibrium |
| Alternative generators | Diffusion, queue-conditioned Poisson price events and signed self-excitation | F09 full transfer matrix; parameters remain assumptions |
| Options | Multi-strike/two-maturity calls/puts, Greeks, shared execution and hedges | F08 European cash-settled cohort; no independent fake fill stream |
| Exercise and assignment | American CRR valuation and explicit cash/physical exercise flows | Separate parity, tree, multiplier and opposite-party cash-flow tests |
| Nonlinear risk | Pending delta/gamma/vega boxes, hedge costs and correlated inventory challenges | Sensitivities can change after admission; no jump-loss guarantee |
| Risk-sensitive learning | Training-only tail-aware hedge selection and finite-MDP tabular Q learning | Exact controlled optimum/regret; not deep-RL production trading |
| Numerical reproducibility | Frozen models, batch/scalar/permuted/float32 inference, margins and paths | Fresh one/two-thread CPU comparison; no universal GPU guarantee |
| Operational controls | Halts, emergency cancellation, solvency, stale feeds and reconciliation | Outstanding orders still resolve through exchange timing |
| Evaluation | Several-horizon markouts, conditional diagnostics, tails, inventory/capital-time and service | Whole-episode intervals; short episodes are not daily forecasts |

## Economic interpretation

For each account, posted cash P&L is

\[
\Pi = H + E - F - C_{\mathrm{finance}} - C_{\mathrm{impact}}.
\]

Here \(H\) is inventory revaluation, \(E\) execution edge and \(F\) actual trading
fees. Net financing expense can be negative when posted cash interest exceeds
expenses. Economic profit additionally subtracts unposted net accrual and the
declared capital opportunity cost. Opportunity cost is not also debited from cash.

Funding, borrow and cash-yield rates are annual ACT/365.25 assumptions. Accrual
retains rational fractional cents; cumulative whole-cent postings avoid losing
small charges at every event. Fees remain per execution unit. Costs accrue over
the declared market/exit horizon; report-only runoff beyond it does not extend
the financial study indefinitely. An open residual remains marked and censored.

Capital-time measures gross marked inventory for cash instruments or fixed
collateral for futures. It is not regulatory capital or idle firm-wide funding.
Pending orders also constrain admission through the risk book. Quoting service
measures actual exchange orders, not intent messages.

## Direction is a separate decision

A better estimate of fair value can move quotes without requiring persistent
directional exposure. A target inventory changes the exposure the maker prefers
to retain. The directional reference trades aggressively toward a target using
the same delivered observations, capital and costs.

F03 chooses that reference's target on training exposure. Evaluation can still be
unmatched. In that case the project reports the mismatch rather than calling an
unequal-exposure result a liquidity-provision improvement.

## Options units and contract boundaries

A contract with multiplier 100 and delta 0.50 has about 50 shares of delta.
Selling it creates about minus 50 shares of immediate exposure. One underlying
unit in the example is one share, not one option contract.

Black–Scholes inputs use dollars, calendar years, annual volatility and continuous
rates. Vega and rho are per 1.0 change in volatility/rate; multiply by 0.01 for a
one-percentage-point change. Theta and charm are calendar-time derivatives per year.
The exchange uses premium cents as price ticks, with the option multiplier as the
monetary tick value.

The example uses common volatility across strikes at each instant. It does not fit
empirical skew or assert that an arbitrary strike-dependent volatility function
is arbitrage-free. Greek risk uses delivered spot and a declared nominal volatility.
Actual option values may use a different simulated volatility.

The executable cohort uses two European maturities, cash settlement and finite
continued-market unwind. Expiry cancels quotes and rejects late arrivals before
terminal liquidation; settlement reaches the strategy through ordered reports. The American
tree and explicit exercise/assignment operation are reusable, independently tested
building blocks. Automatic optimal early exercise by strategic counterparties,
venue-specific delivery, dividends, stock lending and production margin are not
represented by the European cohort.

## Business and employee goals

The shared objective is sustainable net return for the risks and capital used.
Researchers should explain a mechanism, compare a strong baseline, preserve losing
runs and show when a result fails. Traders should connect prices, size, inventory
and hedges. Engineers should preserve decisions through timing, numeric layouts
and recovery. Risk work aggregates pending as well as filled exposure.

Exchange making, OTC dealing, ETF basket creation, FX credit networks, bond financing
and on-chain pools have different mechanics. This is an exchange research laboratory,
not each of those businesses. Sharing a hedge account does not implement ETF
creation/redemption, and a short-borrow rate does not model a stock locate/default.

Primary reading and its limitations are in the [research map](research_frontier.md).
The [mathematics](mathematics.md) describes the actual objectives; the
[status matrix](status.md) separates implementation from empirical evidence.

Options comparisons also separate sampled directional/volatility exposures from
net account returns. Greek P&L is a Taylor diagnostic, not a second accounting
ledger: delta, gamma, vega, theta and cross terms are reported with a residual that
contains higher-order moves, jumps, timing, settlement and book-price quantisation.
A better tail statistic accompanied by a directional tilt must be interpreted
with those exposures. This does not turn a single synthetic cohort into an
empirical hedge-performance claim.
