# Contributing

Start with the [quick start](docs/quickstart.md) and [current status](docs/status.md).
Small, well-explained changes are easier to review than a collection of unrelated models.

For a bug report, include the configuration, seed, expected behaviour and the shortest
event sequence that reproduces the problem. For a model change, explain the assumption,
units, benchmark and how you would know the idea failed.

Before opening a pull request, run the checks in [AGENTS.md](AGENTS.md). Include a
regression for a bug fix or an independent mathematical check for a new formula.
Keep generated research outputs outside Git unless they are a small, deliberately
selected reference result with its configuration and provenance.

Please write comments in ordinary language. Explain why something is done when the
reason is not clear from the code. Long function docstrings are useful when they
define an assumption; repeating every line of the implementation is not.

Open research questions belong in a versioned study protocol. Do not tune against a
final holdout, hide failed trials or claim novelty without checking prior work.

The published v0.3 cohort is already inspected. Use development seeds for debugging
and declare a new evaluation cohort before tuning subsequent claims. The compact
compressed result bundles in `studies/` intentionally retain all evaluated rows.
Do not check in complete event logs for every seed; those are reproducible locally.
