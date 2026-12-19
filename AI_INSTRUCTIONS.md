# Project map

Start with [AGENTS.md](AGENTS.md), then [current status](docs/status.md).

- `core.py`, `exchange.py`, `accounting.py`: event, matching and money contracts.
- `risk.py`, `simulation.py`: reservations, delayed observations and synthetic execution.
- `models.py`, `portfolio.py`, `research.py`: analytical and proposed research primitives.
- `evaluation.py`, `experiments.py`, `artifacts.py`, `cli.py`: comparisons and reproducibility.
- `tests/`: analytical checks, hand-worked fixtures, generated cases and integration runs.
- `docs/blueprint.md`: full research plan; it is not an implementation inventory.

Do not describe pilot heuristics as learned models, solved optimal controllers or
novel inventions. Keep status and limitations current as features are added.
