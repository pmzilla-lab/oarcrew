"""Invented settings of the night tools, and a helper that lays tools beside them in a throwaway tools/ folder. Used by several suites; no test here."""
import copy
import json
import shutil
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
NAME = "night_settings.json"

SETTINGS = {
    "time_zone": "America/New_York",
    "place": "New York",
    "night_start": 21,
    "deadline": "05:00",
    "late_until": "05:45",
    "morning_hour": "04:00",
    "code_branches": ["feature/", "repair/"],
    "proof_phases": ["unit", "web"],
    "lane_days": {"A": 1, "B": 4},
    "push_target": 300,
    "files": {
        "steps": "steps",
        "deliveries": "steps/deliveries.tsv",
        "heavy_proof": "ci/heavy.tsv",
        "night_conf": "steps/night.conf",
        "pass_reports": "ci",
        "push_records": "ci/before-push",
        "push_journal": "ci/push.jsonl",
    },
    "notes": {
        "fr": {"proofs_note": "Preuves du projet.", "wt_lane": "Voie du projet."},
        "en": {"proofs_note": "Proofs of the project.", "wt_lane": "Lane of the project."},
    },
}


def settings():
    """A copy that a test may change."""
    return copy.deepcopy(SETTINGS)


def lay(folder, *tools, values=None, with_settings=True):
    """Copies the named tools and the reader into folder, with the settings beside them. A reader not yet written is left out: the test then fails on what the tool does."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name in tools:
        shutil.copyfile(WORKSHOP / "tools" / name, folder / name)
    reader = WORKSHOP / "tools" / "night_settings.py"
    if reader.is_file():
        shutil.copyfile(reader, folder / reader.name)
    if with_settings:
        (folder / NAME).write_text(json.dumps(SETTINGS if values is None else values), encoding="utf-8")
    return folder
