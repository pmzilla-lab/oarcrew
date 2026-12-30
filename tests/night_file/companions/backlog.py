"""Test double of the companion that gives the lane of a branch: the test writes <repository>/lanes.tsv, one branch, a tab and a lane per line."""
from pathlib import Path


def voie_de_branche(ws, branche):
    try:
        lines = (Path(ws) / "lanes.tsv").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    return dict(line.split("\t", 1) for line in lines if "\t" in line).get(branche)
