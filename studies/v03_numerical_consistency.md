# Numerical quote-decision diagnostic

Frozen fitted model weights were evaluated under repeated batch, scalar-per-input and reversed-batch layouts. Three separate diagnostic seeds (810000–810002), 300 world steps each, use the same two-asset synthetic futures configuration and typed uncertainty controls. This is a bounded compatibility check, not a performance cohort or proof of universal numerical invariance.

[Every configuration, metric, frozen model and decision difference](v03_numerical_consistency.json.gz).

| Layout versus batch | Scheduled decision comparisons | Changed quotes | P&L differences (cents) |
|---|---:|---:|---|
| batch_repeat | 90 | 0 | [0.0, 0.0, 0.0] |
| scalar | 90 | 0 | [0.0, 0.0, 0.0] |
| reversed | 90 | 0 | [0.0, 0.0, 0.0] |

The denominator is scheduled quote decisions, including withdrawal/unavailable-book decisions, not trade count. A side with zero size has no supplied price. Identical runs also require every metric to match exactly. Differences after an initial decision flip can compound through the book; they are not independent samples. All runs used the recorded NumPy/SciPy versions with `OPENBLAS_NUM_THREADS=1`.

The larger protocol—precision/thread/hardware changes, rare boundary states, decision margins and production matching—remains proposed. The [research map](../docs/research_frontier.md) connects this check to Optiver’s December 2026 batching discussion without treating its internal figures as our results.

Reproduce with `OPENBLAS_NUM_THREADS=1 uv run python scripts/check_numerical_consistency.py --example studies/v03_futures_example.json.gz --output artifacts/numerics.json.gz`.
