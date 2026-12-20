from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from mmrl.core import Instrument, Side
from mmrl.exchange import Exchange
from mmrl.microstructure import CostAccrual, DirectionSignal, FlowState, LinearImpact, QuoteBelief
from mmrl.simulation import Config, Simulation


def reconcile(result):
    m = result.metrics
    assert m["net_pnl_cents"] == (
        m["holding_pnl_cents"]
        + m["execution_edge_cents"]
        - m["fees_cents"]
        - m["financing_cost_cents"]
        - m["impact_cost_cents"]
    )
    assert m["economic_pnl_cents"] == pytest.approx(
        m["net_pnl_cents"] - m["capital_opportunity_cost_cents"] - m["accrual_remainder_cents"]
    )
    assert all(r["source_time"] <= r["time"] for r in result.audit if "source_time" in r)


def test_linear_kernel_has_exact_block_cost_decay_and_nonnegative_round_trips():
    model = LinearImpact(0.2, 0.5, 10)
    shift, cost = model.trade(2, 0)
    assert shift == pytest.approx(1.4) and cost == pytest.approx(1.4)
    assert model.advance(0.1) == pytest.approx(0.4 + np.exp(-1))
    for seed in range(20):
        rng = np.random.default_rng(seed)
        trades = list(map(int, rng.integers(-4, 5, size=6)))
        trades.append(-sum(trades))
        kernel = LinearImpact(0.2, 0.5, 10)
        total = 0.0
        for t, q in zip(np.cumsum(rng.uniform(0.001, 0.1, len(trades))), trades, strict=True):
            before = kernel.advance(float(t))
            _, adjustment = kernel.trade(q, float(t))
            total += q * before + adjustment
        assert total >= -1e-10
    with pytest.raises(ValueError):
        model.advance(-1)
    with pytest.raises(ValueError):
        model.trade(0.5, 0.2)
    for args in [(-1, 0, 1), (0, float("nan"), 1), (0, 0, -1)]:
        with pytest.raises(ValueError):
            LinearImpact(*args)


def test_causal_signals_beliefs_flow_and_exact_cent_remainder():
    signal = DirectionSignal()
    signal.observe(100, 0)
    signal.observe(101, 10000000)
    assert 0 < signal.value <= 2
    with pytest.raises(ValueError):
        signal.observe(100, 0)
    belief = QuoteBelief(0.5)
    assert belief.update(100) == 100
    assert belief.update(104) == 102
    with pytest.raises(ValueError):
        belief.update(float("nan"))
    flow = FlowState()
    assert flow.probability(0, 0.3, 10, True) > 0.3
    flow.observe(3)
    excited = flow.probability(0.001, 0.3, 40, False)
    assert excited > flow.probability(1, 0.3, 40, False)
    for f in [lambda: flow.observe(-1), lambda: flow.probability(0, 0.3, 1, True)]:
        with pytest.raises(ValueError):
            f()
    accrual = CostAccrual()
    assert accrual.add("funding", Fraction(1, 3)) == 0
    assert accrual.add("funding", Fraction(2, 3)) == 1
    assert accrual.remaining() == 0
    with pytest.raises(ValueError):
        accrual.add("funding", Fraction(-1))


@pytest.mark.parametrize("matching, expected", [("fifo", [2, 2]), ("pro_rata", [1, 3])])
def test_same_price_allocation_and_finite_volume(matching, expected):
    exchange = Exchange([Instrument("A")], matching)
    exchange.submit("a", "one", "A", Side.SELL, 100, 2, 0)
    exchange.submit("b", "two", "A", Side.SELL, 100, 6, 0)
    _, fills = exchange.submit("c", "customer", "A", Side.BUY, 100, 4, 1)
    assert [f.quantity for f in fills if f.maker] == expected
    assert sum(f.quantity for f in fills if not f.maker) == 4


def test_pro_rata_integer_remainder_price_priority_and_self_trade():
    exchange = Exchange([Instrument("A")], "pro_rata")
    for i in range(3):
        exchange.submit(str(i), str(i), "A", Side.SELL, 100, 1, 0)
    exchange.submit("higher", "other", "A", Side.SELL, 101, 5, 0)
    _, fills = exchange.submit("buy", "taker", "A", Side.BUY, 101, 2, 1)
    assert [f.order_id for f in fills if f.maker] == ["0", "1"]
    _, fills = exchange.submit("own", "2", "A", Side.BUY, 101, 3, 2)
    assert not fills
    _, fills = exchange.submit("rest", "taker", "A", Side.BUY, 99, 1, 3)
    assert not fills
    with pytest.raises(ValueError):
        Exchange([Instrument("A")], "unknown")


@pytest.mark.parametrize(
    "settings",
    [
        {"unwind_steps": -1},
        {"unwind_retry_steps": 0},
        {"news_window_ms": -1},
        {"world_interval_ms": 0},
        {"refresh_period_steps": 0},
        {"generator_style": "bad"},
        {"matching": "bad"},
        {"signal_mode": "bad"},
        {"news_policy": "bad"},
        {"target_inventory": 100},
        {"quoting_obligation": 2},
        {"impact_permanent": -1},
        {"funding_rate": float("nan")},
        {"competitor_noise_ticks": -1},
        {"news_steps": (-1,)},
        {"news_steps": (1, 1)},
        {"tick_values": (1, 2)},
        {"tick_values": (0,)},
        {"fee_values": ((1,),)},
        {"interventions": ((1, 0, 0, 1),)},
        {"interventions": ((1, 2, 1, 1),)},
        {"interventions": ((1, 0, 1, 0),)},
        {"joint_hedge_impact": True},
    ],
)
def test_new_configuration_contracts_reject_invalid_units(settings):
    with pytest.raises(ValueError):
        Config(**settings)


@pytest.mark.parametrize("style", ["nominal", "queue_reactive", "self_exciting"])
@pytest.mark.parametrize("matching", ["fifo", "pro_rata"])
def test_generator_paths_and_complete_order_event_exports_reconcile(style, matching):
    c = Config(
        seed=12,
        steps=80,
        generator_style=style,
        matching=matching,
        order_size=1,
        competitor_learning=True,
        quote_disclosure=True,
        competitor_noise_ticks=1,
    )
    a, b = Simulation(c).run(), Simulation(c).run()
    reconcile(a)
    assert a.metrics == b.metrics and a.market_events == b.market_events
    assert {e["kind"] for e in a.market_events} >= {"new", "cancel", "trade"}
    assert all(e["quantity"] > 0 for e in a.market_events)


def test_continued_market_exit_refills_liquidity_and_retains_censoring():
    config = Config(
        seed=3,
        steps=40,
        policy="none",
        market_family="simple",
        volatility=0,
        initial_inventory=(8,),
        background_size=1,
        flow_probability=0,
        feed_delay=0,
        order_delay=0,
        cancel_delay=0,
        report_delay=0,
    )
    frozen = Simulation(config).run()
    continued = Simulation(replace(config, unwind_steps=100)).run()
    reconcile(frozen)
    reconcile(continued)
    assert frozen.metrics["residual_inventory"] > 0 and frozen.metrics["exit_censored"] == 1
    assert continued.metrics["residual_inventory"] == 0 and continued.metrics["exit_censored"] == 0
    assert continued.metrics["time_to_flat_ms"] >= 0


@pytest.mark.parametrize("mode", ["forecast", "target"])
@pytest.mark.parametrize("news", ["widen", "reduce", "hedge"])
def test_signal_news_and_directional_controls_use_delivered_state(mode, news):
    c = Config(
        seed=11,
        steps=80,
        signal_mode=mode,
        target_inventory=2,
        news_steps=(40,),
        news_policy=news,
        drift=0.05,
        news_window_ms=10,
        order_size=2,
    )
    sim = Simulation(c)
    result = sim.run()
    reconcile(result)
    assert sim.signals["A"].time <= sim.now
    assert result.metrics["peak_inventory"] <= c.inventory_limit
    directional = Simulation(replace(c, directional_only=True)).run()
    reconcile(directional)
    assert all(f["purpose"] != "maker" for f in directional.fills)
    assert directional.metrics["filled_units"] > 0


@pytest.mark.parametrize(
    "accounting, expected_borrow, expected_funding",
    [
        ("cash", 2000, 0),
        ("futures", 0, 100),
    ],
)
def test_annual_funding_cash_postings_and_capital_opportunity_are_separate(
    accounting,
    expected_borrow,
    expected_funding,
):
    c = Config(
        steps=1,
        policy="none",
        market_family="simple",
        accounting=accounting,
        initial_inventory=(-2,),
        world_interval_ms=31557600000,
        volatility=0,
        liquidate=False,
        borrow_rate=0.1,
        funding_rate=0.05,
        capital_rate=0.1,
        feed_delay=0,
        order_delay=0,
        cancel_delay=0,
        report_delay=0,
    )
    result = Simulation(c).run()
    reconcile(result)
    assert result.metrics["financing_cost_cents"] == expected_borrow + expected_funding
    assert result.metrics["capital_opportunity_cost_cents"] == (
        2000 if accounting == "cash" else 200
    )


def test_operating_cost_reports_terminate_at_the_declared_cost_horizon():
    result = Simulation(
        Config(steps=20, policy="none", operating_cost_per_second=2000000, quoting_obligation=0.8)
    ).run()
    reconcile(result)
    assert result.metrics["financing_cost_cents"] == 40000
    assert result.metrics["net_pnl_cents"] == -40000
    assert result.metrics["obligation_breached"] == 1


@pytest.mark.parametrize("visible", [False, True])
def test_intervention_impact_uses_actual_fills_and_cost_identity(visible):
    c = Config(
        seed=7,
        steps=100,
        policy="none",
        volatility=0,
        market_family="simple",
        flow_probability=0,
        impact_permanent=0.2,
        impact_transient=0.5,
        impact_visible=visible,
        interventions=((20, 0, 1, 3), (60, 0, -1, 3)),
        feed_delay=0,
        order_delay=0,
        report_delay=0,
    )
    result = Simulation(c).run()
    reconcile(result)
    assert result.metrics["filled_units"] == 6
    assert result.metrics["net_pnl_cents"] <= 0
    assert (result.metrics["impact_cost_cents"] > 0) == visible


def test_joint_quote_hedge_executes_and_each_book_has_its_own_tick_and_fee():
    c = Config(
        seed=8,
        steps=80,
        symbols=("A", "B"),
        hedge=True,
        hedge_ratio=0.8,
        initial_inventory=(4, 0),
        joint_hedge_impact=True,
        risk_aversion=0.2,
        impact_permanent=0.1,
        impact_transient=0.5,
        unwind_steps=40,
        tick_values=(1, 5),
        fee_values=((0, 1), (1, 3)),
    )
    result = Simulation(c).run()
    reconcile(result)
    assert result.metrics["hedged_units"] > 0
    assert all(
        f["fee_cents"]
        == f["quantity"] * (c.fee_values[c.symbols.index(f["symbol"])][0 if f["maker"] else 1])
        for f in result.fills
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"stale_after_ms": 0},
        {"kill_at_step": -1},
        {"kill_at_step": 1000},
        {"feed_outages": ((3, 2),)},
        {"gateway_outages": ((-1, 2),)},
        {"halt_windows": ((1,),)},
        {"matching": "pro_rata", "policy": "queue_optimal"},
    ],
)
def test_operational_configuration_validation(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


def test_outage_and_kill_keep_inflight_reservations_and_reconcile():
    config = Config(
        seed=5,
        steps=100,
        order_size=1,
        stale_after_ms=8,
        feed_outages=((25, 55),),
        gateway_outages=((35, 65),),
        kill_at_step=40,
        halt_windows=((70, 80),),
    )
    sim = Simulation(config)
    result = sim.run()
    reconcile(result)
    assert result.metrics["kill_switch_triggered"] == 1
    assert not sim.local_orders and not sim.risk.pending
    assert not [
        o
        for o in result.orders
        if o["action"] == "new" and o["time"] >= 40_000_000 and o["purpose"] != "exit"
    ]
    assert sim.gateway_time(40_000_000) == 65_000_000
    sim.killed = True
    assert not sim.send("A", Side.BUY, 9999, 1)


def test_stale_feed_blocks_hedges_and_halts_reject_new_orders():
    c = Config(steps=80, stale_after_ms=5, feed_outages=((10, 50),), halt_windows=((55, 65),))
    sim = Simulation(c)
    sim.now = 20_000_000
    assert sim.desired("A") is None
    assert not sim.send("A", Side.BUY, 9999, 1, purpose="hedge")
    sim = Simulation(c)
    result = sim.run()
    reconcile(result)
    exchange = Exchange([Instrument("A")], "pro_rata")
    exchange.halted = True
    order, fills = exchange.submit("halted", "m", "A", Side.BUY, 100, 1, 0)
    assert order.status == "rejected" and not fills
    with pytest.raises(ValueError):
        exchange.ahead("halted")


def test_cash_interest_accrues_as_income_and_events_never_run_backwards():
    config = Config(
        steps=1, policy="none", world_interval_ms=31557600000, cash_yield_rate=0.05, volatility=0
    )
    result = Simulation(config).run()
    reconcile(result)
    assert result.metrics["interest_income_cents"] == 50000
    assert result.metrics["financing_cost_cents"] == -50000
    assert result.metrics["net_pnl_cents"] == 50000
    times = [e["time"] for e in result.audit]
    assert times == sorted(times)


def test_target_and_forecast_centres_round_only_after_the_inventory_adjustment():
    from mmrl.core import Snapshot

    book = Snapshot("A", 0, ((9999, 10),), ((10001, 10),))
    for mode in ["target", "forecast"]:
        sim = Simulation(Config(initial_inventory=(-1,), signal_mode=mode, target_inventory=3))
        sim.features["A"].update(book, 0)
        sim.observed["A"] = book
        sim.observed_marks["A"] = book.mid
        sim.signals["A"].value = 0 if mode == "target" else 0.4
        assert sim.desired("A") == (9999, 10002, 2, 2)


def test_multiplier_adjusted_hedging_uses_quantity_beta_and_primary_tick_risk_units():
    sim = Simulation(
        Config(
            steps=50,
            symbols=("A", "B"),
            hedge=True,
            hedge_ratio=0.16,
            initial_inventory=(4, 0),
            tick_values=(1, 5),
            risk_aversion=100,
            volatility=0,
            flow_probability=0,
            liquidate=False,
            market_family="simple",
        )
    )
    result = sim.run()
    assert result.metrics["hedged_units"] == 1
    assert sim.ledger.positions["B"] == -1


def test_cross_inventory_skew_converts_other_contracts_into_primary_tick_units():
    from mmrl.core import Snapshot

    sim = Simulation(
        Config(
            symbols=("A", "B"),
            coordinated=True,
            initial_inventory=(0, 3),
            tick_values=(1, 5),
            order_size=1,
        )
    )
    sim.features["A"].update(Snapshot("A", 0, ((9999, 10),), ((10001, 10),)), 0)
    assert sim.desired("A") == (9997, 10000, 1, 1)
