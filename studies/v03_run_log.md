# v0.3 execution record

This note records validation failures and reruns as well as successful outputs.
It is not a selection log for profitable seeds.

1. Development checks used 50000-series policy seeds, 41000-series baseline checks
   and separate small calibration/test fixtures. These identified structural
   economics, time-unit and research-integration issues before final reporting.
2. An early full test run overlapped source edits. Its provenance checks correctly
   rejected the economic audit; mixed loaded/source code also exposed an unserialised
   training configuration. No results from that run are published as final evidence.
3. The next core suite passed 210 checks at 96.81% branch-inclusive coverage; the
   documentation check failed because the long-run reports did not yet exist.
4. A clean futures example then exposed an opening-state bug: carried futures had
   a known transfer price but no observed starting mark before the first feed.
   The fix initialises that known mark for futures. A regression checks pre-feed
   equity/margin, delayed execution, reconciliation and futures-model calibration.
5. The first long research/audit batches were interrupted before producing final
   bundles. They were restarted against the corrected package with the same declared
   cohorts and parameters. No evaluation-based parameter selection took place.
6. Review found that the generic two-unit hedge deadband could suppress a one-unit
   capacity-policy recommendation. The fix lets capacity policies execute legal
   single-unit hedges. New regressions follow both static and dynamic recommendations
   through actual fills. The statistical batches were interrupted and restarted
   with the same cohorts; no evaluation result selected a parameter.
7. A forecast-value audit found different references in quote edge and the markout
   label. Labels now use the frozen submission-time observed midpoint, so entry edge
   plus the target exactly equals future marked value minus execution price. Buy/sell
   regression oracles cover the intervening price move. Recorded batches restart
   against this correction without changing parameters or evaluation seeds.
8. Final outputs, source fingerprint and validation are recorded in the accompanying
   audit/research reports and the repository's CI run. Historical v0.1/v0.2 files
   remain unchanged. Current-engine legacy pilots are separately labelled.

The default world changed deliberately as well as receiving code fixes: competitive
one-tick half-spread unit quotes with mild inventory skew, 0.15 volatility, a 30% informed mixture and passive background
liquidity define the ordinary reference. They are declared assumptions, not facts
estimated from ES/NQ. Higher volatility, fully informed flow, aggressive competition,
fragmented observations, own-book marks and incomplete exits remain explicit audit
or regime cases. A better result in the new default alone cannot identify which
change caused it or establish a real-market edge.

The archived v0.2 E02 fitted cohort contains 100 episodes: mean execution edge
+39.455 cents, holding P&L −53.720, fees 2.760 and net −17.025. Mean residual
inventory was 0.1 units. This is an accounting decomposition, not a claim that
all holding losses are adverse selection. The new factorial estimates separate
counterfactual effects under declared synthetic mechanisms.

Final release validation: 226 tests passed in the locked Python 3.12.16 environment,
with 96.84% branch-inclusive coverage. Ruff, strict mypy and local documentation
links passed. The walkthrough completed from a fresh namespace. Saved R01, R03,
R04 and R05 trading rows reproduced every metric; the final wheel installed outside
the checkout also reproduced R05. The wheel contains its offline replay template,
and the source distribution includes the frozen reports, notebook and follow-on
protocols. The full final cohort uses source fingerprint
`71447c94d0a828094a6c12ab9213d38dd60a505b944ba848fc71780358dbedc0`.
All 15 study IDs, 100 seeds per trading policy, four regime cells and selected
interactions completed; no final seed was excluded or used for parameter tuning.
