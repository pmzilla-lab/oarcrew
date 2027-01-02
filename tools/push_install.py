#!/usr/bin/env python3
"""The owner's step: lay push_workshop.py in a folder of its own, switched off, then switch it on. Refused inside a session.

    python3 -I -B tools/push_install.py lay <folder> --settings F --suites F --hook F --known-hosts F [--control F ...] [--local-trial]
    python3 -I -B tools/push_install.py activate <folder> --review F

`lay` refuses an existing folder, and a `remote_url` that is a local path unless `--local-trial` is given (trials only). `--control` names every file of the control tool that the command runs: each gets a fingerprint.
`activate` asks for a passed review naming the commit of this repository whose command is the installed one. Codes: 0 done, 95 refused.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import push_workshop as push  # noqa: E402

TOOLS = ("push_workshop.py", "run_suites.sh", "suite_engine.sh", "workshop_settings.py", "loosened_tests.py", "test_runs.py",
         "file_times.py", "guide_suites.py")


class Refused(Exception):
    pass


def write_fingerprints(folder, controls):
    paths = push.installed_files(folder) + sorted(controls)
    lines = [f"{push.digest(folder / path)}\t{path}\n" for path in paths]
    (folder / push.FINGERPRINTS).write_text("".join(lines), encoding="utf-8")


def lay(args):
    folder = Path(args.folder).resolve()
    if folder.exists():
        raise Refused("the folder already exists")
    sources = [(Path(__file__).resolve().parent / name, name) for name in TOOLS]
    sources += [(args.settings, push.SETTINGS), (args.suites, push.SUITES), (args.hook, push.HOOK),
                (args.known_hosts, push.KNOWN_HOSTS)]
    controls = [str(Path(path).resolve()) for path in args.control]
    for source, _ in sources + [(path, path) for path in controls]:
        if not Path(source).is_file():
            raise Refused(f"missing file: {Path(source).name}")
    settings = json.loads(Path(args.settings).read_text(encoding="utf-8"))
    if settings.get("active") is not False:
        raise Refused("the laid settings must hold \"active\": false")
    (folder / "hooks").mkdir(parents=True)
    for source, name in sources:
        shutil.copyfile(source, folder / name)
    os.chmod(folder / push.HOOK, 0o755)
    (folder / push.JOURNAL).touch()
    write_fingerprints(folder, controls)
    local = args.local_trial and push.repository_of(str(settings.get("remote_url")), ("ssh",)) is None   # the option admits a path
    try:
        push.read_settings(folder, push.check_fingerprints(folder), local)
    except push.Stop:
        (folder / "push_workshop.py").unlink()   # a refused laying leaves no command to run
        raise
    print("push_install: laid, not in service")


def activate(args):
    folder = Path(args.folder).resolve()
    recorded = push.check_fingerprints(folder)
    header = [line.strip().strip("`") for line in Path(args.review).read_text(encoding="utf-8").splitlines()] if args.review else []
    header = [line for line in header if line.startswith("revue :")]
    fields = dict(p.strip().split("=", 1) for p in header[0].split(";") if "=" in p) if header else {}
    named = all(push.FULL_COMMIT.fullmatch(fields.get(key, "")) for key in ("sha", "base"))
    if not (named and fields.get("verdict") == "passe" and fields.get("bloquants") == "0"):
        raise Refused("missing condition: review of the command missing or with a blocking finding")
    repository = Path(__file__).resolve().parents[1]
    for name in TOOLS:
        reviewed = subprocess.run(["git", "--no-replace-objects", "-C", str(repository), "show", f"{fields['sha']}:tools/{name}"],
                                  capture_output=True)
        if reviewed.returncode != 0 or reviewed.stdout != (folder / name).read_bytes():
            raise Refused(f"missing condition: the review does not cover the installed file {name}")
    target = folder / push.SETTINGS
    settings = json.loads(target.read_text(encoding="utf-8"))
    settings["active"] = True
    target.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_fingerprints(folder, [path for path in recorded if os.path.isabs(path)])
    print("push_install: in service")


def main(argv):
    parser = argparse.ArgumentParser(prog="push_install.py")
    steps = parser.add_subparsers(dest="step", required=True)
    laying = steps.add_parser("lay")
    laying.add_argument("folder")
    for option in ("--settings", "--suites", "--hook", "--known-hosts"):
        laying.add_argument(option, required=True)
    laying.add_argument("--control", action="append", default=[])
    laying.add_argument(push.TRIAL, action="store_true")
    activating = steps.add_parser("activate")
    activating.add_argument("folder")
    activating.add_argument("--review")
    args = parser.parse_args(argv)
    try:
        if "CLAUDECODE" in os.environ:
            raise Refused("this install is run by the author, outside a session")
        {"lay": lay, "activate": activate}[args.step](args)
    except Refused as refused:
        print(f"push_install: {refused}")
        return 95
    except push.Stop as stop:
        print(f"push_install: {stop.cause}")
        return 95
    except (OSError, ValueError) as error:
        print(f"push_install: failed ({type(error).__name__})")
        return 95
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
