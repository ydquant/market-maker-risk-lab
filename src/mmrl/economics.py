"""Independent economic oracles and paired friction attribution."""

from collections.abc import Callable
from dataclasses import asdict, replace
from fractions import Fraction
from itertools import product
from math import factorial
from typing import Any

import numpy as np

from mmrl.accounting import CashLedger
from mmrl.core import Instrument, Side
from mmrl.evaluation import paired_interval
from mmrl.exchange import Exchange
from mmrl.simulation import Config, Simulation


def expected_flat_inventory(steps: int, probability: float) -> float:
    """E|q| for a symmetric lazy unit random walk; exact distribution recursion."""
    if type(steps) is not int or steps < 1 or not 0 <= probability <= 1:
        raise ValueError("Positive integer horizon and valid arrival probability required.")
    mass = np.zeros(2 * steps + 1)
    mass[steps] = 1
    for _ in range(steps):
        previous = mass.copy()
        mass = previous * (1 - probability)
        mass[1:] += previous[:-1] * probability / 2
        mass[:-1] += previous[1:] * probability / 2
    return float(mass @ abs(np.arange(-steps, steps + 1)))


def analytical_session(
    seed: int,
    steps: int = 100,
    probability: float = 0.5,
    spread: int = 2,
    maker_fee: int = 0,
    taker_fee: int = 1,
    adverse_jump: int = 0,
) -> dict[str, float | int]:
    """One-unit quotes face independent signed arrivals, optionally informed jumps.

    At an opportunity the reference moves with the customer's sign before their
    stale quote trades. Quotes cannot see that move in advance. Terminal liquidity
    is finite and posted after our quotes are withdrawn.
    """
    expected_q = expected_flat_inventory(steps, probability)
    if (
        min(spread, adverse_jump) < 0
        or spread < 1
        or any(type(v) is not int for v in [spread, adverse_jump, maker_fee, taker_fee])
    ):
        raise ValueError("Use integer ticks and integer-cent fees.")
    exchange = Exchange([Instrument("A")])
    account = CashLedger(10_000_000, {"A": Instrument("A")}, allow_short=True)
    rng = np.random.default_rng(seed)
    fair, fills = 10000, 0
    for step in range(steps):
        t = 3 * step
        exchange.submit(f"b{step}", "mm", "A", Side.BUY, fair - spread, 1, t)
        exchange.submit(f"a{step}", "mm", "A", Side.SELL, fair + spread, 1, t)
        arrival, sign = rng.random(), 1 if rng.random() < 0.5 else -1
        if arrival < probability:
            fair += adverse_jump * sign
            _, executions = exchange.submit(
                f"t{step}",
                "client",
                "A",
                Side(sign),
                1_000_000 if sign > 0 else 1,
                1,
                t + 1,
                ioc=True,
            )
            for execution in executions:
                if execution.owner == "mm":
                    account.apply(execution, maker_fee)
                    fills += 1
        for order in list(exchange.live("A")):
            exchange.cancel(order.order_id, t + 2)
    position = account.positions.get("A", 0)
    if position:
        side = Side.SELL if position > 0 else Side.BUY
        exchange.submit(
            "liquidity",
            "exit_venue",
            "A",
            Side(-side),
            fair + int(side) * spread,
            abs(position),
            3 * steps,
        )
        _, executions = exchange.submit(
            "exit",
            "mm",
            "A",
            side,
            1_000_000 if side == Side.BUY else 1,
            abs(position),
            3 * steps + 1,
            ioc=True,
        )
        for execution in executions:
            if execution.owner == "mm":
                account.apply(execution, execution.quantity * taker_fee)
    expected = (spread - adverse_jump - maker_fee) * steps * probability - (
        spread + taker_fee
    ) * expected_q
    return {
        "seed": seed,
        "net_pnl_cents": float(account.equity({"A": Fraction(fair)}) - 10_000_000),
        "fills": fills,
        "pre_exit_inventory": position,
        "expected_pnl_cents": expected,
        "terminal_inventory": account.positions.get("A", 0),
    }


def baseline_config(steps: int = 1000) -> Config:
    return Config(
        steps=steps,
        policy="baseline",
        order_size=1,
        quote_distance=1,
        reference_feed=True,
        background_takes=False,
        volatility=0.15,
        informed_fraction=0.3,
        market_family="clustered",
        variable_latency=True,
    )


def run_economic_audit(
    seeds: tuple[int, ...] = tuple(range(60000, 60032)),
    steps: int = 1000,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("Use distinct paired audit seeds.")
    from mmrl.artifacts import source_metadata

    provenance = source_metadata()
    note = progress or (lambda _: None)
    # These are economic mechanisms, not post-hoc changes chosen for profitability.
    names = ["informed_consumers", "transport_delay", "fees", "taking_competitors", "exit"]
    base = replace(
        baseline_config(steps),
        informed_fraction=0,
        variable_latency=False,
        taker_fee_cents=0,
        feed_delay=0,
        order_delay=0,
        cancel_delay=0,
        report_delay=0,
        liquidate=False,
    )
    outcomes: dict[tuple[int, ...], list[dict[str, Any]]] = {}
    for bits in product([0, 1], repeat=len(names)):
        informed, delay, fees, takes, exit_policy = bits
        config = replace(
            base,
            informed_fraction=float(informed),
            feed_delay=2 * delay,
            order_delay=2 * delay,
            cancel_delay=2 * delay,
            report_delay=2 * delay,
            taker_fee_cents=fees,
            background_takes=bool(takes),
            liquidate=bool(exit_policy),
        )
        outcomes[bits] = [
            {"seed": seed, **Simulation(replace(config, seed=seed)).run().metrics} for seed in seeds
        ]
        note("Audit " + "".join(map(str, bits)))
    contributions = []
    n = len(names)
    for j, name in enumerate(names):
        effects = np.zeros(len(seeds))
        for bits, rows in outcomes.items():
            if bits[j]:
                continue
            after = list(bits)
            after[j] = 1
            weight = factorial(sum(bits)) * factorial(n - sum(bits) - 1) / factorial(n)
            effects += weight * np.array(
                [
                    b["net_pnl_cents"] - a["net_pnl_cents"]
                    for a, b in zip(rows, outcomes[tuple(after)], strict=True)
                ]
            )
        average, low, high = paired_interval(effects, np.zeros(len(seeds)))
        contributions.append(
            {
                "factor": name,
                "pnl_effect_cents": average,
                "paired_95_interval": [low, high],
                "per_seed": effects.tolist(),
            }
        )
    all_off = np.array([r["net_pnl_cents"] for r in outcomes[(0,) * n]])
    all_on = np.array([r["net_pnl_cents"] for r in outcomes[(1,) * n]])
    if not np.allclose(sum(np.asarray(c["per_seed"]) for c in contributions), all_on - all_off):
        raise AssertionError("Factor contributions must sum to the complete paired effect.")
    structural = {}
    structural_cases: dict[str, dict[str, Any]] = {
        "competitive_quote": {},
        "behind_competitors": {"quote_distance": 2.0},
        "fragmented_feed": {"atomic_refresh": False},
        "own_book_features": {"reference_feed": False},
        "old_volatility": {"volatility": 0.7},
        "own_valuation": {"external_valuation": False},
        "legacy_combination": {
            "policy": "linear",
            "quote_distance": 2.0,
            "volatility": 0.7,
            "informed_fraction": 1.0,
            "background_takes": True,
            "reference_feed": False,
            "external_valuation": False,
            "atomic_refresh": False,
        },
    }
    for name, changes in structural_cases.items():
        config = replace(baseline_config(steps), **changes)
        structural[name] = {
            "config": asdict(config),
            "rows": [
                {"seed": seed, **Simulation(replace(config, seed=seed)).run().metrics}
                for seed in seeds
            ],
        }
        note("Structure " + name)
    oracles = {}
    for name, options in {
        "uninformed": {},
        "adverse": {"adverse_jump": 3},
        "high_fees": {"maker_fee": 2},
    }.items():
        rows = [analytical_session(seed, **options) for seed in range(80000, 81000)]
        pnl = np.asarray([r["net_pnl_cents"] for r in rows])
        mean, low, high = paired_interval(pnl, np.zeros(len(rows)))
        expected = rows[0]["expected_pnl_cents"]
        error = float(abs(mean - expected) / (pnl.std(ddof=1) / np.sqrt(len(pnl))))
        if error > 4:
            raise AssertionError("Analytical benchmark disagrees with Monte Carlo.")
        oracles[name] = {
            "rows": rows,
            "mean_pnl_cents": mean,
            "expected_pnl_cents": expected,
            "mean_95_interval": [low, high],
            "error_standard_errors": error,
        }
    if provenance["package_source_sha256"] != source_metadata()["package_source_sha256"]:
        raise ValueError("Source changed during the economic audit.")
    return {
        "environment": "controlled_synthetic_audit",
        "provenance": provenance,
        "oracles": oracles,
        "seeds": list(seeds),
        "steps": steps,
        "factors": names,
        "base_config": asdict(base),
        "factorial": [{"switches": list(bits), "rows": rows} for bits, rows in outcomes.items()],
        "shapley_effects": contributions,
        "structural": structural,
        "warning": (
            "Effects depend on this declared world. Hold-without-exit cells carry marked residuals."
        ),
    }
