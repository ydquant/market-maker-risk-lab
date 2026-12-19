"""An offline replay page; no external scripts, fonts or market-data service."""

import json
from pathlib import Path


def dashboard(directory: Path, output: Path) -> None:
    payload = {
        name: json.loads((directory / f"{name}.json").read_text())
        for name in ["config", "metrics", "equity", "orders", "fills", "audit", "manifest"]
    }
    if not payload["equity"]:
        raise ValueError("A replay needs at least one equity observation.")
    encoded = json.dumps(payload, allow_nan=False).replace("<", "\\u003c").replace("&", "\\u0026")
    page = (Path(__file__).parent / "templates/dashboard.html").read_text(encoding="utf-8")
    if output.exists():
        raise ValueError("Choose a new dashboard output path.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page.replace("__PAYLOAD__", encoded), encoding="utf-8")
