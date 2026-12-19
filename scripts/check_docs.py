"""Catch broken local documentation links before publishing a clean checkout."""

import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
failures = []
for path in [*root.glob("*.md"), *root.glob("docs/**/*.md"), *root.glob("studies/**/*.md")]:
    for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
        if link.startswith(("http:", "https:", "#", "mailto:")):
            continue
        target = link.split("#", 1)[0]
        if target and not (path.parent / target).exists():
            failures.append(f"{path.relative_to(root)}: {link}")
if failures:
    raise SystemExit("Broken documentation links:\n" + "\n".join(failures))
print("Local documentation links are valid.")
