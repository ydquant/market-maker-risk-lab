# Market Maker Risk Lab

[![Tests](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml)

How much market-maker risk can we remove, and what does that protection cost in
profit and liquidity supplied?

A personal quantitative research project by Youp Duvekot. It combines an auditable
exchange, fitted quoting models, shared portfolio risk, fifteen original studies
and ten fundamentals protocols. It is independent of the community strategy project.

**Version 0.7 adds execution-conditioned models:** side-aligned book features,
two training designs, quote-value controls and a frozen comparison against four
references. All 36 development candidates are retained. The selected controller
is evaluated over 1,000 sessions in each of four fixed regimes. The
[execution-value guide](docs/execution_value.md) explains the targets, selection,
acceptance gates and the limits of synthetic versus historical evidence. The new
candidate passes against the older fitted model in every registered synthetic
regime; full promotion and empirical ES improvement remain rejected.

**Version 0.6 audits the two ES losses:** price-event attribution, short-horizon
book forecasting, faster and inventory-aware quote controls, and a fixed
validation comparison under unchanged market and execution assumptions. The
[loss investigation](docs/loss_improvement.md) records what improved and what failed.
Price prediction improves slightly; a better trading policy is **not validated**.
All candidates and negative results are retained.

**Version 0.5 adds a real-feed assessment:** exact MBO reconstruction, chronological
observed-order fill/markout and unconditional return models, a fitted event-rate
generator, held-out fidelity diagnostics, costed historical quoting scenarios,
own-report validation and measured local performance. Start with the
[empirical guide](docs/empirical.md). The public sample is one ES contract on one
date; live execution and institutional parity remain unestablished.

**Version 0.4 extends the economics baseline:** a competitive baseline, an independent
analytical profit oracle and a complete simulator-friction audit. Six experiments,
four portfolio studies and five exploratory research ideas run on the same exchange.
Exit, recovery and future-capacity controls now affect executable orders. All four
price/fill/latency/hedge forecast families are fitted on separate training episodes.

The [fundamentals guide](docs/fundamentals.md) covers the new directional/news
policies, continued-market exits, financing, responsive competitors, market impact
and shared-account options. Nine frontier protocols and the scheduled-news study
now have runnable synthetic models. A full GitHub cloud workflow retains their
complete evidence as artifacts before release publication.

The original study programmes use synthetic data. The empirical path uses
explicitly identified real or fixture inputs. Neither synthetic profits nor
no-impact replay establishes a live edge or an invention unknown to practitioners.

## Run it

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --seed 42 --output artifacts/demo --plot
uv run mmrl dashboard --run artifacts/demo --output artifacts/replay.html
uv run mmrl demo --policy optimal --fit --seed 42 --output artifacts/fitted
uv run mmrl research --output artifacts/research.json
uv run mmrl frontier --steps 500 --episodes 20 --output artifacts/frontier.json.gz
uv run mmrl options --steps 120 --output artifacts/options
```

Python 3.12+ is required. No exchange account, API key or market-data subscription
is needed. The offline replay shows equity, inventory, delivered books and fills.
The [quick start](docs/quickstart.md) covers saved configurations, Python APIs,
full-cohort runs and exact replay from frozen models. A restartable
[walkthrough notebook](notebooks/Research_Walkthrough.ipynb) explains the economics,
loss attribution, controls and portfolio evidence.

## Version 0.7 frozen model comparison

The [complete comparison](studies/v07_validation.md) evaluates one frozen choice
from 36 development candidates, with 1,000 sessions per regime and five policies:
20,000 retained episodes. The market, queues, fees, transport and limits are fixed.
The approximate simultaneous intervals cover the full family of 20 comparisons.

The frozen candidate improves marked P&L over the original fitted model in all
four registered synthetic regimes, passing every declared check against that
reference and the original-probe linear reference. **Full promotion is rejected.**
It does not establish a positive gain over the competitive reference in ordinary,
stressed or thin conditions. Against the deployment-data linear reference, all
profit-gain bounds pass, but jump loss ES97.5 is 30.48 versus 29.20 cents: the
1.28-cent difference exceeds the predeclared one-cent allowance. That failed gate
is retained without changing its threshold.

All table values are cents per synthetic episode. This is the existing single-cash-
instrument scenario with a one-cent tick; it is not an ES contract or a live return.

| Regime | Frozen candidate | Competitive | Original fitted | Gain vs original, simultaneous interval |
|---|---:|---:|---:|---|
| ordinary | 34.609 | 34.392 | 23.320 | 11.289 [10.356, 12.217] |
| stressed | 41.566 | 41.959 | 32.806 | 8.759 [7.576, 9.953] |
| jump | 24.375 | 17.053 | 16.421 | 7.955 [6.386, 9.466] |
| thin | 51.029 | 50.920 | 47.639 | 3.389 [2.256, 4.497] |

![Complete frozen comparison](docs/figures/v07_validation.svg)

Error bars show approximate simultaneous intervals for the selected mean P&L;
the report separately lists every paired-gain interval.

The [historical ES diagnostic](studies/v07_conditional.md) still rejects an
empirical trading improvement. Its common validation choice loses USD 1,344.50
under trade-through and USD 2,636.75 under visible-queue assumptions. Observed-order
forecast metrics improve, but the selected quoting decisions do not. Profitable
unselected or low-activity alternatives remain in the report; none replaces the
selection after observing test results.

![All historical candidates](docs/figures/v07_conditional.svg)

The [run log](studies/v07_run_log.md) records **452 passing tests on Python 3.12
and 3.13, 97.23% branch-inclusive coverage**, all 136 compatibility cases and
installed-wheel replays matching every saved metric. The [models/portfolio](studies/v07_results.md),
[fundamentals](studies/v07_frontier.md), [economic audit](studies/v07_audit.md),
[legacy ES](studies/v07_empirical.md) and [earlier control comparison](studies/v07_improvement.md)
were all rerun. Earlier policies and source-tagged records stay available.

## Version 0.6 loss audit and model comparison

The [loss audit](docs/loss_improvement.md) separates pricing before the fill event,
the fill-event price move, subsequent inventory P&L and fees. Both original selected
policies still lose with fees removed. Negative post-fill markouts and inventory
losses explain why more executions alone do not solve the problem.

The [fixed comparison](studies/v06_improvement.md) tests six new controls alongside
three legacy policies with unchanged tape, matching rules, fees, transport and risk
limits. The 100 ms forecast improves test MSE by 1.53% against zero, but worsens
MAE. The common validation ranking selects a legacy policy that loses $969.50 and
$809.50 in the two test scenarios. All validation risk scores are negative;
**no new trading policy is promoted**. A profitable faster-refresh test ablation
was not selected on validation and is not presented as a verified winner.

![Fixed policy comparison](docs/figures/v06_improvement.svg)

The [run log](studies/v06_run_log.md) records **434 passing tests on Python 3.12
and 3.13, 97.12% branch-inclusive coverage**, all 136 compatibility cases and
installed-wheel replays. The [models and portfolio](studies/v06_results.md),
[fundamentals](studies/v06_frontier.md), [economic audit](studies/v06_audit.md)
and [legacy ES assessment](studies/v06_empirical.md) were all rerun. These are
reproductions and development diagnostics on inspected cohorts, not fresh holdouts.

## Version 0.5 empirical evidence

The [ES assessment](studies/v05_empirical.md) reconstructs 3,667,804 real records.
All 2,031,476 matched provider BBO records agree exactly; unmatched coverage is
reported separately. The observed-order fill head improves Brier score against
a training-prior reference. The return and conditional-markout heads underperform
their simple MAE references.

Both validation-selected historical quoting policies lose on the test window:
**$969.50** under trade-through and **$529.50** under visible-queue assumptions,
with marked residual positions. Execution edge, inventory gains/losses and fees
explain the outcomes. This receive-clock, no-impact replay does not establish
actual venue fills or live returns. One ES date and three short generated paths
cannot establish institutional-level simulation or strategy quality.

![Real-feed assessment](docs/figures/v05_empirical.svg)

The [run log](studies/v05_run_log.md) records **419 passing tests, 97.27% coverage**,
136 compatibility cases, installed-wheel replay and all successful cloud jobs.
The [original models and portfolio](studies/v05_results.md),
[frontier protocols](studies/v05_frontier.md) and [economic audit](studies/v05_audit.md)
were rerun on their declared public cohorts and reproduced the v0.4 numerical
records exactly. These are reproductions, not new holdouts. Older reports remain
available below with their original source fingerprints.

## Version 0.4 evidence

The [full model and portfolio report](studies/v04_results.md) retains 100 evaluation
seeds per trading policy, all fifteen original studies, regime comparisons, fitted
models and complete per-seed rows. The [economic audit](studies/v04_audit.md)
retains 32 paired audit seeds, every friction combination and independent analytical
references. Source fingerprints and checks are in the [run log](studies/v04_run_log.md).

The competitive baseline earns **34.47 cents per one-second episode**, versus
24.00 for the fitted controller. The future-capacity policy improves its static
comparison by **2.72 cents** (paired 95% interval 0.98–4.50). Several other controls
reduce activity and profit; stress losses and incomplete exits remain in the data.
These are assumed one-cent ticks, not observed exchange returns.

![Model and portfolio comparisons](docs/figures/v04_study_results.svg)

![Complete regime matrix](docs/figures/v04_regimes.svg)

The [fundamentals report](studies/v04_frontier.md) adds all F01–F09/N01 comparisons,
100 separate options episodes, the full transfer matrix and numerical path checks.
Financing and operating costs, directional matching, news responses and hedge
impact remain visible alongside the baseline.

Continuing the market during exits reduces mean residual inventory from 6.15 to
0.43 units but increases executable losses. Joint options hedging reduces
sampled episode-loss ES97.5 from 64,530 to 43,464.2 cents versus no active hedge;
its mean remains a loss of 2,181.64 cents. All three options policies retain marked
option residuals in 63% of episodes. These are finite-horizon synthetic diagnostics,
not fully realised returns or empirical hedge validation.

The declared operating expense exceeds the short-session baseline's compensation.
Directional matching fails its tolerance, impact-aware control does not improve the
tested reference, and news size reduction hits the one-unit minimum. Negative
outcomes and finite-learning regret are retained. The
[reproducibility note](studies/v04_reproducibility.md) explains a cross-environment
failure found and corrected before release.

![Fundamentals comparisons](docs/figures/v04_frontier.svg)

## Historical v0.3 evidence

The [economic audit](studies/v03_audit.md) checks a market with known expected
profit and loss, then evaluates all 32 combinations of informed flow, transport,
fees, aggressive competition and terminal liquidation. Structural ablations expose
quote competitiveness, own-book marks, fragmented snapshots and volatility assumptions.

In the 32-seed structural audit, competitive quotes earn **33.91 cents per episode**
(95% interval 31.56–36.06), with every exit completed. The legacy-assumption
combination loses 30.84 cents on average; higher-volatility losses remain in the
report. These are one-second synthetic episodes with a one-cent tick value and
assumed fees, not observed exchange returns.

![Simulator economics audit](docs/figures/v03_audit.svg)

The [full research report](studies/v03_results.md) retains 100 evaluation seeds per
trading policy, selected control interactions, quiet/ordinary/jump/thin regimes,
forecast diagnostics and participation differences. Every losing seed and incomplete
exit stays in the machine-readable output. Money is in cents, not currency units;
these short synthetic sessions do not justify daily Sharpe or tail-risk claims.
[Metric definitions](docs/metrics.md) include the finite terminal-book assumption.

On the 100-seed ordinary cohort, the competitive baseline earns 34.59 cents per
episode versus 26.84 for the fitted controller. The conditional forecast improves
that controller by 4.08 cents relative to its forecast-free comparison, but added
complexity does not consistently improve the baseline. In the carried-exposure
hedging experiment, crossing costs and fees exceed the reduction in holding losses.
The jump regime remains loss-making for both baseline and fitted policies.

![Paired model comparisons](docs/figures/v03_study_results.svg)

![All evaluation episodes across four regimes](docs/figures/v03_regimes.svg)

[v0.2](studies/v02_results.md) and the [initial pilot archive](studies/initial_results.md)
remain unchanged. The earlier losses motivated the audit; old outputs are not
silently relabelled as evidence for the corrected engine. The
[current-engine pilot rerun](studies/v03_pilots.md) covers all seven legacy definitions.

## Models and execution

- FIFO or integer pro-rata allocation, finite depth, partial fills, post-only checks and self-trade prevention.
- Delayed feeds, gateway actions and ordered reports; pending cancellations still reserve risk.
- Exact cash/futures variation, shared margin, funded counterparties and wealth conservation.
- External reference marks, coherent event snapshots and policy-independent customer streams.
- Approximate Avellaneda–Stoikov and a finite-grid quadratic-penalty HJB benchmark.
- Causal fitted execution forecasts, session-bootstrap disagreement and finite-action quoting.
- Inventory-aware queue value, clock-decayed volume, integer cost-aware hedges and shared allocation.
- Executable censored-exit admission, recovery-hazard resumption and replenishing hedge capacity.
- Clustered volatility, heavy-tailed jumps, thin liquidity and joint delay/depth stress generators.
- Continuing-market exits, directional targets, public news calendars and operational outages.
- Borrow/funding, cash interest, operating and capital costs with quoting-service measurements.
- Specified permanent/transient impact and a noisy quote-updating competitor.
- Shared-book European options, seven Greeks, integer joint hedges and ordered expiry settlement.
- Distribution/intervention diagnostics, structural transfer, exact/Q-learning controls and numeric path checks.

The [completion matrix](docs/status.md) states the implementation and limits of each
study. Finite-menu optimality depends on supplied forecasts/scenarios; the capacity
DP is exact only in its reference model. Background accounts have finite resources,
with optional quote-responsive beliefs; these rules do not solve an equilibrium of competing firms.

## Check it

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/mmrl
uv run pytest --cov=mmrl --cov-report=term-missing
uv run python scripts/check_docs.py
uv build
```

Tests use independent accounting oracles, explicit Poisson sums, factor-box corner
enumeration, HJB action enumeration, Bellman/Monte Carlo agreement and actual delayed
sessions. CI checks Python 3.12 and 3.13 with a 95% branch-inclusive coverage gate.
Coverage measures exercised code; mathematical or economic correctness needs more.

[Documentation](docs/index.md) · [Mathematics](docs/mathematics.md) ·
[Experiments](docs/experiments.md) · [Full blueprint](docs/blueprint.md) ·
[Contributing](CONTRIBUTING.md) · [Research frontier](docs/research_frontier.md)

Released under the [MIT licence](LICENSE). Research sources are credited in the
blueprint; licensed feeds and papers are not redistributed here.
