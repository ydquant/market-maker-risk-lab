# Current status

Version 0.1 is a working synthetic foundation. The full research programme is still
in development. This page separates code that runs from claims that need evidence.

| Area | Status |
|---|---|
| FIFO execution, finite depth, partial fills, post-only and self-trade rules | Implemented and tested |
| Cash ledger, futures cost-basis ledger and variation settlement | Implemented and tested; futures not integrated into simulator yet |
| Separate observed/exchange state and pending-order risk | Implemented and tested |
| Fixed, inventory-skew and approximate AS quoting | Runnable synthetic controllers |
| Inventory-constrained HJB reference | Numerical implementation with enumeration/refinement tests |
| Six experimental directions | Runnable pilot comparisons; see exact limitations in experiments.md |
| Shared two-instrument execution and capital | Implemented with a basic coordinated skew controller |
| Five original research ideas | Protocols and tested primitives; no novelty or performance claim |
| Reproducible outputs, CLI, optional plots and CI | Implemented |
| Historical order-book adapter and empirical calibration | Planned; no licensed dataset is bundled |
| Full robust/queue/portfolio optimisation and fitted forecasts | Planned |
| Interactive dashboard and live gateway | Planned dashboard; live trading outside the first release |

The next substantive milestone is a normalised event-data adapter and quality audit,
followed by better queue/markout estimation. No period already inspected during
development will be described as an untouched holdout.

The package is usable today for inspecting execution, reproducing the mathematical
checks and extending the synthetic experiments. It is not a validated trading system.
