# Related work and novelty boundaries

Targeted public-source check, 19 December 2026. This is a starting comparison, not
an exhaustive literature review or evidence about private trading firms. The
project's contribution is its inspectable implementation and controlled experiments;
its broad research themes have clear precedents.

| Workstream | Relevant precedent | What this repository actually adds |
|---|---|---|
| E02 / simulation | Lalor and Swishchuk study fill probabilities and adverse fills in market-making simulation [1] | A separate causal probe/markout pipeline and shared finite FIFO environment; no replication of their empirical results |
| E04 / R03 | Cartea, Donnelly and Jaimungal distinguish ambiguity in market-order arrivals, limit fills and midpoint dynamics [2] | A small bootstrap price/fill intervention comparison; no claim that typed uncertainty is new |
| E05 / portfolio | Barzykin, Bergault and Guéant model dealer external hedging versus internalising inventory [3] | A finite-grid integer hedge reference with shared books and actual transaction costs |
| R01 / R04 | Panayi, Peters, Danielsson and Zigrand model liquidity-threshold exceedance duration against book state [4] | Controlled censoring/exit/recovery estimators and explicit falsification baselines; not a new claim to liquidity-duration modelling |
| R05 | Weill studies dynamic market making with constrained trading capacity [5] | A small fully enumerated inventory/hedge-capacity DP with replenishment, static-buffer baseline and independently checked value |
| R02 | Latency-aware and robust control are already represented in blueprint sources S05/S06/S08 | A reproducible coupling ablation; not a claim that joint stress has never been considered |

Our inference is that none of the broad labels should be advertised as an unknown
market-making invention. A future narrow contribution would require a precise
mathematical distinction, stronger baselines, independent data and a fuller search.
For a CV, describe the systems, models and tests built. Add a numerical risk-reduction
claim only with the comparison, units, participation and synthetic-data qualification.

1. Luca Lalor and Anatoliy Swishchuk, *Market Simulation under Adverse Selection*,
   [author manuscript, arXiv:2409.12721](https://arxiv.org/abs/2409.12721).
2. Álvaro Cartea, Ryan Donnelly and Sebastian Jaimungal, *Algorithmic Trading with
   Model Uncertainty*, [SIAM record](https://doi.org/10.1137/16M106282X).
3. Alexander Barzykin, Philippe Bergault and Olivier Guéant, *Algorithmic market making
   in dealer markets with hedging and market impact*,
   [author manuscript, arXiv:2106.06974](https://arxiv.org/abs/2106.06974).
4. Efstathios Panayi, Gareth W. Peters, Jon Danielsson and Jean-Pierre Zigrand,
   *Designating market maker behaviour in Limit Order Book markets*,
   [author manuscript, arXiv:1508.04348](https://arxiv.org/abs/1508.04348).
5. Pierre-Olivier Weill, *Liquidity Provision in Capacity-Constrained Markets* (2011),
   [publisher record](https://doi.org/10.1017/S1365100510000714).

Only short descriptions of the primary records are used here; no papers are
redistributed. The [blueprint](blueprint.md) includes the broader baseline bibliography.
