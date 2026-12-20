# Empirical feed assessment

Empirical research baseline; no institutional parity, live profitability or near-1:1 counterfactual simulation claim.

Evidence: **public_real_sample**, ESZ5.
Source fingerprint: `738e31f7df4a2000614255643847d34a1b704c78495842c18886fd3da1a577fe`.

Reconstructed 3,667,804 records into 2,930,048 complete events.
Matured observed-order landmarks: 28,600; right-censored: 0.

Provider BBO comparison: **2,031,476 matched, 0 mismatched**;
898,572 unmatched reconstructed records, 0 unmatched reference rows.
This verifies matched visible direct-book prices and quantities. It does not verify implied books, every depth level, or hypothetical own fills.

## Held-out predictions

| Target | Test score | Simple reference | Test observations |
|---|---:|---:|---:|
| Observed-order execution Brier | 0.0670549 | 0.0764813 | 21,826 |
| Unconditional return MAE, ticks | 0.298973 | 0.268421 | 14,399 |
| Conditional markout MAE, ticks | 0.504091 | 0.493778 | 1,776 |

Lower is better. Execution and markout labels describe other observed participants after their Add event, including their later cancellation/repricing decisions. They do not measure our own fills.

## Generated-market fidelity

| Diagnostic | Mean generated/test Wasserstein distance | Validation/test distance |
|---|---:|---:|
| spread | 0.00564972 | 0.0225989 |
| depth | 69.1808 | 87.8305 |
| imbalance | 0.224004 | 0.195342 |
| returns | 0.172414 | 0.136364 |
| absolute_returns | 0.172414 | 0.136364 |

Distances have each diagnostic's units; they cannot be added or interpreted as a realism percentage. Generation uses training data only. Clock samples and first held-out slices are matched in length; a few short paths cannot establish tail or impact fidelity.

## Historical no-impact scenarios

| Policy | Test marked P&L, cents | Filled units | Fees, cents | Residual units | Drawdown, cents |
|---|---:|---:|---:|---:|---:|
| trade_through/forecast=0.0 | -43025.000 | 99 | 9900 | 1 | 148575.000 |
| trade_through/forecast=0.5 | 46500.000 | 160 | 16000 | 0 | 85375.000 |
| trade_through/forecast=1.0 | -96950.000 | 182 | 18200 | 2 | 142100.000 |
| visible_queue/forecast=0.0 | 22750.000 | 260 | 26000 | 2 | 120775.000 |
| visible_queue/forecast=0.5 | -52950.000 | 392 | 39200 | 2 | 114225.000 |
| visible_queue/forecast=1.0 | -80950.000 | 422 | 42200 | 2 | 118300.000 |

Selection used validation marked P&L within each declared fill scenario; every test candidate is retained.

- trade_through: validation selected `trade_through/forecast=1.0`.
- visible_queue: validation selected `visible_queue/forecast=0.5`.

Trade-through and visible-queue assumptions are alternative scenarios, not guaranteed upper/lower bounds. Old orders can fill before same-boundary cancels; pending liabilities survive delayed reports. Marked terminal positions remain open. No market response, executable final exit, financing or actual venue fee/margin schedule is claimed. JSON includes fixed-fill fee sensitivity, which does not reoptimise decisions or account for fee-driven margin changes. The virtual market uses provider receive time; separate exchange-event and delayed-public-delivery clocks are not reconstructed for these scenarios, so they do not validate venue latency.

## Attribution for validation-selected policies

| Fill scenario | Execution edge, cents | Holding P&L, cents | Fees, cents | Net, cents |
|---|---:|---:|---:|---:|
| trade_through | -107500.000 | 28750.000 | 18200 | -96950.000 |
| visible_queue | 63750.000 | -77500.000 | 39200 | -52950.000 |

Net equals execution edge plus holding P&L minus fees. The event mark used for edge is the completed fill event's midpoint; price movement is not charged twice.

## Measured local performance

Local CSV reconstruction: 48,871 records/second on the recorded environment.
Single-row fitted inference p99: 11,695 ns.
These are local Python/file measurements, with decompression and allocation overhead. They are not exchange transport latency or a comparison to proprietary firms.

## Evidence still required

- Independent days, contracts, regimes and licensed market depth including NQ
- Own timestamped predictions, order acknowledgements, fills and cancels
- Causal market-response validation and venue-specific implied/matching mechanisms
- Measured live transport, operational controls and net returns on actual capital
