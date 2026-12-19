import json
from dataclasses import replace

import pytest

from mmrl.artifacts import plot_run, write_json, write_run
from mmrl.cli import main
from mmrl.core import Side, Snapshot
from mmrl.experiments import STUDIES, run_study
from mmrl.simulation import STEP_NS, Config, Simulation


@pytest.mark.parametrize(
    "policy",
    ["none", "fixed", "linear", "inventory", "as", "adverse", "latency", "robust", "queue"],
)
def test_policies_reconcile_and_respect_inventory(policy):
    simulation = Simulation(Config(steps=150, policy=policy))
    result = simulation.run()
    m = result.metrics
    assert (
        m["net_pnl_cents"] == m["holding_pnl_cents"] + m["execution_edge_cents"] - m["fees_cents"]
    )
    assert m["peak_inventory"] <= result.config.inventory_limit
    assert m["residual_inventory"] == 0
    assert not simulation.risk.pending
    for event in result.audit:
        assert event.get("source_time", event["time"]) <= event["time"]


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(),
        dict(stress=True),
        dict(feed_delay=0, order_delay=0, report_delay=0, cancel_delay=0),
        dict(order_delay=15, report_delay=20, cancel_delay=10),
        dict(report_delay=200, order_delay=100, cancel_delay=100),
        dict(symbols=("A", "B"), coordinated=True),
        dict(symbols=("A", "B"), hedge=True),
        dict(capital_cents=1),
        dict(inventory_limit=1),
        dict(gross_limit_cents=1),
        dict(policy="latency", feed_delay=100),
    ],
)
def test_latency_capital_and_portfolio_scenarios(kwargs):
    config = Config(steps=120, **kwargs)
    simulation = Simulation(config)
    result = simulation.run()
    assert result.metrics["peak_inventory"] <= config.inventory_limit
    assert simulation.ledger.cash == simulation.local_ledger.cash
    assert simulation.ledger.positions == simulation.local_ledger.positions


@pytest.mark.parametrize("seed", range(10))
def test_random_paths_and_reproducibility(seed):
    config = Config(seed=seed, steps=80, stress=True, symbols=("A", "B"), hedge=seed % 2 == 0)
    a = Simulation(config).run()
    b = Simulation(config).run()
    assert a.metrics == b.metrics
    assert a.fills == b.fills


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(steps=0),
        dict(capital_cents=-1),
        dict(order_size=True),
        dict(feed_delay=-1),
        dict(seed=-1),
        dict(policy="missing"),
        dict(symbols=()),
        dict(symbols=("A", "A")),
        dict(symbols=tuple("ABCDEFGHI")),
        dict(hedge=True),
        dict(volatility=float("nan")),
        dict(volatility=-1),
        dict(correlation=2),
        dict(maker_fee_cents=0.5),
    ],
)
def test_invalid_config(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


def test_scheduler_rejects_future_data_and_past_events():
    simulation = Simulation(Config(steps=1))
    simulation.now = 10
    with pytest.raises(ValueError):
        simulation.schedule(9, 0, "world", 0)
    simulation.now = 0
    simulation.schedule(0, 1, "feed", Snapshot("A", 100, (), ()))
    with pytest.raises(AssertionError, match="Future"):
        simulation.run()


def test_strategy_does_not_read_undelivered_book():
    simulation = Simulation(Config(steps=1))
    simulation.exchange.submit("b", "external", "A", Side.BUY, 99, 2, 0)
    simulation.exchange.submit("a", "external", "A", Side.SELL, 101, 2, 0)
    assert simulation.desired("A") is None
    simulation.decision()
    assert not simulation.local_orders


def test_cash_only_baseline_has_no_execution_risk():
    result = Simulation(Config(steps=100, policy="none")).run()
    assert result.metrics["net_pnl_cents"] == 0
    assert result.metrics["fills"] == 0
    assert result.metrics["messages"] == 0
    assert result.metrics["maximum_drawdown_cents"] == 0


def test_end_of_run_with_pending_new_order():
    simulation = Simulation(
        Config(
            steps=3, feed_delay=0, quote_interval=1, order_delay=10, report_delay=5, cancel_delay=3
        )
    )
    result = simulation.run()
    assert result.orders
    assert not simulation.local_orders
    assert not simulation.risk.pending


def test_artifacts_have_units_and_checksums(tmp_path):
    result = Simulation(Config(steps=50)).run()
    directory = tmp_path / "run"
    write_run(result, directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["money_units"] == "cents"
    assert manifest["external_data"] is False
    assert len(manifest["package_source_sha256"]) == 64
    assert "fills.json" in manifest["files"]
    with pytest.raises(ValueError):
        write_run(result, directory)
    with pytest.raises(ValueError):
        write_json(tmp_path / "bad.json", {"x": float("nan")})


def test_plot_optional_extra(tmp_path):
    pytest.importorskip("matplotlib")
    plot_run(Simulation(Config(steps=20)).run(), tmp_path / "plot.png")
    assert (tmp_path / "plot.png").stat().st_size > 1000


@pytest.mark.parametrize("study", STUDIES)
def test_each_study_runs_paired_sessions(study):
    result = run_study(study, seeds=2, steps=60)
    assert result["status"] == "pilot"
    assert len(result["results"]["candidate"]) == 2
    assert len(result["paired_95_interval_cents"]) == 2


def test_invalid_study():
    for study, seeds in [("missing", 2), ("e01", 1)]:
        with pytest.raises(ValueError):
            run_study(study, seeds)


def test_cli_runs_and_refuses_overwrite(tmp_path, capsys):
    main(["demo", "--steps", "30", "--output", str(tmp_path / "demo")])
    assert "net_pnl_cents" in capsys.readouterr().out
    main(
        ["study", "e01", "--seeds", "2", "--steps", "30", "--output", str(tmp_path / "study.json")]
    )
    assert "pilot" in capsys.readouterr().out
    for args in [
        ["demo", "--steps", "0"],
        ["study", "e01", "--output", str(tmp_path / "study.json")],
    ]:
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 2


def test_fees_rebate_and_flat_market():
    config = Config(steps=100, volatility=0, maker_fee_cents=-1)
    result = Simulation(config).run()
    assert result.metrics["net_pnl_cents"] == (
        result.metrics["holding_pnl_cents"]
        + result.metrics["execution_edge_cents"]
        - result.metrics["fees_cents"]
    )
    assert replace(config, taker_fee_cents=2).taker_fee_cents == 2
    assert STEP_NS == 1_000_000
