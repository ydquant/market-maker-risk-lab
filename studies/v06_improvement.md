# Loss diagnosis and model/control comparison

Input: **ESZ5**, public_real_sample.
Tape, fill rules, costs, transport delays and hard limits are unchanged.
Decision cadence and quoted prices are strategy choices. This is development data,
not a fresh independent holdout.

## All test candidates

| Scenario | Policy | P&L, cents | Edge | Holding | Fees | Fills | Unit-seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| trade_through | legacy_0.0 | -43025.00 | -56875.00 | 23750.00 | 9900 | 99 | 16769.31 |
| trade_through | legacy_0.5 | 46500.00 | -93750.00 | 156250.00 | 16000 | 160 | 12123.60 |
| trade_through | legacy_1.0 | -96950.00 | -107500.00 | 28750.00 | 18200 | 182 | 18764.76 |
| trade_through | cadence_only | 9375.00 | -19375.00 | 31250.00 | 2500 | 25 | 21538.74 |
| trade_through | touch_only | -586675.00 | -558125.00 | 63750.00 | 92300 | 923 | 10978.89 |
| trade_through | touch_fast | -221425.00 | -363125.00 | 205000.00 | 63300 | 633 | 10664.08 |
| trade_through | inventory_fast | -219475.00 | -370000.00 | 215625.00 | 65100 | 651 | 10264.09 |
| trade_through | microprice_inventory | -88700.00 | -144375.00 | 81875.00 | 26200 | 262 | 4112.39 |
| trade_through | fitted_inventory | -131100.00 | -188750.00 | 91250.00 | 33600 | 336 | 5126.65 |
| visible_queue | legacy_0.0 | 22750.00 | 43125.00 | 5625.00 | 26000 | 260 | 17026.97 |
| visible_queue | legacy_0.5 | -52950.00 | 63750.00 | -77500.00 | 39200 | 392 | 12682.83 |
| visible_queue | legacy_1.0 | -80950.00 | 71250.00 | -110000.00 | 42200 | 422 | 17309.19 |
| visible_queue | cadence_only | 78700.00 | 1250.00 | 86250.00 | 8800 | 88 | 17641.50 |
| visible_queue | touch_only | -513550.00 | 560625.00 | -789375.00 | 284800 | 2848 | 10659.17 |
| visible_queue | touch_fast | -793075.00 | 1105000.00 | -1419375.00 | 478700 | 4787 | 10021.60 |
| visible_queue | inventory_fast | -781075.00 | 1145000.00 | -1434375.00 | 491700 | 4917 | 9676.45 |
| visible_queue | microprice_inventory | -325600.00 | 246250.00 | -431250.00 | 140600 | 1406 | 2685.96 |
| visible_queue | fitted_inventory | -375925.00 | 400625.00 | -571250.00 | 205300 | 2053 | 3689.45 |

## Validation selection

Objective: mean hourly marked P&L minus hourly standard deviation minus 0.1 drawdown.
Minimum validation fills: 10; minimum quote fraction: 0.25.
The primary choice maximizes the worst validation score across both fill assumptions.

No common candidate achieved a nonnegative validation objective.
The ranking below does not approve a replacement trading policy.

Common policy: **legacy_1.0**.
- trade_through: -969.50 USD, 182 fills, 2 residual units.
- visible_queue: -809.50 USD, 422 fills, 2 residual units.
- Separately selected trade_through: `fitted_inventory`.
- Separately selected visible_queue: `legacy_0.5`.

## Original selections versus the common choice

| Scenario | Old P&L, USD | Common P&L, USD | Old drawdown, USD | Common drawdown, USD |
|---|---:|---:|---:|---:|
| trade_through | -969.50 | -969.50 | 1421.00 | 1421.00 |
| visible_queue | -529.50 | -809.50 | 1142.25 | 1183.00 |

## Original selected-policy diagnosis

The v0.5 choices were legacy_1.0 in trade-through and legacy_0.5 in visible queue.
Net equals execution edge plus holding P&L minus fees; price losses are counted once.

| Original choice | Fill age, s | Cancel-pending fills | 100ms markout | 1s markout |
|---|---:|---:|---:|---:|
| trade_through/legacy_1.0 | 3.0949608174340653 | 1 | -0.532967032967033 | -0.489010989010989 |
| visible_queue/legacy_0.5 | 3.4381437320663264 | 16 | -0.11734693877551021 | -0.14540816326530612 |

The aggregate JSON retains hourly P&L/fills, inventory residence, signed exposure,
quoted unit-time, post-fill markouts and their censoring for every candidate.
Quote age runs from intent to fill on the virtual receive clock.

## Short-horizon forecast

Shrinkage weight chosen on calibration: 1.0.
Test scores: `{'count': 143999, 'mse_ticks_squared': 0.04318333934881603, 'zero_mse_ticks_squared': 0.043854471211605635, 'mae_ticks': 0.048757388821074964, 'zero_mae_ticks': 0.04423641830846047}`.
The forecast is trained before 06:00, shrunk on 06:00–08:00, and frozen before
08:00–12:00 policy validation. MSE matches the conditional-mean fitting objective;
MAE and zero-head references remain visible. Zero shrinkage can win.

Legacy compatibility checks: 12, all passed.
Market events exactly on replay clock ticks: 0.
Clock forecasts are available after timestamp ties, at t+1ns, and expire at t+100ms.
Package source: `6f53409c5d699d4e14c079499a7e8fc2bebefc2e1d06afbfd1921925d314232b`.

## Boundaries

- Inspected ES date; evaluation is a regression diagnostic, not a new holdout
- Receive-clock no-impact scenarios, not actual own executions
- Faster decisions and touch/inventory quoting are strategy changes, not easier fills
- Marked terminal inventory and censored markouts remain explicit
