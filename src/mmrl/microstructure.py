"""Small causal mechanisms used by the exchange experiments.

Impact parameters and financing rates are scenario inputs, not venue estimates.
Times are seconds here; the exchange converts its integer nanosecond clock.
"""

import math
from dataclasses import dataclass, field
from fractions import Fraction


@dataclass
class LinearImpact:
    permanent_rate: float = 0.0
    transient_rate: float = 0.0
    decay: float = 20.0
    permanent: float = 0.0
    transient: float = 0.0
    time: float = 0.0

    def __post_init__(self) -> None:
        if not all(
            math.isfinite(x) and x >= 0
            for x in [self.permanent_rate, self.transient_rate, self.decay]
        ):
            raise ValueError("Impact coefficients must be finite and nonnegative.")

    def advance(self, time: float) -> float:
        if not math.isfinite(time) or time < self.time:
            raise ValueError("Impact time cannot run backwards.")
        self.transient *= math.exp(-self.decay * (time - self.time))
        self.time = time
        return self.permanent + self.transient

    def trade(self, signed_quantity: int, time: float) -> tuple[float, float]:
        """Return the post-trade shift and within-block execution adjustment.

        The adjustment includes half of the new linear block impact. Omitting it
        would let a trader buy before its own permanent jump and sell after it.
        Existing impact is already present in the reference quote.
        """
        self.advance(time)
        if type(signed_quantity) is not int:
            raise ValueError("Impact requires whole signed units.")
        adjustment = 0.5 * (self.permanent_rate + self.transient_rate) * signed_quantity**2
        self.permanent += self.permanent_rate * signed_quantity
        self.transient += self.transient_rate * signed_quantity
        return self.permanent + self.transient, adjustment


@dataclass
class FlowState:
    """Discrete-time, stable self-excitation and queue-dependent consumption."""

    excitation: float = 0.0
    time: float = 0.0
    decay: float = 40.0
    branching: float = 0.25

    def probability(self, now: float, base: float, depth: float, reactive: bool) -> float:
        if now < self.time or not 0 <= base <= 1 or depth < 0:
            raise ValueError("Invalid flow state or clock.")
        self.excitation *= math.exp(-self.decay * (now - self.time))
        self.time = now
        queue_factor = 1.0 if not reactive else min(2.0, math.sqrt(40 / max(depth, 1)))
        return min(0.95, base * queue_factor + self.excitation)

    def observe(self, units: int) -> None:
        if type(units) is not int or units < 0:
            raise ValueError("Flow size must be a nonnegative integer.")
        self.excitation += self.branching * self.decay * units / 1000


@dataclass
class QuoteBelief:
    """A competitor's quote-derived estimate; it never receives the latent price."""

    gain: float = 0.2
    estimate: float | None = None

    def update(self, quote_mid: float) -> float:
        if not math.isfinite(quote_mid) or not 0 <= self.gain <= 1:
            raise ValueError("Invalid quote observation or learning gain.")
        self.estimate = (
            quote_mid
            if self.estimate is None
            else ((1 - self.gain) * self.estimate + self.gain * quote_mid)
        )
        return self.estimate


@dataclass
class DirectionSignal:
    value: float = 0.0
    time: int = -1
    mid: float | None = None

    def observe(self, mid: float, time: int) -> None:
        if not math.isfinite(mid) or time < self.time:
            raise ValueError("A signal requires finite, ordered delivered observations.")
        if self.mid is not None and time > self.time:
            dt = (time - self.time) / 1e9
            weight = -math.expm1(-dt / 0.05)
            # Forecast a 20 ms move; cap this noisy trend estimator at two ticks.
            self.value = (1 - weight) * self.value + weight * (mid - self.mid) * 0.02 / dt
            self.value = max(-2.0, min(2.0, self.value))
        self.mid, self.time = mid, time


@dataclass
class CostAccrual:
    """Exact accrual with cumulative whole-cent postings and a retained remainder."""

    accrued: dict[str, Fraction] = field(default_factory=dict)
    posted: dict[str, int] = field(default_factory=dict)

    def add(self, name: str, amount: Fraction) -> int:
        if amount < 0:
            raise ValueError("Cost accrual cannot be negative.")
        self.accrued[name] = self.accrued.get(name, Fraction(0)) + amount
        total = self.accrued[name].numerator // self.accrued[name].denominator
        charge = total - self.posted.get(name, 0)
        self.posted[name] = total
        return charge

    def remaining(self) -> Fraction:
        return sum(self.accrued.values(), Fraction(0)) - sum(self.posted.values())
