# Quick start

Use Python 3.12 or newer; CI checks 3.12 and 3.13.

```bash
git clone https://github.com/ydquant/market-maker-risk-lab.git
cd market-maker-risk-lab
uv sync --frozen --extra dev --extra plots
uv run mmrl demo --seed 42 --output artifacts/demo --plot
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

This runs E01–E06, P01–P04 and R01–R05, selected control interactions, a full regime
matrix, development activity frontier, five delay settings and a forecast check. All evaluated seeds/configurations,
model coefficients and comparisons are saved. It can take several minutes.
Training uses seeds 30000 onward, model selection 40000–40001, evaluation 90000 onward,
and forecast validation 70000–70001. Carried exit training uses training seeds +100000. The test cohort is never used to select the robust controller.
Every repeat of these public seeds is a reproduction, not a new untouched holdout.

World steps are one millisecond: 500 steps means half a simulated second, plus
pending reports and executable exits. Increase `--steps` for longer sessions.
Long sessions cost more memory because complete audit logs are retained.


To fit execution forecasts, use `uv run mmrl demo --policy optimal --fit --seed 42
--output artifacts/fitted` on one line. The plain demo establishes a competitive
unit-size reference with mild inventory skew before adding fitted controls. A fitted policy need not beat it.

The published full rerun uses 1000 steps, 16 training episodes and 100 evaluation
episodes. Serial execution is `mmrl research` with those three flags. To partition
independent evaluation cohorts across four processes and pool all episode statistics:

```bash
OPENBLAS_NUM_THREADS=1 uv run python scripts/run_full_program.py --steps 1000 --train-episodes 16 --test-episodes 100 --workers 4 --seed-start 93000 --output artifacts/research.json.gz
uv run mmrl audit --steps 1000 --seeds 32 --output artifacts/audit.json.gz
# Optional parallel equivalent:
OPENBLAS_NUM_THREADS=1 uv run python scripts/run_full_audit.py --steps 1000 --seeds 32 --workers 3 --output artifacts/audit-parallel.json.gz
uv run python scripts/summarize_program.py artifacts/research.json.gz --output artifacts/research.md
uv run python scripts/summarize_audit.py artifacts/audit.json.gz --output artifacts/audit.md
uv run python scripts/run_pilots.py --steps 1000 --seeds 20 --output artifacts/pilots
```

A `.json.gz` output is deterministic compressed JSON; use Python `gzip` or
`mmrl.artifacts.read_json` to inspect it. Keep package source frozen during recorded
runs; start/end fingerprints catch concurrent edits. The complete run is considerably
slower than the smoke defaults. Intervals and ES are recomputed from pooled rows.
No shard or negative seed is dropped. See the source-tagged audit reports linked from the README.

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
uv run python scripts/replay_study.py studies/v04_results.json.gz --study e02 --role candidate --seed 93000 --output artifacts/frozen-row
uv run mmrl dashboard --run artifacts/frozen-row --output artifacts/frozen-row.html
```

The replay checks the package fingerprint and compares every metric against the
saved row before writing the new artifact bundle. For an archived v0.3 row, first
check out its recorded source commit and use its recorded seed; current source
correctly rejects historical fingerprints.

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

## Research dashboard and notebook

```bash
uv run python scripts/research_dashboard.py studies/v04_results.json.gz --audit studies/v04_audit.json.gz --output artifacts/research.html
```

Open the HTML locally for study returns, per-seed rows, exact P&L components,
participation/residuals, independent forecast calibration, regime stress and friction
attribution. P03 and both R02 dependence variants are included. No server, external
JavaScript or paid feed is required. The [walkthrough](../notebooks/Research_Walkthrough.ipynb)
can run in an existing Jupyter installation using this project's Python environment;
all model logic stays in the package. Notebook/Jupyter is optional, not needed by CLI.

## Fundamentals, options and cloud research

The fundamentals guide describes the additional mechanisms and their units.

    uv run mmrl frontier --steps 500 --episodes 20 --output artifacts/frontier.json.gz
    uv run python scripts/summarize_frontier.py artifacts/frontier.json.gz --output artifacts/frontier.md
    uv run mmrl options --steps 120 --output artifacts/options
    uv run mmrl dashboard --run artifacts/options --output artifacts/options.html

For full cohorts, run the GitHub Actions workflow named Full synthetic research.
Its three independent jobs evaluate all original studies, F01–F09/N01 and the
economic audit, and upload complete evidence artifacts. It can take hours; the
ordinary tests are a shorter separate workflow.

Equivalent local/cloud-terminal commands:

    OPENBLAS_NUM_THREADS=1 uv run python scripts/run_full_frontier.py --steps 500 --episodes 100 --workers 2 --seed-start 920000 --output artifacts/v04_frontier.json.gz
    uv run python scripts/check_thread_consistency.py artifacts/v04_frontier.json.gz --output artifacts/v04_threads.json.gz
    uv run python scripts/replay_frontier.py artifacts/v04_frontier.json.gz --study f08 --policy joint --output artifacts/frozen-options

Replay restores every contract, configuration and frozen policy and compares all
metrics. Old studies still require their source revision. To customise options,
use OptionContract, OptionsSettings and OptionsSimulation from mmrl.derivatives.
The generic execution-head calibration is restricted to millisecond world events;
the options example uses a declared valuation/Greek model instead.

To compare two saved run bundles from separate environments:

```bash
uv run python scripts/compare_replays.py artifacts/cloud-row artifacts/local-row --output artifacts/portable.json
```

This verifies file checksums and source/configuration agreement, then compares every
metric, model and execution field exactly. Only diagnostic feature floats use the
reported 1e-12 absolute tolerance. A changed price, quantity, timestamp or P&L fails.
It is a bounded portability check, not a guarantee for every platform.
