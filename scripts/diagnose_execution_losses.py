"""Separate pre-fill pricing edge from the completed fill event's mark change."""

import argparse
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.empirical import collect_market
from mmrl.execution import PassiveReplay, ReplaySettings, VirtualQuote, return_signals
from mmrl.feed import BookPoint, FeedSpec, file_digest, read_mbo, reconstruct
from mmrl.forecasting import FittedModel


class PricingDiagnosis(PassiveReplay):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pre_event_edge = Fraction(0)
        self.event_mark_change = Fraction(0)
        self.unattributed_edge = Fraction(0)
        self.missing_previous_marks = 0

    def fill(self, quote: VirtualQuote, point: BookPoint) -> None:
        sign = 1 if quote.side == "B" else -1
        k = self.settings.tick_value_cents
        if point.mid is not None:
            if self.previous is not None and self.previous.mid is not None:
                before = Fraction(str(self.previous.mid))
                self.pre_event_edge += sign * (before - quote.price) * k
                self.event_mark_change += sign * (Fraction(str(point.mid)) - before) * k
            else:
                self.unattributed_edge += sign * (Fraction(str(point.mid)) - quote.price) * k
                self.missing_previous_marks += 1
        super().fill(quote, point)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mbo", type=Path, required=True)
    parser.add_argument("--legacy-record", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output.")
    old = read_json(args.legacy_record)
    spec = FeedSpec(**old["specification"])
    digest = file_digest(args.mbo)
    if digest != old["input"]["mbo_sha256"]:
        raise ValueError("Different source tape.")
    provenance = source_metadata()
    dataset = collect_market(read_mbo(args.mbo, spec), (), probe_stride=10**9)
    signals = return_signals(
        dataset.points, FittedModel.restore(old["unconditional_returns"]["model"])
    )
    settings = ReplaySettings(**old["replay"]["assumptions"]["test"])
    engines = {
        mode: PricingDiagnosis(settings, mode, float(s["selected"].split("=")[-1]), signals)
        for mode, s in old["replay"]["validation_selection"].items()
    }
    for p, b, book in reconstruct(read_mbo(args.mbo, spec), full_channel=spec.full_channel):
        for engine in engines.values():
            engine.update(p, b, book)
        if p.recv_ns >= settings.end_ns:
            break
    rows = {}
    for mode, e in engines.items():
        v = e.finish()
        for key in [
            "marked_pnl_cents",
            "filled_units",
            "fees_cents",
            "execution_edge_cents",
            "holding_pnl_cents",
        ]:
            if v[key] != old["replay"]["validation_selection"][mode]["test"][key]:
                raise AssertionError("Original policy changed.")
        assert (
            float(e.pre_event_edge + e.event_mark_change + e.unattributed_edge)
            == v["execution_edge_cents"]
        )
        rows[mode] = dict(
            pre_event_pricing_edge_cents=float(e.pre_event_edge),
            fill_event_mark_change_cents=float(e.event_mark_change),
            unattributed_edge_cents=float(e.unattributed_edge),
            missing_previous_marks=e.missing_previous_marks,
            metrics=v,
        )
    if (
        source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]
        or file_digest(args.mbo) != digest
    ):
        raise ValueError("Source/input changed during diagnosis.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        args.output,
        dict(
            provenance=provenance,
            input_sha256=digest,
            specification=asdict(spec),
            rows=rows,
            identity=(
                "Post-event execution edge = pre-event pricing edge + "
                "fill-event mark change + unattributed edge"
            ),
            boundary=(
                "Observed events on the unchanged receive clock; diagnostic decomposition, "
                "not identification of private information."
            ),
        ),
    )


if __name__ == "__main__":
    main()
