# Version 0.2 synthetic research results

Run: 16 training episodes, selection seeds 100–101, 100 test episodes per trading policy, 1000 one-millisecond world steps per episode plus delayed exits/reports. All evaluated test seeds are retained. All trading money below is in cents, not currency units.

The [machine-readable record](v02_results.json) contains full per-seed metrics, configurations, fitted model coefficients, folds, development sweeps and provenance. These public seeds have now been inspected. This is synthetic evidence with exogenous background funding, not an untouched empirical holdout or proof of a trading edge.

## Trading comparisons

| Study | Baseline mean | Candidate mean | Paired difference [95% interval] | Filled units B / C | Quote notional-time B / C |
|---|---:|---:|---:|---:|---:|
| E01 | -60.57 | -19.20 | 41.37 [25.54, 58.45] | 49.4 / 20.9 | 21002 / 18930 |
| E02 | -71.03 | -17.02 | 54.01 [38.80, 70.66] | 61.7 / 21.4 | 19607 / 19022 |
| E03 | -17.02 | -13.32 | 3.71 [-4.71, 11.96] | 21.4 / 18.4 | 19022 / 17175 |
| E04 | -51.77 | -16.26 | 35.51 [13.46, 58.10] | 25.8 / 7.5 | 17371 / 5091 |
| E05 | -35.10 | -35.10 | 0.00 [0.00, 0.00] | 22.6 / 22.6 | 18578 / 18578 |
| E06 | -17.02 | -18.24 | -1.22 [-11.80, 9.22] | 21.4 / 16.8 | 19022 / 22413 |
| P01 | -70.74 | -59.07 | 11.67 [-4.83, 30.30] | 67.3 / 66.0 | 56379 / 55326 |
| P02 | -59.07 | -22.83 | 36.24 [11.98, 61.82] | 66.0 / 19.4 | 55326 / 12756 |
| P04 | 29.56 | -23.77 | -53.33 [-83.55, -25.51] | 72.1 / 18.4 | 36499 / 8151 |
| R03 | -1.69 | -3.09 | -1.40 [-7.86, 4.85] | 6.8 / 3.9 | 6059 / 3241 |

Intervals resample whole paired episodes; they are exploratory and not adjusted for multiple hypotheses. ES from one-second episodes is not a daily tail forecast. Unmatched participation is explicit; a lower loss with fewer quotes is not by itself an improved risk/service frontier. No negative result or seed was removed.

E05 has identical paired metrics with fitted hedge ratio 0.0427. The cost-aware integer hedge is effectively inactive in this setting; this cohort provides no evidence about the value of active hedging. A separate execution test forces a carried exposure and checks actual B-book hedges and their costs. No parameters were retuned against this final cohort.

![Paired synthetic model comparisons](../docs/figures/study_results.svg)

## Controlled research models

P03 same final hedge: external units 17 → 3; fees 17 → 3 cents. This is a shared-execution fixture, not a portfolio return estimate.

R01 matched admissions: 133; bounded synthetic exit-loss ES 3.652 → 3.822. Its controlled loss units are not the exchange account's cents.

R04 Brier 0.1868 → 0.1356; matched false-recovery rate 0.053 → 0.038. Calibration/resumption scores are not trading P&L.

R05 dynamic minus static utility: 3.642, paired interval [3.168375000000001, 4.109000000000001]; 200 new episodes. Utility subtracts running risk and terminal cost as well as hedge cost. It must not be presented as cash earned.

R02 preserves factor marginals under a circular depth shift; both coupling variants and their trading rows are in the JSON. R03 fits price/fill disagreement, not four independently validated error families. See the [experiment definitions](../docs/experiments.md).

## Forecasts and reproduction

Calibration: 3108 matured probe orders, 1028 conditional markout examples. Independent jump-family forecast check: 386 orders; fill Brier 0.2024, conditional markout MAE 3.0737690202310657 ticks. Reliability bins are saved in the JSON. A fitted model is not necessarily a good transferred model.

Package Python-source SHA-256: `79393efffc0e155112e0066ded0a0b7c2a391d996c60bedb9387a8fa53762f10`. Version and Python/NumPy/SciPy versions are recorded alongside it. The original source export had no local Git HEAD; its exact package contents are identified by this fingerprint.

```bash
uv run mmrl research --steps 1000 --train-episodes 16 --test-episodes 100 --output artifacts/reproduce-v02.json
uv run python scripts/summarize_program.py artifacts/reproduce-v02.json --output artifacts/reproduce-v02.md
```
