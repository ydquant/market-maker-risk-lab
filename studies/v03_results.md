# Version 0.3.0 synthetic research results

Run: 16 training episodes, selection seeds [40000, 40001], 100 test episodes per trading policy, 1000 one-millisecond world steps per episode plus delayed exits/reports. All evaluated test seeds are retained. All trading money below is in cents, not currency units.

The [machine-readable record](v03_results.json.gz) contains full per-seed metrics, configurations, fitted model coefficients, folds, development sweeps and provenance. These public seeds have now been inspected. Counterparties have finite budgets, but their behaviour is exogenous. This is synthetic evidence, not an untouched empirical holdout or proof of a trading edge.

## Trading comparisons

| Study | Baseline mean | Candidate mean | Paired difference [95% interval] | Filled units B / C | Quote notional-time B / C |
|---|---:|---:|---:|---:|---:|
| E01 | 34.59 | 26.84 | -7.75 [-9.55, -5.98] | 44.6 / 33.6 | 11881 / 11883 |
| E02 | 22.75 | 26.84 | 4.08 [2.48, 5.58] | 24.1 / 33.6 | 13843 / 11883 |
| E03 | 26.84 | 22.52 | -4.32 [-5.67, -2.94] | 33.6 / 25.2 | 11883 / 12990 |
| E04 | 17.80 | 6.20 | -11.60 [-22.31, -1.20] | 27.8 / 16.9 | 8789 / 4403 |
| E05 | 2.99 | -41.87 | -44.86 [-51.84, -37.93] | 28.5 / 51.6 | 9199 / 9157 |
| E06 | 26.84 | 9.31 | -17.52 [-21.38, -13.82] | 33.6 / 17.4 | 11883 / 17029 |
| P01 | 89.65 | 91.21 | 1.56 [-0.74, 3.87] | 119.3 / 119.0 | 35507 / 35428 |
| P02 | 91.21 | 60.10 | -31.11 [-33.94, -28.51] | 119.0 / 83.7 | 35428 / 23320 |
| P04 | 52.27 | 0.24 | -52.03 [-74.34, -28.02] | 82.7 / 13.1 | 19419 / 2273 |
| R01 | 26.84 | 27.05 | 0.21 [-0.52, 1.03] | 33.6 / 33.5 | 11883 / 11840 |
| R03 | 27.66 | 18.66 | -9.00 [-11.50, -6.39] | 42.1 / 28.0 | 26537 / 11233 |
| R04 | 31.44 | 14.92 | -16.52 [-18.96, -14.03] | 34.8 / 20.7 | 10061 / 7341 |
| R05 | 22.92 | 24.35 | 1.43 [-0.20, 3.15] | 40.5 / 37.3 | 12256 / 10376 |

Intervals resample whole paired episodes; they are exploratory and not adjusted for multiple hypotheses. ES from one-second episodes is not a daily tail forecast. Unmatched participation is explicit; a lower loss with fewer quotes is not by itself an improved risk/service frontier. No negative result or seed was removed.

## Controlled research models

P03 same final hedge: external units 17 → 3; fees 17 → 3 cents. This is a shared-execution fixture, not a portfolio return estimate.

R01 matched admissions: 133; bounded synthetic exit-loss ES 3.652 → 3.822. Its controlled loss units are not the exchange account's cents.

R04 Brier 0.1868 → 0.1356; matched false-recovery rate 0.053 → 0.038. Calibration/resumption scores are not trading P&L.

R05 dynamic minus static utility: 3.642, paired interval [3.168375000000001, 4.109000000000001]; 200 new episodes. Utility subtracts running risk and terminal cost as well as hedge cost. It must not be presented as cash earned.

R01/R04/R05 reference scores below are separate controlled checks; their trading rows use actual exchange P&L in the table. R02 preserves factor marginals under a circular depth shift; both coupling variants and their trading rows are in the JSON. R03 in v0.3 fits price, fill, latency and conditional hedge-cost heads. See the [experiment definitions](../docs/experiments.md).

## Forecasts and reproduction

Calibration: 2753 matured probe orders, 829 conditional markout examples. Independent jump-family forecast check: 343 orders; fill Brier 0.1239, conditional markout MAE 0.7009497252034564 ticks. Reliability bins are saved in the JSON. The price target is 20 ms after the first eligible fill, referenced to the submission-time observed midpoint; fill eligibility is 20 ms from submission. A fitted model is not necessarily a good transferred model.

Package Python-source SHA-256: `71447c94d0a828094a6c12ab9213d38dd60a505b944ba848fc71780358dbedc0`. Version and Python/NumPy/SciPy versions are recorded alongside it. The original source export had no local Git HEAD; its exact package contents are identified by this fingerprint.

```bash
uv run mmrl research --steps 1000 --train-episodes 16 --test-episodes 100 --output artifacts/reproduce-v03.json
uv run python scripts/summarize_program.py artifacts/reproduce-v03.json --output artifacts/reproduce-v03.md
```
## P&L sources and terminal risk

| Study / role | Holding | Maker edge | Hedge edge | Exit edge | Fees | Mean residual | Hedge units |
|---|---:|---:|---:|---:|---:|---:|---:|
| E01 / baseline | 1.695 | 34.340 | 0.000 | -0.740 | 0.710 | 0.010 | 0.000 |
| E01 / candidate | 2.560 | 26.530 | 0.000 | -1.205 | 1.050 | 0.010 | 0.000 |
| E02 / baseline | 2.550 | 21.925 | 0.000 | -0.910 | 0.810 | 0.010 | 0.000 |
| E02 / candidate | 2.560 | 26.530 | 0.000 | -1.205 | 1.050 | 0.010 | 0.000 |
| E03 / baseline | 2.560 | 26.530 | 0.000 | -1.205 | 1.050 | 0.010 | 0.000 |
| E03 / candidate | 2.655 | 21.980 | 0.000 | -1.140 | 0.980 | 0.030 | 0.000 |
| E04 / baseline | -2.955 | 22.425 | 0.000 | -0.905 | 0.770 | 0.060 | 0.000 |
| E04 / candidate | -8.435 | 15.135 | 0.000 | -0.280 | 0.220 | 0.010 | 0.000 |
| E05 / baseline | -6.985 | 11.895 | 0.000 | -1.090 | 0.830 | 0.040 | 0.000 |
| E05 / candidate | -3.950 | 11.595 | -23.540 | -1.865 | 24.110 | 0.030 | 22.550 |
| E06 / baseline | 2.560 | 26.530 | 0.000 | -1.205 | 1.050 | 0.010 | 0.000 |
| E06 / candidate | 0.585 | 14.190 | 0.000 | -2.890 | 2.570 | 0.050 | 0.000 |
| P01 / baseline | 4.600 | 91.060 | 0.000 | -3.080 | 2.930 | 0.000 | 0.000 |
| P01 / candidate | 6.840 | 90.225 | 0.000 | -2.995 | 2.860 | 0.000 | 0.000 |
| P02 / baseline | 6.840 | 90.225 | 0.000 | -2.995 | 2.860 | 0.000 | 0.000 |
| P02 / candidate | 5.135 | 62.525 | 0.000 | -3.890 | 3.670 | 0.000 | 0.000 |
| P04 / baseline | -43.655 | 102.945 | 0.000 | -4.145 | 2.870 | 0.330 | 0.000 |
| P04 / candidate | -3.335 | 11.415 | 0.000 | -4.645 | 3.190 | 0.290 | 0.000 |
| R01 / baseline | 2.560 | 26.530 | 0.000 | -1.205 | 1.050 | 0.010 | 0.000 |
| R01 / candidate | 2.875 | 26.470 | 0.000 | -1.220 | 1.080 | 0.010 | 0.000 |
| R03 / baseline | 3.975 | 33.645 | -2.855 | -2.315 | 4.790 | 0.000 | 2.700 |
| R03 / candidate | 1.785 | 20.570 | -0.565 | -1.360 | 1.770 | 0.000 | 0.540 |
| R04 / baseline | -0.155 | 33.795 | 0.000 | -1.140 | 1.060 | 0.020 | 0.000 |
| R04 / candidate | 1.325 | 15.930 | 0.000 | -1.215 | 1.120 | 0.020 | 0.000 |
| R05 / baseline | 2.430 | 29.190 | -2.170 | -2.330 | 4.200 | 0.000 | 2.080 |
| R05 / candidate | 1.465 | 27.530 | -0.835 | -1.570 | 2.240 | 0.000 | 0.810 |

All monetary columns are cents; components reconcile exactly per episode.

## Complete regime matrix

| Regime | Competitive mean [95% interval] | Fitted mean | Paired improvement | Fitted residual |
|---|---:|---:|---:|---:|
| quiet | 58.765 [57.880, 59.715] | 42.185 | -16.580 | 0.150 |
| ordinary | 34.585 [32.900, 36.190] | 26.835 | -7.750 | 0.010 |
| jump | -37.240 [-49.472, -25.770] | -26.890 | 10.350 | 0.000 |
| thin | 17.350 [-1.057, 35.890] | 20.870 | 3.520 | 0.120 |

The final cohort is retained in every regime, including stress failures.

## Selected 2×2 interactions

| Controls | Interaction cents [paired 95% interval] |
|---|---:|
| inventory_queue | 0.000 [0.000, 0.000] |
| forecasts_latency | -0.850 [-2.540, 0.901] |
| inventory_hedging | -3.765 [-6.796, -1.129] |

Each value is Y11 − Y10 − Y01 + Y00 on paired seeds. All four cells are saved.

Additional calibration counts/horizons: `{'fill': 2753, 'markout': 829, 'latency': 3214, 'hedge': 361, 'exit': 48, 'covariance_horizon_ms': 100, 'recovery_intervals': 9442, 'recoveries': 205}`.

Independent observed-latency MAE: 1.513761660958332 ms; conditional hedge-cost MAE: 0.24185824397895628 ticks. These errors are measured on separate shifted-family probes, not refitted.

## Risk alongside service

| Study | Mean max drawdown B / C (cents) | Episode-loss ES B / C (cents) | Inventory-time B / C (unit-seconds) |
|---|---:|---:|---:|
| E01 | 4.240 / 4.845 | -0.800 / -6.400 | 0.771 / 0.928 |
| E02 | 3.960 / 4.845 | -4.200 / -6.400 | 0.782 / 0.928 |
| E03 | 4.845 / 4.785 | -6.400 / -3.200 | 0.928 / 0.927 |
| E04 | 38.485 / 26.300 | 82.400 / 74.000 | 0.836 / 0.351 |
| E05 | 48.440 / 70.465 | 113.600 / 137.600 | 1.520 / 2.673 |
| E06 | 4.845 / 14.880 | -6.400 / 54.200 | 0.928 / 2.013 |
| P01 | 9.440 / 8.195 | -46.600 / -52.000 | 2.946 / 2.936 |
| P02 | 8.195 / 11.345 | -52.000 / -14.600 | 2.936 / 3.447 |
| P04 | 84.825 / 80.850 | 209.000 / 222.000 | 3.367 / 3.156 |
| R01 | 4.845 / 4.525 | -6.400 / -6.600 | 0.928 / 0.910 |
| R03 | 9.540 / 5.600 | 5.800 / 5.400 | 1.859 / 1.056 |
| R04 | 8.165 / 8.535 | -0.400 / 10.600 | 0.943 / 0.925 |
| R05 | 7.605 / 5.430 | 16.800 / -0.600 | 2.286 / 1.645 |

Compare within each paired row: environments and initial inventories differ across experiments. Episode ES can be negative when the entire loss tail is profitable; it is not clipped to zero. Drawdown uses sampled world/final equity.

## Controlled diagnostic contrasts

E01's main comparison bundles a competitive heuristic with a fitted adaptive finite-action controller. It does not isolate a single mechanism. Holding forecasts and the finite-action architecture fixed, the adaptive inventory switch from the 2×2 cells changes mean P&L by 0.000 cents [0.000, 0.000]. A nonbinding soft limit can produce no effect.

R02's control-advantage contrast between coupled and shifted worlds is 1.220 cents [-5.645, 8.650]. This is a paired difference-in-differences diagnostic; matching marginals does not imply independence, and these intervals are not multiplicity adjusted.
