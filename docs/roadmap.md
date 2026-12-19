# Build roadmap

The full milestone plan is in section 18 of the [blueprint](blueprint.md).

The first release implements the reference exchange, cash accounting, delayed order
handling, pending-risk reservations, analytical benchmarks and small synthetic pilots.
The following work remains substantive research and engineering:

1. Audit available order-level/depth data and implement one normalised replay adapter.
2. Compare reconstructed queues with hand-inspected events and alternate assumptions.
3. Add fill-conditioned markout labels, forecast calibration and chronological splits.
4. Replace conservative spread and refresh heuristics with explicit decision-value models.
5. Estimate hedge ratios and integrate futures/margin/borrow accounting into the simulator.
6. Add constrained portfolio allocation with pending-order factor/capital reservations.
7. Complete the five proposed research studies, starting with joint infrastructure stress.
8. Add an interactive replay dashboard and publish evidence-backed research reports.

Each feature needs a small correctness fixture and a declared research benchmark.
Publish negative results. Keep the initial synthetic demo runnable while adding a
data adapter; contributors should not need a private feed to understand the code.
