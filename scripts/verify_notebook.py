"""Execute the walkthrough's ordinary Python cells in a fresh shared namespace."""

import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
notebook = root / "notebooks/Research_Walkthrough.ipynb"
namespace = {"__name__": "__main__"}
for index, cell in enumerate(json.loads(notebook.read_text())["cells"]):
    if cell["cell_type"] == "code":
        source = "".join(cell["source"])
        exec(compile(source, f"{notebook.name}, cell {index}", "exec"), namespace)
print("Walkthrough completed from a fresh namespace.")
