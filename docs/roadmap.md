# Build order and next work

The synthetic build now follows the computational layers in the [blueprint](blueprint.md):

1. FIFO exchange, exact ledgers, delayed observed state and pending reservations.
2. Analytical AS/HJB references and independent mathematical tests.
3. Three expanded stress generators with finite execution.
4. Causal probes, fill/markout fitting, frozen seed folds and forecast validation.
5. Finite price/size/withdrawal decisions, adaptive limits, latency and queue values.
6. Estimated cost-aware hedging, integrated futures margin and portfolio allocation.
7. Six model experiments, four portfolio studies and five exploratory research runners.
8. Reproducible result/model records, offline replay, package distribution and CI.

The [status matrix](status.md) records where a research idea is a controlled model
rather than a full order-book policy. The remaining work is about stronger evidence:
longer repeated sessions, queue model sensitivity, alternative dependence structures,
more precise activity matching, and eventual lawful event-data calibration. R01/R04
can next be connected to executable exchange exit/recovery episodes; R03 can add
separately calibrated latency and hedge ensembles. None is claimed complete as an
empirically validated strategy.

Keep the project useful without paid data. Publish failed hypotheses and avoid
renaming inspected evaluation seeds as new holdouts. Live routing is a separate
engineering project, not the next checkbox for a CV research repository.
