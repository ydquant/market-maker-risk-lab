# Validation

Run `uv run pytest --cov=mmrl --cov-report=term-missing`. The suite covers hand-worked
cash and futures examples, FIFO sharing, cancel/fill races, partial fills, rebates,
idempotent reports, delayed state, pending reservations, formula limits, an independently
enumerated HJB problem, covariance identities, random event sizes and seeded end-to-end runs.

The cash oracle independently calculates signed cash and inventory. The futures
fixture checks partial closes, position flips and settlement without creating equity.
The HJB test enumerates one-step action combinations; a separate test refines its time grid.
These checks do more than ask whether a function returns its own stored value.

Research validation is a separate milestone. Synthetic seed sessions share exogenous
price/noise streams where possible. Different policies still create different books
and subsequent endogenous fills. Paired resampling does not make these paths identical.
The pilots neither tune on a final holdout nor assert that every controller improves P&L.

Core changes must preserve exact P&L attribution and final account reconciliation.
Property-based tests generate trade sizes and ledger sequences. Regression tests should
use the shortest event sequence that exposes the failure, with expected money/units
written down explicitly.

The coverage gate is 95% including branches. Safety assertions may remain untriggered
on valid runs. Do not erase an invariant or add a meaningless test merely to reach 100%.
Coverage is evidence of exercised code, not proof of correct economics or live execution.
