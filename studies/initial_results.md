# Initial synthetic pilots (v0.1 archive)

These are short execution demonstrations, not empirical strategy validation. Each row uses 10 paired seed sessions (0-9), with 1,000 one-millisecond world steps per session. Starting capital is 1,000,000 cents, maker fees are zero, and taker fees are one cent per unit. All seven comparisons retain every session.

| Study | Baseline mean P&L (cents) | Candidate mean P&L (cents) | Difference (cents) | Baseline / candidate filled units |
|---|---:|---:|---:|---:|
| e01 | -70.70 | -58.00 | 12.70 | 60.4 / 53.8 |
| e02 | -58.00 | -41.40 | 16.60 | 53.8 / 50.6 |
| e03 | -58.00 | -14.20 | 43.80 | 53.8 / 29.4 |
| e04 | -87.00 | -16.80 | 70.20 | 55.8 / 31.8 |
| e05 | -11.30 | -59.80 | -48.50 | 49.8 / 78.0 |
| e06 | -58.00 | -26.30 | 31.70 | 53.8 / 60.4 |
| portfolio | -36.50 | -65.30 | -28.80 | 100.4 / 97.2 |

A wider spread can appear safer because it receives few or no fills. Hedging can lose money after costs, and coordinated quoting can perform worse. The next research comparisons need matched participation/risk frontiers, stronger models and independent validation.

The machine-readable companion retains all per-seed metrics and exploratory paired intervals. ES estimates from ten one-second episodes are not reliable estimates of live tail risk. The reference seed-42 chart uses a separate seed.

Reproduce with `python scripts/run_pilots.py --seeds 10 --steps 1000 --output artifacts/pilots`, then run this summary script on that directory.

These values were generated before the v0.2 simulator/model expansion. For exact
source reproduction, check out revision `61600fa99929d1339d69f62c7ad4766e4db51c56`
from the repository, then use its locked environment and pilot commands. Running
the retained pilot definitions under v0.2 may change paths as execution evolves.
