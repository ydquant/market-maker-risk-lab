"""Compare portable execution paths exactly, allowing roundoff only in features."""

import argparse
import hashlib
import math
from pathlib import Path

from mmrl.artifacts import read_json, write_json


def compare_replays(first: Path, second: Path, feature_atol: float = 1e-12):
    if not math.isfinite(feature_atol) or feature_atol < 0:
        raise ValueError("Feature tolerance must be finite and nonnegative.")
    manifests = [read_json(root / "manifest.json") for root in [first, second]]
    for root, manifest in zip([first, second], manifests, strict=True):
        for name, digest in manifest["files"].items():
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Artifact checksum mismatch: {name}")
    source = manifests[0]["package_source_sha256"]
    if manifests[1]["package_source_sha256"] != source:
        raise ValueError("Different package sources.")
    files = [
        "config.json",
        "metrics.json",
        "models.json",
        "equity.json",
        "market_marks.json",
        "market_events.json",
        "orders.json",
        "fills.json",
    ]
    counts, maximum, records = {}, 0.0, 0
    for name in files:
        left, right = [read_json(root / name) for root in [first, second]]
        if name not in {"orders.json", "fills.json"}:
            if left != right:
                raise ValueError(f"Exact replay mismatch: {name}")
            continue
        if len(left) != len(right):
            raise ValueError(f"Execution count mismatch: {name}")
        counts[name] = len(left)
        for a, b in zip(left, right, strict=True):
            if a.keys() != b.keys():
                raise ValueError(f"Execution schema mismatch: {name}")
            a, b = a.copy(), b.copy()
            x, y = a.pop("features", None), b.pop("features", None)
            if a != b:
                raise ValueError(f"Execution field mismatch: {name}")
            if x is None or y is None:
                if x != y:
                    raise ValueError(f"Feature schema mismatch: {name}")
                continue
            if len(x) != len(y):
                raise ValueError(f"Feature dimension mismatch: {name}")
            records += 1
            for u, v in zip(x, y, strict=True):
                error = abs(u - v)
                if not math.isfinite(error) or error > feature_atol:
                    raise ValueError(f"Feature roundoff exceeds tolerance: {name}")
                maximum = max(maximum, error)
    return dict(
        package_source_sha256=source,
        compared_files=files,
        execution_records=counts,
        feature_records=records,
        feature_atol=feature_atol,
        maximum_feature_absolute_difference=maximum,
        scope="Every metric and execution field exact; only feature floats use tolerance.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--feature-atol", type=float, default=1e-12)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new comparison output.")
    result = compare_replays(args.first, args.second, args.feature_atol)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, result)
    print(args.output)


if __name__ == "__main__":
    main()
