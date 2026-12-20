# Conditional ES quote-value diagnostic

Same inspected ES tape, matching, fees, transport and risk limits.
Observed-participant labels are not own causal execution labels.
Empirical promotion is **not approved**, regardless of this reused-date result.

Common validation choice: **value_w1.0_p1.0**.

## All test candidates and references

| Scenario | Policy | P&L, USD | Edge | Holding | Fees | Fills | Residual |
|---|---|---:|---:|---:|---:|---:|---:|
| trade_through | value_w0.0_p0.15 | 335.25 | -25.00 | 381.25 | 21.00 | 21 | -1 |
| trade_through | value_w0.0_p1.0 | -14.00 | -6.25 | 6.25 | 14.00 | 14 | 0 |
| trade_through | value_w0.5_p0.15 | 111.00 | -6.25 | 131.25 | 14.00 | 14 | 0 |
| trade_through | value_w0.5_p1.0 | 213.00 | -18.75 | 243.75 | 12.00 | 12 | 0 |
| trade_through | value_w1.0_p0.15 | -1959.25 | -2031.25 | 425.00 | 353.00 | 353 | 1 |
| trade_through | value_w1.0_p1.0 | -1344.50 | -1400.00 | 287.50 | 232.00 | 232 | 0 |
| trade_through | legacy_0.0 | -430.25 | -568.75 | 237.50 | 99.00 | 99 | 1 |
| trade_through | legacy_0.5 | 465.00 | -937.50 | 1562.50 | 160.00 | 160 | 0 |
| trade_through | legacy_1.0 | -969.50 | -1075.00 | 287.50 | 182.00 | 182 | 2 |
| trade_through | cadence_only | 93.75 | -193.75 | 312.50 | 25.00 | 25 | 1 |
| visible_queue | value_w0.0_p0.15 | 642.00 | 81.25 | 618.75 | 58.00 | 58 | 0 |
| visible_queue | value_w0.0_p1.0 | 167.50 | 31.25 | 156.25 | 20.00 | 20 | 0 |
| visible_queue | value_w0.5_p0.15 | 117.50 | 50.00 | 87.50 | 20.00 | 20 | 0 |
| visible_queue | value_w0.5_p1.0 | 134.00 | 37.50 | 112.50 | 16.00 | 16 | 0 |
| visible_queue | value_w1.0_p0.15 | -4711.25 | 4768.75 | -7075.00 | 2405.00 | 2405 | 1 |
| visible_queue | value_w1.0_p1.0 | -2636.75 | 2568.75 | -3912.50 | 1293.00 | 1293 | 1 |
| visible_queue | legacy_0.0 | 227.50 | 431.25 | 56.25 | 260.00 | 260 | 2 |
| visible_queue | legacy_0.5 | -529.50 | 637.50 | -775.00 | 392.00 | 392 | 2 |
| visible_queue | legacy_1.0 | -809.50 | 712.50 | -1100.00 | 422.00 | 422 | 2 |
| visible_queue | cadence_only | 787.00 | 12.50 | 862.50 | 88.00 | 88 | 2 |

## Observed-order forecast checks

| Fold | Orders | Fills | Brier | Prior Brier | Markout MAE, ticks | Zero MAE |
|---|---:|---:|---:|---:|---:|---:|
| calibration | 1893 | 84 | 0.035645 | 0.042490 | 0.417810 | 0.404762 |
| validation | 2976 | 136 | 0.035228 | 0.043721 | 0.410328 | 0.474265 |
| test | 21815 | 1775 | 0.065567 | 0.076880 | 0.490540 | 0.503099 |

## Validation ranks

trade_through: selected `value_w1.0_p1.0`, scores `{'value_w1.0_p0.15': -47821.28566937357, 'value_w1.0_p1.0': -24018.640018572525}`.
visible_queue: selected `value_w0.0_p0.15`, scores `{'value_w0.0_p0.15': -2170.575259243964, 'value_w1.0_p0.15': -65561.73509820673, 'value_w1.0_p1.0': -28116.98014167216}`.

Legacy compatibility checks: 12, all passed.
Signed-trade and edge + holding - fees identities reconcile; residuals stay marked.
The JSON retains validation rows, all exposure/markout diagnostics and all losses.
Package source: `e74992cc2471ada053b2816656e14b43d8af12fb13908366a989ffe62b60de9d`.
