# Simulator economics audit — v0.4.0

Full paired audit: 32 seeds, 1000 one-millisecond world steps per episode plus delayed exits/reports. Money is in cents, one cent per tick/unit. [All rows, configurations and provenance](v04_audit.json.gz).

## Independent tractable market

The oracle quotes at ±2 ticks for 100 independent customer opportunities, arrival probability 0.5, terminal crossing at two ticks plus one-cent fee. Informed moves are three ticks; high-fee maker cost is two cents. Each case retains 1000 seeds.

| World | Exact expectation | Simulated mean [95% interval] | Error / standard error |
|---|---:|---:|---:|
| uninformed | 83.095 | 83.343 [82.366, 84.324] | 0.494 |
| adverse | -66.905 | -64.443 [-71.451, -57.656] | 0.692 |
| high_fees | -16.905 | -16.707 [-17.463, -15.948] | 0.498 |

This validates spread capture, adverse selection and fee losses in a known model. It is independent of the richer simulator's profitability.

## Structural checks in the event simulator

Competitive means unit quotes with one-tick half-spread around the delayed external midpoint minus 0.15 ticks per inventory unit, post-only background, 0.15 volatility and 30% informed mixture. Each changed case retains the same seed cohort.

| Case | Mean net P&L [95% interval] | Maker edge | Holding P&L | Exit edge | Fees | Filled units | Mean residual |
|---|---:|---:|---:|---:|---:|---:|---:|
| competitive_quote | 33.906 [31.562, 36.062] | 35.344 | 0.266 | -0.891 | 0.812 | 45.062 | 0.000 |
| behind_competitors | 14.031 [11.844, 16.031] | 14.219 | 1.766 | -1.016 | 0.938 | 13.562 | 0.000 |
| fragmented_feed | 30.938 [28.688, 33.375] | 31.828 | 1.000 | -0.984 | 0.906 | 42.312 | 0.062 |
| own_book_features | 35.281 [33.156, 37.313] | 35.609 | 1.188 | -0.797 | 0.719 | 45.188 | 0.000 |
| old_volatility | -8.000 [-24.877, 8.534] | 15.281 | -18.406 | -2.719 | 2.156 | 36.875 | 0.062 |
| own_valuation | 33.906 [31.562, 36.062] | 41.766 | -6.156 | -0.891 | 0.812 | 45.062 | 0.000 |
| legacy_combination | -30.844 [-42.816, -18.968] | 39.641 | -66.812 | -1.922 | 1.750 | 27.000 | 0.000 |

Maker edge + holding P&L + hedge/exit edge − fees reconciles to net P&L per seed. The legacy combination restores old economic assumptions on the current random-stream and accounting engine; it is not an exact historical replay. Isolated changes can help or hurt because of interactions, queue rank and participation.

## Complete friction attribution

Every combination of five switches is evaluated. Exact Shapley values average over every ordering and sum per seed to all-on minus all-off P&L. Negative values reduce profit in this declared comparison.

| Switch | P&L contribution [paired 95% interval] |
|---|---:|
| informed_consumers | -3.677 [-5.460, -2.072] |
| transport_delay | -7.859 [-10.034, -5.462] |
| fees | -0.456 [-0.552, -0.368] |
| taking_competitors | -0.047 [-0.415, 0.266] |
| exit | -1.414 [-1.707, -1.162] |

All off: 46.484; all on: 33.031; total difference: -13.453 cents. All-off holds residual inventory at the last external mark. Exit-on pays executable unwind costs; this difference is not a free guaranteed way to avoid losses. Intervals are exploratory whole-episode resampling and not multiplicity adjusted.

## What was repaired

- Competitive baseline quotes replace an automatically disadvantaged reference.
- External marks exclude our quotes; coherent snapshots prevent transient-book artefacts.
- Customer opportunities consume a policy-independent random stream.
- Counterparties have finite budgets and inventory reservations; matching conserves wealth.
- Risk horizons are distinct; covariance avoids one-millisecond attenuation.
- Entry edge and forecast targets share the same observed midpoint reference.
- Queue volume decays with time and keep/replace uses both inventory-risk moments.
- Exit, recovery and capacity models act on real orders with pending-liability accounting.

The corrected forecast target is future mark minus the frozen observed midpoint. Adding it to observed entry edge gives future mark minus execution price exactly; the intervening move is neither omitted nor credited twice. Actual ledger P&L remains holding gains plus execution edge minus fees.

Synthetic reference profit checks mechanics under declared assumptions. Stress losses, forecast errors, activity matching and empirical calibration remain research questions. No negative seed was removed.

Package source SHA-256: `4b339d8407ea1389d843353f50aa7ebaa7b591fc145f8958df5f71298ecfcfa6`.

Reproduce with `uv run mmrl audit --steps 1000 --seeds 32 --output artifacts/audit.json.gz`, then run this script on that file.
