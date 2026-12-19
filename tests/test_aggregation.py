import copy
import importlib.util
from itertools import product
from pathlib import Path

import numpy as np
import pytest


def load_runner():
    path = Path(__file__).resolve().parents[1] / "scripts/run_full_audit.py"
    spec = importlib.util.spec_from_file_location("audit_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def audit_fixture(seeds):
    # Known additive values plus one pair interaction give exact Shapley effects.
    factorial = []
    for bits in product([0, 1], repeat=5):
        value = sum((i + 1) * b for i, b in enumerate(bits)) + bits[0] * bits[1]
        factorial.append(
            {
                "switches": list(bits),
                "rows": [{"seed": seed, "net_pnl_cents": seed + value} for seed in seeds],
            }
        )
    return {
        "provenance": {"source": "known fixture"},
        "steps": 100,
        "factors": list(range(5)),
        "base_config": {},
        "oracles": {"known": 1},
        "seeds": seeds,
        "factorial": factorial,
        "shapley_effects": [
            {"factor": i, "per_seed": [value] * len(seeds)}
            for i, value in enumerate([1.5, 2.5, 3, 4, 5])
        ],
        "structural": {"competitive": {"config": {}, "rows": [{"seed": s} for s in seeds]}},
    }


def test_audit_pooling_preserves_the_complete_cohort_and_exact_effects():
    runner = load_runner()
    result = runner.pool_audits([audit_fixture([1, 2]), audit_fixture([3, 4])])
    assert result["seeds"] == [1, 2, 3, 4]
    assert all(len(cell["rows"]) == 4 for cell in result["factorial"])
    values = [effect["pnl_effect_cents"] for effect in result["shapley_effects"]]
    np.testing.assert_array_equal(values, [1.5, 2.5, 3, 4, 5])
    assert sum(values) == 16
    assert result["oracles"] == {"known": 1}
    for effect in result["shapley_effects"]:
        assert effect["paired_95_interval"] == [effect["pnl_effect_cents"]] * 2


def test_audit_pooling_rejects_overlap_mismatches_and_broken_attribution():
    runner = load_runner()
    first, second = audit_fixture([1, 2]), audit_fixture([3, 4])
    with pytest.raises(ValueError, match="overlap"):
        runner.pool_audits([first, first])
    wrong = copy.deepcopy(second)
    wrong["steps"] = 200
    with pytest.raises(ValueError, match="mismatch"):
        runner.pool_audits([first, wrong])
    wrong = copy.deepcopy(second)
    wrong["shapley_effects"][0]["per_seed"] = [0, 0]
    with pytest.raises(ValueError, match="reconcile"):
        runner.pool_audits([first, wrong])
