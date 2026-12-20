from dataclasses import replace
from fractions import Fraction
from itertools import product

import numpy as np
import pytest

from mmrl.accounting import CashLedger
from mmrl.core import Instrument, Side
from mmrl.derivatives import (
    OptionContract,
    OptionsSettings,
    OptionsSimulation,
    american_price,
    black_scholes,
    exercise,
    greek_box,
    options_example,
)


@pytest.mark.parametrize("kind", ["call", "put"])
@pytest.mark.parametrize(
    "spot, strike, years, sigma",
    [
        (100, 100, 1, 0.2),
        (70, 100, 0.1, 0.4),
        (140, 100, 2, 0.3),
    ],
)
def test_price_greeks_against_independent_finite_differences(kind, spot, strike, years, sigma):
    g = black_scholes(spot, strike, years, sigma, 0.03, 0.01, kind)

    def price(s, t, v, r):
        return black_scholes(s, strike, t, v, r, 0.01, kind).price

    h = 0.001
    delta = (price(spot + h, years, sigma, 0.03) - price(spot - h, years, sigma, 0.03)) / (2 * h)
    gamma = (
        price(spot + h, years, sigma, 0.03) - 2 * g.price + price(spot - h, years, sigma, 0.03)
    ) / h**2
    vega = (price(spot, years, sigma + 1e-5, 0.03) - price(spot, years, sigma - 1e-5, 0.03)) / 2e-5
    theta = (price(spot, years - 1e-5, sigma, 0.03) - price(spot, years + 1e-5, sigma, 0.03)) / 2e-5
    rho = (price(spot, years, sigma, 0.03 + 1e-5) - price(spot, years, sigma, 0.03 - 1e-5)) / 2e-5
    np.testing.assert_allclose(
        [g.delta, g.gamma, g.vega, g.theta, g.rho],
        [delta, gamma, vega, theta, rho],
        rtol=2e-3,
        atol=1e-5,
    )
    vanna = (
        black_scholes(spot, strike, years, sigma + 1e-5, 0.03, 0.01, kind).delta
        - black_scholes(spot, strike, years, sigma - 1e-5, 0.03, 0.01, kind).delta
    ) / 2e-5
    charm = (
        black_scholes(spot, strike, years - 1e-5, sigma, 0.03, 0.01, kind).delta
        - black_scholes(spot, strike, years + 1e-5, sigma, 0.03, 0.01, kind).delta
    ) / 2e-5
    assert g.vanna == pytest.approx(vanna, abs=1e-5)
    assert g.charm == pytest.approx(charm, abs=1e-5)


def test_put_call_parity_convexity_expiry_and_published_reference_value():
    assert black_scholes(100, 100, 1, 0.2, 0.05).price == pytest.approx(10.450583572185565)
    for strike in [80, 100, 120]:
        call = black_scholes(100, strike, 0.7, 0.25, 0.03, 0.01).price
        put = black_scholes(100, strike, 0.7, 0.25, 0.03, 0.01, "put").price
        assert call - put == pytest.approx(100 * np.exp(-0.01 * 0.7) - strike * np.exp(-0.03 * 0.7))
    prices = [black_scholes(100, k, 1, 0.2).price for k in [80, 90, 100, 110, 120]]
    assert np.all(np.diff(prices) <= 0) and np.all(np.diff(prices, 2) >= 0)
    assert black_scholes(110, 100, 0, 0.2).price == 10
    assert black_scholes(90, 100, 0, 0.2, kind="put").price == 10
    assert black_scholes(100, 100, 0, 0).delta == 0.5
    assert black_scholes(90, 100, 1, 0).price == 0
    assert black_scholes(100, 90, 1, 0).price == 10


@pytest.mark.parametrize(
    "args",
    [
        (0, 100, 1, 0.2),
        (100, -1, 1, 0.2),
        (100, 100, -1, 0.2),
        (100, 100, 1, -1),
        (float("nan"), 100, 1, 0.2),
    ],
)
def test_invalid_valuation_inputs(args):
    with pytest.raises(ValueError):
        black_scholes(*args)


def test_american_tree_early_exercise_bounds_and_zero_volatility():
    assert american_price(100, 100, 1, 0.2, 0.05, kind="call", steps=500) == pytest.approx(
        black_scholes(100, 100, 1, 0.2, 0.05).price, abs=0.01
    )
    assert american_price(60, 100, 1, 0.2, 0.1) >= 40
    assert american_price(100, 100, 0, 0.2) == 0
    assert american_price(60, 100, 1, 0, 0.1) == 40
    for args in [{"steps": 0}, {"steps": 1, "rate": 10}, {"kind": "bad"}]:
        with pytest.raises(ValueError):
            american_price(100, 100, 1, 0.2, **args)


@pytest.mark.parametrize(
    "kind, settlement, q", list(product(["call", "put"], ["cash", "physical"], [2, -2]))
)
def test_exercise_assignment_multipliers_and_zero_sum(kind, settlement, q):
    contract = OptionContract("O", 100, 0, kind, 100, settlement)
    spot = Fraction(11000 if kind == "call" else 9000)
    books = [
        CashLedger(1000000, {"O": Instrument("O", 100), "U": Instrument("U")}, True)
        for _ in range(2)
    ]
    books[0].positions["O"], books[1].positions["O"] = q, -q
    before = sum(book.cash for book in books)
    for book in books:
        exercise(book, contract, "U", spot)
    assert sum(book.cash for book in books) == before
    assert sum(book.positions.get("U", 0) for book in books) == 0
    assert books[0].positions["O"] == books[1].positions["O"] == 0
    if settlement == "cash":
        assert books[0].cash == 1000000 + q * 100 * 1000
    else:
        assert books[0].positions["U"] == q * 100 * (1 if kind == "call" else -1)
    assert exercise(books[0], contract, "U", spot) == 0


def test_otm_expiry_has_no_cash_or_stock_transfer():
    book = CashLedger(1000, {"O": Instrument("O", 100)}, True, {"O": -2})
    exercise(book, OptionContract("O", 100, 0), "U", Fraction(9000))
    assert book.cash == 1000 and book.positions == {"O": 0}


def test_greek_reservation_box_equals_corner_enumeration():
    sensitivities = {"A": (50, 2, 20), "B": (-30, 1, 10)}
    pending = [("A", 1, 2), ("B", -1, 3), ("A", -1, 1)]
    positions = {"A": 1, "B": 2}
    corners = []
    for flags in product([0, 1], repeat=3):
        values = np.array([50, 2, 20]) + 2 * np.array([-30, 1, 10])
        for flag, (symbol, side, size) in zip(flags, pending, strict=True):
            values = values + flag * side * size * np.array(sensitivities[symbol])
        corners.append(abs(values))
    np.testing.assert_allclose(
        greek_box(positions, pending, sensitivities), np.max(corners, axis=0)
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"volatility": 0},
        {"delta_limit": -1},
        {"gamma_limit": 0},
        {"vega_limit": 0},
        {"volatility_of_volatility": -1},
        {"contract_limit": 0},
        {"hedge_policy": "bad"},
    ],
)
def test_invalid_options_risk_settings(kwargs):
    with pytest.raises(ValueError):
        OptionsSettings(**kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"symbol": ""},
        {"strike": 0},
        {"expiry_seconds": -1},
        {"kind": "bad"},
        {"settlement": "bad"},
        {"multiplier": 0},
    ],
)
def test_invalid_contracts(kwargs):
    with pytest.raises(ValueError):
        OptionContract(**({"symbol": "O", "strike": 100, "expiry_seconds": 1} | kwargs))


@pytest.mark.parametrize("policy", ["none", "delta", "joint"])
def test_delayed_options_market_has_real_fills_and_exact_cash_pnl(policy):
    example = options_example(940003, 60)
    c = replace(example.config, interventions=((5, 1, -1, 1), (8, 2, -1, 1)), risk_aversion=0.3)
    sim = OptionsSimulation(
        c, tuple(example.contracts.values()), OptionsSettings(hedge_policy=policy)
    )
    result = sim.run()
    m = result.metrics
    assert m["filled_units"] > 0
    assert m["net_pnl_cents"] == pytest.approx(
        m["holding_pnl_cents"]
        + m["execution_edge_cents"]
        - m["fees_cents"]
        - m["financing_cost_cents"]
        - m["impact_cost_cents"]
    )
    assert all(row["time"] >= row["source_time"] for row in result.audit if "source_time" in row)
    assert not sim.local_orders
    assert all(abs(q) <= 5 for symbol, q in sim.ledger.positions.items() if symbol != "U")
    assert sim.ledger.cash == sim.local_ledger.cash


def test_options_settlement_and_pending_greek_gate_on_actual_shared_book():
    example = options_example(940001, 30)
    config = replace(example.config, liquidate=False, interventions=((5, 1, 1, 1),))
    settings = OptionsSettings(hedge_policy="none", delta_limit=50, contract_limit=1)
    contracts = tuple(replace(c, expiry_seconds=30 * 300) for c in example.contracts.values())
    sim = OptionsSimulation(config, contracts, settings)
    result = sim.run()
    assert result.metrics["greek_rejections"] > 0
    assert all(sim.ledger.positions.get(s, 0) == 0 for s in sim.contracts)
    with pytest.raises(ValueError):
        OptionsSimulation(replace(config, accounting="futures"), tuple(example.contracts.values()))
    with pytest.raises(ValueError):
        OptionsSimulation(replace(config, tick_values=()), tuple(example.contracts.values()))
    with pytest.raises(ValueError):
        OptionsSimulation(
            config, tuple(replace(c, settlement="physical") for c in example.contracts.values())
        )


def test_expiry_precedes_terminal_liquidation_and_rejects_late_exchange_arrivals():
    example = options_example(940003, 30)
    config = replace(
        example.config,
        interventions=((5, 1, -1, 1), (8, 2, -1, 1)),
        order_delay=300000,
        report_delay=2,
    )
    sim = OptionsSimulation(
        config, tuple(example.contracts.values()), OptionsSettings(hedge_policy="none")
    )
    result = sim.run()
    expiries = {symbol: round(c.expiry_seconds * 1e9) for symbol, c in sim.contracts.items()}
    assert all(
        f["timestamp"] < expiries[f["symbol"]] for f in result.fills if f["symbol"] in expiries
    )
    assert all(sim.ledger.positions.get(s, 0) == 0 for s in sim.contracts)
    assert sim.ledger.cash == sim.local_ledger.cash and not sim.local_orders
    due = {symbol for symbol, expiry in expiries.items() if expiry <= sim.now}
    assert {e["symbol"] for e in result.audit if e["kind"] == "settlement"} == due
    symbol = next(iter(sim.contracts))
    sim.now += 1
    assert not sim.send(symbol, Side.BUY, 1, 1)
    sim.submit_exchange(("late", "mm", symbol, Side.BUY, 100, 1, False, True))
    assert sim.exchange.orders["late"].status == "rejected"


def test_mid_session_expiry_uses_shared_clock_and_delayed_settlement_report():
    example = options_example(940003, 30)
    contracts = tuple(replace(c, expiry_seconds=3000) for c in example.contracts.values())
    config = replace(example.config, interventions=((2, 1, -1, 1),), liquidate=False)
    sim = OptionsSimulation(config, contracts, OptionsSettings(hedge_policy="none"))
    result = sim.run()
    assert all(f["timestamp"] < 3_000_000_000_000 for f in result.fills if f["symbol"] != "U")
    assert all(e["time"] == 3_000_000_000_000 for e in result.audit if e["kind"] == "settlement")
    m = result.metrics
    assert m["net_pnl_cents"] == pytest.approx(
        m["holding_pnl_cents"]
        + m["execution_edge_cents"]
        - m["fees_cents"]
        - m["financing_cost_cents"]
        - m["impact_cost_cents"]
    )
    assert sim.ledger.cash == sim.local_ledger.cash


def test_option_expiry_cash_flow_oracle_and_total_counterparty_cash_conservation():
    example = options_example(940003, 30)
    config = replace(example.config, interventions=((2, 1, -1, 1), (3, 2, -1, 1)))
    sim = OptionsSimulation(
        config, tuple(example.contracts.values()), OptionsSettings(hedge_policy="delta")
    )
    result = sim.run()
    trade_cash = sum(
        -f["side"] * f["quantity"] * f["price"] * sim.tick_value(f["symbol"]) - f["fee_cents"]
        for f in result.fills
    )
    settlement_cash = sum(
        Fraction(str(e["payoff_per_contract_cents"])) * e["position"]
        for e in result.audit
        if e["kind"] == "settlement"
    )
    assert sim.ledger.cash == config.capital_cents + trade_cash + settlement_cash
    assert sum(account.cash for account in [sim.ledger, *sim.participants.values()]) == (
        config.capital_cents
        + len(sim.participants) * config.participant_capital_cents
        - sim.ledger.fees
    )


def test_greek_pnl_units_directional_neutrality_and_explicit_accounting_residual():
    from mmrl.derivatives import Greeks, greek_pnl_terms

    g = Greeks(0, 0.5, 0.02, 20, -2, 0, 0.1, 0.02)
    terms = greek_pnl_terms(-50, [(1, 100, g)], 2, 0.01, 1 / 365)
    assert terms["delta"] == 0
    assert terms["gamma"] == 400
    assert terms["vega"] == 2000
    assert terms["theta"] == pytest.approx(-20000 / 365)
    assert terms["vanna"] == 20
    assert terms["charm"] == pytest.approx(400 / 365)
    with pytest.raises(ValueError):
        greek_pnl_terms(0, [], 1, 1, -1)
    result = options_example(940003, 30).run()
    m = result.metrics
    assert sum(
        m[key + "_pnl_cents"] for key in ["delta", "gamma", "vega", "theta", "vanna", "charm"]
    ) + (m["greek_attribution_residual_cents"]) == pytest.approx(m["holding_pnl_cents"])
    assert len(result.models["greek_history"]) == 35
    assert m["rms_delta"] >= abs(m["mean_delta"])
