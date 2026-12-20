# A cross-environment replay failure

The first fully completed v0.4 cloud candidate used source commit
[a3cebe0](https://github.com/ydquant/market-maker-risk-lab/commit/a3cebe0dda36a4ac86df9390e955a16e6cb2d641)
and package fingerprint `ed3b410c93ebbc8697b994f329f0ef015e02ccaed924390e90e9834115b00852`.
Its cloud options replay agreed exactly. A separate local installed-wheel replay
of the same frozen F08/joint/940000 row failed, despite matching package source,
Python 3.12.16, NumPy 2.5.5 and SciPy 1.18.1. Editable source reproduced the local
failure, excluding wheel packaging as the cause.

The first external underlying mark was 9,997 ticks in the cloud and 10,007 locally,
before strategy execution. The multi-instrument covariance transform used numerical
eigenvectors. Equicorrelation has a repeated eigenvalue, so an eigensolver can
rotate or flip its basis while still producing correct covariance. Those choices
changed the seeded innovations and finite portfolio scenarios.

The fix defines the unique symmetric PSD covariance root analytically, including
singular endpoints. An exhaustive discrete-noise covariance oracle and analytical
common/contrast eigenmodes check its mathematics. A regression prevents eigensolver
basis choices from entering generated paths or portfolio menus. All cohorts are
rerun with a new source fingerprint; candidate results are not merged as final
release evidence. This is a reproducibility fix, not outcome-based policy tuning.

The [small diagnostic](v04_replay_failure.json.gz) preserves the frozen configuration,
contracts, cloud/local metrics and first marks. Full superseded candidates remain
in the original Actions artifacts subject to their retention period. Historical
v0.1–v0.3 files are unchanged. Exact replay is checked again after the fix; no
universal hardware-invariance guarantee follows from these tested environments.

The replacement f1750cf cohort uses fingerprint
`4b339d8407ea1389d843353f50aa7ebaa7b591fc145f8958df5f71298ecfcfa6`.
The independent installed wheel now reproduces every metric for all three frozen
options policies and the capacity/portfolio examples. Joint-options and capacity
configurations, models, equity, market and execution fields match the cloud bundles.
Options diagnostic features differ by at most 2.23e-16; the portable comparator
permits 1e-12 only for those feature values. It requires exact prices, quantities,
timestamps, metrics and other fields. It verifies artifact checksums first.
See the [comparison](v04_options_portability.json) and [run record](v04_run_log.md).
