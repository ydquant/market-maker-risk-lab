# Version 0.6.0 synthetic research results

Run: 16 training episodes, selection seeds [40000, 40001], 100 test episodes per trading policy, 1000 one-millisecond world steps per episode plus delayed exits/reports. All evaluated test seeds are retained. All trading money below is in cents, not currency units.

The [machine-readable record](v06_results.json.gz) contains full per-seed metrics, configurations, fitted model coefficients, folds, development sweeps and provenance. These public seeds have now been inspected. Counterparties have finite budgets, but their behaviour is exogenous. This is synthetic evidence, not an untouched empirical holdout or proof of a trading edge.

## Trading comparisons

| Study | Baseline mean | Candidate mean | Paired difference [95% interval] | Filled units B / C | Quote notional-time B / C |
|---|---:|---:|---:|---:|---:|
| E01 | 34.47 | 24.00 | -10.47 [-12.35, -8.61] | 44.5 / 30.5 | 11919 / 12537 |
| E02 | 23.38 | 24.00 | 0.61 [-0.77, 1.94] | 24.6 / 30.5 | 13791 / 12537 |
| E03 | 24.00 | 20.60 | -3.40 [-4.55, -2.28] | 30.5 / 24.4 | 12537 / 13269 |
| E04 | 6.74 | 7.18 | 0.44 [-7.97, 9.06] | 30.0 / 17.7 | 8831 / 5038 |
| E05 | 7.13 | -13.93 | -21.06 [-27.58, -15.11] | 29.9 / 38.6 | 9264 / 9303 |
| E06 | 24.00 | 8.60 | -15.39 [-18.29, -12.67] | 30.5 / 16.3 | 12537 / 17289 |
| P01 | 71.22 | 70.21 | -1.01 [-3.11, 1.21] | 87.4 / 87.9 | 38264 / 37935 |
| P02 | 70.21 | 49.85 | -20.36 [-23.36, -17.53] | 87.9 / 64.8 | 37935 / 27817 |
| P04 | 74.23 | -11.39 | -85.62 [-102.52, -69.19] | 86.1 / 12.4 | 19064 / 2055 |
| R01 | 24.00 | 23.59 | -0.41 [-0.90, 0.09] | 30.5 / 30.3 | 12537 / 12491 |
| R03 | 30.99 | 18.65 | -12.34 [-14.69, -10.11] | 35.8 / 22.7 | 27382 / 11531 |
| R04 | 29.70 | 14.62 | -15.07 [-17.36, -12.94] | 31.7 / 18.6 | 10604 / 8086 |
| R05 | 23.88 | 26.60 | 2.72 [0.98, 4.50] | 40.2 / 38.5 | 12299 / 10338 |

Intervals resample whole paired episodes; they are exploratory and not adjusted for multiple hypotheses. ES from one-second episodes is not a daily tail forecast. Unmatched participation is explicit; a lower loss with fewer quotes is not by itself an improved risk/service frontier. No negative result or seed was removed.

## Controlled research models

P03 same final hedge: external units 17 → 3; fees 17 → 3 cents. This is a shared-execution fixture, not a portfolio return estimate.

R01 matched admissions: 133; bounded synthetic exit-loss ES 3.652 → 3.822. Its controlled loss units are not the exchange account's cents.

R04 Brier 0.1868 → 0.1356; matched false-recovery rate 0.053 → 0.038. Calibration/resumption scores are not trading P&L.

R05 dynamic minus static utility: 3.642, paired interval [3.168375000000001, 4.109000000000001]; 200 new episodes. Utility subtracts running risk and terminal cost as well as hedge cost. It must not be presented as cash earned.

R01/R04/R05 reference scores below are separate controlled checks; their trading rows use actual exchange P&L in the table. R02 preserves factor marginals under a circular depth shift; both coupling variants and their trading rows are in the JSON. R03 fits price, fill, latency and conditional hedge-cost heads. See the [experiment definitions](../docs/experiments.md).

## Forecasts and reproduction

Calibration: 2735 matured probe orders, 795 conditional markout examples. Independent jump-family forecast check: 339 orders; fill Brier 0.1230, conditional markout MAE 0.7818548665615452 ticks. Reliability bins are saved in the JSON. The price target is 20 ms after the first eligible fill, referenced to the submission-time observed midpoint; fill eligibility is 20 ms from submission. A fitted model is not necessarily a good transferred model.

Package Python-source SHA-256: `6f53409c5d699d4e14c079499a7e8fc2bebefc2e1d06afbfd1921925d314232b`. Version and Python/NumPy/SciPy versions are recorded alongside it. Recorded Git source: `86d173cdbcfc83d1caae0b7cd47ee67bf942217c`; dirty checkout: False. Use the recorded source and verify its fingerprint before reproduction.

```bash
OPENBLAS_NUM_THREADS=1 uv run python scripts/run_full_program.py --steps 1000 --train-episodes 16 --test-episodes 100 --workers 2 --seed-start 93000 --output artifacts/reproduced.json.gz
uv run python scripts/summarize_program.py artifacts/reproduced.json.gz --output artifacts/reproduced.md
```
## P&L sources and terminal risk

| Study / role | Holding | Maker edge | Hedge edge | Exit edge | Fees | Mean residual | Hedge units |
|---|---:|---:|---:|---:|---:|---:|---:|
| E01 / baseline | 2.355 | 33.780 | 0.000 | -0.860 | 0.810 | 0.010 | 0.000 |
| E01 / candidate | 2.335 | 23.685 | 0.000 | -1.035 | 0.990 | 0.010 | 0.000 |
| E02 / baseline | 2.775 | 22.370 | 0.000 | -0.925 | 0.840 | 0.020 | 0.000 |
| E02 / candidate | 2.335 | 23.685 | 0.000 | -1.035 | 0.990 | 0.010 | 0.000 |
| E03 / baseline | 2.335 | 23.685 | 0.000 | -1.035 | 0.990 | 0.010 | 0.000 |
| E03 / candidate | 1.890 | 20.795 | 0.000 | -1.085 | 1.000 | 0.020 | 0.000 |
| E04 / baseline | -15.565 | 24.095 | 0.000 | -0.990 | 0.800 | 0.020 | 0.000 |
| E04 / candidate | -7.600 | 15.300 | 0.000 | -0.260 | 0.260 | 0.030 | 0.000 |
| E05 / baseline | -3.255 | 12.225 | 0.000 | -0.970 | 0.870 | 0.070 | 0.000 |
| E05 / candidate | -6.000 | 11.860 | -8.825 | -1.355 | 9.610 | 0.090 | 8.420 |
| E06 / baseline | 2.335 | 23.685 | 0.000 | -1.035 | 0.990 | 0.010 | 0.000 |
| E06 / candidate | 1.615 | 12.840 | 0.000 | -3.045 | 2.810 | 0.000 | 0.000 |
| P01 / baseline | 6.455 | 69.945 | 0.000 | -2.660 | 2.520 | 0.000 | 0.000 |
| P01 / candidate | 6.005 | 69.900 | 0.000 | -2.925 | 2.770 | 0.000 | 0.000 |
| P02 / baseline | 6.005 | 69.900 | 0.000 | -2.925 | 2.770 | 0.000 | 0.000 |
| P02 / candidate | 5.990 | 51.050 | 0.000 | -3.670 | 3.520 | 0.000 | 0.000 |
| P04 / baseline | -22.085 | 103.475 | 0.000 | -4.265 | 2.890 | 0.430 | 0.000 |
| P04 / candidate | -14.090 | 9.305 | 0.000 | -3.865 | 2.740 | 0.100 | 0.000 |
| R01 / baseline | 2.335 | 23.685 | 0.000 | -1.035 | 0.990 | 0.010 | 0.000 |
| R01 / candidate | 2.325 | 23.360 | 0.000 | -1.075 | 1.020 | 0.020 | 0.000 |
| R03 / baseline | 3.275 | 32.135 | -0.370 | -1.920 | 2.130 | 0.000 | 0.340 |
| R03 / candidate | 2.205 | 18.410 | -0.050 | -0.965 | 0.950 | 0.000 | 0.050 |
| R04 / baseline | 1.885 | 29.735 | 0.000 | -0.995 | 0.930 | 0.010 | 0.000 |
| R04 / candidate | 1.450 | 14.830 | 0.000 | -0.865 | 0.790 | 0.010 | 0.000 |
| R05 / baseline | 1.860 | 29.680 | -1.945 | -2.015 | 3.700 | 0.000 | 1.800 |
| R05 / candidate | 2.325 | 28.560 | -0.690 | -1.505 | 2.090 | 0.000 | 0.680 |

All monetary columns are cents; components reconcile exactly per episode.

## Complete regime matrix

| Regime | Competitive mean [95% interval] | Fitted mean | Paired improvement | Fitted residual |
|---|---:|---:|---:|---:|
| quiet | 58.740 [57.900, 59.550] | 22.470 | -36.270 | 0.020 |
| ordinary | 34.465 [32.840, 36.080] | 23.995 | -10.470 | 0.010 |
| jump | -48.720 [-62.321, -35.946] | -31.860 | 16.860 | 0.000 |
| thin | 6.620 [-9.963, 23.405] | 21.585 | 14.965 | 0.180 |

The final cohort is retained in every regime, including stress failures.

## Selected 2×2 interactions

| Controls | Interaction cents [paired 95% interval] |
|---|---:|
| inventory_queue | 0.000 [0.000, 0.000] |
| forecasts_latency | -0.715 [-2.240, 0.780] |
| inventory_hedging | -0.840 [-3.420, 1.580] |

Each value is Y11 − Y10 − Y01 + Y00 on paired seeds. All four cells are saved.

Additional calibration counts/horizons: `{'fill': 2735, 'markout': 795, 'latency': 3190, 'hedge': 365, 'exit': 48, 'covariance_horizon_ms': 100, 'recovery_intervals': 9296, 'recoveries': 199}`.

Independent observed-latency MAE: 1.4345665695458538 ms; conditional hedge-cost MAE: 0.25263954941248845 ticks. These errors are measured on separate shifted-family probes, not refitted.

## Risk alongside service

| Study | Mean max drawdown B / C (cents) | Episode-loss ES B / C (cents) | Inventory-time B / C (unit-seconds) |
|---|---:|---:|---:|
| E01 | 3.950 / 4.630 | -6.600 / -6.200 | 0.785 / 0.905 |
| E02 | 3.975 / 4.630 | -7.800 / -6.200 | 0.835 / 0.905 |
| E03 | 4.630 / 5.315 | -6.200 / -0.800 | 0.905 / 0.986 |
| E04 | 39.740 / 25.735 | 93.800 / 56.400 | 0.796 / 0.326 |
| E05 | 45.190 / 52.240 | 97.000 / 118.800 | 1.501 / 2.120 |
| E06 | 4.630 / 13.590 | -6.200 / 28.400 | 0.905 / 2.077 |
| P01 | 8.135 / 7.865 | -40.800 / -40.200 | 2.683 / 2.742 |
| P02 | 7.865 / 10.265 | -40.200 / -11.200 | 2.742 / 3.385 |
| P04 | 76.305 / 73.050 | 93.400 / 172.000 | 3.401 / 2.630 |
| R01 | 4.630 / 4.650 | -6.200 / -6.400 | 0.905 / 0.898 |
| R03 | 7.710 / 4.555 | -0.000 / 3.000 | 1.587 / 0.905 |
| R04 | 7.220 / 7.935 | -3.400 / 7.600 | 0.877 / 0.831 |
| R05 | 6.935 / 4.905 | 5.600 / -7.800 | 2.190 / 1.486 |

Compare within each paired row: environments and initial inventories differ across experiments. Episode ES can be negative when the entire loss tail is profitable; it is not clipped to zero. Drawdown uses sampled world/final equity.

## Controlled diagnostic contrasts

E01's main comparison bundles a competitive heuristic with a fitted adaptive finite-action controller. It does not isolate a single mechanism. Holding forecasts and the finite-action architecture fixed, the adaptive inventory switch from the 2×2 cells changes mean P&L by 0.000 cents [0.000, 0.000]. A nonbinding soft limit can produce no effect.

R02's control-advantage contrast between coupled and shifted worlds is 0.570 cents [-6.470, 7.650]. This is a paired difference-in-differences diagnostic; matching marginals does not imply independence, and these intervals are not multiplicity adjusted.
