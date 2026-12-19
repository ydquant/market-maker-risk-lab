# Research registry

[program_protocols.toml](program_protocols.toml) defines v0.3's six experiments,
four portfolio studies and five exploratory models. `mmrl research` runs every ID,
selected 2×2 interactions, the complete regime matrix and development diagnostics.
[Results](v03_results.md) and [compressed full cohorts](v03_results.json.gz) retain
all configurations, models and episode metrics. The [economic audit](v03_audit.md)
and [full audit rows](v03_audit.json.gz) isolate simulator frictions and check the
independent profit oracle. The [legacy rerun](v03_pilots.md) checks all seven old
pilot definitions against the current engine; it does not rewrite their archives.

The [v0.2 report](v02_results.md) and [v0.2 JSON](v02_results.json) remain unchanged.
Their source revision is required for exact historical reproduction. The protocol
is a computational declaration, not empirical validation or an external preregistration.

[protocols.toml](protocols.toml), [initial results](initial_results.md) and
[initial JSON](initial_results.json) archive the simpler v0.1 pilots. Those protocols
remain unchanged to explain what the old results measured. `mmrl study` still runs
those definitions; exact historical source is identified in the archive.

Never edit an old result to match a new protocol. Record a new version, source
fingerprint and run ID. Public test seeds have been inspected; use a new cohort
when tuning subsequent scientific claims. A failed idea belongs here as much as
a successful one.

The [execution record](v03_run_log.md) preserves debugging failures and why batches
were restarted before the final source freeze.

Historical source snapshots: [v0.2](https://github.com/ydquant/market-maker-risk-lab/commit/891c07a8901bfd3a7e98ea39e291bf50d6d2437a)
and [v0.1](https://github.com/ydquant/market-maker-risk-lab/commit/61600fa99929d1339d69f62c7ad4766e4db51c56).
Use the matching revision before replaying an archived fingerprint.

The [numerical diagnostic](v03_numerical_consistency.md) is a bounded inference-layout
check. [Follow-on protocols](frontier_protocols.toml) are separately marked proposed
and do not expand the completed fifteen-study registry.
