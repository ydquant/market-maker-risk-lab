from pathlib import Path

import pytest

from mmrl.artifacts import read_json, write_json
from mmrl.cli import main
from mmrl.frontier import compare, diagnose, run_frontier
from mmrl.simulation import Config, Simulation


@pytest.fixture(scope="module")
def programme():
    return run_frontier(100, 2, 970000)


def test_every_frontier_protocol_runs_with_disjoint_folds_and_reconciled_actual_orders(programme):
    assert set(programme["studies"]) == {*(f"f{i:02}" for i in range(1, 10)), "n01"}
    assert not set(programme["test_seeds"]) & set(programme["training_seeds"])
    for study in ["f02", "f03", "f05", "f06", "f07", "n01"]:
        for name, rows in programme["studies"][study]["rows"].items():
            assert len(rows) == 2, name
            for row in rows:
                m = row["metrics"]
                assert m["net_pnl_cents"] == (
                    m["holding_pnl_cents"]
                    + m["execution_edge_cents"]
                    - m["fees_cents"]
                    - m["financing_cost_cents"]
                    - m["impact_cost_cents"]
                )
    options = programme["studies"]["f08"]
    assert not set(options["training_seeds"]) & set(options["test_seeds"])
    assert options["selected_risk_aversion"] in [0.03, 0.3, 1.0]
    assert all(len(rows) == 2 for rows in options["rows"].values())
    assert len(programme["studies"]["f01"]["intervention"]["rows"]) == 8
    assert set(programme["studies"]["f01"]["generators"]) == {
        "nominal",
        "queue_reactive",
        "self_exciting",
    }
    assert programme["studies"]["f09"]["controlled_q_learning"]["exact_regret"] >= -1e-10
    assert "matched_within_10pct" in programme["studies"]["f03"]["exposure_match"]
    assert (
        programme["studies"]["f05"]["annual_accounting_reference"]["cash"]["metrics"][
            "financing_cost_cents"
        ]
        == 2000
    )


def test_frontier_cli_writes_compressed_full_rows_without_overwriting(
    programme, tmp_path, monkeypatch
):
    import mmrl.cli

    monkeypatch.setattr(mmrl.cli, "run_frontier", lambda *a, **k: programme)
    output = tmp_path / "frontier.json.gz"
    main(["frontier", "--steps", "100", "--episodes", "2", "--output", str(output)])
    assert set(read_json(output)["studies"]) == set(programme["studies"])
    with pytest.raises(SystemExit):
        main(["frontier", "--output", str(output)])
    options = tmp_path / "options"
    main(["options", "--steps", "30", "--output", str(options)])
    assert (options / "market_events.json").exists()


def test_frontier_input_contracts_and_empty_diagnostics(tmp_path):
    for steps, count in [(1, 2), (100, 1), (5001, 2)]:
        with pytest.raises(ValueError):
            run_frontier(steps, count)
    with pytest.raises(ValueError):
        run_frontier(100, 2, 910000)
    with pytest.raises(ValueError):
        compare({"one": Config()}, (1, 1))
    result = Simulation(Config(policy="none", steps=1)).run()
    assert diagnose(result)["fill_sign"]["count"] >= 0
    write_json(tmp_path / "row.json", diagnose(result))


def test_markout_units_horizons_and_censoring_are_independent_of_realised_pnl():
    from mmrl.frontier import fill_markouts
    from mmrl.simulation import Result

    config = Config(tick_cents=5)
    result = Result(
        config,
        {},
        [],
        [],
        [
            {
                "symbol": "A",
                "timestamp": 0,
                "side": 1,
                "price": 99,
                "quantity": 2,
                "features": [0.5],
            },
            {
                "symbol": "A",
                "timestamp": 0,
                "side": -1,
                "price": 101,
                "quantity": 1,
                "features": [-0.5],
            },
        ],
        [],
        market_marks=[(0, "A", 100.0), (1000000, "A", 102.0), (20000000, "A", 98.0)],
    )
    diagnostics = fill_markouts(result)
    assert diagnostics["1"]["per_unit_cents"]["mean"] == 5
    assert diagnostics["20"]["per_unit_cents"]["mean"] == 5
    assert diagnostics["100"]["per_unit_cents"]["count"] == 0
    assert diagnostics["1"]["conditioned_on_delivered_imbalance"]["high_imbalance"]["mean"] == 15
    with pytest.raises(ValueError):
        fill_markouts(result, (0,))


def test_parallel_frontier_pool_preserves_all_rows_and_recomputes_paired_statistics(programme):
    import copy
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts/run_full_frontier.py"
    spec = importlib.util.spec_from_file_location("pool_frontier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    other = run_frontier(100, 2, 970002)
    pooled = module.pool_frontier([programme, other])
    assert len(pooled["test_seeds"]) == 4
    for study in ["f02", "f03", "f05", "f06", "f07", "n01"]:
        for name, rows in pooled["studies"][study]["rows"].items():
            assert len(rows) == 4
            assert len({r["config"]["seed"] for r in rows}) == 4
            assert pooled["studies"][study]["comparisons"][name]["mean_net_cents"] == (
                sum(r["metrics"]["net_pnl_cents"] for r in rows) / 4
            )
    assert len(pooled["studies"]["f01"]["intervention"]["rows"]) == 16
    assert len(pooled["studies"]["f08"]["rows"]["joint"]) == 4
    assert pooled["studies"]["f04"] == programme["studies"]["f04"]
    with pytest.raises(ValueError):
        module.pool_frontier([programme, programme])
    bad = copy.deepcopy(other)
    bad["provenance"]["version"] = "bad"
    with pytest.raises(AssertionError):
        module.pool_frontier([programme, bad])


def test_frontier_summary_and_frozen_options_replay_are_reviewable(programme, tmp_path):
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    source = tmp_path / "frontier.json.gz"
    write_json(source, programme)
    output, figure = tmp_path / "frontier.md", tmp_path / "frontier.svg"
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts/summarize_frontier.py"),
            str(source),
            "--output",
            str(output),
            "--figure",
            str(figure),
        ],
        check=True,
    )
    text = output.read_text()
    assert "F02" in text and "F07" in text and "Residual" in text
    assert "RMS delta" in text and "not emergent empirical realism" in text
    assert figure.stat().st_size > 1000
    replay = tmp_path / "replay"
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts/replay_frontier.py"),
            str(source),
            "--study",
            "f08",
            "--policy",
            "joint",
            "--output",
            str(replay),
        ],
        check=True,
    )
    assert (
        read_json(replay / "metrics.json")
        == programme["studies"]["f08"]["rows"]["joint"][0]["metrics"]
    )
    assert (replay / "market_events.json").exists()


def test_fresh_process_thread_comparison_checks_full_quote_and_fill_paths(programme, tmp_path):
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    source, output = tmp_path / "frontier.json.gz", tmp_path / "threads.json.gz"
    write_json(source, programme)
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts/check_thread_consistency.py"),
            str(source),
            "--output",
            str(output),
        ],
        check=True,
    )
    result = read_json(output)
    assert set(result["threads"]) == {"1", "2"}
    assert len(result["comparisons"]) == 15
    assert all(
        "quote_path_equal" in row and "fill_path_equal" in row for row in result["comparisons"]
    )
