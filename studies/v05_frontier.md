# Fundamentals and frontier results — v0.5.0

100 evaluation episodes per ordinary trading policy. F08 uses 100 separate options episodes. Training/selection folds, full rows and frozen model records remain in the [compressed evidence](v05_frontier.json.gz). All money below is cents. Ordinary steps are milliseconds; each options world step is five minutes. These are different economic units and horizons, not comparable investment returns.

## Trading comparisons

| Study | Policy | Mean net | Difference [paired 95% interval] | Loss ES97.5 | Filled units | Residual | Two-sided service |
|---|---|---:|---:|---:|---:|---:|---:|
| F02 | terminal_book | -7.045 | 0.000 [0.000, 0.000] | 67.500 | 1.85 | 6.150 | 0.000 |
| F02 | continued_market | -22.420 | -15.375 [-17.615, -13.135] | 81.000 | 7.57 | 0.430 | 0.000 |
| F03 | neutral | 16.080 | 0.000 [0.000, 0.000] | 5.000 | 23.06 | 0.000 | 0.348 |
| F03 | forecast_quotes | 11.910 | -4.170 [-5.250, -3.160] | 10.600 | 18.98 | 0.000 | 0.385 |
| F03 | target_inventory | 9.540 | -6.540 [-8.601, -4.500] | 30.600 | 23.14 | 0.000 | 0.370 |
| F05 | zero_cost | 16.080 | 0.000 [0.000, 0.000] | 5.000 | 23.06 | 0.000 | 0.348 |
| F05 | funded | -43.500 | -59.580 [-60.240, -58.950] | 61.800 | 22.94 | 0.000 | 0.350 |
| F05 | withdrawn | 0.000 | -16.080 [-17.240, -14.780] | 0.000 | 0.00 | 0.000 | 0.000 |
| F06 | no_signal_fixed | 8.800 | 0.000 [0.000, 0.000] | 33.200 | 18.14 | 0.000 | 0.285 |
| F06 | signal_fixed | 1.270 | -7.530 [-9.850, -5.220] | 49.600 | 17.36 | 0.000 | 0.242 |
| F06 | no_signal_learning | 9.900 | 1.100 [-0.951, 3.260] | 15.600 | 18.28 | 0.000 | 0.302 |
| F06 | signal_learning | 5.520 | -3.280 [-5.520, -1.220] | 23.400 | 17.38 | 0.000 | 0.281 |
| F07 | mechanical_only | -0.260 | 0.000 [0.000, 0.000] | 30.400 | 27.00 | 0.000 | 0.363 |
| F07 | impact_separate | -10.990 | -10.730 [-12.390, -9.140] | 45.200 | 27.68 | 0.000 | 0.360 |
| F07 | impact_joint | -12.420 | -12.160 [-15.751, -8.958] | 86.800 | 16.32 | 0.000 | 0.358 |
| N01 | none | -4.900 | 0.000 [0.000, 0.000] | 80.600 | 29.34 | 0.000 | 0.357 |
| N01 | widen | -4.200 | 0.700 [-1.590, 2.970] | 78.200 | 26.98 | 0.000 | 0.361 |
| N01 | reduce | -4.900 | 0.000 [0.000, 0.000] | 80.600 | 29.34 | 0.000 | 0.357 |
| N01 | hedge | -7.560 | -2.660 [-5.050, -0.120] | 71.200 | 29.20 | 0.000 | 0.358 |

| Exit model | Censored fraction | Completed episodes | Mean time to flat, completed only (ms) |
|---|---:|---:|---:|
| terminal_book | 1.000 | 0 | n/a |
| continued_market | 0.170 | 83 | 57.143 |

Intervals resample whole paired episodes. They are exploratory, without multiplicity adjustment. Censored exits and negative outcomes stay in the data. A frozen terminal book can leave a profitable-looking marked position that cannot be exited at that mark.

## Direction and disclosure

F03 selected directional target: 3. Evaluation signed inventory-time: maker 1.1834, aggressive reference 1.4711 unit-seconds. Matched within the declared 10% tolerance: False. The aggressive reference is selected on training exposure, not evaluation P&L. An unmatched reference cannot establish a direction-neutral causal gain. Holding gains, execution edge, actual expenses and inventory-time are separately retained.

F06 signal/disclosure difference-in-differences: [3.15, 0.73, 5.56] cents. This is a particular noisy-signal/EWMA competitor model, not an equilibrium theorem.

## Balance-sheet economics and service

Cash P&L subtracts posted trading, impact and financing charges, with cash interest credited separately. Economic P&L additionally subtracts unposted net accrual and capital opportunity cost. Annual rates make little difference over a millisecond session; a separate one-year no-price-risk oracle exercises borrow and funding cash flows exactly. Capital opportunity cost is never deducted twice from ledger equity.

Descriptive nondominated operating points: ['spread1_size1', 'spread1_size2', 'spread2_size1', 'spread2_size2', 'spread3_size1', 'spread3_size2']. The complete fixed spread/size grid is retained. It is not an evaluation-selected production policy. Quoting obligations are measured and breached rather than overriding hard risk limits. Declared announcement windows can be exempt.

| Operating point | Mean cash P&L | Mean economic P&L | Capital cent-seconds | Service | Breach fraction |
|---|---:|---:|---:|---:|---:|
| spread1_size1 | -43.500 | -43.597 | 3541.057 | 0.350 | 1.000 |
| spread1_size2 | -32.450 | -32.567 | 6817.437 | 0.396 | 1.000 |
| spread2_size1 | -53.200 | -53.327 | 3410.184 | 0.615 | 0.410 |
| spread2_size2 | -48.810 | -48.907 | 6131.420 | 0.642 | 0.240 |
| spread3_size1 | -59.320 | -59.447 | 1995.849 | 0.690 | 0.090 |
| spread3_size2 | -59.090 | -59.237 | 3482.998 | 0.694 | 0.090 |

## Options and correlated exposures

Training-selected joint hedge aversion: 0.3. Selection minimises training mean loss plus half ES90; it is not deep RL. European cash-settled options share the underlying, finite exchange and capital account. The CRR American valuation and explicit physical exercise/assignment functions have separate correctness tests; this cohort does not simulate an American exercise game.

| Policy | Mean net cents | Loss ES97.5 | Mean fees | Hedge-tagged units | Max drawdown | Greek rejections |
|---|---:|---:|---:|---:|---:|---:|
| none | -3545.000 | 64530.000 | 1718.000 | 1.050 | 18001.500 | 47.500 |
| delta | -3623.370 | 49275.000 | 3024.500 | 1109.230 | 16998.190 | 45.210 |
| joint | -2181.640 | 43464.200 | 2803.360 | 850.820 | 15935.070 | 45.500 |

| Policy | Mean residual shares | Mean residual option contracts | Exit censored fraction |
|---|---:|---:|---:|
| none | 0.000 | 1.870 | 0.630 |
| delta | 0.000 | 1.870 | 0.630 |
| joint | 0.000 | 1.870 | 0.630 |

| Policy | Mean sampled delta | RMS delta | Mean gamma | Mean vega |
|---|---:|---:|---:|---:|
| none | -3.459 | 152.071 | 6.641 | 18.782 |
| delta | 2.508 | 51.799 | 3.907 | 16.755 |
| joint | 2.495 | 51.007 | 4.570 | 17.079 |

| Policy | Delta P&L | Gamma P&L | Vega P&L | Theta P&L | Cross terms | Residual |
|---|---:|---:|---:|---:|---:|---:|
| none | -2328.015 | -878.227 | -1.320 | -189.903 | -7.916 | -229.120 |
| delta | -354.883 | -881.877 | -1.906 | -104.845 | -4.717 | 756.028 |
| joint | -267.889 | -846.691 | -2.015 | -126.576 | -5.309 | 1591.989 |

Greek P&L components plus residual reconcile to holding P&L, not net profit. Actual trading/financing/impact expenses remain separate. Exposure diagnostics use world-sampled actual positions/model states for every policy; they are not strategy inputs. A directional tilt is reported rather than silently credited as hedge quality.

Greeks use delivered spot and a declared nominal volatility estimate for admission. News and volatility misspecification can change sensitivities after admission. Pretrade Greek boxes include pending buy/sell extremes; they are not a guarantee against jump losses. The full Greek history, fees, contracts, frozen selection and residuals are saved. Hedge-tagged units include the common paid inventory-challenge interventions, including in the no-active-hedge control.

## Numerical sensitivity and independent market structures

F04 compares repeated, scalar, reversed-batch and actual float32 model-head inference. Full quote paths, fill/order hashes, complete metrics and near-tie margins are saved. A constructed threshold flips under float32 rounding even when ordinary episodes do not. A separate fresh-process one/two-thread report covers CPU layout sensitivity.

| Layout | Quote decisions | Changed quotes | Unequal fill paths |
|---|---:|---:|---:|
| batch_repeat | 90 | 0 | 0 |
| scalar | 90 | 0 | 0 |
| reversed | 90 | 0 | 0 |
| float32 | 90 | 0 | 0 |

## Distribution and intervention diagnostics

F01 retains spread/depth/imbalance, order-message intervals, return tails, volatility clustering and trade-sign statistics. Visible/blind intervention paths retain both signs. A specified linear impact kernel is a declared mechanism, not emergent empirical realism. No LOB-Bench score or agreement with real ES/NQ events is asserted. The following means weight each retained observation equally, rather than weighting episode means equally. Markouts are per unit, per fill record; unavailable end horizons remain censored.

| Generator | Spread ticks | Visible depth units | Message gap ns | 20 ms markout cents | Markout records |
|---|---:|---:|---:|---:|---:|
| nominal | 2.051 | 109.521 | 628992.163 | 0.746 | 2281 |
| queue_reactive | 2.028 | 107.633 | 671176.292 | 0.753 | 2079 |
| self_exciting | 2.236 | 106.140 | 549565.777 | 0.573 | 2840 |

## Structural transfer and controlled learning

F09 trains spread selection separately under diffusion, queue-conditioned Poisson price events and self-exciting signed events, then evaluates every source/target pair. Training scores and all transfer rows are saved, including ranking failures. Each cell below is mean net account cents on the target generator; it is not a return normalised for exposure or service.

| Training generator | Target generator | Selected half-spread ticks | Mean net cents |
|---|---|---:|---:|
| nominal | nominal | 1.0 | 16.080 |
| nominal | queue_reactive | 1.0 | 14.840 |
| nominal | self_exciting | 1.0 | 5.380 |
| queue_reactive | nominal | 1.0 | 16.080 |
| queue_reactive | queue_reactive | 1.0 | 14.840 |
| queue_reactive | self_exciting | 1.0 | 5.380 |
| self_exciting | nominal | 2.0 | 6.500 |
| self_exciting | queue_reactive | 2.0 | 4.230 |
| self_exciting | self_exciting | 2.0 | 2.380 |

Controlled finite-MDP Q learning: optimal utility 2.079711; learned utility 1.977627; exact regret 0.102084, after 100000 generative training queries. Utility is in sandbox quote-tick units, not account cents. Later continuation layers train before earlier stages. The exchange is not this MDP.

Package source SHA-256: 738e31f7df4a2000614255643847d34a1b704c78495842c18886fd3da1a577fe.
