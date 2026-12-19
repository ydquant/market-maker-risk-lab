# Quick start

Use Python 3.12 or newer. The first release is tested on 3.12; CI also checks 3.13.

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --seed 42 --output artifacts/seed42 --plot
```

Without uv, create a virtual environment and run `python -m pip install -e '.[dev,plots]'`.
The pip route resolves compatible dependencies; uv uses the committed lockfile.

The demo writes configuration, metrics, fills, order requests, equity, an event audit,
a manifest with hashes, a short report and an equity/inventory plot. Money in JSON is
in **cents**. A gain of 100 cents is one currency unit, not 100 currency units.

Output directories must be new or empty. This prevents accidentally overwriting a
previous run. Use another `--output` path when repeating an experiment.

Try the analytical quoting benchmark:

```bash
uv run mmrl demo --policy as --seed 42 --output artifacts/as42
```

Use `--policy none` for the cash-only baseline or `--policy linear` for fixed sizes
with inventory skew. The cash-only baseline matters when a protective controller
looks safer simply because it stops receiving fills.

Compare two policies on paired synthetic sessions:

```bash
uv run mmrl study e01 --seeds 10 --steps 1000 --output artifacts/e01.json
uv run mmrl study portfolio --seeds 10 --steps 1000 --output artifacts/portfolio.json
```

The study names are `e01`, `e02`, `e03`, `e04`, `e05`, `e06` and `portfolio`.
These are pilot comparisons. Their simplifications are listed in [experiments](experiments.md).
The simulator currently advances in one-millisecond world steps. The default 1,000
steps are one simulated second, suitable for inspecting execution rather than
estimating a trading strategy's daily risk.

For direct use from Python:

```python
from mmrl.simulation import Config, Simulation

result = Simulation(Config(seed=42, steps=1000, symbols=("A", "B"), coordinated=True)).run()
print(result.metrics)
```

Run the same checks as CI:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/mmrl
uv run pytest --cov=mmrl --cov-report=term-missing
```

No API key or market-data subscription is needed. The simulator makes no network
requests. Plotting is optional; omit `--plot` and the `plots` extra for a smaller install.
