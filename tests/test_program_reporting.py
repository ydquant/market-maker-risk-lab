import json
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from mmrl import __version__
from mmrl.artifacts import write_run
from mmrl.cli import main
from mmrl.control import OptimalQuoter
from mmrl.forecasting import FittedModel, Forecasts
from mmrl.program import run_program
from mmrl.reporting import dashboard
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate, validate_forecasts


@pytest.fixture(scope="module")
def programme():
    return run_program(150, 2, 2, test_seed_start=50000)


def test_complete_programme_preserves_folds_and_every_study(programme):
    assert set(programme["studies"]) == {
        *(f"e{i:02}" for i in range(1, 7)),
        *(f"p{i:02}" for i in range(1, 5)),
        *(f"r{i:02}" for i in range(1, 6)),
    }
    folds = [programme[k] for k in ["training_seeds", "validation_seeds", "test_seeds"]]
    assert len(set(sum(folds, []))) == sum(map(len, folds))
    assert programme["forecast_validation"]["fitted_on_validation"] is False
    assert programme["forecast_validation"]["orders"] > 0
    assert programme["studies"]["r02"]["factor_marginals_match"]
    assert set(programme["development_latency_sweep_ms"]) == {"0", "0.1", "1", "10", "100"}
    for key in ["e01", "e02", "e03", "e04", "e05", "e06", "p01", "p02", "p04", "r03"]:
        report = programme["studies"][key]
        assert [r["seed"] for r in report["rows"]["candidate"]] == programme["test_seeds"]
        assert [r["seed"] for r in report["rows"]["baseline"]] == programme["test_seeds"]
        assert report["participation_matched"] is False
        for rows in report["rows"].values():
            for r in rows:
                assert r["net_pnl_cents"] == (
                    r["holding_pnl_cents"] + r["execution_edge_cents"] - r["fees_cents"]
                )
    assert programme["provenance"]["version"] == __version__
    assert len(programme["provenance"]["package_source_sha256"]) == 64
    json.dumps(programme, allow_nan=False)


def test_model_restore_preserves_predictions(programme):
    record = programme["calibration"]["models"]
    forecasts = Forecasts.restore(record)
    x = np.zeros(7)
    np.testing.assert_array_equal(
        forecasts.fill.predict(x), Forecasts.restore(forecasts.record()).fill.predict(x)
    )
    assert len(forecasts.estimate(x)) == 3
    assert forecasts.fill_uncertainty(x) >= 0
    for change in [{"scale": [0] * 7}, {"coefficients": [1]}, {"logistic": 1}]:
        with pytest.raises(ValueError):
            FittedModel.restore({**record["fill"], **change})
    with pytest.raises(ValueError, match="horizons"):
        OptimalQuoter(forecasts, horizon=0.1)


def test_summary_preserves_saved_comparisons(programme, tmp_path):
    import sys

    source = tmp_path / "programme.json"
    source.write_text(json.dumps(programme))
    output, figure = tmp_path / "report.md", tmp_path / "report.svg"
    script = Path(__file__).resolve().parents[1] / "scripts/summarize_program.py"
    command = [
        sys.executable,
        str(script),
        str(source),
        "--output",
        str(output),
        "--figure",
        str(figure),
    ]
    subprocess.run(command, check=True)
    assert "| E05 |" in output.read_text()
    assert f"{programme['studies']['e05']['mean_difference_cents']:.2f}" in output.read_text()
    assert "Utility subtracts running risk" in output.read_text()
    assert figure.stat().st_size > 1000
    assert subprocess.run(command, capture_output=True).returncode != 0


def test_frozen_study_row_can_be_replayed_without_refitting(programme, tmp_path):
    import sys

    source = tmp_path / "programme.json"
    source.write_text(json.dumps(programme))
    script = Path(__file__).resolve().parents[1] / "scripts/replay_study.py"
    command = [sys.executable, str(script), str(source), "--output", str(tmp_path / "replay")]
    subprocess.run(command, check=True)
    metrics = json.loads((tmp_path / "replay/metrics.json").read_text())
    assert (
        metrics["net_pnl_cents"]
        == programme["studies"]["e02"]["rows"]["candidate"][0]["net_pnl_cents"]
    )
    assert subprocess.run(command + ["--seed", "999"], capture_output=True).returncode != 0
    assert subprocess.run(command + ["--study", "r01"], capture_output=True).returncode != 0


@pytest.mark.parametrize("train,test", [(1, 2), (2, 1), (65, 2), (2, 257)])
def test_invalid_programme_folds(train, test):
    with pytest.raises(ValueError):
        run_program(150, train, test)


def test_dashboard_is_self_contained_and_escapes_payload(tmp_path):
    result = Simulation(Config(steps=50, symbols=("</script><script>bad</script>",))).run()
    run = tmp_path / "run"
    write_run(result, run)
    output = tmp_path / "page.html"
    dashboard(run, output)
    page = output.read_text()
    assert "__PAYLOAD__" not in page
    assert "</script><script>bad</script>" not in page
    assert "\\u003c/script>" in page
    assert "<script src=" not in page and "https://" not in page
    scripts = page.split("<script>")[1].split("</script>")[0]
    js = tmp_path / "page.js"
    js.write_text(scripts)
    # Syntax-check the distributed script without requiring a browser or Node in CI.
    from shutil import which

    if which("node"):
        subprocess.run(["node", "--check", str(js)], check=True)
        # A tiny DOM harness exercises the generated controls without browser services.
        harness = r"""
const assert = require('node:assert/strict');
const elements = new Map();
let callback = null;
function element() {
  return {
    value: '', textContent: '', children: [], width: 1000, height: 220,
    append(child) {
      this.children.push(child);
      if (this === document.getElementById('symbol') && !this.value) this.value = child.value;
    },
    replaceChildren() { this.children = []; },
    getContext() {
      return { clearRect(){}, beginPath(){}, lineTo(){}, moveTo(){}, stroke(){}, fillText(){} };
    }
  };
}
const document = {
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, element()); return elements.get(id);
  },
  createElement() { return element(); }
};
global.setInterval = fn => { callback = fn; return 1; };
global.clearInterval = () => {};
"""
        assertions = r"""
assert.equal($('time').value, rows.length - 1);
assert.ok($('clock').textContent.endsWith('seconds'));
$('time').value = 0;
$('time').oninput();
$('symbol').onchange();
$('play').onclick();
assert.equal($('play').textContent, 'Pause');
callback();
$('play').onclick();
assert.equal($('play').textContent, 'Play replay');
$('time').value = rows.length - 1;
$('play').onclick();
assert.equal($('time').value, 0);
$('time').value = rows.length - 1;
callback();
assert.equal($('play').textContent, 'Play replay');
"""
        js.write_text(harness + scripts + assertions)
        subprocess.run(["node", str(js)], check=True)
    with pytest.raises(ValueError, match="new dashboard"):
        dashboard(run, output)
    (run / "equity.json").write_text("[]")
    with pytest.raises(ValueError, match="observation"):
        dashboard(run, tmp_path / "empty.html")


def test_cli_configuration_research_and_fitted_run(tmp_path, capsys, monkeypatch, programme):
    import mmrl.cli as cli

    config = tmp_path / "config.json"
    config.write_text(json.dumps({"seed": 1000, "steps": 60, "symbols": ["A", "B"]}))
    calibration = calibrate((10, 11), 150)
    monkeypatch.setattr(cli, "calibrate", lambda **kwargs: calibration)
    main(["run", "--config", str(config), "--output", str(tmp_path / "run"), "--fit"])
    assert "net_pnl_cents" in capsys.readouterr().out
    main(["dashboard", "--run", str(tmp_path / "run"), "--output", str(tmp_path / "run.html")])
    assert (tmp_path / "run.html").exists()
    main(["demo", "--steps", "30", "--plot", "--output", str(tmp_path / "plot")])
    assert (tmp_path / "plot/equity.png").exists()
    # The complete real runner is tested above; this check isolates CLI serialisation.
    monkeypatch.setattr(cli, "run_program", lambda *args, **kwargs: programme)
    target = tmp_path / "suite.json"
    main(["research", "--output", str(target)])
    assert json.loads(target.read_text())["version"] == __version__
    for args in [
        ["research", "--output", str(target)],
        ["run", "--config", str(tmp_path / "absent"), "--output", str(tmp_path / "x")],
        ["demo", "--seed", "10", "--fit", "--output", str(tmp_path / "overlap")],
    ]:
        with pytest.raises(SystemExit) as exc:
            main(args)
        assert exc.value.code == 2
    with pytest.raises(ValueError):
        validate_forecasts(calibration, (10,), 150)
    with pytest.raises(ValueError, match="complete"):
        validate_forecasts(calibration, (1000,), 1)
    assert replace(Config(), feed_delay=0.1).feed_delay == 0.1


def test_saved_configs_are_executable():
    root = Path(__file__).resolve().parents[1]
    for path in (root / "configs").glob("*.json"):
        settings = json.loads(path.read_text())
        if "symbols" in settings:
            settings["symbols"] = tuple(settings["symbols"])
        result = Simulation(replace(Config(**settings), steps=100)).run()
        assert result.metrics["peak_inventory"] <= result.config.inventory_limit


def test_parallel_cohort_pooling_recomputes_episode_statistics(programme):
    import copy
    import importlib.util

    from mmrl.evaluation import expected_shortfall, paired_interval

    script = Path(__file__).resolve().parents[1] / "scripts/run_full_program.py"
    spec = importlib.util.spec_from_file_location("full_program", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    first, second = copy.deepcopy(programme), copy.deepcopy(programme)
    second["test_seeds"] = [seed + 2 for seed in second["test_seeds"]]
    for study in second["studies"].values():
        if "rows" in study:
            for rows in study["rows"].values():
                for row in rows:
                    row["seed"] += 2
                    row["net_pnl_cents"] -= 10
    pooled = module.pool_reports([first, second])
    assert len(pooled["test_seeds"]) == 4
    study = pooled["studies"]["e02"]
    a, b = [[r["net_pnl_cents"] for r in study["rows"][role]] for role in ["candidate", "baseline"]]
    expected, low, high = paired_interval(a, b)
    assert study["mean_difference_cents"] == expected
    assert study["paired_95_interval_cents"] == [low, high]
    assert study["candidate_es_975_cents"] == expected_shortfall(-np.asarray(a))
    assert len(pooled["interactions"]["inventory_queue"]["per_seed"]) == 4
    with pytest.raises(ValueError, match="overlap"):
        module.pool_reports([first, first])
    second["training_seeds"] = [99]
    with pytest.raises(ValueError, match="mismatch"):
        module.pool_reports([first, second])


@pytest.mark.parametrize("study", ["r01", "r03", "r04", "r05"])
def test_integrated_controls_replay_exactly(programme, tmp_path, study):
    import sys

    from mmrl.artifacts import write_json

    source = tmp_path / "programme.json.gz"
    write_json(source, programme)
    output = tmp_path / study
    script = Path(__file__).resolve().parents[1] / "scripts/replay_study.py"
    subprocess.run(
        [sys.executable, str(script), str(source), "--study", study, "--output", str(output)],
        check=True,
    )
    metrics = json.loads((output / "metrics.json").read_text())
    assert (
        metrics["net_pnl_cents"]
        == programme["studies"][study]["rows"]["candidate"][0]["net_pnl_cents"]
    )


def test_audit_cli_validates_and_writes_complete_result(tmp_path, monkeypatch):
    from mmrl import cli

    def audit(seeds, steps, progress):
        progress("checking economic oracle")
        return {"seeds": list(seeds), "steps": steps}

    monkeypatch.setattr(cli, "run_economic_audit", audit)
    output = tmp_path / "audit.json"
    main(["audit", "--seeds", "2", "--steps", "100", "--output", str(output)])
    assert json.loads(output.read_text()) == {"seeds": [60000, 60001], "steps": 100}
    for args in [["--seeds", "1"], ["--seeds", "257"], ["--output", str(output)]]:
        with pytest.raises(SystemExit):
            main(["audit", *args])


def test_research_dashboard_controls_and_safe_embedding(programme, tmp_path):
    import sys
    from shutil import which

    from mmrl.artifacts import write_json

    source = tmp_path / "study.json.gz"
    write_json(source, programme)
    output = tmp_path / "research.html"
    script = Path(__file__).resolve().parents[1] / "scripts/research_dashboard.py"
    command = [sys.executable, str(script), str(source), "--output", str(output)]
    subprocess.run(command, check=True)
    page = output.read_text()
    assert "__PAYLOAD__" not in page and "<script src=" not in page
    assert "P03: same final hedge" in page
    assert subprocess.run(command, capture_output=True).returncode != 0
    if not which("node"):
        return
    javascript = page.split("<script>")[1].split("</script>")[0]
    harness = r"""
const assert = require('node:assert/strict');
const elements = new Map();
function element() {
  return {value:'',textContent:'',children:[],width:1100,height:280,hidden:false,
    append(child){this.children.push(child);
      if(this === document.getElementById('study') && !this.value)this.value=child.value;},
    replaceChildren(){this.children=[];},
    getContext(){return {clearRect(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},
      fillText(){},arc(){},fill(){}};}
  };
}
const document={getElementById(id){if(!elements.has(id))elements.set(id,element());
  return elements.get(id);},createElement(){return element();}};
"""
    assertions = r"""
assert.equal($('navigation').children.length, 6);
assert.equal($('study').children.length, 15);
assert.equal($('rows').children.length, data.studies.e01.rows.baseline.length + 1);
$('study').value = 'r05'; $('study').onchange();
assert.equal($('rows').children[1].children[1].textContent,
  fmt(data.studies.r05.rows.baseline[0].net_pnl_cents));
$('navigation').children[3].onclick();
assert.equal($('forecasts').hidden, false); assert.equal($('overview').hidden, true);
assert.equal($('sharedHedge').children.length, 3);
assert.equal($('regimeTable').children.length, 5);
"""
    node_script = tmp_path / "research.js"
    node_script.write_text(harness + javascript + assertions)
    subprocess.run(["node", str(node_script)], check=True)


def test_portable_replay_only_tolerates_feature_roundoff_and_rejects_execution_changes(tmp_path):
    import hashlib
    import importlib.util
    import math

    from mmrl.artifacts import read_json, write_json, write_run
    from mmrl.simulation import Config, Simulation

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "compare_replays", root / "scripts/compare_replays.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = Simulation(Config(seed=19, steps=50)).run()
    first, second = tmp_path / "first", tmp_path / "second"
    write_run(result, first)
    write_run(result, second)
    orders = read_json(second / "orders.json")
    index = next(i for i, row in enumerate(orders) if row.get("features"))
    original = orders[index]["features"][0]

    def save():
        write_json(second / "orders.json", orders)
        manifest = read_json(second / "manifest.json")
        manifest["files"]["orders.json"] = hashlib.sha256(
            (second / "orders.json").read_bytes()
        ).hexdigest()
        write_json(second / "manifest.json", manifest)

    orders[index]["features"][0] = math.nextafter(original, math.inf)
    save()
    report = module.compare_replays(first, second)
    assert 0 < report["maximum_feature_absolute_difference"] < 1e-12
    orders[index]["price"] += 1
    save()
    with pytest.raises(ValueError, match="Execution field mismatch"):
        module.compare_replays(first, second)
    orders[index]["price"] -= 1
    orders[index]["features"][0] = original + 1e-6
    save()
    with pytest.raises(ValueError, match="Feature roundoff"):
        module.compare_replays(first, second)
    orders[index]["features"][0] = original
    write_json(second / "orders.json", orders)
    with pytest.raises(ValueError, match="checksum"):
        module.compare_replays(first, second)
