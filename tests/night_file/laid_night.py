"""Lays tools/night_file.py in a throwaway tools/ folder with invented settings, the places of the example project and the two companion doubles. No test here."""
import atexit
import shutil
import sys
import tempfile
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSHOP / "tests" / "night_settings"))
import invented_settings  # noqa: E402

NAMES = ("night_file.py", "night_file_messages.py", "nuit_trunk.py", "delivery_lead_times.py", "lab_paths.py", "messages.py")
COMPANIONS = Path(__file__).resolve().parent / "companions"
MACHINE_ZONE = "Etc/GMT+4"   # the zone of the machine is kept apart from the one of the settings


def settings():
    """The invented settings, with a third lane so that three limits are judged."""
    values = invented_settings.settings()
    values["lane_days"]["C"] = 9
    return values


def lay(folder, values=None, with_settings=True, companions=("backlog", "echappements")):
    """A tool not yet written is left out: the test then fails on what is missing."""
    present = [name for name in NAMES if (WORKSHOP / "tools" / name).is_file()]
    folder = invented_settings.lay(folder, *present, values=settings() if values is None else values, with_settings=with_settings)
    (folder / "hooks").mkdir(exist_ok=True)
    shutil.copyfile(WORKSHOP / "tests" / "example_project" / "lab_paths.tsv", folder / "hooks" / "lab_paths.tsv")
    for name in companions:
        shutil.copyfile(COMPANIONS / f"{name}.py", folder / f"{name}.py")
    return folder


_LAID = tempfile.mkdtemp(prefix="night-file-")
atexit.register(shutil.rmtree, _LAID, True)
TOOLS = lay(Path(_LAID) / "tools")
