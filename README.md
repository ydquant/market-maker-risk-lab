# Market Maker Risk Lab

[![Tests](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/ydquant/market-maker-risk-lab/actions/workflows/ci.yml)

How much market-maker risk can we remove, and what does that protection cost in
profit and liquidity supplied?

A personal quantitative research project by Youp Duvekot. It combines an auditable
FIFO exchange, fitted quoting models, shared portfolio risk and fifteen reproducible
synthetic studies. It is independent of the community strategy project.

**Version 0.2 implements the synthetic research programme:** six market-making
experiments, four portfolio studies and five exploratory research questions. The
[completion matrix](docs/status.md) lists the exact implementation and its limits.
All market data is generated locally. No empirical calibration, live profitability
or previously unknown discovery is claimed.

## Run it

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --policy optimal --fit --market jump --seed 1000 --output artifacts/demo --plot
uv run mmrl dashboard --run artifacts/demo --output artifacts/replay.html
uv run mmrl research --output artifacts/research.json
```

Open `artifacts/replay.html` locally to inspect P&L, inventory, delivered books and
fills with the replay slider. It needs no server or external scripts. Python 3.12+
is required; no exchange account, API key or market-data subscription is needed.
See the [quick start](docs/quickstart.md) for configurations and direct Python use.

![Fitted synthetic quoting and inventory](docs/figures/fitted_inventory.svg)

The fixed seed-1000 showcase loses 318 cents after costs and exits flat. Its
[configuration and fitted models](studies/showcase.json) are retained. The demo
uses eight probe training episodes; the full study report uses sixteen.

## Models and execution

- FIFO priority, finite depth, partial fills, post-only rejection and self-trade prevention.
- Delayed feeds, gateway actions and reports; pending cancellations continue to reserve risk.
- Exact cash and futures variation accounting, contract multipliers and shared margin checks.
- Approximate Avellaneda–Stoikov and a finite-grid quadratic-penalty HJB benchmark.
- Causal fill/markout regressions, session-bootstrap disagreement and finite-action quoting.
- Volatility-sensitive inventory limits, cancellation-risk allowances and queue-value refreshes.
- Cost-aware integer hedging, shared factor/capital constraints and scenario allocation.
- Clustered volatility, heavy-tailed jumps, thin liquidity and joint delay/depth stress generators.

The [new study report](studies/v02_results.md) retains negative results and all test
seeds. The [original pilot archive](studies/initial_results.md) is kept separately.
A smaller exposure or fewer fills alone is not evidence of a better market maker;
results include participation and development activity comparisons.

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
enumeration, HJB action enumeration, Bellman/Monte Carlo agreement and delayed
end-to-end sessions. CI tests Python 3.12 and 3.13 with a 95% branch-inclusive
coverage gate. Coverage measures exercised code, not economic validity.

## Read and extend

[Documentation](docs/index.md) · [Mathematics](docs/mathematics.md) ·
[Experiments](docs/experiments.md) · [Full blueprint](docs/blueprint.md) ·
[Contributing](CONTRIBUTING.md)

Background liquidity is exogenous and replenished without agent funding constraints.
The generators are plausible stress mechanisms, not measured exchange populations.
Finite-menu optimality depends on the specified forecasts and scenarios. Sessions
are short and the reported tail statistics are exploratory. The project is a
research environment, not a live gateway or a validated production trading system.

Released under the [MIT licence](LICENSE). Research sources are credited in the
blueprint; papers and licensed feeds are not redistributed here.
