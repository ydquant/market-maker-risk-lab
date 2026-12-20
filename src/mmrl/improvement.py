"""Frozen loss diagnosis and inventory-aware control on the unchanged historical tape."""

import heapq
import math
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from mmrl.artifacts import read_json, source_metadata
from mmrl.empirical import collect_market
from mmrl.execution import PassiveReplay, ReplaySettings, VirtualQuote, return_signals
from mmrl.feed import BookPoint, FeedEvent, FeedSpec, OrderBook, file_digest, read_mbo, reconstruct
from mmrl.forecasting import FittedModel, fit_model

SECOND = 10**9


def book_features(point: BookPoint) -> list[float]:
    """Stationary public-book features; prices enter only as differences/ratios."""
    if not point.tradable:
        raise ValueError("A tradable delivered book is required.")
    bid, ask = point.bids[0], point.asks[0]
    spread = ask[0] - bid[0]
    b, a = sum(q for _, q in point.bids[:5]), sum(q for _, q in point.asks[:5])
    imbalance = point.imbalance
    return [
        imbalance,
        imbalance**3,
        imbalance * spread,
        (b - a) / (b + a),
        math.log1p(b + a),
        float(spread),
    ]


def fit_short_forecast(
    points: list[BookPoint],
    fit_end: int,
    calibration_end: int,
    evaluation_start: int,
    horizon_ns: int,
) -> dict[str, Any]:
    """Ridge plus shrinkage selected before policy validation, including a zero head."""
    if not 0 < fit_end < calibration_end <= evaluation_start or horizon_ns < 1:
        raise ValueError("Use chronological fit/calibration/evaluation intervals.")
    lookup = {p.recv_ns: p for p in points if p.tradable}
    rows: list[dict[str, Any]] = []
    for p in points:
        future = lookup.get(p.recv_ns + horizon_ns)
        if p.tradable and p.mid is not None and future is not None and future.mid is not None:
            rows.append(
                dict(
                    start=p.recv_ns,
                    end=future.recv_ns,
                    features=book_features(p),
                    target=future.mid - p.mid,
                )
            )
    train = [r for r in rows if r["end"] < fit_end]
    calibration = [r for r in rows if fit_end <= r["start"] and r["end"] < calibration_end]
    evaluation = [r for r in rows if r["start"] >= evaluation_start]
    if min(map(len, [train, calibration, evaluation])) < 3:
        raise ValueError("Insufficient matured rows in each forecast fold.")
    model = fit_model(
        [r["features"] for r in train],
        [r["target"] for r in train],
        [r["start"] for r in train],
        [r["end"] for r in train],
        fit_end,
        ridge=10,
    )
    candidate = model.predict([r["features"] for r in calibration])
    target = np.asarray([r["target"] for r in calibration])
    # Squared error matches the conditional-mean model's fitting loss. MAE remains visible.
    scores = {str(w): float(np.mean((w * candidate - target) ** 2)) for w in [0.0, 0.25, 0.5, 1.0]}
    weight = float(min(scores, key=lambda key: scores[key]))

    def evaluate(group: list[dict[str, Any]]) -> dict[str, Any]:
        y = np.asarray([r["target"] for r in group])
        prediction = weight * model.predict([r["features"] for r in group])
        return dict(
            count=len(group),
            mse_ticks_squared=float(np.mean((y - prediction) ** 2)),
            zero_mse_ticks_squared=float(np.mean(y**2)),
            mae_ticks=float(np.mean(abs(y - prediction))),
            zero_mae_ticks=float(np.mean(abs(y))),
        )

    return dict(
        model=model.record(),
        weight=weight,
        shrinkage_scores=scores,
        fit_end=fit_end,
        calibration_end=calibration_end,
        horizon_ns=horizon_ns,
        calibration=evaluate(calibration),
        test=evaluate(evaluation),
        target="Unconditional short-horizon midpoint change, not observed-order markout.",
    )


def forecast_signals(
    points: list[BookPoint], forecast: dict[str, Any], available_after: int
) -> list[tuple[int, float, float]]:
    """Publish a clock observation only after every equal-timestamp event is known."""
    eligible = [p for p in points if p.recv_ns >= available_after and p.tradable]
    if not eligible:
        return []
    model = FittedModel.restore(forecast["model"])
    prediction = forecast["weight"] * model.predict([book_features(p) for p in eligible])
    return [
        (p.recv_ns + 1, float(p.mid or 0), float(v))
        for p, v in zip(eligible, prediction, strict=True)
    ]


@dataclass(frozen=True)
class QuoteControl:
    name: str
    decision_ns: int
    inventory_penalty_ticks: float
    forecast_weight: float = 0.0
    microprice_weight: float = 0.0
    touch: bool = True

    def __post_init__(self) -> None:
        if (
            not self.name
            or type(self.decision_ns) is not int
            or self.decision_ns < 1
            or not math.isfinite(self.inventory_penalty_ticks)
            or self.inventory_penalty_ticks < 0
            or not 0 <= self.forecast_weight <= 1
            or not 0 <= self.microprice_weight <= 1
        ):
            raise ValueError("Invalid quote control.")


class DiagnosedReplay(PassiveReplay):
    """Add diagnostics and a price rule, without changing matching or transport."""

    def __init__(
        self,
        settings: ReplaySettings,
        mode: str,
        *,
        control: QuoteControl | None = None,
        signals: list[tuple[int, float, float]] | None = None,
        legacy_scale: float = 0,
    ):
        super().__init__(settings, mode, legacy_scale, signals)
        self.control = control
        self.markouts: dict[int, list[float]] = {100_000_000: [], SECOND: [], 10 * SECOND: []}
        self.maturities: list[tuple[int, int, int, int, int]] = []
        self.age: list[float] = []
        self.cancel_fills = 0
        self.exposure: dict[int, float] = defaultdict(float)
        self.signed_exposure = 0.0
        self.quote_unit_seconds = 0.0
        self.fill_by_hour: dict[int, int] = defaultdict(int)

    def prices(self, point: BookPoint, now: int) -> list[tuple[str, int]]:
        c = self.control
        if c is None:
            return super().prices(point, now)
        assert point.mid is not None
        spread = point.asks[0][0] - point.bids[0][0]
        alpha = c.microprice_weight * point.imbalance * spread / 2
        index = bisect_right(self.signal_times, now) - 1
        if index >= 0 and now < self.signals[index][0] + self.settings.forecast_horizon_ns:
            _, old_mid, prediction = self.signals[index]
            alpha += c.forecast_weight * max(
                -spread / 2, min(spread / 2, old_mid + prediction - point.mid)
            )
        centre = point.mid + alpha - c.inventory_penalty_ticks * self.local_position
        half = spread / 2 if c.touch else 1.0
        # Risk-reducing quotes may improve the spread, but can never cross it.
        return [
            ("B", min(point.asks[0][0] - 1, math.floor(centre - half))),
            ("A", max(point.bids[0][0] + 1, math.ceil(centre + half))),
        ]

    def fill(self, quote: VirtualQuote, point: BookPoint) -> None:
        super().fill(quote, point)
        self.age.append((point.recv_ns - quote.intent_ns) / 1e9)
        self.cancel_fills += int(quote.cancel_pending)
        self.fill_by_hour[point.recv_ns // (3600 * SECOND)] += 1
        sign = 1 if quote.side == "B" else -1
        for horizon in self.markouts:
            heapq.heappush(
                self.maturities,
                (point.recv_ns + horizon, len(self.fills), horizon, sign, quote.price),
            )

    def update(self, point: BookPoint, batch: tuple[FeedEvent, ...], book: OrderBook) -> None:
        if self.settings.start_ns <= point.recv_ns < self.settings.end_ns:
            if self.previous is not None:
                dt = (point.recv_ns - self.previous.recv_ns) / 1e9
                q = self.account.positions.get(self.settings.symbol, 0)
                self.exposure[q] += dt
                self.signed_exposure += q * dt
                self.quote_unit_seconds += dt * sum(
                    q.actual_status == "live" and q.actual_remaining for q in self.quotes.values()
                )
                while self.maturities and self.maturities[0][0] < point.recv_ns:
                    _, _, horizon, sign, price = heapq.heappop(self.maturities)
                    if self.previous.tradable and self.previous.mid is not None:
                        self.markouts[horizon].append(sign * (self.previous.mid - price))
        super().update(point, batch, book)

    def finish(self) -> dict[str, Any]:
        result = super().finish()
        hours: dict[int, float] = defaultdict(float)
        previous_value = 0.0
        for time, value in [*self.equity, (self.previous.recv_ns, result["marked_pnl_cents"])]:  # type: ignore[union-attr]
            hours[time // (3600 * SECOND)] += value - previous_value
            previous_value = value
        result["diagnostics"] = dict(
            hourly_pnl_cents={str(h): v for h, v in hours.items()},
            hourly_fills={str(h): v for h, v in self.fill_by_hour.items()},
            exposure_seconds={str(q): v for q, v in self.exposure.items()},
            signed_unit_seconds=self.signed_exposure,
            quote_unit_seconds=self.quote_unit_seconds,
            mean_fill_age_seconds=float(np.mean(self.age)) if self.age else None,
            fills_while_cancel_pending=self.cancel_fills,
            markouts_ticks={
                str(h): dict(count=len(values), mean=float(np.mean(values)) if values else None)
                for h, values in self.markouts.items()
            },
            censored_markouts=len(self.maturities),
        )
        return result


def control_grid() -> tuple[QuoteControl, ...]:
    """Fixed mechanism ablations; this menu is not enlarged after seeing test P&L."""
    return (
        QuoteControl("cadence_only", 100_000_000, 0.15, touch=False),
        QuoteControl("touch_only", SECOND, 0.15),
        QuoteControl("touch_fast", 100_000_000, 0.15),
        QuoteControl("inventory_fast", 100_000_000, 1.0),
        QuoteControl("microprice_inventory", 100_000_000, 1.0, microprice_weight=1.0),
        QuoteControl("fitted_inventory", 100_000_000, 1.0, forecast_weight=1.0),
    )


def robust_selection(
    rows: dict[str, dict[str, Any]],
    *,
    minimum_quote_fraction: float = 0.25,
    minimum_fills: int = 10,
) -> dict[str, Any]:
    """Prefer repeatable hourly economics, charging for path risk and exposure."""
    if not rows or not 0 <= minimum_quote_fraction <= 1 or minimum_fills < 0:
        raise ValueError("Invalid validation selection.")
    service = max(r["diagnostics"]["quote_unit_seconds"] for r in rows.values())
    scores = {}
    for name, row in rows.items():
        hourly = list(row["diagnostics"]["hourly_pnl_cents"].values())
        if (
            row["filled_units"] < minimum_fills
            or row["diagnostics"]["quote_unit_seconds"] < minimum_quote_fraction * service
        ):
            continue
        # All coefficients are fixed before evaluation; money stays in cents.
        scores[name] = float(np.mean(hourly) - np.std(hourly) - 0.1 * row["maximum_drawdown_cents"])
    if not scores:
        raise ValueError("No candidate meets the predeclared activity constraints.")
    best = max(scores, key=lambda name: scores[name])
    return dict(
        selected=best,
        scores=scores,
        minimum_quote_fraction=minimum_quote_fraction,
        minimum_fills=minimum_fills,
        objective="Mean hourly P&L - hourly SD - 0.1 maximum drawdown",
    )


def run_improvement(
    path: Path,
    spec: FeedSpec,
    fit_end: int,
    calibration_end: int,
    validation_end: int,
    replay_end: int,
    *,
    legacy_record: Path,
    progress: Callable[[str], None] | None = None,
    minimum_fills: int = 10,
) -> dict[str, Any]:
    if not 0 < fit_end < calibration_end < validation_end < replay_end:
        raise ValueError("Use ordered fit/calibration/validation/test boundaries.")
    notify = progress or (lambda _: None)
    provenance = source_metadata()
    input_sha = file_digest(path)
    old = read_json(legacy_record)
    if old["input"]["mbo_sha256"] != input_sha or asdict(spec) != old["specification"]:
        raise ValueError("Benchmark data/specification changed.")
    notify("Collecting 100ms clock observations from the unchanged tape")
    data = collect_market(
        read_mbo(path, spec),
        (fit_end, calibration_end, validation_end),
        sample_ns=100_000_000,
        probe_stride=10**9,
        full_channel=spec.full_channel,
    )
    if data.audit.counts["invalid_records"] or data.audit.counts["incomplete_final_events"]:
        raise ValueError("Feed integrity failed")
    notify("Fitting and calibrating short-horizon forecasts before policy validation")
    forecast = fit_short_forecast(
        data.points, fit_end, calibration_end, validation_end, 100_000_000
    )
    short_signals = forecast_signals(data.points, forecast, calibration_end)
    seconds = [p for p in data.points if p.recv_ns % SECOND == 0]
    legacy_signals = return_signals(
        seconds, FittedModel.restore(old["unconditional_returns"]["model"])
    )
    controls = control_grid()
    engines = {}
    for fold, left, right in [
        ("validation", calibration_end, validation_end),
        ("test", validation_end, replay_end),
    ]:
        for mode in ["trade_through", "visible_queue"]:
            for scale in [0.0, 0.5, 1.0]:
                settings = ReplaySettings(
                    spec.symbol,
                    spec.tick_value_cents,
                    left,
                    right,
                    quote_stop_ns=right - 5 * SECOND,
                )
                engines[fold, mode, f"legacy_{scale}"] = DiagnosedReplay(
                    settings, mode, legacy_scale=scale, signals=legacy_signals
                )
            for c in controls:
                settings = ReplaySettings(
                    spec.symbol,
                    spec.tick_value_cents,
                    left,
                    right,
                    decision_ns=c.decision_ns,
                    forecast_horizon_ns=100_000_000 - 1,
                    quote_stop_ns=right - 5 * SECOND,
                )
                engines[fold, mode, c.name] = DiagnosedReplay(
                    settings, mode, control=c, signals=short_signals
                )
    notify("Replaying original and mechanism-ablation policies on identical event streams")
    clock_ties = 0
    for point, batch, book in reconstruct(read_mbo(path, spec), full_channel=spec.full_channel):
        if point.recv_ns >= calibration_end and point.recv_ns % 100_000_000 == 0:
            clock_ties += 1
        for engine in engines.values():
            engine.update(point, batch, book)
        if point.recv_ns >= replay_end:
            break
    rows: dict[str, dict[str, dict[str, Any]]] = {
        fold: {mode: {} for mode in ["trade_through", "visible_queue"]}
        for fold in ["validation", "test"]
    }
    for (fold, mode, name), engine in engines.items():
        rows[fold][mode][name] = engine.finish()
    compatibility = {}
    for fold in rows:
        for mode in rows[fold]:
            for scale in [0.0, 0.5, 1.0]:
                actual = rows[fold][mode][f"legacy_{scale}"]
                expected = old["replay"]["rows"][fold][f"{mode}/forecast={scale}"]
                for key in [
                    "marked_pnl_cents",
                    "fees_cents",
                    "execution_edge_cents",
                    "holding_pnl_cents",
                    "filled_units",
                    "residual_inventory",
                    "maximum_drawdown_cents",
                    "inventory_unit_seconds",
                ]:
                    if actual[key] != expected[key]:
                        raise AssertionError(f"Legacy replay changed: {fold}/{mode}/{scale}/{key}")
                compatibility[f"{fold}/{mode}/{scale}"] = True
    selection = {
        mode: robust_selection(rows["validation"][mode], minimum_fills=minimum_fills)
        for mode in rows["validation"]
    }
    selected_test = {mode: rows["test"][mode][s["selected"]] for mode, s in selection.items()}
    common = set.intersection(*(set(s["scores"]) for s in selection.values()))
    if not common:
        raise ValueError("No candidate meets activity constraints in both fill scenarios.")
    worst_scores = {
        name: min(s["scores"][name] for s in selection.values()) for name in sorted(common)
    }
    common_policy = max(worst_scores, key=lambda name: worst_scores[name])
    if (
        source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]
        or file_digest(path) != input_sha
    ):
        raise ValueError("Source or input changed during evaluation")
    return dict(
        provenance=provenance,
        input_sha256=input_sha,
        specification=asdict(spec),
        boundaries=dict(
            fit_end=fit_end,
            calibration_end=calibration_end,
            validation_end=validation_end,
            replay_end=replay_end,
        ),
        forecast=forecast,
        controls=[asdict(c) for c in controls],
        rows=rows,
        selection=selection,
        selected_test=selected_test,
        common_selection=dict(
            selected=common_policy,
            validation_worst_scores=worst_scores,
            test={mode: rows["test"][mode][common_policy] for mode in rows["test"]},
        ),
        legacy_compatibility=compatibility,
        audit=dict(data.audit.counts),
        clock_tie_market_events=clock_ties,
        unchanged_mechanics=[
            "Source tape",
            "FIFO fill rules",
            "Fees",
            "Gateway and report delay",
            "Position/capital/margin limits",
            "Post-only checks",
            "Pending reservations",
        ],
        limitations=[
            "Inspected ES date; evaluation is a regression diagnostic, not a new holdout",
            "Receive-clock no-impact scenarios, not actual own executions",
            "Faster decisions and touch/inventory quoting are strategy changes, not easier fills",
            "Marked terminal inventory and censored markouts remain explicit",
        ],
    )
