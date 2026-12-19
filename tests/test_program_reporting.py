import json
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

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
    return run_program(150, 2, 2)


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
    assert programme["provenance"]["version"] == "0.2.0"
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
    monkeypatch.setattr(cli, "calibrate", lambda: calibration)
    main(["run", "--config", str(config), "--output", str(tmp_path / "run"), "--fit"])
    assert "net_pnl_cents" in capsys.readouterr().out
    main(["dashboard", "--run", str(tmp_path / "run"), "--output", str(tmp_path / "run.html")])
    assert (tmp_path / "run.html").exists()
    main(["demo", "--steps", "30", "--plot", "--output", str(tmp_path / "plot")])
    assert (tmp_path / "plot/equity.png").exists()
    # The complete real runner is tested above; this check isolates CLI serialisation.
    monkeypatch.setattr(cli, "run_program", lambda *args: programme)
    target = tmp_path / "suite.json"
    main(["research", "--output", str(target)])
    assert json.loads(target.read_text())["version"] == "0.2.0"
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
