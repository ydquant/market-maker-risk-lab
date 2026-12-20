"""Fresh-run CLI regressions: output directories must exist before costly research."""

import os
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from mmrl.artifacts import read_json, write_json
from mmrl.empirical_program import run_empirical
from mmrl.policy_validation import validate_frozen

ROOT = Path(__file__).parents[1]


def command(script, *arguments):
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *map(str, arguments)],
        check=True,
        capture_output=True,
        text=True,
        env=dict(os.environ, OPENBLAS_NUM_THREADS="1"),
    )


def test_conditional_cli_writes_new_nested_output_and_keeps_all_rows(tmp_path):
    fixture = runpy.run_path(str(ROOT / "scripts/make_event_fixture.py"))
    feed = tmp_path / "feed"
    spec = fixture["write_fixture"](feed)
    legacy = run_empirical(
        feed / "mbo.csv",
        spec,
        30 * 10**9,
        40 * 10**9,
        probe_stride=1,
        generated_seconds=3,
        generated_seeds=(7,),
    )
    old = tmp_path / "legacy.json.gz"
    write_json(old, legacy)
    out = tmp_path / "new" / "nested" / "conditional.json.gz"
    assert not out.parent.exists()
    command(
        "run_conditional_replay.py",
        "--mbo",
        feed / "mbo.csv",
        "--spec",
        feed / "feed.json",
        "--legacy-record",
        old,
        "--fit-end",
        20 * 10**9,
        "--calibration-end",
        30 * 10**9,
        "--validation-end",
        40 * 10**9,
        "--replay-end",
        legacy["protocol"]["replay_end"],
        "--output",
        out,
    )
    record = read_json(out)
    assert len(record["legacy_compatibility"]) == 12
    assert all(record["legacy_compatibility"].values())
    assert sum(len(p) for fold in record["rows"].values() for p in fold.values()) == 40
    assert record["empirical_promotion_approved"] is False


def test_development_cli_writes_a_new_nested_directory(tmp_path):
    out = tmp_path / "new" / "nested" / "development.json.gz"
    command(
        "run_execution_research.py",
        "develop",
        "--steps",
        100,
        "--development-episodes",
        2,
        "--workers",
        1,
        "--output",
        out,
    )
    record = read_json(out)
    assert record["steps"] == 100
    assert len(record["menu"]) == 36
    assert sum(len(rows) for p in record["rows"].values() for rows in p.values()) == 320


def test_profile_cli_writes_a_new_nested_directory(tmp_path):
    out = tmp_path / "new" / "nested" / "profile.json.gz"
    command(
        "profile_execution_policy.py",
        "--input",
        ROOT / "studies/v07_development.json.gz",
        "--repeats",
        100,
        "--output",
        out,
    )
    record = read_json(out)
    assert record["measured_calls"] == 100 and record["static_states"] == 9


def test_actual_validation_output_round_trips_as_strict_json(tmp_path):
    def sessions(pnl):
        return [
            dict(
                seed=i,
                net_pnl_cents=pnl,
                filled_units=10,
                quoted_notional_cent_seconds=100,
                maximum_drawdown_cents=0,
            )
            for i in range(20)
        ]

    names = [
        "candidate",
        "competitive",
        "original_fitted",
        "linear_same_data",
        "linear_deployment_data",
    ]
    rows = {
        regime: {name: sessions(20 if name == "candidate" else 10) for name in names}
        for regime in ["ordinary", "stressed", "jump", "thin"]
    }
    validation = validate_frozen(rows, "candidate", resamples=100)
    writer = runpy.run_path(str(ROOT / "scripts/run_execution_research.py"))[
        "write_research_record"
    ]
    out = tmp_path / "validation.json.gz"
    writer(out, dict(validation=validation, rows=rows))
    saved = read_json(out)
    assert saved["rows"] == rows
    assert saved["validation"]["promotion_approved"] is True
    assert saved["validation"]["confidence_family_tests"] == 20
    assert all(type(v) is bool for v in saved["validation"]["full_checks_by_reference"].values())
    assert saved["validation"]["comparisons"]["jump"]["comparisons"]["competitive"][
        "simultaneous_interval_cents"
    ] == [10, 10]


@pytest.mark.parametrize("value,error", [(np.float64("nan"), ValueError), (object(), TypeError)])
def test_research_writer_keeps_nonfinite_and_unsupported_values_rejected(tmp_path, value, error):
    writer = runpy.run_path(str(ROOT / "scripts/run_execution_research.py"))[
        "write_research_record"
    ]
    out = tmp_path / "bad.json.gz"
    with pytest.raises(error):
        writer(out, dict(value=value))
    assert not out.exists()
