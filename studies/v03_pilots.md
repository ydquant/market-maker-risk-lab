# Legacy pilot definitions on the v0.3 engine

All seven definitions ran on 20 paired seeds (0–19), 1000 one-millisecond world steps plus delayed exits. These public training/development seeds are not a new untouched evaluation cohort. Defaults now use the corrected engine; this is not a relabelling of the historical v0.1 results. Money is in cents, one cent per tick/unit, maker fee zero and taker fee one.

[Complete rows and source fingerprint](v03_pilots.json.gz).

| Pilot | Baseline mean | Candidate mean | Difference [paired 95% interval] | Filled units B / C |
|---|---:|---:|---:|---:|
| e01 | 72.300 | 58.500 | -13.800 [-26.254, -0.650] | 114.0 / 78.1 |
| e02 | 58.500 | 44.400 | -14.100 [-20.902, -7.600] | 78.1 / 65.1 |
| e03 | 58.500 | 44.950 | -13.550 [-18.200, -8.900] | 78.1 / 49.6 |
| e04 | 69.750 | 27.600 | -42.150 [-50.050, -33.349] | 87.6 / 14.3 |
| e05 | 56.900 | -17.600 | -74.500 [-85.552, -64.398] | 76.8 / 107.0 |
| e06 | 58.500 | 42.950 | -15.550 [-23.450, -7.148] | 78.1 / 64.0 |
| portfolio | 114.450 | 98.150 | -16.300 [-24.250, -8.250] | 152.5 / 138.7 |

These heuristic comparisons are compatibility checks. They use two-unit quotes, the current Config defaults and policy pairs in `experiments.STUDIES`; E04 adds stress, E05 adds a second hedge book and portfolio adds two-asset coordination. They do not replace the fitted-model programme, independent calibration or participation matching. Every losing seed and incomplete exit is retained.

Reproduce with `uv run python scripts/run_pilots.py --steps 1000 --seeds 20 --output artifacts/pilots-new`.
