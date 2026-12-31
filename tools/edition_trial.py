#!/usr/bin/env python3
"""Trial of a built edition: it installs into a new empty folder and plays its demo.

    python3 -I -B <version>/tools/edition_trial.py --root <project> --commit <full commit> --edition <folder> --result <file>

The commands are those of the section edition_trial of the project's workshop.json: install, demo, demo_done (the exact line the
demo prints on its standard output once its last step is played), path (their PATH), time_limit (seconds, for each command) and,
optionally, clean. They are run without a shell from the root of a copy of the edition, with no keyboard, no terminal, an empty home
folder and only PATH, HOME and TMPDIR. This is not a sandbox: a command that names an absolute path or a local database reaches it.

The result file holds commit, edition (the fingerprint publish_release.py computes) and verdict (green, red or broken).
Codes: 0 green, 1 red, 2 usage, 3 broken (the trial could not be played), 4 settings.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workshop_settings  # noqa: E402
from publish_release import Refusal as EditionRefused, edition_files, fingerprint  # noqa: E402

USAGE = "usage: edition_trial.py --root <project> --commit <full commit> --edition <folder> --result <file>"
OPTIONS = ("root", "commit", "edition", "result")
SECTION = "edition_trial"
KEYS = ("install", "demo", "demo_done", "path", "time_limit", "clean")
CODES = {"green": 0, "red": 1, "broken": 3}
RESULT_KEYS = {"commit", "edition", "verdict"}
_COMMIT = re.compile(r"[0-9a-f]{40}")


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Interrupted(Exception):
    pass


# --- Arguments and settings: a message names the argument or the setting, never its value ---

def options(argv):
    found = {}
    for name, value in zip(argv[::2], argv[1::2]):
        key = name.removeprefix("--")
        if not name.startswith("--") or key not in OPTIONS or key in found:
            raise Refusal(2, USAGE)
        found[key] = value
    if len(argv) % 2:
        raise Refusal(2, USAGE)
    return found


def inside(path, folder):
    """True when `path` names something in `folder`, through a link or another spelling included."""
    named = os.path.join(os.path.realpath(os.path.dirname(path) or "."), os.path.basename(path))
    for candidate in (Path(named), Path(os.path.realpath(path))):
        for part in (candidate, *candidate.parents):
            try:
                if os.path.samefile(part, folder):
                    return True
            except OSError:
                pass
    return False


def former_result(path):
    """True when `path` is a file written by a former trial: the only kind of file the tool removes."""
    if not os.path.isfile(path):
        return False
    try:
        with open(path, "rb") as source:
            content = json.loads(source.read(4096))
    except (OSError, ValueError, RecursionError):
        return False
    return (isinstance(content, dict) and set(content) == RESULT_KEYS
            and all(isinstance(value, str) for value in content.values()) and content["verdict"] in CODES)


def arguments(argv):
    """The four arguments, checked, and the files of the edition. A former result is removed as soon as it is safe to do so."""
    found = options(argv)
    result, edition = found.get("result"), found.get("edition")
    if not result:
        raise Refusal(2, "--result is missing")
    if edition and inside(result, edition):
        raise Refusal(2, "--result must not be inside the edition")
    if os.path.isdir(result) or not os.path.isdir(os.path.dirname(result) or "."):
        raise Refusal(2, "--result must name a file in an existing folder")
    if os.path.lexists(result):
        if not former_result(result):
            raise Refusal(2, "--result names an existing file that is not a trial result")
        Path(result).unlink()
    for name in OPTIONS:
        if not found.get(name):
            raise Refusal(2, f"--{name} is missing")
    if not os.path.isdir(found["root"]):
        raise Refusal(2, "--root is not a folder")
    if not _COMMIT.fullmatch(found["commit"]):
        raise Refusal(2, "--commit must be 40 hexadecimal characters")
    if not os.path.isdir(edition):
        raise Refusal(2, "--edition is not a folder")
    try:
        files = edition_files(edition)
    except EditionRefused:
        raise Refusal(2, "--edition holds a link") from None
    except OSError:
        raise Refusal(2, "--edition cannot be read") from None
    if not files:
        raise Refusal(2, "--edition is empty")
    return found, files


def settings(root):
    try:
        unknown = sorted(set(workshop_settings.keys(root, SECTION)) - set(KEYS))
        if unknown:
            raise Refusal(4, f"{workshop_settings.NAME}: unknown setting {SECTION}.{unknown[0]}")
        values = {key: workshop_settings.read(root, SECTION, key, kind) for key, kind in
                  (("install", list), ("demo", list), ("demo_done", str), ("path", str), ("time_limit", int))}
        values["clean"] = workshop_settings.read_optional(root, SECTION, "clean", list, None)
    except workshop_settings.SettingsError as error:
        raise Refusal(4, str(error)) from None
    for key, value in values.items():
        if key in ("install", "demo", "clean") and value is not None:
            wrong = not value or not value[0] or any("\0" in word for word in value)
        elif key in ("demo_done", "path"):
            wrong = not value or any(mark in value for mark in "\n\r\0")
        else:
            wrong = key == "time_limit" and value < 1
        if wrong:
            raise Refusal(4, f"{workshop_settings.NAME}: setting {SECTION}.{key} has a wrong value")
    return values


# --- The trial ---

def copy_edition(edition, files, into):
    for name, (_, executable) in files.items():
        target = into / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(edition) / name, target)
        target.chmod(0o755 if executable else 0o644)


def emit(stream, data):
    """Write to an output of the caller. One that is closed or gone is given up: it never stops the trial."""
    if stream is None:   # closed before the start
        return
    try:
        stream.buffer.write(data)
        stream.flush()
    except OSError:
        try:   # what is still buffered, and all that follows, goes nowhere
            with open(os.devnull, "wb") as sink:
                os.dup2(sink.fileno(), stream.fileno())
        except OSError:
            pass


def say(message):
    emit(sys.stdout, f"{message}\n".encode())


def printed(path, stream):
    """Copy what a command wrote to `stream`, ended by a line feed."""
    last = b"\n"
    with open(path, "rb") as source:
        while chunk := source.read(65536):
            emit(stream, chunk)
            last = chunk[-1:]
    if last != b"\n":
        emit(stream, b"\n")


# --- Process groups. A number is signalled only while its leader is not reaped: nobody else can get it until then ---

def exit_code(process, limit):
    """Wait for the end of the leader without reaping it."""
    end = time.monotonic() + limit
    while not (state := os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)):
        if time.monotonic() >= end:
            raise subprocess.TimeoutExpired(process.args, limit)
        time.sleep(0.02)
    return state.si_status if state.si_code == os.CLD_EXITED else -state.si_status


def empty(group):
    """Signal 0 only, which harms nobody. macOS answers "not permitted" when only ended processes remain."""
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):
        return True
    return False


def stop(process):
    """Kill the process group of a command, reap its leader and wait until the group is gone."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    end = time.monotonic() + 10
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        return
    while not empty(process.pid) and time.monotonic() < end:
        time.sleep(0.02)


def remove(folder):
    for root, folders, _ in os.walk(folder):
        for name in folders:
            path = os.path.join(root, name)
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o700)
    shutil.rmtree(folder)


class Trial:
    def __init__(self, values):
        self.values = values
        self.groups = []
        self.signal = None
        self.waiting = False

    def interrupt(self, number, _frame):
        """Only a wait for install or demo is cut short: the end of the trial is never interrupted."""
        self.signal = number
        if self.waiting:
            self.waiting = False
            raise Interrupted

    def halt(self, process):
        """Stop a group once, and forget it."""
        self.groups.remove(process)
        stop(process)

    def run(self, step, interruptible=True):
        """(state, path of the standard output) of one command; the state is that of the last line."""
        output, errors = self.folder / f"{step}.out", self.folder / f"{step}.err"
        with open(output, "wb") as out, open(errors, "wb") as err:
            try:
                process = subprocess.Popen(self.values[step], cwd=self.copy, env=self.environment, stdin=subprocess.DEVNULL,
                                           stdout=out, stderr=err, start_new_session=True)
            except OSError:
                return "not started", output
            self.groups.append(process)
        try:
            self.waiting = interruptible
            if interruptible and self.signal:
                raise Interrupted
            code = exit_code(process, self.values["time_limit"])
            self.waiting = False
            if empty(process.pid):   # nothing left to stop: reap the leader and never signal this number again
                self.groups.remove(process)
                process.wait()
        except subprocess.TimeoutExpired:
            self.waiting = False
            self.halt(process)
            code = None
        finally:
            self.waiting = False
            printed(output, sys.stdout)
            printed(errors, sys.stderr)
        if code is None:
            return "red (time limit)", output
        return "green" if code == 0 else f"red (code {code})", output

    def play(self, edition, files):
        """(install, demo, clean-up steps that failed); whatever happens, nothing the commands started or wrote is left."""
        self.folder = Path(tempfile.mkdtemp(prefix="edition-trial-")).resolve()
        install, demo, failures = "not started", "not run", []
        started = False
        try:
            self.copy, home, scratch = self.folder / "edition", self.folder / "home", self.folder / "tmp"
            for path in (self.copy, home, scratch):
                path.mkdir()
            copy_edition(edition, files, self.copy)
            self.environment = {"PATH": self.values["path"], "HOME": str(home), "TMPDIR": str(scratch)}
            if not self.signal:
                install, _ = self.run("install")
                started = install != "not started"
            if install == "green" and not self.signal:
                demo, output = self.run("demo")
                done = self.values["demo_done"].encode()
                if demo == "green":
                    with open(output, "rb") as lines:
                        if not any(line.removesuffix(b"\n") == done for line in lines):
                            demo = "red (last line missing)"
        except Interrupted:
            started = True
        except OSError:
            say("edition_trial: the copy of the edition could not be prepared or read")
        finally:
            for process in list(self.groups):
                self.halt(process)
            try:
                if started and self.values["clean"]:
                    if self.run("clean", interruptible=False)[0] != "green":
                        failures.append("clean failed")
            except OSError:
                failures.append("clean failed")
            finally:
                for process in list(self.groups):
                    self.halt(process)
                try:
                    remove(self.folder)
                except OSError:
                    failures.append("folder not removed")
        return install, demo, failures


def write_result(path, content):
    """The whole file or nothing."""
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".edition-trial-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as sink:
            sink.write(json.dumps(content) + "\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main(argv):
    if argv in (["-h"], ["--help"]):
        say(__doc__)
        return 0
    try:
        found, files = arguments(argv)
        trial = Trial(settings(found["root"]))
    except Refusal as refusal:
        say(f"edition_trial: {refusal}")
        return refusal.code
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, trial.interrupt)
    install, demo, failures = trial.play(found["edition"], files)
    if trial.signal:
        say("edition_trial: broken: interrupted, no result file")
        return CODES["broken"]
    if "not started" in (install, demo):
        verdict = "broken"
    elif (install, demo) == ("green", "green"):
        verdict = "broken" if failures else "green"
    else:
        verdict = "red"
    try:
        write_result(found["result"], {"commit": found["commit"], "edition": fingerprint(files), "verdict": verdict})
    except OSError:
        say("edition_trial: broken: the result file could not be written")
        return CODES["broken"]
    failed = "".join(f", {failure}" for failure in failures)
    say(f"edition_trial: {verdict}: install {install}, demo {demo}{failed}")
    return CODES[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
