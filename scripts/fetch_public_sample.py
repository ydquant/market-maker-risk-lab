"""Download Databento's public CME examples privately; no account or purchases."""

import argparse
import gzip
import hashlib
import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--schema", choices=["mbo", "mbp-1"], required=True)
    p.add_argument("--directory", type=Path, default=Path("data/raw/databento_sample"))
    p.add_argument(
        "--expected-sha256", help="Pinned uncompressed input; fail if the public sample changed"
    )
    args = p.parse_args()
    root = args.directory
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{args.schema}.csv.gz"
    manifest = root / f"{args.schema}.source.json"
    if target.exists() or manifest.exists():
        p.error("Choose an empty destination for this schema.")
    url = f"https://hist.databento.com/v0/dataset/sample/download/glbx.mdp3/{args.schema}?sample_type=futures"
    temporary = target.with_suffix(".partial")
    digest, size = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed:
                while chunk := response.read(1024 * 1024):
                    if size == 0 and not chunk.startswith(b"ts_recv,ts_event,"):
                        raise ValueError("The public endpoint did not return the expected CSV.")
                    digest.update(chunk)
                    size += len(chunk)
                    compressed.write(chunk)
        if args.expected_sha256 and digest.hexdigest() != args.expected_sha256:
            raise ValueError("Public sample hash changed; select new folds and review provenance.")
        temporary.rename(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    manifest.write_text(
        json.dumps(
            dict(
                source=url,
                provider="Databento",
                dataset="GLBX.MDP3",
                schema=args.schema,
                evidence_kind="public_real_sample",
                fetched_utc=datetime.now(UTC).isoformat(),
                uncompressed_bytes=size,
                uncompressed_sha256=digest.hexdigest(),
                file_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                redistribution="Raw sample remains private; only aggregate results enter Git.",
            ),
            indent=2,
        )
        + "\n"
    )
    print(target, size, digest.hexdigest(), flush=True)


if __name__ == "__main__":
    main()
