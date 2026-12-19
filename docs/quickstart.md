# Quick start

Use Python 3.12 or newer; CI checks 3.12 and 3.13.

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --policy optimal --fit --market jump --seed 1000 --output artifacts/demo --plot
uv run mmrl dashboard --run artifacts/demo --output artifacts/replay.html
```

Without uv, use a virtual environment and `python -m pip install -e '.[dev,plots]'`.
Pip resolves compatible dependencies; uv uses the committed lockfile. Omit the plots
extra and `--plot` if you do not need PNG charts.

The demo writes configuration, metrics, equity, order intents, fills, audit events,
fitted models, a checksummed manifest and a short report. JSON money is in **cents**,
prices in **ticks**, times in **nanoseconds**. `tick_cents` converts each price tick
per unit to money. Delays in configurations use milliseconds and accept fractions.
Output directories must be new or empty; research/replay files must not exist.

`--fit` trains on separate probe seeds 0–7. Choose a demonstration seed outside that
cohort. It takes longer than the unfitted demo. Without `--fit`, finite-action policies
use the declared nominal model, not an implicitly trained estimator.

## The complete programme

```bash
uv run mmrl research --steps 500 --train-episodes 8 --test-episodes 8 --output artifacts/research.json
```

This runs E01–E06, P01–P04 and R01–R05, a development activity frontier, five delay
settings and an independent forecast check. All evaluated seeds/configurations,
model coefficients and comparisons are saved. It can take several minutes.
Training uses seeds 0 onward, model selection 100–101, test 1000 onward, and forecast
validation 2000–2001. The test cohort is never used to select the robust controller.
Every repeat of these public seeds is a reproduction, not a new untouched holdout.

World steps are one millisecond: 500 steps means half a simulated second, plus
pending reports and executable exits. Increase `--steps` for longer sessions.
Long sessions cost more memory because complete audit logs are retained.

## Configurations and Python

```bash
uv run mmrl run --config configs/portfolio.json --fit --output artifacts/portfolio
uv run mmrl run --config configs/futures.json --fit --output artifacts/futures
uv run mmrl demo --policy hjb --output artifacts/hjb
uv run mmrl demo --policy none --output artifacts/noquote
```

The portfolio example shares three instruments, one account and finite liquidity.
The futures example uses variation P&L, a larger tick value and fixed synthetic
margin. Its example fees are assumed 100/125 cents per maker/taker unit; they
are not a current exchange quote. `none` is the no-quote baseline. `as` is the analytical benchmark.

```python
from mmrl.control import OptimalQuoter
from mmrl.forecasting import Forecasts
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate

training = calibrate(seeds=(0, 1, 2, 3), steps=500)
model = OptimalQuoter(training.forecasts, latency_aware=True)
result = Simulation(
    Config(seed=1000, policy="latency_optimal", market_family="jump", variable_latency=True),
    model,
).run()
restored = Forecasts.restore(result.models["forecasts"])
print(result.metrics)
```

The standalone `mmrl study e01 --seeds 10 --output artifacts/pilot.json` command
retains the original v0.1 heuristic pilot; use `research` for the expanded models.
The [experiment table](experiments.md) describes the comparisons.

To reproduce a saved trading row without fitting again:

```bash
uv run python scripts/replay_study.py studies/v02_results.json --study e02 --role candidate --seed 1000 --output artifacts/frozen-row
uv run mmrl dashboard --run artifacts/frozen-row --output artifacts/frozen-row.html
```

The replay checks the package fingerprint and compares every metric against the
saved row before writing the new artifact bundle.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/mmrl
uv run pytest --cov=mmrl --cov-report=term-missing
uv run python scripts/check_docs.py
uv build
```

No network service is used during simulations or replay. Library installation
needs package access. Do not compare these short-session scores with live daily
Sharpe, exchange fill ratios or institutionally measured risk.
