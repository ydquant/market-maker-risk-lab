# Execution-conditioned policy validation

Frozen development choice: **deployment_aligned_w0.5_r0.03**. All development candidates remain below.
Market mechanics, fees, transport, limits and liquidation are unchanged.
This is a finite synthetic evaluation, not validation of real ES profitability.
The declared sessions use one synthetic cash instrument, 1,000 world steps
and a one-cent tick value.
The existing scenario charges zero maker fee and one cent per taker unit;
funding, capital and operating rates are zero. F05 separately stresses economic costs.

## Development menu

| Candidate | Worst-regime development score, cents |
|---|---:|
| aligned_w0.0_r0.01 | -16.8743 |
| aligned_w0.0_r0.03 | -13.4988 |
| aligned_w0.0_r0.1 | -7.9126 |
| aligned_w0.5_r0.01 | -12.9246 |
| aligned_w0.5_r0.03 | -10.0932 |
| aligned_w0.5_r0.1 | -9.9129 |
| aligned_w1.0_r0.01 | -13.9367 |
| aligned_w1.0_r0.03 | -7.3203 |
| aligned_w1.0_r0.1 | -10.1587 |
| volatility_w0.0_a0.5 | -10.0065 |
| volatility_w0.0_a1.0 | -12.1174 |
| volatility_w0.0_a2.0 | -9.0326 |
| volatility_w0.5_a0.5 | -9.6838 |
| volatility_w0.5_a1.0 | -7.4156 |
| volatility_w0.5_a2.0 | -9.3269 |
| volatility_w1.0_a0.5 | -10.9659 |
| volatility_w1.0_a1.0 | -8.4645 |
| volatility_w1.0_a2.0 | -9.6764 |
| deployment_aligned_w0.0_r0.01 | -12.5059 |
| deployment_aligned_w0.0_r0.03 | -11.8081 |
| deployment_aligned_w0.0_r0.1 | Fails activity constraints |
| deployment_aligned_w0.5_r0.01 | -17.2453 |
| deployment_aligned_w0.5_r0.03 | -7.0328 |
| deployment_aligned_w0.5_r0.1 | Fails activity constraints |
| deployment_aligned_w1.0_r0.01 | -17.9741 |
| deployment_aligned_w1.0_r0.03 | -9.4608 |
| deployment_aligned_w1.0_r0.1 | -12.1312 |
| deployment_volatility_w0.0_a0.5 | -11.1370 |
| deployment_volatility_w0.0_a1.0 | -8.1621 |
| deployment_volatility_w0.0_a2.0 | -9.3189 |
| deployment_volatility_w0.5_a0.5 | -9.9752 |
| deployment_volatility_w0.5_a1.0 | -9.4232 |
| deployment_volatility_w0.5_a2.0 | -8.3647 |
| deployment_volatility_w1.0_a0.5 | -14.5939 |
| deployment_volatility_w1.0_a1.0 | -9.2052 |
| deployment_volatility_w1.0_a2.0 | -8.8522 |

## Frozen holdout

Full promotion approved: **False**.
All four regimes and all four comparators must pass the declared gates.
The family contains 20 comparisons,
using 20000 paired whole-session bootstrap resamples.
No alternative candidate is selected on these outcomes.

| Regime | Reference | Gain, cents | Simultaneous interval | Activity | Risk | Pass |
|---|---|---:|---|---|---|---|
| ordinary | competitive | 0.217 | [-0.507, 0.935] | True | True | False |
| ordinary | original_fitted | 11.289 | [10.356, 12.217] | True | True | True |
| ordinary | linear_same_data | 13.230 | [12.249, 14.199] | True | True | True |
| ordinary | linear_deployment_data | 10.079 | [9.176, 11.000] | True | True | True |
| stressed | competitive | -0.394 | [-1.619, 0.817] | True | True | False |
| stressed | original_fitted | 8.759 | [7.576, 9.953] | True | True | True |
| stressed | linear_same_data | 10.954 | [9.700, 12.230] | True | True | True |
| stressed | linear_deployment_data | 8.090 | [6.854, 9.345] | True | True | True |
| jump | competitive | 7.322 | [5.155, 9.569] | True | True | True |
| jump | original_fitted | 7.955 | [6.386, 9.466] | True | True | True |
| jump | linear_same_data | 8.554 | [7.028, 10.096] | True | True | True |
| jump | linear_deployment_data | 7.139 | [5.716, 8.578] | True | False | False |
| thin | competitive | 0.108 | [-0.940, 1.198] | True | True | False |
| thin | original_fitted | 3.389 | [2.256, 4.497] | True | True | True |
| thin | linear_same_data | 4.891 | [3.763, 6.043] | True | True | True |
| thin | linear_deployment_data | 2.963 | [1.887, 4.086] | True | True | True |

## Comparator-specific outcomes

| Reference | Positive P&L gain in every regime | All reference checks pass |
|---|---|---|
| competitive | False | False |
| original_fitted | True | True |
| linear_same_data | True | True |
| linear_deployment_data | True | False |

## Absolute profitability bounds

| Regime | Mean P&L, cents | Simultaneous interval, cents |
|---|---:|---|
| ordinary | 34.609 | [33.710, 35.515] |
| stressed | 41.566 | [40.337, 42.793] |
| jump | 24.375 | [22.599, 26.123] |
| thin | 51.029 | [50.022, 52.068] |

## Absolute profit and activity

| Regime | Policy | Mean P&L, cents | Mean DD, cents | ES97.5, cents | Units |
|---|---|---:|---:|---:|---:|
| ordinary | competitive | 34.392 | 4.114 | -11.360 | 44796 |
| ordinary | original_fitted | 23.320 | 4.686 | -4.120 | 29895 |
| ordinary | linear_same_data | 21.380 | 4.418 | -2.480 | 25150 |
| ordinary | linear_deployment_data | 24.530 | 4.168 | -4.920 | 30680 |
| ordinary | deployment_aligned_w0.5_r0.03 | 34.609 | 4.738 | -11.840 | 47633 |
| stressed | competitive | 41.959 | 8.521 | 0.280 | 49410 |
| stressed | original_fitted | 32.806 | 7.295 | 1.680 | 35062 |
| stressed | linear_same_data | 30.611 | 7.271 | 4.160 | 30455 |
| stressed | linear_deployment_data | 33.475 | 6.998 | -2.000 | 35232 |
| stressed | deployment_aligned_w0.5_r0.03 | 41.566 | 7.053 | -6.600 | 47885 |
| jump | competitive | 17.053 | 23.468 | 92.840 | 57247 |
| jump | original_fitted | 16.421 | 13.623 | 35.840 | 43177 |
| jump | linear_same_data | 15.822 | 13.125 | 36.400 | 37934 |
| jump | linear_deployment_data | 17.236 | 13.143 | 29.200 | 42011 |
| jump | deployment_aligned_w0.5_r0.03 | 24.375 | 12.311 | 30.480 | 49979 |
| thin | competitive | 50.920 | 5.620 | -24.000 | 49215 |
| thin | original_fitted | 47.639 | 5.326 | -20.400 | 42231 |
| thin | linear_same_data | 46.138 | 5.332 | -19.400 | 37485 |
| thin | linear_deployment_data | 48.066 | 4.816 | -21.480 | 39877 |
| thin | deployment_aligned_w0.5_r0.03 | 51.029 | 5.120 | -25.040 | 47276 |

## Accounting and residuals

Mean money columns are cents per synthetic episode; residuals stay marked.
These accounting terms are not a causal attribution of model improvements.

| Regime | Policy | Edge | Holding | Fees | Sessions with residual inventory |
|---|---|---:|---:|---:|---:|
| ordinary | competitive | 33.407 | 1.748 | 0.763 | 4 |
| ordinary | original_fitted | 22.256 | 1.952 | 0.888 | 3 |
| ordinary | linear_same_data | 20.118 | 2.094 | 0.832 | 2 |
| ordinary | linear_deployment_data | 23.625 | 1.619 | 0.714 | 3 |
| ordinary | deployment_aligned_w0.5_r0.03 | 34.377 | 1.093 | 0.860 | 5 |
| stressed | competitive | 42.201 | 0.585 | 0.826 | 3 |
| stressed | original_fitted | 32.669 | 1.004 | 0.867 | 2 |
| stressed | linear_same_data | 30.654 | 0.790 | 0.832 | 1 |
| stressed | linear_deployment_data | 33.722 | 0.486 | 0.733 | 2 |
| stressed | deployment_aligned_w0.5_r0.03 | 42.075 | 0.314 | 0.823 | 3 |
| jump | competitive | 43.469 | -24.881 | 1.534 | 12 |
| jump | original_fitted | 34.270 | -16.881 | 0.969 | 11 |
| jump | linear_same_data | 32.325 | -15.533 | 0.971 | 16 |
| jump | linear_deployment_data | 34.707 | -16.565 | 0.906 | 13 |
| jump | deployment_aligned_w0.5_r0.03 | 39.202 | -14.008 | 0.818 | 11 |
| thin | competitive | 52.944 | -1.141 | 0.883 | 49 |
| thin | original_fitted | 48.807 | -0.240 | 0.927 | 55 |
| thin | linear_same_data | 47.166 | -0.150 | 0.878 | 54 |
| thin | linear_deployment_data | 48.742 | 0.110 | 0.786 | 50 |
| thin | deployment_aligned_w0.5_r0.03 | 53.110 | -1.232 | 0.850 | 49 |

Bootstrap intervals are approximate. Tail checks are descriptive, not tail
confidence bounds. Shared seeds, finite episodes and specified generators remain
limitations. Positive synthetic P&L is not a live execution or firm-parity claim.

Package source: `e74992cc2471ada053b2816656e14b43d8af12fb13908366a989ffe62b60de9d`.
Frozen development SHA-256: `5b2f9b2f671edbc9e5f454688887cf43e4380500e7248d0894ae8fb2e21f7b27`.
