"""Selection and promotion gates use full paired sessions, with no fallback winner."""

import copy

import pytest

from mmrl.policy_validation import activity_ok, select_development, validate_frozen


def rows(pnl=20, count=20, fills=10, service=100, dd=0):
    return [
        dict(
            seed=i,
            net_pnl_cents=pnl,
            filled_units=fills,
            quoted_notional_cent_seconds=service,
            maximum_drawdown_cents=dd,
        )
        for i in range(count)
    ]


def cohort():
    return {
        r: dict(
            competitive=rows(10),
            original_fitted=rows(12),
            linear_same_data=rows(15),
            linear_deployment_data=rows(14),
            candidate=rows(20),
        )
        for r in ["ordinary", "stress"]
    }


def test_constant_paired_gain_has_exact_interval_and_passes_all_declared_checks():
    data = cohort()
    choice = select_development(data, ["candidate"])
    assert choice["selected"] == "candidate" and not choice["promotion_approved"]
    result = validate_frozen(data, "candidate", resamples=100)
    assert result["promotion_approved"]
    assert result["confidence_family_tests"] == 10
    assert result["comparisons"]["ordinary"]["simultaneous_profit_interval_cents"] == [20, 20]
    comparison = result["comparisons"]["ordinary"]["comparisons"]["competitive"]
    assert comparison["paired_mean_gain_cents"] == 10
    assert comparison["simultaneous_interval_cents"] == [10, 10]


def test_inactivity_risk_and_nonpositive_profit_block_promotion():
    data = cohort()
    data["ordinary"]["candidate"] = rows(100, fills=0)
    assert select_development(data, ["candidate"])["selected"] is None
    assert not validate_frozen(data, "candidate", resamples=100)["promotion_approved"]
    data = cohort()
    data["stress"]["candidate"] = rows(20, dd=100)
    assert not validate_frozen(data, "candidate", resamples=100)["promotion_approved"]
    data = cohort()
    data["stress"]["candidate"] = rows(0)
    assert not validate_frozen(data, "candidate", resamples=100)["promotion_approved"]
    data = cohort()
    data["stress"]["candidate"] = rows(11)
    assert not validate_frozen(data, "candidate", resamples=100)["promotion_approved"]


def test_bad_pairing_counts_and_nonfinite_results_are_rejected():
    with pytest.raises(ValueError):
        activity_ok([], [])
    for mutation in ["reverse", "few", "nan", "duplicate", "regime"]:
        data = copy.deepcopy(cohort())
        if mutation == "reverse":
            data["ordinary"]["competitive"].reverse()
        elif mutation == "few":
            data["ordinary"]["candidate"] = rows(count=19)
        elif mutation == "nan":
            data["ordinary"]["candidate"][0]["net_pnl_cents"] = float("nan")
        elif mutation == "duplicate":
            data["ordinary"]["candidate"][0]["seed"] = 1
        else:
            for policy in data["stress"].values():
                for row in policy:
                    row["seed"] += 100
        with pytest.raises(ValueError):
            validate_frozen(data, "candidate", resamples=100)
    for kwargs in [dict(selected="competitive"), dict(selected="candidate", resamples=1)]:
        with pytest.raises(ValueError):
            validate_frozen(cohort(), **kwargs)
    with pytest.raises(ValueError):
        activity_ok(rows(fills=-1), rows())
    with pytest.raises(ValueError):
        select_development({}, ["candidate"])
    data = cohort()
    data["ordinary"]["candidate"][0]["seed"] = 100
    with pytest.raises(ValueError):
        select_development(data, ["candidate"])
    data = cohort()
    data["ordinary"]["candidate"][0]["net_pnl_cents"] = float("nan")
    with pytest.raises(ValueError):
        select_development(data, ["candidate"])
    data = cohort()
    data["ordinary"]["competitive"][0]["net_pnl_cents"] = float("nan")
    with pytest.raises(ValueError):
        validate_frozen(data, "candidate", resamples=100)
