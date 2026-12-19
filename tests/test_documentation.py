import subprocess
import sys
import tomllib
from pathlib import Path


def test_protocol_registry_matches_runnable_studies():
    from mmrl.experiments import STUDIES

    root = Path(__file__).resolve().parents[1]
    registry = tomllib.loads((root / "studies/protocols.toml").read_text())
    pilots = {study["id"] for study in registry["study"] if study["status"] == "pilot"}
    assert pilots == set(STUDIES)
    assert registry["final_holdout_used"] is False
    assert registry["empirical_calibration"] is False
    proposed = [study for study in registry["study"] if study["status"] == "proposed"]
    assert len(proposed) == 5
    assert all(study["falsification"] for study in proposed)


def test_documentation_links_resolve():
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "scripts/check_docs.py"], cwd=root, check=True)
