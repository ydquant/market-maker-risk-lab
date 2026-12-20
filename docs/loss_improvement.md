# Diagnosing the ES losses

The v0.5 trade-through choice lost $969.50: execution edge -$1,075, holding gains
$287.50, and fees $182. Its visible-queue choice lost $529.50: execution edge
$637.50, holding losses $775 and fees $392. Both retained two contracts. These
identities describe virtual, receive-clock, no-impact replay, not real executions.

Removing all fees would still leave both original choices with losses:
-$787.50 and -$137.50 respectively. Fees worsen the result but do not explain it
alone. The trade-through assumption also deliberately excludes at-price fills:
it concentrates executions in aggressive flow that trades beyond the resting
quote. It is an adverse execution stress scenario, not an unbiased estimate of
market-maker spread revenue. That condition is preserved in the comparison.

The controller waited one second between decisions. It placed quotes at midpoint
plus/minus one tick, rounded outward. In a one-tick market this normally means
quoting one level behind each touch. An inventory skew of only 0.15 ticks/unit
can still leave an inventory-reducing quote behind the touch. After a cancel it
can wait another decision interval before replacing the order. The unconditional
one-second ridge forecast also underperformed its zero MAE reference, while
single-window P&L selection preferred policies that failed in the later regime.

Version 0.6 adds measured fill ages, post-fill markouts, hourly marked P&L,
inventory residence, signed exposure, cancel-race fills and quote service. Its
[fixed protocol](../studies/improvement_protocol.toml) compares cadence, touch,
inventory, microprice and fitted short-horizon changes independently. The matching
rules, tape, fees, transport, post-only rejects, risk limits and pending liability
are shared with the legacy controller. Every old validation/test result must
reproduce before the new comparison is accepted.

The new model uses stationary imbalance, nonlinear imbalance, imbalance times
spread, five-level depth imbalance, log depth and spread. Ridge fitting uses only
labels fully matured before 06:00 UTC. Shrinkage (including a zero head) is selected
on 06:00–08:00 MSE, matching the conditional-mean model's fitting loss. Both MSE
and MAE references remain visible. No signal is inferred from conditional fills.

Policy selection uses 08:00–12:00 only, penalizes hourly instability and drawdown,
and imposes minimum fills and quoted unit-time. The primary policy must meet those
constraints in both fill scenarios and maximize its worst validation score.
All candidates, separately selected policies and test losses remain in the report.
There is no withdrawal candidate that can win by doing nothing.

```bash
uv run mmrl improve --mbo data/raw/databento_sample/mbo.csv.gz \
  --spec configs/feeds/es_sample.json --legacy-record studies/v05_empirical.json.gz \
  --fit-end 2025-09-22T06:00:00Z --calibration-end 2025-09-22T08:00:00Z \
  --validation-end 2025-09-22T12:00:00Z --replay-end 2025-09-22T15:59:50Z \
  --output artifacts/improvement.json.gz
uv run python scripts/summarize_improvement.py artifacts/improvement.json.gz \
  --output artifacts/improvement.md --figure artifacts/improvement.svg
```

Faster decision computation is a strategy assumption, while gateway and report
delays stay at 1 ms. The virtual market still runs on provider receive time;
separate exchange-event and public-delivery clocks remain outside this benchmark.
Quotes consume finite historical flow under the original scenario rules and lose
queue priority on replacement. Residuals are marked; there is no free flattening.
Hour attribution uses sampled equity differences, not independent daily returns.

The date and v0.5 test outcomes were already inspected. New test outcomes are
therefore development diagnostics on a reused period. Better results on it need
independent days and actual own-order records before any live-edge claim.

## What the completed comparison established

The [complete comparison](../studies/v06_improvement.md) does **not** validate a
replacement trading policy. The common validation ranking chooses `legacy_1.0`:
its test marked P&L is still -$969.50 in trade-through and -$809.50 in visible
queue, worse than the original visible-queue selection's -$529.50. Every common
validation risk score is negative. A maximum among negative scores is a ranking,
not approval to trade. No new controller replaces a default trading policy.

The short-horizon model reduces test MSE from 0.0438545 to 0.0431833 tick-squared,
a descriptive 1.53% improvement against zero at the same 100 ms horizon. Its MAE
remains worse than zero. This does not establish a profitable execution signal:
prices conditional on our fills differ from prices at ordinary clock times.

The faster-refresh-only ablation earns +$93.75 and +$787.00 on the later window,
but loses on validation and is not the selected policy. Its trade-through maximum
drawdown rises from $1,421 to $2,014.50, and absolute inventory exposure increases
in both scenarios. Positive later-window P&L therefore does not establish safer
liquidity provision. Most of its positive P&L comes from inventory holding gains;
its visible-queue execution edge is only $12.50 before $88 of fees.

Quoting at the touch substantially increases activity and fees. Some new policies
reduce inventory residence while losing much more on the positions they take.
Duration alone is an inadequate risk measure: exposure conditional on subsequent
price movement matters. These failed hypotheses remain in the comparison.

The [price-event audit](../studies/v06_loss_diagnosis.json.gz) separates the two
original execution edges exactly:

| Original policy | Pricing edge before fill event | Fill-event mark change | Execution edge |
|---|---:|---:|---:|
| Trade-through | -$750.00 | -$325.00 | -$1,075.00 |
| Visible queue | $2,500.00 | -$1,862.50 | $637.50 |

Pre-event pricing edge is measured against the previous public midpoint; it is
not a causal estimate of private information. Mean 100 ms post-fill markouts are
-0.533 and -0.117 ticks respectively, before fees. These are diagnostics, not
additional charges to the P&L identity. Quote age also is not the same as stale
pricing: a quote can remain valid for a long time in a quiet book.

The new clock guard records zero replay events exactly on its clock timestamps
in this sample. It repairs an information-ordering edge case for other inputs;
it does not explain the original losses or create this comparison's gains.

The next evidence needed is execution-conditioned quote value and independent
periods, rather than further tuning this inspected date until a winner appears.
Prospective own-order logs are still missing, and this no-impact receive-clock
benchmark cannot establish actual venue profitability.
