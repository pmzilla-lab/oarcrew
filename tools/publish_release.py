#!/usr/bin/env python3
"""Publish one proven commit: record of the pass, publication registry, candidate, dry run and sending.

    python3 -I -B <copy>/publish_release.py record --results <json> --edition <folder>
    python3 -I -B <copy>/publish_release.py note audit --commit C --scope tree edition history git-metadata --edition <folder>
    python3 -I -B <copy>/publish_release.py note review --from S --to T [--file F] [--defect N]
    python3 -I -B <copy>/publish_release.py note defect --number N --point 1|2|3 --commit C
    python3 -I -B <copy>/publish_release.py note fix --number N --commit C
    python3 -I -B <copy>/publish_release.py dry-run | publish
    python3 -I -B <copy>/publish_release.py announce --audit <review file> --trial <result file>
    python3 -I -B <copy>/publish_release.py stop <tag> | depart | trigger

It runs from the frozen copy that release_install.py lays: settings.json, fingerprints.tsv and journal.tsv stand beside it. Every value
of the project comes from the settings. Standard library only; programs are called directly, never through a shell. Codes: 0 done,
2 usage, 3 session (or a terminal for depart and trigger), 4 unreadable settings, 12 differs from what is proven, 13 a check is not green or cannot run, 15 sending
incomplete, 16 sent but the public reading fails, 17 no "y", 78 not ready yet.

The scheduled departure exists only when the settings hold the block "departure". depart sends without the typed "y" only when, at that
moment: mechanical checks green, audit of Argus without blocker on the exact commit, empty-folder trial green, announcement made, delay
passed, no stop. The announcements and stops are in departures.jsonl, in the records folder. The audit, the trial and the announcement
are files a session can write, and the frozen copy protects against errors, not against a malicious session.

With departure.trigger, trigger (a scheduled task) reads the tickets; once the current release is complete it has the project's program
prepare the commit of the last green pass, then announces it. It sends nothing. With departure.wait_for_y, depart sends nothing: the
announced version waits for publish and its "y", and publish sends only the announced commit.
"""
import os
import sys

if __name__ == "__main__" and not sys.flags.isolated:   # a file planted beside the script must never be imported
    os.execv(sys.executable, [sys.executable, "-I", "-B", *sys.argv])

import contextlib
import datetime
import fcntl
import hashlib
import json
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

USAGE = "publish_release: usage: publish_release.py record|note|dry-run|publish|announce|stop|depart|trigger (see the file header)"
DEPARTURES, DELAY_HOURS = "departures.jsonl", 12
NETWORK_SECONDS = 120   # limit of a git call that uses the network, for depart and trigger: nobody watches them
TICKET_SECONDS = 120
LAST_PASS = "refs/ticket-life/last-green-pass"   # written by ticket_life.py
CLOSING_HEADING = "## Was it useful?"   # closes the release notes (sheet of Calliope)
STATUSES = {"delivered": "Delivered", "dropped": "Dropped"}
TRIGGER_LOCK = "trigger.lock"   # in the records folder: the laid folder holds nothing its fingerprint does not list
NOT_ANNOUNCED_YET = ("ready", "not_ready")   # the messages that give no earliest departure
LATE_STOP = "version already public, stop has no effect"
ENDINGS = ("stop", "red", "difference")   # what ends an announcement, besides its sending; "open" keeps it
SCOPE = ("tree", "edition", "history", "git-metadata")
STATES = ("green", "red", "broken")
SCRIPT, SETTINGS, FINGERPRINTS, JOURNAL = "publish_release.py", "settings.json", "fingerprints.tsv", "journal.tsv"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_HOUR = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
_GIT_REDIRECTS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG_COUNT",
                  "GIT_CONFIG_PARAMETERS")


class Refusal(Exception):
    def __init__(self, code, message, kind="open"):
        super().__init__(message)
        self.code, self.kind = code, kind


# --- Settings ---

def _pairs(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("double key")
    return dict(pairs)


def read_json(text):
    return json.loads(text, object_pairs_hook=_pairs)


def _text(value):
    return isinstance(value, str) and value != ""


def _texts(value):
    return isinstance(value, list) and all(map(_text, value))


def _command(value):
    return _texts(value) and len(value) > 0


def _limit(value):
    return type(value) is int and value > 0


def _shape(**fields):
    return lambda value: isinstance(value, dict) and set(value) == set(fields) and all(test(value[k]) for k, test in fields.items())


def _finding(value):
    try:
        return {"path", "line"} <= set(re.compile(value).groupindex)
    except (re.error, TypeError):
        return False


def _codes(value):
    return isinstance(value, dict) and bool(value) and all(re.fullmatch(r"\d+", k) and v in STATES for k, v in value.items())


_CHECK = _shape(name=_text, command=_command, codes=_codes, finding=_finding, time_limit=_limit)
_HOUR_TEXT = lambda value: isinstance(value, str) and _HOUR.fullmatch(value) is not None
_SCHEMA = {
    **{key: _text for key in ("repository", "branch", "private_remote", "public_copy", "public_url", "public_branch", "public_slug",
                              "identity_file", "registry", "records_folder", "pass_journal", "release_file",
                              "known_limits_heading", "title", "commit_message", "tag_message")},
    "hours": _shape(**{"from": _HOUR_TEXT, "to": _HOUR_TEXT}),
    "private_folders": _texts, "refused_variables": _texts,
    "mac_replay_required": lambda value: type(value) is bool,
    "build": _shape(command=_command, time_limit=_limit),
    "checks": lambda value: isinstance(value, list) and bool(value) and all(map(_CHECK, value)),
    "text_check": _CHECK,
    "preconditions": lambda value: isinstance(value, list) and all(map(_shape(name=_text, command=_command), value)),
    "programs": _shape(git=_text, github=_text),
}


def _holds(*names):
    return lambda value: _command(value) and all(any("{" + name + "}" in part for part in value) for name in names)


def _trigger(value):
    prepare = _shape(command=_holds("commit", "audit", "trial"), time_limit=_limit)
    fields = dict(read_command=_command, prepare=prepare)
    if isinstance(value, dict) and "statuses" in value:
        fields["statuses"] = _shape(delivered=_text, dropped=_text)
    return _shape(**fields)(value)


def _inside(value):
    """A path relative to the root of the edition, without '..'."""
    return _text(value) and not os.path.isabs(value) and ".." not in value.split("/")


def _departure_fault(value):
    """The name of what is wrong in the block departure, None when it is right."""
    tell = _shape(command=_holds("file"), time_limit=_limit)
    if not (isinstance(value, dict) and "tell" in value and set(value) <= {"tell", "delay_hours", "trigger", "wait_for_y"}
            and tell(value["tell"]) and _limit(value.get("delay_hours", DELAY_HOURS))):
        return "departure"
    if "trigger" in value and not _trigger(value["trigger"]):
        return "departure.trigger"
    if type(value.get("wait_for_y", False)) is not bool:
        return "departure.wait_for_y"
    return None


def parse_settings(text):
    try:
        settings = read_json(text)
    except ValueError:
        raise Refusal(4, "unreadable settings") from None
    if not isinstance(settings, dict):
        raise Refusal(4, "unreadable settings")
    wrong = sorted((set(settings) ^ set(_SCHEMA)) - {"departure", "version_file"}) \
        or sorted(k for k, test in _SCHEMA.items() if not test(settings[k]))
    fault = _departure_fault(settings["departure"]) if "departure" in settings else None
    if fault:
        wrong.append(fault)
    if "version_file" in settings and not _inside(settings["version_file"]):
        wrong.append("version_file")
    if wrong:
        raise Refusal(4, "missing, unknown or wrong setting: " + ", ".join(wrong))
    return settings


# --- Small tools ---

def sha(data):
    return hashlib.sha256(data).hexdigest()


def environment(identity=None):
    kept = {k: v for k, v in os.environ.items() if k not in _GIT_REDIRECTS and not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    if identity:
        for role in ("AUTHOR", "COMMITTER"):
            kept[f"GIT_{role}_NAME"], kept[f"GIT_{role}_EMAIL"] = identity["name"], identity["email"]
        if "date" in identity:
            kept["GIT_COMMITTER_DATE"] = "@" + identity["date"]
    return kept


def run(command, limit=None, identity=None):
    """(code, stdout, stderr); code None when the program is absent or too slow."""
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=environment(identity), start_new_session=limit is not None)
    except OSError:
        return None, "", ""
    try:
        out, err = process.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):   # the leader ended: macOS refuses a group of ended processes only
            pass
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:   # a process that left the group keeps the output open: it is given up
            process.stdout.close()
            process.stderr.close()
            process.wait()
        return None, "", ""
    return process.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def fill(command, **values):
    for name, value in values.items():
        command = [part.replace("{" + name + "}", str(value)) for part in command]
    return command


def edition_files(folder):
    """{path: (sha256, executable)} of a folder, the .git folder left aside; a link is refused."""
    found = {}
    for root, folders, files in os.walk(folder):
        if Path(root) == Path(folder) and ".git" in folders:
            folders.remove(".git")
        for name in folders + files:
            path = Path(root) / name
            if path.is_symlink():
                raise Refusal(12, f"link in the edition: {path.relative_to(folder)}")
            if name in files:
                found[path.relative_to(folder).as_posix()] = (sha(path.read_bytes()), os.access(path, os.X_OK))
    return found


def fingerprint(files):
    return sha("".join(f"{'x' if x else '-'} {digest} {path}\0" for path, (digest, x) in sorted(files.items())).encode())


def now():
    return datetime.datetime.now().astimezone()


def contents(path):
    """The bytes of a file, None when it cannot be read."""
    try:
        return Path(path).read_bytes()
    except (OSError, ValueError):
        return None


def red_check(message):
    return re.match(r"check .*: red( \(|$)", message) is not None


def version_gap(message):
    """A refusal of the version file of the edition (setting version_file)."""
    return message.startswith("version file missing or unreadable: ") \
        or re.fullmatch(r".+ says .*, the release is \S+", message, re.DOTALL) is not None


def red_gap(gap):
    return gap.startswith(("defect ", "pass:", "e2e:", "Mac replay:", "private folder")) or gap.endswith("on the record") \
        or version_gap(gap)


def review_fault(data, commit):
    """Why the review file of the audit does not say "passed, no blocker, on this exact commit"; None when it does."""
    try:
        lines = [line for line in data.decode("utf-8").splitlines() if line.startswith("revue :")]
        if len(lines) != 1:
            return "audit: the review file needs one single 'revue :' line"
        pairs = [tuple(part.strip() for part in field.split("=", 1)) for field in lines[0][len("revue :"):].split(";") if "=" in field]
        fields = _pairs(pairs)
    except (AttributeError, ValueError):
        return "audit: review file missing or unreadable"
    named = [fields[key] for key in ("sommet", "sha") if key in fields]
    if not named or set(named) != {commit}:
        return "audit: the review does not name this exact commit in full"
    if fields.get("verdict") != "passe" or fields.get("bloquants") != "0":
        return "audit: the review has a blocker or did not pass"
    return None


def trial_fault(data, commit, edition):
    try:
        result = read_json(data.decode("utf-8"))
    except (AttributeError, ValueError):
        return "trial: result missing or unreadable"
    if not _shape(commit=_text, edition=_text, verdict=_text)(result):
        return "trial: result unreadable"
    if result["commit"] != commit or result["edition"] != edition:
        return "trial: the result bears on another commit or another edition"
    return None if result["verdict"] == "green" else "trial: not green"


_FILE = _shape(path=_text, sha256=_text)
_DEPARTURE_LINES = {
    "announced": dict(commit=lambda v: isinstance(v, str) and _COMMIT.fullmatch(v) is not None, record=_text, edition=_text,
                      copy=_texts, notes=_FILE, release_file=_FILE, review=_FILE, trial=_FILE, ships=_texts, postponed=_texts),
    "stopped": {},
    "ended": dict(reason=lambda v: v in ("sent", *ENDINGS), reasons=_texts),
    "told": dict(of=_text),   # the refusal of the line "ended" or "not_ready" of that date has reached the author
    # written for trigger: release is "" when the tickets could not be read
    "started": dict(release=_text, commit=_text,
                    tickets=lambda v: isinstance(v, dict) and all(x is None or isinstance(x, str) for x in v.values())),
    "not_ready": dict(release=lambda v: isinstance(v, str), commit=lambda v: isinstance(v, str), reasons=_texts),
    "incomplete": dict(release=lambda v: isinstance(v, str)),
}


def departure_line(raw):
    """One line of the announcements and stops, None when it cannot be read."""
    try:
        line = read_json(raw)
        fields = dict(_DEPARTURE_LINES[line["kind"]], kind=_text, date=_text, tag=_text)
        if line["kind"] == "announced" and "release" in line:   # announced by trigger: its tickets are read again
            fields["release"] = _text
        if line["kind"] in ("told", "not_ready", "incomplete"):
            fields["tag"] = lambda v: isinstance(v, str)   # "" when the upcoming release file could not be read
        if not _shape(**fields)(line) or datetime.datetime.fromisoformat(line["date"]).tzinfo is None:
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return line


def opened(rows):
    """The last announcement, unless a later line ended it."""
    found = None
    for row in rows:
        if row["kind"] == "announced":
            found = row
        elif row["kind"] == "ended" and found and row["tag"] == found["tag"]:
            found = None
    return found


def untold(rows):
    """(announcement, end) of each end of announcement, or failed preparation, whose reasons have not reached the author."""
    announced, waiting = {}, []
    for row in rows:
        if row["kind"] == "announced":
            announced[row["tag"]] = row
        elif row["kind"] == "ended" and row["reasons"] and row["tag"] in announced:
            waiting.append((announced[row["tag"]], row))
        elif row["kind"] == "not_ready":
            waiting.append((row, row))
        elif row["kind"] == "told":
            waiting = [(line, end) for line, end in waiting if (end["tag"], end["date"]) != (row["tag"], row["of"])]
    return waiting


def stopped(rows, tag):
    return any(row["kind"] == "stopped" and row["tag"] == tag for row in rows)


def since_incomplete(rows, release):
    """The lines of this release since it was last found no longer complete."""
    found = []
    for row in rows:
        if row.get("release") == release:
            found = [] if row["kind"] == "incomplete" else [*found, row]
    return found


# --- The tickets ---

def release_tickets(issues, title):
    """{number: ticket} of the release, the sub-tickets that carry no release included."""
    found = {number: ticket for number, ticket in issues.items() if ticket["release"] == title}
    while True:
        more = {number: ticket for number, ticket in issues.items()
                if number not in found and ticket["release"] is None and ticket["parent"] in found}
        if not more:
            return found
        found.update(more)


def unfinished(tickets, title, statuses):
    """Why the release is not complete; empty when every ticket is closed as delivered or dropped, one at least delivered."""
    ends = (statuses["delivered"], statuses["dropped"])
    faults = [f"ticket {number} is not closed as {' or '.join(ends)}" for number, ticket in sorted(tickets.items())
              if ticket["state"] != "closed" or ticket["status"] not in ends]
    if not faults and not any(ticket["status"] == statuses["delivered"] for ticket in tickets.values()):
        faults.append(f"release {title}: no delivered ticket")
    return faults


def moved_since(issues, title, snapshot, statuses):
    """The tickets added or reopened since the preparation started, its snapshot {number: reopened_at}."""
    found = [f"ticket {number} added since the preparation started"
             for number, ticket in sorted(release_tickets(issues, title).items())
             if str(number) not in snapshot and ticket["status"] != statuses["dropped"]]
    for number, reopened in snapshot.items():
        ticket = issues.get(int(number))
        if ticket and ticket["reopened"] != reopened:
            found.append(f"ticket {number} reopened since the preparation started")
    return found


def plural(count, word):
    return f"{count} {word}{'s' if count > 1 else ''}"


# --- The publication ---

class Release:
    def __init__(self, home, settings):
        self.home, self.settings = home, settings
        self.script, self.laid = sha((home / SCRIPT).read_bytes()), sha((home / SETTINGS).read_bytes())
        self.records = Path(settings["records_folder"])
        self.registry = Path(settings["registry"])
        self.copy, self.repo = settings["public_copy"], settings["repository"]
        self.network, self.public = None, False   # set by depart and trigger

    # --- git and journal ---

    def git(self, folder, *args, identity=None):
        command = next(word for word in args if not word.startswith("-"))   # git's own options may come first
        limit = self.network if command in ("push", "ls-remote") else None
        return run([self.settings["programs"]["git"], "-C", str(folder), *args], limit, identity)

    def out(self, folder, *args, identity=None):
        code, out, _ = self.git(folder, *args, identity=identity)
        if code != 0:
            raise Refusal(15, f"git {args[0]} failed")
        return out.strip()

    def is_commit(self, value):
        return (isinstance(value, str) and _COMMIT.fullmatch(value) is not None
                and self.git(self.repo, "cat-file", "-t", value)[1].strip() == "commit")

    def within(self, older, newer):
        return self.git(self.repo, "merge-base", "--is-ancestor", older, newer)[0] == 0

    def span(self, start, end):
        return self.out(self.repo, "rev-list", "--reverse", "--topo-order", f"{start}..{end}").split()

    def journal(self, kind, **facts):
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        with open(self.home / JOURNAL, "a", encoding="utf-8") as sink:
            sink.write(f"{stamp}\t{kind}\t{json.dumps(facts, ensure_ascii=False)}\n")
            sink.flush()
            os.fsync(sink.fileno())

    def pending(self, tag):
        """What the journal holds of a sending of this tag that neither ended nor was undone."""
        found = None
        for kind, facts in self.journalled():
            if kind == "start" and facts.get("tag") == tag:
                found = facts
            elif kind in ("done", "aborted") and facts.get("tag") == tag:
                found = None
        return found

    def journalled(self):
        """(kind, facts) of each readable line of the journal."""
        try:
            lines = (self.home / JOURNAL).read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        for line in lines:
            try:
                _, kind, facts = line.split("\t", 2)
                facts = json.loads(facts)
            except ValueError:
                continue
            yield kind, facts

    def departed(self, line):
        """True when a departure of this very announcement already ended well, its end not written."""
        return any(kind == "departed" and (facts.get("tag"), facts.get("announced")) == (line["tag"], line["date"])
                   for kind, facts in self.journalled())

    # --- Registry ---

    def lines(self):
        try:
            text = self.registry.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise Refusal(78, "registry missing") from None
        except (OSError, ValueError):
            raise Refusal(78, "registry unreadable") from None
        if text and not text.endswith("\n"):
            raise Refusal(78, "registry: last line cut off")
        lines, known = [], {}

        def commit(value):
            if value not in known:
                known[value] = self.is_commit(value)
            return known[value]

        def numbers(value):
            return isinstance(value, list) and all(map(_limit, value))
        shapes = {"defect": dict(number=_limit, point=lambda v: v in (1, 2, 3), commit=commit),
                  "fix": dict(number=_limit, commit=commit),
                  "review": {"from": commit, "to": commit, "files": _texts, "defects": numbers},
                  "audit": dict(commit=commit, scope=_texts, files=_texts),
                  "record": dict(commit=commit, sha256=_text)}
        for rank, raw in enumerate(text.split("\n")[:-1], 1):
            try:
                line = read_json(raw)
                line.pop("date", None)
                kind = line.pop("kind")
                good = _shape(**shapes[kind])(line)
            except (ValueError, KeyError, AttributeError, TypeError):
                good = False
            if not good:
                raise Refusal(78, f"registry: line {rank} unreadable, or of unknown kind or commit")
            lines.append(dict(line, kind=kind))
        return lines

    def add_line(self, **line):
        line["date"] = datetime.datetime.now().isoformat(timespec="seconds")
        self.registry.parent.mkdir(parents=True, exist_ok=True)
        with open(self.registry, "a", encoding="utf-8") as sink:
            sink.write(json.dumps(line, ensure_ascii=False) + "\n")

    @staticmethod
    def defects(lines):
        """{number: commit of the fix, or None while open}."""
        state = {}
        for line in lines:
            if line["kind"] == "defect":
                state[line["number"]] = None
            elif line["kind"] == "fix":
                state[line["number"]] = line["commit"]
            elif line["kind"] == "review":
                for number in line["defects"]:
                    state[number] = None   # seen by a reviewer: open until a later fix
        return state

    def note(self, args):
        refused = Refusal(2, "note refused: " + USAGE)
        if not args or args[0] not in ("audit", "review", "defect", "fix"):
            raise refused
        kind, options, name = args[0], {}, None
        for part in args[1:]:
            if part.startswith("--"):
                name = part[2:]
                options.setdefault(name, [])
            elif name is None:
                raise refused
            else:
                options[name].append(part)
        needed, more = {"audit": (("commit", "scope", "edition"), ()), "review": (("from", "to"), ("file", "defect")),
                        "defect": (("number", "point", "commit"), ()), "fix": (("number", "commit"), ())}[kind]
        if set(needed) - set(options) or set(options) - set(needed) - set(more):
            raise refused

        def one(key):
            if len(options[key]) != 1:
                raise refused
            return options[key][0]

        def number(text):
            if not re.fullmatch(r"[1-9]\d*", text):
                raise refused
            return int(text)

        def commit(key):
            if not self.is_commit(one(key)):
                raise refused
            return one(key)
        if kind == "audit":
            scope, folder = options["scope"], Path(one("edition"))
            if not scope or set(scope) - set(SCOPE) or not folder.is_dir():
                raise refused
            line = dict(commit=commit("commit"), scope=scope, files=sorted(edition_files(folder)))
        elif kind == "review":
            line = {"from": commit("from"), "to": commit("to"), "files": options.get("file", []),
                    "defects": [number(text) for text in options.get("defect", [])]}
        elif kind == "defect":
            point = number(one("point"))
            if point > 3:
                raise refused
            line = dict(number=number(one("number")), point=point, commit=commit("commit"))
        else:
            line = dict(number=number(one("number")), commit=commit("commit"))
            try:
                known = self.defects(self.lines())
            except Refusal:
                raise refused from None
            if line["number"] not in known:
                raise refused
        self.add_line(kind=kind, **line)

    # --- Checks and edition ---

    def check(self, check, **values):
        """(state, places): only path:line is kept from what a check prints."""
        code, out, _ = run(fill(check["command"], **values), check["time_limit"])
        state = "broken" if code is None else check["codes"].get(str(code), "broken")
        found = (re.search(check["finding"], line) for line in out.splitlines()) if state == "red" else ()
        return state, [f"{match['path']}:{match['line']}" for match in found if match]

    @staticmethod
    def verdict(name, state, places=()):
        word = "red" if state == "red" else "broken"
        return f"check {name}: {word}" + (f" ({', '.join(places)})" if places else "")

    def failures(self, folder):
        """The checks see the files of the edition only, never the bytes of a .git folder the build may leave."""
        found = []
        with tempfile.TemporaryDirectory() as tree:
            for name in edition_files(folder):
                if ".git" not in name.split("/"):
                    target = Path(tree) / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(Path(folder) / name, target)
            for check in self.settings["checks"]:
                state, places = self.check(check, tree=tree)
                if state != "green":
                    found.append(self.verdict(check["name"], state, places))
        return found

    def edition_faults(self, folder, files, record, body, tag):
        """(code, messages) of everything that refuses a rebuilt edition and the published texts, in the order of the sending."""
        fault = self.version_fault(folder, tag)
        if fault:   # first: it names the cause of an edition that also differs from the record
            yield 13, [fault]
        if record and fingerprint(files) != record["edition"]["sha256"]:
            yield 12, ["edition differs from the record"]
        for name in self.private(files):
            yield 13, [f"private folder in the edition: {name}"]
        failures = self.failures(folder) + (self.text_failures(body, tag) if body is not None else [])
        if failures:
            yield 13, failures

    def version_fault(self, folder, tag):
        """Why the version file of the edition does not hold the number of the tag; None when it does or none is set."""
        name = self.settings.get("version_file")
        if name is None or tag is None:   # without a tag, the release file is already told as the gap
            return None
        try:
            written = (Path(folder) / name).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            return f"version file missing or unreadable: {name}"
        return None if written == tag.removeprefix("v") else f"{name} says {written}, the release is {tag}"

    def text_failures(self, body, tag):
        check = self.settings["text_check"]
        with tempfile.TemporaryDirectory() as folder:
            texts = {"notes.md": body, **{f"{key}.txt": self.message(key, tag) + "\n"
                                          for key in ("title", "commit_message", "tag_message")}}
            identity = self.identity()
            if identity:   # the author and address of the new commit, proven equal to these by verified()
                texts["author.txt"] = f"{identity['name']}\n{identity['email']}\n"
            for name, text in texts.items():
                (Path(folder) / name).write_text(text, encoding="utf-8")
            state, places = self.check(check, folder=folder)
        return [] if state == "green" else [self.verdict(check["name"], state, places)]

    def message(self, key, tag):
        return self.settings[key].replace("{tag}", tag)

    def build_code(self, commit, folder):
        command = self.settings["build"]
        return run(fill(command["command"], commit=commit, output=folder), command["time_limit"])[0]

    def build(self, commit, folder):
        return self.build_code(commit, folder) == 0

    @staticmethod
    def build_broken(code):
        # absent or too slow is an obstacle; a build that ends on another code than 0 is a red
        return Refusal(13, "edition build broken", "open" if code is None else "red")

    def private(self, paths):
        return sorted({folder for folder in self.settings["private_folders"] for path in paths
                       if path == folder.rstrip("/") or path.startswith(folder.rstrip("/") + "/")})

    # --- Records ---

    def record_path(self, commit):
        return self.records / f"{commit}-{self.script[:16]}-{self.laid[:16]}.json"

    def write_record(self, results, files):
        commit = results["commit"]
        with tempfile.TemporaryDirectory() as tree:
            for name in files:
                target = Path(tree) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(files[name][2], target)
            checks = {check["name"]: self.check(check, tree=tree)[0] for check in self.settings["checks"]}
        plain = {name: value[:2] for name, value in files.items()}
        record = dict(results, tree=self.out(self.repo, "rev-parse", commit + "^{tree}"), checks=checks,
                      edition={"sha256": fingerprint(plain), "files": sorted(plain)}, script=self.script, settings=self.laid)
        content = (json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()
        self.records.mkdir(parents=True, exist_ok=True)
        path = self.record_path(commit)
        partial = path.with_suffix(".tmp")
        partial.unlink(missing_ok=True)
        partial.write_bytes(content)
        partial.chmod(0o444)
        try:
            os.link(partial, path)   # whole or absent, and never over an existing record
        except FileExistsError:
            # a cut between the file and its registry line: only the very same bytes are taken up again
            if path.read_bytes() != content:
                raise Refusal(2, "record already written for this commit and this copy") from None
        finally:
            partial.unlink()
        self.add_line(kind="record", commit=commit, sha256=sha(content))

    def registered(self, commit):
        """True when the record of this copy stands and the registry holds its fingerprint."""
        try:
            content = self.record_path(commit).read_bytes()
            lines = self.lines()
        except (OSError, Refusal):
            return False
        return any(line["kind"] == "record" and line["commit"] == commit and line["sha256"] == sha(content) for line in lines)

    @staticmethod
    def sources(folder):
        return {name: (*value, str(Path(folder) / name)) for name, value in edition_files(folder).items()}

    @staticmethod
    def results_of(value):
        reserve = _shape(text=_text, visible=lambda v: type(v) is bool)
        good = _shape(commit=_text, verdict=lambda v: v in STATES, e2e_green=lambda v: type(v) is int and v >= 0,
                      mac_replay=lambda v: v in (*STATES, "not_run"),
                      reserves=lambda v: isinstance(v, list) and all(map(reserve, v)))
        return good(value)

    def record(self, args):
        if len(args) != 4 or {args[0], args[2]} != {"--results", "--edition"}:
            raise Refusal(2, USAGE)
        options = {args[0]: args[1], args[2]: args[3]}
        try:
            results = read_json(Path(options["--results"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Refusal(2, "pass results unreadable") from None
        if not self.results_of(results) or not self.is_commit(results["commit"]):
            raise Refusal(2, "pass results missing or unknown")
        if not Path(options["--edition"]).is_dir():
            raise Refusal(2, "edition missing")
        if self.registered(results["commit"]):
            raise Refusal(2, "record already written for this commit and this copy")
        self.write_record(results, self.sources(options["--edition"]))

    def proven(self, commit, lines):
        """The record of this commit and this copy, checked against the registry and the journal of the pass."""
        hashes = [line["sha256"] for line in lines if line["kind"] == "record" and line["commit"] == commit]
        try:
            content = self.record_path(commit).read_bytes()
        except OSError:
            raise Refusal(12, "no record from this copy for this commit: run the dry run", "difference") from None
        if sha(content) not in hashes:
            raise Refusal(12, "record differs from the registry", "difference")
        if sha(content) != hashes[-1]:
            raise Refusal(12, "a newer record of this commit is in the registry: this one no longer counts", "difference")
        record = json.loads(content)
        verdict = None
        try:
            for line in Path(self.settings["pass_journal"]).read_text(encoding="utf-8").splitlines():
                parts = line.split("\t")
                if len(parts) == 3 and parts[1] == commit:
                    verdict = parts[2]
        except (OSError, ValueError):
            pass
        if verdict != record["verdict"]:
            raise Refusal(12, "the pass journal does not hold the verdict of the record", "open" if verdict is None else "red")
        return record

    def renew(self, commit, lines):
        """A new laid copy writes its own record from a proven one, without replaying the pass."""
        hashes = [line["sha256"] for line in lines if line["kind"] == "record" and line["commit"] == commit]
        for path in self.records.glob(f"{commit}-*.json"):
            content = path.read_bytes()
            if sha(content) != hashes[-1]:
                continue   # only the last record counts: never fall back on an older one
            old = json.loads(content)
            results = {key: old[key] for key in ("commit", "verdict", "e2e_green", "mac_replay", "reserves")}
            with tempfile.TemporaryDirectory() as folder:
                if not self.build(commit, folder):
                    return False
                try:
                    self.write_record(results, self.sources(folder))
                except Refusal:
                    return False   # this copy holds another record: proven() says why
            return True
        return False

    # --- Candidate ---

    def gaps(self, commit, lines, record):
        found = []
        if record is not None:
            if record["verdict"] != "green":
                found.append("pass: not green on this commit")
            if record["e2e_green"] < 1:
                found.append("e2e: no green on this commit")
            if self.settings["mac_replay_required"] and record["mac_replay"] != "green":
                found.append("Mac replay: not green on this commit")
            found += [self.verdict(name, state) + " on the record" for name, state in record["checks"].items() if state != "green"]
            found += [f"private folder in the edition: {name}" for name in self.private(record["edition"]["files"])]
        for number, fix in sorted(self.defects(lines).items()):
            if fix is None or not self.within(fix, commit):
                found.append(f"defect {number} not fixed")
        audits = [line for line in lines if line["kind"] == "audit" and set(SCOPE) <= set(line["scope"])
                  and self.within(line["commit"], commit)]
        if not audits:
            return found + ["full audit: none covers this commit"]
        audit = min(audits, key=lambda line: len(self.span(line["commit"], commit)))
        start, gap = audit["commit"], self.span(audit["commit"], commit)
        reviews = [line for line in lines if line["kind"] == "review"]
        seen = set().union(*(self.span(line["from"], line["to"]) for line in reviews), ())
        unread = [one for one in gap if one not in seen]
        if unread:
            last = start
            for one in gap:
                if one not in seen:
                    break
                last = one
            found.append(f"unreviewed gap: {plural(len(unread), 'commit')} since {last[:7]}")
        if record is not None:
            changed = set(self.out(self.repo, "diff", "--name-only", "--no-renames", "-z", start, commit).split("\0"))
            named = {name for line in reviews if self.within(line["to"], commit) for name in line["files"]}
            old = sorted(set(record["edition"]["files"]) - set(audit["files"]) - changed - named)
            if old:
                found.append("old file published without review: " + ", ".join(old))
        return found

    def candidate(self, renew):
        """(commit, record, gaps): the most recent publishable commit of main, else the most recent judged one and what it lacks."""
        try:
            lines = self.lines()
        except Refusal as refusal:
            return None, None, [str(refusal)]
        head = self.out(self.repo, "rev-parse", f"refs/heads/{self.settings['branch']}")
        judged = {line["commit"] for line in lines if line["kind"] == "record"}
        first = None
        for commit in self.out(self.repo, "rev-list", "--topo-order", head).split():
            if commit not in judged:
                continue
            if renew and not self.registered(commit):
                self.renew(commit, lines)
                lines = self.lines()
            try:
                record = self.proven(commit, lines)
                found = self.gaps(commit, lines, record)
            except Refusal as refusal:
                if not renew:
                    raise
                # publish stops at this commit: an older one is never offered in its place
                return commit, None, [str(refusal)] + self.gaps(commit, lines, None)
            if not found:
                return commit, record, []
            first = first or (commit, record, found)
        return first or (head, None, ["no record"] + self.gaps(head, lines, None))

    # --- What stands around the sending ---

    def release_data(self, content=None):
        try:
            if content is None:
                content = Path(self.settings["release_file"]).read_bytes()
            data = read_json(content.decode("utf-8"))
        except (OSError, ValueError):
            data = None
        line = lambda v: _texts(v) and not any("\n" in text for text in v)
        if not _shape(tag=lambda v: _text(v) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", v) is not None, notes=_text,
                      ships=line, postponed=line)(data):
            raise Refusal(78, "upcoming release file missing or wrong")
        return data

    def identity(self):
        try:
            value = read_json(Path(self.settings["identity_file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            value = None
        return value if _shape(name=_text, email=_text)(value) else None

    def body(self, notes, record):
        """The notes, the visible reserves added under the known limits, before the closing questions."""
        added = ["- " + " ".join(r["text"].split()) for r in (record or {}).get("reserves", []) if r["visible"]]
        if not added:
            return notes
        heading, lines = self.settings["known_limits_heading"], notes.rstrip("\n").split("\n")
        if heading not in lines:
            if CLOSING_HEADING in lines:
                end = lines.index(CLOSING_HEADING)
                return "\n".join(lines[:end] + [heading, ""] + added + [""] + lines[end:]) + "\n"
            return "\n".join(lines + ["", heading, ""] + added) + "\n"
        start = lines.index(heading) + 1
        end = next((i for i in range(start, len(lines)) if lines[i].startswith(("# ", "## "))), len(lines))
        while end > start and not lines[end - 1].strip():
            end -= 1
        return "\n".join(lines[:end] + added + lines[end:]) + "\n"

    def remote(self, folder, where, *names):
        """{ref: object} of a remote, None when it cannot be read."""
        code, out, _ = self.git(folder, "ls-remote", where, *names)
        if code != 0:
            return None
        return {ref: value for value, ref in (line.split("\t") for line in out.splitlines())}

    def public_state(self, tag):
        branch = "refs/heads/" + self.settings["public_branch"]
        found = self.remote(self.copy, self.settings["public_url"], branch, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
        if found is None:
            return None
        return found.get(branch), found.get(f"refs/tags/{tag}^{{}}", found.get(f"refs/tags/{tag}"))

    def view(self, tag):
        """(state, release): state is present, absent or unknown."""
        code, out, err = run([self.settings["programs"]["github"], "release", "view", tag, "--repo", self.settings["public_slug"],
                              "--json", "tagName,name,body,isDraft"], 60)
        if code == 0:
            try:
                return "present", json.loads(out)
            except ValueError:
                return "unknown", None
        return ("absent" if code is not None and "release not found" in err else "unknown"), None

    def sent(self, intent, tag, state=None):
        """The public commit of an earlier sending, when it reached the public repository; state, when already read."""
        state = state or self.public_state(tag)
        if not intent or not state or not state[1]:
            return None
        code, out, _ = self.git(self.copy, "log", "-1", "--format=%P%n%B", state[1])
        parent, _, message = out.partition("\n")
        ours = code == 0 and parent == intent["base"] and message.strip() == self.message("commit_message", tag).strip()
        return state[1] if ours else None

    def our_commit(self, head, base, tag):
        """True when head is the public commit of this sending, right on base: its subject is ours."""
        parent = self.git(self.copy, "rev-parse", head + "^")[1].strip()
        subject = self.git(self.copy, "log", "-1", "--format=%B", head)[1].split("\n")[0]
        return parent == base and subject == self.message("commit_message", tag).split("\n")[0]

    def own_leftovers(self, intent, tag):
        """True when the public copy holds nothing but what an interrupted sending of ours wrote."""
        head = self.out(self.copy, "rev-parse", "HEAD")
        if head != intent["base"] and not self.our_commit(head, intent["base"], tag):
            return False
        base = {}
        for entry in self.out(self.copy, "ls-tree", "-r", "-z", intent["base"]).split("\0"):
            if entry:
                meta, path = entry.split("\t", 1)
                base[path] = meta.split()[2]
        for path, (digest, _) in edition_files(self.copy).items():
            if intent["files"].get(path) != digest and self.out(self.copy, "hash-object", "--no-filters", path) != base.get(path):
                return False
        return True

    def private_tags(self, tag):
        """({"local" | "remote": commit on which the private tag stands}, False when the private remote cannot be read)."""
        ref, held = f"refs/tags/{tag}", {}
        if self.git(self.repo, "tag", "-l", tag)[1].strip():
            held["local"] = self.git(self.repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")[1].strip()
        found = self.remote(self.repo, self.settings["private_remote"], ref, ref + "^{}")
        if found:
            held["remote"] = found.get(ref + "^{}", found.get(ref))
        return held, found is not None

    def own_labels(self, facts):
        """({"local" | "remote": tag object} this sending put there and undo() removes, False when the private remote cannot be read).
        Its own tag is known by the date written in the journal before it was made; "label" is the kept local tag it pushes."""
        ref, identity, stamp = f"refs/tags/{facts['tag']}", self.identity(), facts.get("stamp")
        found = self.remote(self.repo, self.settings["private_remote"], ref)
        values = {"local": self.git(self.repo, "rev-parse", "--verify", "--quiet", ref)[1].strip(), "remote": (found or {}).get(ref)}
        own = {}
        for place, value in values.items():
            if not value or place in facts.get("kept", []):
                continue
            if place == "remote" and value == facts.get("label"):
                own[place] = value
                continue
            if not (identity and stamp):
                continue
            code, out, _ = self.git(self.repo, "cat-file", "tag", value)
            head, _, message = out.partition("\n\n")
            made = {f"object {facts['commit']}", f"tagger {identity['name']} <{identity['email']}> {stamp}"}
            if code == 0 and made <= set(head.split("\n")) and message.strip() == self.message("tag_message", facts["tag"]).strip():
                own[place] = value
        return own, found is not None

    def surroundings(self, tag, commit, intent, sent, timed=True):
        """(gaps, not verified) of everything that would prevent the sending."""
        settings, gaps, unknown = self.settings, [], []
        gaps += [f"refused variable present: {name}" for name in settings["refused_variables"] if name in os.environ]
        now = datetime.datetime.now().strftime("%H:%M")
        if timed and not settings["hours"]["from"] <= now <= settings["hours"]["to"]:
            gaps.append(f"hours: sending allowed from {settings['hours']['from']} to {settings['hours']['to']}")
        for condition in settings["preconditions"]:
            if run(condition["command"], 60)[0] != 0:
                gaps.append(f"precondition not met: {condition['name']}")
        if not self.identity():
            gaps.append("public identity unreadable")
        if tag is None:
            return gaps, unknown
        code, url, _ = self.git(self.copy, "remote", "get-url", "origin")
        if code != 0 or url.strip() != settings["public_url"]:
            gaps.append("public copy: wrong origin")
            return gaps, unknown
        state = self.public_state(tag)
        if state is None:
            unknown.append("public repository")
        release = self.view(tag)[0]
        if release == "unknown":
            unknown.append("release of the public repository")
        if sent:
            return gaps, unknown
        if intent and state and state[1] and self.sent(intent, tag, state):
            self.public = True   # our own sending arrived after it was read as absent: nothing is concluded
            gaps.append(f"{tag} reached the public repository late: run again to finish")
        elif (state and state[1]) or release == "present":
            gaps.append(f"number already published: {tag}")
        branch = self.git(self.copy, "symbolic-ref", "--short", "HEAD")[1].strip()
        if intent:
            if not self.own_leftovers(intent, tag):
                gaps.append("public copy changed by something else")
            if state and state[0] != intent["base"]:
                gaps.append("public repository differs from the base of the interrupted sending")
        else:
            if self.git(self.copy, "status", "--porcelain", "--untracked-files=all", "--ignored")[1].strip():
                gaps.append("public copy not clean")
            if state and state[0] != self.git(self.copy, "rev-parse", "HEAD")[1].strip():
                gaps.append("public copy differs from the public repository")
            if self.git(self.copy, "tag", "-l", tag)[1].strip():
                gaps.append(f"tag already present in the public copy: {tag}")
        if branch != settings["public_branch"]:
            gaps.append("public copy on another branch")
        held, readable = self.private_tags(tag)
        if not readable:
            unknown.append("private repository")
        # one already on the published commit is taken as it is; after a cut, only a tag that stood before the sending is judged
        if {at for place, at in held.items() if not intent or place in intent.get("kept", [])} - {commit}:
            gaps.append(f"private tag already present: {tag}")
        return gaps, unknown

    # --- Dry run ---

    def examine(self, timed=True):
        """Everything publish does before and after its question, by the same code, except the sending; every gap in one pass.
        timed=False leaves the sending hours aside: an announcement is not a sending."""
        gaps, unknown, notes, raw, release = [], [], None, None, None
        try:
            release = self.release_data()
        except Refusal as refusal:
            gaps.append(str(refusal))
        if release:
            try:
                raw = Path(release["notes"]).read_bytes()
                notes = raw.decode("utf-8")
            except (OSError, ValueError):
                raw = None
                gaps.append(f"notes missing or unreadable: {release['notes']}")
        tag = release["tag"] if release else None
        intent = self.pending(tag) if tag else None
        sent = self.sent(intent, tag) if intent else None

        def add(items, found):
            found.extend(item for item in items if item not in found)
        if sent:
            commit, record = intent["commit"], None
            try:
                record = self.proven(commit, self.lines())
            except Refusal as refusal:
                gaps.append(str(refusal))
        else:
            commit, record, found = self.candidate(renew=True)
            add(found, gaps)
        around, unseen = self.surroundings(tag, commit, intent, sent, timed)
        add(around, gaps)
        add(unseen, unknown)
        body = self.body(notes, record) if notes is not None else None
        if body is None:
            unknown.append("published texts")
        if sent:
            if body is not None:
                add(self.text_failures(body, tag), gaps)
        elif commit:
            with tempfile.TemporaryDirectory() as folder:
                if not self.build(commit, folder):
                    gaps.append("edition build broken")
                else:
                    try:
                        files = edition_files(folder)
                        for _, messages in self.edition_faults(folder, files, record, body, tag):
                            add(messages, gaps)
                        if tag:
                            # publish looks again after its build
                            around, unseen = self.surroundings(tag, commit, intent, None, timed)
                            add(around, gaps)
                            add(unseen, unknown)
                            self.rehearse(folder, files, commit, tag, release["notes"], raw and sha(raw), intent, gaps, unknown,
                                          timed)
                    except Refusal as refusal:
                        add([str(refusal)], gaps)
        return gaps, unknown, commit, record, release, raw

    def dry_run(self):
        gaps, unknown, commit, *_ = self.examine()
        for item in unknown:
            print(f"not verified: {item}")
        if "version_file" not in self.settings:
            print("version file not checked: version_file is not set")
        print("not verified: what the remote repositories and GitHub only judge on reception (server rules, release creation)")
        if gaps or unknown:
            gaps = gaps or [f"{item} not verified" for item in unknown]
            verdict = f"not publishable: {plural(len(gaps), 'gap')}: " + "; ".join(gaps)
        else:
            verdict = f"publishable: {commit}"
        self.journal("dry-run", commit=commit, result=verdict)
        print(verdict)
        return 78 if gaps or unknown else 0

    # --- Sending ---

    def publish(self):
        release = self.release_data()
        tag = release["tag"]
        intent = self.pending(tag)
        sent = self.sent(intent, tag) if intent else None
        gaps, ready = [], None if sent else self.told_ready(tag)
        if sent:
            commit = intent["commit"]
            record = self.proven(commit, self.lines())
        elif ready:   # the "y" sends only the version told as ready
            commit = ready[0]["commit"]
            self.still_ready(*ready)
            lines = self.lines()
            record = self.proven(commit, lines)
            gaps = self.gaps(commit, lines, record)
        else:
            commit, record, gaps = self.candidate(renew=False)
        try:
            raw = Path(release["notes"]).read_bytes()
            notes = raw.decode("utf-8")
        except (OSError, ValueError):
            raw, notes = None, None
            gaps.append(f"notes missing or unreadable: {release['notes']}")
        around, unknown = self.surroundings(tag, commit, intent, sent)
        gaps += around + [f"{item} not verified" for item in unknown]
        if gaps:
            raise Refusal(78, f"not publishable: {plural(len(gaps), 'gap')}: " + "; ".join(gaps))
        reserves = [" ".join(r["text"].split()) for r in record["reserves"]]
        if ready:
            if self.stop_written(tag):
                print(f"{tag} is stopped: a stop is recorded, this y sends it all the same")
            later = self.later_than(commit)
            if later and not later[1]:
                print(f"{later[0][:12]} is later than the announced commit and is not sent")
        print(f"Publication {tag}: commit {commit[:12]}" + (" (already sent, the release remains)" if sent else ""))
        print("Ships: " + ("; ".join(release["ships"]) or "nothing listed"))
        print("Postponed: " + ("; ".join(release["postponed"]) or "nothing"))
        print("Reserves: " + ("; ".join(reserves) or "none"))
        print(f"Edition: {record['edition']['sha256'][:12]}")
        print(f"Notes: {sha(raw)[:12]} {release['notes']}")
        print("Publish? (y / n) ", end="", flush=True)
        if sys.stdin.readline().rstrip("\r\n") != "y":
            print()
            raise Refusal(17, 'no "y": nothing is sent')
        print()
        still = None
        if ready:   # read again: the question may have waited, and so does the build
            def still(one):
                self.still_ready(*ready)
                self.candidate_still(one)
            self.still_ready(*ready)
        body = self.body(notes, record)
        if sent:
            failures = self.text_failures(body, tag)
            if failures:
                raise Refusal(13, "; ".join(failures))
        else:
            sent = self.send(commit, record, tag, release["notes"], sha(raw), body, intent, still)
        return self.finish(tag, commit, sent, body)

    def waits_for_y(self):
        return self.settings.get("departure", {}).get("wait_for_y", False)

    def told_ready(self, tag):
        """(last announcement of this tag, its end or None) when the version waits for the "y"; None otherwise."""
        if not self.waits_for_y():
            return None
        rows, damaged = self.departures()
        if damaged:
            raise Refusal(78, f"not publishable: line {damaged[0]} of the announcements and stops cannot be read")
        line = end = None
        for row in rows:
            if row["tag"] == tag and row["kind"] == "announced":
                line, end = row, None
            elif row["tag"] == tag and row["kind"] == "ended" and line:
                end = row
        return (line, end) if line else None

    def later_than(self, commit):
        """(commit, gaps) of a more recent candidate than the announced commit, None without one."""
        try:
            found, _, gaps = self.candidate(renew=False)
        except Refusal:
            return None
        return (found, gaps) if found and found != commit and self.within(commit, found) else None

    def still_ready(self, line, end):
        """Refuse unless the version is still what was announced. Nothing is written: trigger alone ends an announcement."""
        if end and end["reason"] in ("red", "difference"):
            faults = [Refusal(78, reason, "difference") for reason in end["reasons"]]
        else:
            faults = []
            off = self.off_branch(line["commit"])
            if off:
                faults.append(off)
            same_copy = line["copy"] == [self.script, self.laid]
            if not same_copy:
                faults.append(Refusal(78, "difference: the frozen copy was laid again since the announcement", "difference"))
            faults += self.announced_files(line)[1]
            if same_copy:
                changed = self.record_changed(line)
                if changed:
                    faults.append(changed)
            faults += self.release_held(line, self.departures()[0])
        if not faults:
            return
        said = [str(fault) for fault in faults]
        if any(fault.kind == "difference" for fault in faults):
            later = self.later_than(line["commit"])
            if later:
                said.append(f"{later[0][:12]} is not announced")
            said.append("a new announcement is needed, the preparation starts again on the last green commit")
        raise Refusal(78, "not publishable: " + "; ".join(said))

    @staticmethod
    def fault(code, messages):
        """A refusal of edition_faults(): another edition is a difference; a red check or a private folder is a red."""
        if code == 12:
            kind = "difference"
        else:
            kind = "red" if any(red_check(m) or version_gap(m) or m.startswith("private folder") for m in messages) else "open"
        return Refusal(code, "; ".join(messages), kind)

    def send(self, commit, record, tag, notes_path, notes_hash, body, intent, still=None):
        with tempfile.TemporaryDirectory() as folder:
            built = self.build_code(commit, folder)
            if built != 0:
                raise self.build_broken(built)
            files = edition_files(folder)
            for code, messages in self.edition_faults(folder, files, record, body, tag):
                raise self.fault(code, messages)
            self.look_again(tag, commit, intent)   # the world moved during the build
            unknown = []
            stopped, failed = self.rehearse(folder, files, commit, tag, notes_path, notes_hash, intent, [], unknown)
            # the last look, after the rehearsal: what was added meanwhile is refused, never erased
            self.look_again(tag, commit, intent)
            if stopped:   # a refusal of the preparation keeps its code and message
                raise stopped
            # nothing leaves unless every pre-push guard is proven to have played
            if unknown:
                raise Refusal(78, "not publishable: " + "; ".join(f"{item} not verified" for item in unknown))
            if failed:   # a dry push refused or failed: the code and words of the real step
                raise Refusal(15, failed[0])
            if intent:
                self.undo(intent)
            base = self.out(self.copy, "rev-parse", "HEAD")
            held, readable = self.private_tags(tag)
            if not readable:   # a tag not seen would be taken for ours, and removed by undo()
                raise Refusal(78, "not publishable after the build: private repository not verified")
            facts = {"tag": tag, "commit": commit, "base": base, "files": {name: value[0] for name, value in files.items()},
                     "kept": sorted(held),   # what stands before the sending is not ours: never recreated nor removed
                     "stamp": f"{int(now().timestamp())} +0000"}   # date of our private tag: how it is known again
            if set(held.values()) - {commit}:
                held = {}   # on another commit: nothing to take, the preparation or the push fails on it
            if "local" in held:   # kept, and pushed as it is when the remote has none
                facts["label"] = self.out(self.repo, "rev-parse", f"refs/tags/{tag}")
            self.journal("start", **facts)   # before the first write: a cut is then recognised
            try:
                ref = f"refs/tags/{tag}"
                public, public_label, private_label = self.assemble(folder, files, commit, tag, notes_path, notes_hash,
                                                                    still or self.candidate_still, held, facts["stamp"])
                if private_label:
                    self.out(self.repo, "push", self.settings["private_remote"], f"{private_label}:{ref}")
                code, _, _ = self.git(self.copy, "push", "--atomic", "origin", f"{public}:refs/heads/{self.settings['public_branch']}",
                                      f"{public_label}:{ref}")
            except (Refusal, OSError) as problem:
                self.undo(facts)
                self.journal("aborted", tag=tag)
                raise problem if isinstance(problem, Refusal) else Refusal(15, "sending interrupted before it was done")
        if code is None and self.network:   # stopped at its limit: the push may still arrive, nothing is undone
            raise Refusal(15, "sending not answered in time, the version may be public: run again to finish", "sent")
        if code != 0:
            state = self.public_state(tag)
            if state is None or state[1] == public:
                raise Refusal(15, "sending response lost, the version may be public: run again to finish", "sent")
            self.undo(facts)
            self.journal("aborted", tag=tag)
            raise Refusal(15, "sending refused by the public repository: nothing is public")
        return public

    def look_again(self, tag, commit, intent):
        """Refuse the sending when the surroundings no longer allow it: read before any write."""
        around, unknown = self.surroundings(tag, commit, intent, None)
        around += [f"{item} not verified" for item in unknown]
        if around:
            published = any(item.startswith("number already published") for item in around)
            raise Refusal(78, "not publishable after the build: " + "; ".join(around), "difference" if published else "open")

    def assemble(self, folder, files, commit, tag, notes_path, notes_hash, still, held, stamp=None):
        """Everything between the build and the push, for the sending and the dry run alike."""
        public = self.prepare(folder, files, commit, tag, held, stamp)
        still(commit)
        if notes_hash and sha(Path(notes_path).read_bytes()) != notes_hash:
            raise Refusal(12, "notes changed after the question", "difference")
        return (public, *self.verified(public, folder, files, commit, tag, held))

    def rehearse(self, folder, files, commit, tag, notes_path, notes_hash, intent, gaps, unknown, timed=True):
        """assemble() and both pushes, dry, on throwaway copies of the public copy and of the private repository.
        (the refusal that stopped it or None, the dry pushes that failed) besides what gaps and unknown list."""
        what, guard = "preparation of the public commit", "pre-push guard and push rights"
        if not self.identity() or not (Path(self.copy) / ".git").is_dir():
            unknown.extend((what, guard))
            return None, []

        def still(one):
            try:
                self.candidate_still(one, timed)
            except Refusal as refusal:
                if not gaps:   # else already listed, gap by gap
                    gaps.append(str(refusal))
        with tempfile.TemporaryDirectory() as scratch:
            stage = Release(self.home, self.settings)
            stage.network = self.network
            stage.copy, stage.repo = str(Path(scratch).resolve() / "copy"), str(Path(scratch).resolve() / "repository")
            try:
                shutil.copytree(self.copy, stage.copy, symlinks=True)
                if stage.out(stage.copy, "rev-parse", "--show-toplevel") != stage.copy:
                    unknown.extend((what, guard))   # a copy that works elsewhere: never write through it
                    return None, []
                stage.out(self.repo, "clone", "--quiet", "--bare", "--shared", self.repo, stage.repo)
                self.lend_settings(stage)
                held = self.private_tags(tag)[0]
                if intent:
                    stage.unwind(intent)
                leaving = self.own_labels(intent)[0] if intent else {}
                held = {place: at for place, at in held.items() if place not in leaving}   # as undo()
                if set(held.values()) - {commit}:   # as send()
                    held = {}
                if stage.git(stage.copy, "tag", "-l", tag)[1].strip():
                    stage.out(stage.copy, "tag", "-d", tag)
                label = stage.git(stage.repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")[1].strip()
                if label and "local" not in held and (not intent or "local" in leaving):   # as undo()
                    stage.out(stage.repo, "tag", "-d", tag)
                labels = stage.assemble(folder, files, commit, tag, notes_path, notes_hash, still, held)
                return None, self.dry_send(stage, *labels, tag, intent, gaps, unknown)
            except (Refusal, OSError) as problem:
                refused = problem if isinstance(problem, Refusal) else None
                gaps.append(str(refused) if refused else f"{what} impossible")
                unknown.append(guard)
                return refused, []

    def lend_settings(self, stage):
        """Give the throwaway clone what the private repository acts by: its configuration, hooks and remote branches."""
        def path(*args):
            return self.out(self.repo, "rev-parse", "--path-format=absolute", *args)
        hooks = path("--git-path", "hooks")
        shutil.copyfile(Path(path("--git-common-dir")) / "config", Path(stage.repo) / "config")
        stage.out(stage.repo, "config", "core.bare", "true")
        stage.git(stage.repo, "config", "--unset", "core.worktree")   # absent most of the time
        stage.out(stage.repo, "config", "core.hooksPath", hooks)
        stage.out(stage.repo, "fetch", "--quiet", self.repo, "+refs/remotes/*:refs/remotes/*")

    def dry_send(self, stage, public, public_label, private_label, tag, intent, gaps, unknown):
        """The pushes of send() with --dry-run: the pre-push guards and the rights play, nothing is sent.
        Returns, for each push that failed, what the real step says of it, in the order of send()."""
        ref, private, failed = f"refs/tags/{tag}", self.settings["private_remote"], []
        if private_label:   # none when the private remote already holds the tag
            found = self.remote(self.repo, private, ref)
            if found is None or (found and not intent):
                unknown.append("pre-push guard of the private repository")
            else:
                force = "+" if found else ""   # publish first removes the label its interrupted sending left
                code = self.git(self.repo, f"--git-dir={stage.repo}", f"--work-tree={self.repo}", "push", "--dry-run", private,
                                f"{force}{private_label}:{ref}")[0]
                if code is None and self.network:   # stopped at its limit: an obstacle that passes, not a gap
                    unknown.append("pre-push guard of the private repository")
                elif code != 0:
                    failed.append("git push failed")
        state = self.public_state(tag)
        if not state or state[1]:
            unknown.append("pre-push guard of the public repository")
        else:
            code = stage.git(stage.copy, "push", "--dry-run", "--atomic", "origin",
                             f"{public}:refs/heads/{self.settings['public_branch']}", f"{public_label}:{ref}")[0]
            if code is None and stage.network:
                unknown.append("pre-push guard of the public repository")
            elif code != 0:
                failed.append("sending refused by the public repository: nothing is public")
        gaps += failed
        return failed

    def prepare(self, folder, files, commit, tag, held, stamp=None):
        """The public commit and both labels, identity checked. held: the private tag already stands, it is not made again."""
        identity, copy = self.identity(), Path(self.copy)
        for name in self.out(self.copy, "ls-files", "-z").split("\0"):
            if name:
                (copy / name).unlink(missing_ok=True)
                parent = (copy / name).parent
                while parent != copy and parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
                    parent = parent.parent
        scratch = Path(self.out(self.copy, "rev-parse", "--absolute-git-dir")) / "publication.tmp"
        for name, (_, executable) in files.items():
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(folder) / name, scratch)
            os.chmod(scratch, 0o755 if executable else 0o644)
            os.replace(scratch, copy / name)
        self.out(self.copy, "add", "--all", "--force")
        self.out(self.copy, "commit", "--quiet", "--allow-empty", "-m", self.message("commit_message", tag), identity=identity)
        message = self.message("tag_message", tag)
        self.out(self.copy, "tag", "-a", tag, "-m", message, identity=identity)
        if not held:
            private = dict(identity, date=stamp) if stamp else identity
            self.out(self.repo, "tag", "-a", tag, "-m", message, commit, identity=private)
        signature = f"{identity['name']} <{identity['email']}>"
        people = self.out(self.copy, "log", "-1", "--format=%an <%ae>%n%cn <%ce>").split("\n")
        for where in (self.copy,) if held else (self.copy, self.repo):
            label = self.out(where, "cat-file", "tag", f"refs/tags/{tag}")
            people += [line[7:].rsplit(" ", 2)[0] for line in label.split("\n") if line.startswith("tagger ")][:1] or [""]
        if set(people) != {signature}:
            raise Refusal(13, "an author or a signer is not the public identity of the settings")
        if edition_files(copy) != files or self.out(self.copy, "status", "--porcelain"):
            raise Refusal(12, "the public copy differs from the edition")
        return self.out(self.copy, "rev-parse", "HEAD")

    def verified(self, public, folder, files, commit, tag, held):
        """What is about to leave, read from the Git objects themselves: (public label, private label), else a refusal.
        The private label is None when the private remote already holds the tag."""
        identity, state, ref = self.identity(), self.public_state(tag), f"refs/tags/{tag}"
        signature = f"{identity['name']} <{identity['email']}>" if identity else None
        head, _, message = self.out(self.copy, "cat-file", "commit", public).partition("\n\n")
        header = head.split("\n")
        if not state or [line[7:] for line in header if line.startswith("parent ")] != [state[0]]:
            raise Refusal(12, "the commit to send does not start from the head of the public repository")
        found = {}
        for entry in self.out(self.copy, "ls-tree", "-r", "-z", "--full-tree", public).split("\0"):
            if entry:
                meta, path = entry.split("\t", 1)
                found[path] = (meta.split()[0], meta.split()[2])
        expected = {}
        for name, (_, executable) in files.items():
            data = (Path(folder) / name).read_bytes()
            expected[name] = ("100755" if executable else "100644", hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())
        if found != expected:
            raise Refusal(12, "the tree of the commit to send differs from the edition")
        if message.strip() != self.message("commit_message", tag).strip():
            raise Refusal(12, "the message of the commit to send differs from the settings")
        people = [line.split(" ", 1)[1].rsplit(" ", 2)[0] for line in header if line.startswith(("author ", "committer "))]
        labels = []
        made = [(self.copy, public)] + ([] if held else [(self.repo, commit)])   # a label found there is not judged
        for where, target in made:
            label = self.out(where, "rev-parse", ref)
            head, _, message = self.out(where, "cat-file", "tag", label).partition("\n\n")
            fields = dict(line.split(" ", 1) for line in head.split("\n"))
            if fields.get("object") != target or message.strip() != self.message("tag_message", tag).strip():
                raise Refusal(12, "a tag to send differs from what is checked")
            people.append(fields.get("tagger", "").rsplit(" ", 2)[0])
            labels.append(label)
        if people != [signature] * (2 + len(made)):
            raise Refusal(13, "an author or a signer is not the public identity of the settings")
        if held:
            labels.append(None if "remote" in held else self.out(self.repo, "rev-parse", ref))
        return labels

    def candidate_still(self, commit, timed=True):
        """Registry, record and hours read again just before the sending."""
        lines = self.lines()
        found = self.gaps(commit, lines, self.proven(commit, lines))
        now = datetime.datetime.now().strftime("%H:%M")
        if timed and not self.settings["hours"]["from"] <= now <= self.settings["hours"]["to"]:
            found.append("hours: sending is no longer allowed")
        if found:
            raise Refusal(78, "not publishable: " + "; ".join(found), "red" if any(map(red_gap, found)) else "open")

    def unwind(self, facts):
        """The part of undo that only touches the public copy."""
        tag = facts["tag"]
        if self.git(self.copy, "tag", "-l", tag)[1].strip():
            self.out(self.copy, "tag", "-d", tag)
        head = self.out(self.copy, "rev-parse", "HEAD")
        if head == facts["base"] or self.our_commit(head, facts["base"], tag):
            self.out(self.copy, "reset", "--quiet", "--hard", facts["base"])
            self.out(self.copy, "clean", "--quiet", "-fdx")

    def undo(self, facts):
        """Put back what an unsent publication wrote: public copy, both labels. A commit of somebody else is left where it is."""
        tag, ref = facts["tag"], f"refs/tags/{facts['tag']}"
        self.unwind(facts)
        own, readable = self.own_labels(facts)
        # the local label goes only once ours is known to be gone from the remote: else the sending stays open
        gone = readable
        if "remote" in own:
            private = self.settings["private_remote"]
            # the lease: removed only while it is still the object we made
            self.git(self.repo, "push", f"--force-with-lease={ref}:{own['remote']}", private, ":" + ref)
            found = self.remote(self.repo, private, ref)
            gone = found is not None and found.get(ref) != own["remote"]
        if not gone and ("remote" in own or "local" in own and "remote" not in facts.get("kept", [])):
            raise Refusal(15, "remote private tag not removed: run again when the private repository answers")
        if "local" in own:
            self.out(self.repo, "tag", "-d", tag)

    def finish(self, tag, commit, public, body):
        """The release, then the public reading."""
        title = self.message("title", tag)
        state, _ = self.view(tag)
        if state == "unknown":
            raise Refusal(15, "sent; release unreadable: run again to finish")
        if state == "absent":
            with tempfile.TemporaryDirectory() as folder:
                notes = Path(folder) / "notes.md"
                notes.write_text(body, encoding="utf-8")
                code = run([self.settings["programs"]["github"], "release", "create", tag, "--repo", self.settings["public_slug"],
                            "--verify-tag", "--title", title, "--notes-file", str(notes)], 120)[0]
            if code != 0:
                raise Refusal(15, "sent; release not created: run again to finish")
        state, release = self.view(tag)
        public_state = self.public_state(tag)
        plain = lambda text: text.replace("\r\n", "\n").strip()
        if state == "present" and release.get("isDraft") is not False:
            raise Refusal(16, "sent, but the release is a draft")
        if (state != "present" or release.get("name") != title or plain(release.get("body", "")) != plain(body)
                or not public_state or public_state[1] != public):
            raise Refusal(16, "sent, but the public reading fails")
        self.journal("done", tag=tag, commit=commit, public=public)
        print(f"Published: {tag}")
        return 0


    # --- The scheduled departure ---

    @contextlib.contextmanager
    def sending(self, read_only=False):
        """True when no other sending runs from this copy. The system frees the lock of a sending that was cut.
        read_only: a journal that cannot be written is still locked, so that depart can say so."""
        try:
            handle = open(self.home / JOURNAL, "a", encoding="utf-8")
        except OSError:
            if not read_only:
                raise
            handle = open(self.home / JOURNAL, encoding="utf-8")
        with handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                alone = True
            except BlockingIOError:
                alone = False
            yield alone

    def departure(self):
        block = self.settings.get("departure")
        if block is None:
            raise Refusal(4, "the scheduled departure is not set (no departure in the settings)")
        return {"delay_hours": DELAY_HOURS, **block}

    def departures(self):
        """(lines, numbers of the lines that cannot be read) of the announcements and stops."""
        try:
            text = (self.records / DEPARTURES).read_text(encoding="utf-8")
        except FileNotFoundError:
            return [], []
        except (OSError, ValueError):
            raise Refusal(78, "announcements and stops unreadable") from None
        parts = text.split("\n")
        cut = parts.pop()
        rows = [departure_line(raw) for raw in parts] + ([None] if cut else [])
        return [row for row in rows if row], [number for number, row in enumerate(rows, 1) if not row]

    def add_departure(self, **line):
        line.setdefault("date", now().isoformat(timespec="seconds"))
        self.records.mkdir(parents=True, exist_ok=True)
        path = self.records / DEPARTURES
        data = contents(path)
        with open(path, "a", encoding="utf-8") as sink:
            # never glued to a line that was cut off
            sink.write(("\n" if data and not data.endswith(b"\n") else "") + json.dumps(line, ensure_ascii=False) + "\n")
            sink.flush()
            os.fsync(sink.fileno())

    def tell(self, kind, facts, departs, reasons):
        """True once the program of the project says that the author is reached."""
        block = self.departure()
        tag = facts.get("tag")
        message = {"kind": kind, "tag": tag, **{key: facts.get(key) for key in ("commit", "edition", "notes", "ships", "postponed")},
                   "departs_from": departs, "stop": f"python3 -I -B {self.home / SCRIPT} stop {tag}" if tag else None,
                   "reasons": reasons}
        if kind == "ready":
            message["publish"] = f"python3 -I -B {self.home / SCRIPT} publish"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "message.json"
            path.write_text(json.dumps(message, ensure_ascii=False), encoding="utf-8")
            return run(fill(block["tell"]["command"], file=path), block["tell"]["time_limit"])[0] == 0

    def departs_from(self, stamp):
        due = datetime.datetime.fromisoformat(stamp) + datetime.timedelta(hours=self.departure()["delay_hours"])
        return due.isoformat(timespec="seconds")

    def exact_audit(self, commit, lines):
        return any(line["kind"] == "audit" and line["commit"] == commit and set(SCOPE) <= set(line["scope"]) for line in lines)

    def announce(self, args):
        self.departure()
        if len(args) != 4 or {args[0], args[2]} != {"--audit", "--trial"}:
            raise Refusal(2, USAGE)
        options = {args[0]: Path(args[1]).absolute(), args[2]: Path(args[3]).absolute()}
        found = self.readiness(options["--audit"], options["--trial"])
        if found["reasons"]:
            raise Refusal(78, "not announced: " + "; ".join(found["reasons"]))
        tag = found["release"]["tag"]
        # a line written by hand carries no release: it would lift the hold of the tickets on this tag, ended or not
        if any(row["kind"] == "announced" and row["tag"] == tag and "release" in row for row in self.departures()[0]):
            raise Refusal(78, f"not announced: {tag} was announced by trigger, only trigger announces it again")
        self.make_announcement(found)

    def readiness(self, audit, trial_path):
        """Everything an announcement needs: its reasons not to be made, and what it is made of."""
        review, trial = contents(audit), contents(trial_path)
        gaps, unknown, commit, record, release, raw = self.examine(timed=False)
        reasons = gaps + [f"{item} not verified" for item in unknown]
        rows, damaged = self.departures()
        reasons += [f"line {number} of the announcements and stops cannot be read" for number in damaged]
        proofs = []   # what the proofs say, whatever stands around
        if release and stopped(rows, release["tag"]):
            proofs.append(f"{release['tag']} is stopped")
        if commit and record:
            proofs += ["reserve on the record: " + " ".join(r["text"].split()) for r in record["reserves"]]
            if not self.exact_audit(commit, self.lines()):
                proofs.append("audit: no full audit bears on this exact commit")
            proofs += filter(None, (review_fault(review, commit), trial_fault(trial, commit, record["edition"]["sha256"])))
        elif not reasons and not proofs:
            proofs.append("no proven commit")
        return dict(reasons=reasons + proofs, proofs=proofs, gaps=gaps, unknown=unknown, commit=commit, record=record,
                    release=release, raw=raw, audit=(audit, review), trial=(trial_path, trial))

    def make_announcement(self, found, **more):
        """Tell the author, then write the line; more holds the release title of an announcement of trigger."""
        commit, record, release, raw = (found[key] for key in ("commit", "record", "release", "raw"))
        (audit, review), (trial_path, trial) = found["audit"], found["trial"]
        # the list told and the fingerprint kept come from the same bytes
        release_file = Path(self.settings["release_file"])
        content = contents(release_file)
        if content is None or self.release_data(content) != release:
            raise Refusal(78, "not announced: the upcoming release file changed during the announcement")
        facts = dict(tag=release["tag"], commit=commit, record=sha(self.record_path(commit).read_bytes()),
                     edition=record["edition"]["sha256"], copy=[self.script, self.laid],
                     notes={"path": release["notes"], "sha256": sha(raw)},
                     release_file={"path": str(release_file), "sha256": sha(content)},
                     review={"path": str(audit), "sha256": sha(review)},
                     trial={"path": str(trial_path), "sha256": sha(trial)},
                     ships=release["ships"], postponed=release["postponed"], **more)
        stamp = now().isoformat(timespec="seconds")
        waits = self.waits_for_y()
        departs = None if waits else self.departs_from(stamp)
        if not self.tell("ready" if waits else "announcement", facts, departs, []):
            raise Refusal(78, "not announced: the author was not reached")
        self.add_departure(kind="announced", date=stamp, **facts)   # only once the author is reached
        self.journal("announced", tag=release["tag"], commit=commit)
        said = "ready, waits for your y" if waits else f"earliest departure {departs}"
        print(f"Announced: {release['tag']} {commit[:12]}, {said}")

    def stop(self, tag):
        self.departure()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", tag):
            raise Refusal(2, USAGE)
        try:
            rows = self.departures()[0]
        except Refusal:
            rows = []   # a stop is written whatever the state of the file
        announced = opened(rows)
        if announced and announced["tag"] != tag:
            raise Refusal(2, f"the announced version is {announced['tag']}: nothing is stopped")
        if not stopped(rows, tag):
            self.add_departure(kind="stopped", tag=tag)   # first: a cut during what follows leaves the stop
        self.journal("stopped", tag=tag)
        public = self.public_state(tag)
        if (public and public[1]) or any(r["kind"] == "ended" and r["tag"] == tag and r["reason"] == "sent" for r in rows):
            raise Refusal(78, LATE_STOP)
        unread = "" if public else " is recorded; the public repository was not verified"
        print(f"Stopped: {tag}{unread}")

    def depart(self):
        """The sending without the typed "y". Every refusal of an announced version is told to the author."""
        self.departure()
        if self.waits_for_y():   # before any reading: no path of depart can send
            raise Refusal(4, "the settings keep the typed y: this version waits for publish")
        self.network = NETWORK_SECONDS
        with self.sending(read_only=True) as alone:
            faults, line = [], None
            try:
                rows, damaged = self.departures()
                if alone:
                    self.tell_again(rows)
                line = opened(rows)
                if damaged:
                    faults += [Refusal(78, f"line {number} of the announcements and stops cannot be read") for number in damaged]
                elif line is None:
                    self.log("refused", code=78, reason="nothing announced")
                    print("publish_release: nothing announced: nothing leaves")
                    return 78
                elif not alone:
                    faults.append(Refusal(78, "another sending is running"))
                elif self.departed(line):   # sent at an earlier run: only its end remains to be written
                    self.end_sent(line)
                    return 0
                elif self.unwritable():
                    self.public = self.pending(line["tag"]) is not None   # an unfinished sending may be public
                    faults.append(Refusal(78, f"{self.unwritable()} not writable"))
                else:
                    self.leave(line, rows, faults)
            except Refusal as refusal:
                faults.append(refusal)
            except Exception as problem:   # whatever fails, the author is told
                faults.append(Refusal(78, f"departure failed: {type(problem).__name__}"))
            if not faults:
                self.log("departed", tag=line["tag"], announced=line["date"])   # first: the next line may not be writable
                self.end_sent(line)
                return 0
            return self.held(line or {}, faults)

    def end_sent(self, line):
        """The end of a version that left, the author told of a stop given too late."""
        late = [LATE_STOP] if self.stop_written(line["tag"]) else []
        end = dict(tag=line["tag"], date=now().isoformat(timespec="seconds"))
        try:
            self.add_departure(kind="ended", reason="sent", reasons=late, **end)
        except OSError:
            print("publish_release: sent; the end of the announcement could not be written")
            return
        if late:
            print(f"publish_release: {LATE_STOP}")
            if self.reach(line, late, "stop_too_late"):
                self.add_told(end)

    def stop_written(self, tag):
        try:
            return stopped(self.departures()[0], tag)
        except Refusal:
            return False

    def unwritable(self):
        """The name of the file depart could not write after a sending, None when both can be."""
        for path, name in ((self.home / JOURNAL, "journal"), (self.records / DEPARTURES, "announcements and stops")):
            if path.exists() and not os.access(path, os.W_OK):
                return name
        return None

    def log(self, kind, **facts):
        """journal(), for what must not keep the author from being told."""
        try:
            self.journal(kind, **facts)
        except OSError:
            print("publish_release: the journal cannot be written")

    def reach(self, facts, reasons, kind="refused"):
        """tell() after an announcement; False whatever fails."""
        try:
            no_delay = not facts or kind in NOT_ANNOUNCED_YET or self.waits_for_y()
            departs = None if no_delay else self.departs_from(facts["date"])
            reached = self.tell(kind, facts, departs, reasons)
        except Exception:
            reached = False
        if not reached:
            self.log("not-told", reason="the author was not reached")
            print("publish_release: the author was not reached")
        return reached

    def add_told(self, end):
        try:
            self.add_departure(kind="told", tag=end["tag"], of=end["date"])
        except OSError:
            print("publish_release: the announcements and stops cannot be written")

    def tell_again(self, rows):
        """The ends of announcements and failed preparations that have not reached the author. None is reopened."""
        for announced, end in untold(rows):
            if end["kind"] == "not_ready":
                kind = "not_ready"
            else:
                kind = "stop_too_late" if end["reason"] == "sent" else "refused"
            if self.reach(announced, end["reasons"], kind):
                self.add_told(end)

    def held(self, line, faults):
        reasons = [str(fault) for fault in faults]
        codes, kinds = {fault.code for fault in faults}, {fault.kind for fault in faults}
        code = next((one for one in (13, 12) if one in codes), faults[0].code)
        self.log("refused", code=code, reason="; ".join(reasons))
        said = "the version is or may be public" if self.public or "sent" in kinds else "nothing leaves"
        print(f"publish_release: {said}: " + "; ".join(reasons))
        ending, end = next((kind for kind in ENDINGS if kind in kinds), None), None
        if ending and line:
            end = dict(tag=line["tag"], date=now().isoformat(timespec="seconds"))
            try:
                self.add_departure(kind="ended", reason=ending, reasons=reasons, **end)
            except OSError:
                print("publish_release: the announcements and stops cannot be written")
                end = None
        if self.reach(line, reasons) and end:
            self.add_told(end)
        return code

    def announced_files(self, line):
        """(the bytes of each announced file still the same, the refusals of those changed or removed since)."""
        data, faults = {}, []
        for key, label in (("notes", "notes"), ("release_file", "upcoming release file"), ("review", "review"), ("trial", "trial")):
            found = contents(line[key]["path"])
            if found is None or sha(found) != line[key]["sha256"]:
                message = f"difference: {label} changed or removed since the announcement: {line[key]['path']}"
                faults.append(Refusal(78, message, "difference"))
            else:
                data[key] = found
        return data, faults

    def record_changed(self, line):
        content = contents(self.record_path(line["commit"]))
        if content is not None and sha(content) == line["record"]:
            return None
        message = "difference: the record of this commit changed or was removed since the announcement"
        return Refusal(78, message, "difference")

    def off_branch(self, commit):
        """Why the announced commit cannot be said to be on the branch; None when it is."""
        branch = self.settings["branch"]
        code = self.git(self.repo, "merge-base", "--is-ancestor", commit, f"refs/heads/{branch}")[0]
        if code == 0:
            return None
        if code == 1:
            return Refusal(78, f"difference: the announced commit is no longer on the branch {branch}", "difference")
        return Refusal(78, f"branch {branch} not verified")

    def leave(self, line, rows, faults):
        """Check the six conditions, then send by the code of publish; every reason not to is added to faults."""
        tag, commit = line["tag"], line["commit"]

        def add(message, kind="open", code=78):
            faults.append(Refusal(code, message, kind))
        intent = self.pending(tag)
        state = self.public_state(tag) if intent else None   # read once: two readings may disagree
        if intent and state is None:
            self.public = True   # it may have reached the public repository: nothing is decided
            add("public repository not verified: the version may be public")
            return
        sent = self.sent(intent, tag, state) if intent else None
        self.public = bool(sent)
        if sent:   # what is public is not judged again: only the text of its release is held to the announcement
            try:
                self.complete(line, intent, sent, faults)
            except Refusal as refusal:
                faults.append(refusal)
            if faults and self.stop_written(tag):
                add(LATE_STOP)
            return
        if stopped(rows, tag):
            add(f"{tag} is stopped: a stop is recorded", "stop")
        off = self.off_branch(commit)
        if off:
            faults.append(off)
        same_copy = line["copy"] == [self.script, self.laid]
        if not same_copy:
            add("difference: the frozen copy was laid again since the announcement", "difference")
        data, changed = self.announced_files(line)
        faults.extend(changed)
        release = None
        if "release_file" in data:
            release = self.release_data()
            if (release["tag"], release["notes"]) != (tag, line["notes"]["path"]) \
                    or line["release_file"]["path"] != str(Path(self.settings["release_file"])):
                add("difference: the upcoming release is not the announced one", "difference")
        for fault in (review_fault(data["review"], commit) if "review" in data else None,
                      trial_fault(data["trial"], commit, line["edition"]) if "trial" in data else None):
            if fault:
                add(fault, "difference")
        departs = self.departs_from(line["date"])
        if now() < datetime.datetime.fromisoformat(departs):
            add(f"delay not passed: earliest departure {departs}")
        record = None
        try:
            lines = self.lines()
            if same_copy:
                changed_record = self.record_changed(line)
                if changed_record:
                    faults.append(changed_record)
                else:
                    record = self.proven(commit, lines)
                    if record["reserves"] or record["edition"]["sha256"] != line["edition"]:
                        add("difference: the record is not the announced one, or holds a reserve", "difference")
            if not self.exact_audit(commit, lines):
                add("audit: no full audit bears on this exact commit")
            for gap in self.gaps(commit, lines, record):
                add(gap, "red" if red_gap(gap) else "open")
        except Refusal as refusal:
            faults.append(refusal)
        faults.extend(self.release_held(line, rows, mark=True))
        around, unknown = self.surroundings(tag, commit, intent, None)
        for gap in around:
            add(gap, "difference" if gap.startswith("number already published") else "open")
        for item in unknown:
            add(f"{item} not verified")
        body = self.body(data["notes"].decode("utf-8"), record) if record and "notes" in data else None
        if faults:
            if record:   # nothing will leave: the checks are still played, to give every reason
                with tempfile.TemporaryDirectory() as folder:
                    built = self.build_code(commit, folder)
                    if built != 0:
                        faults.append(self.build_broken(built))
                    else:
                        for code, messages in self.edition_faults(folder, edition_files(folder), record, body, tag):
                            faults.append(self.fault(code, messages))
            return
        def still(one):   # read again just before the sending: the build takes time
            latest, damaged = self.departures()
            if damaged:
                raise Refusal(78, f"line {damaged[0]} of the announcements and stops cannot be read")
            if stopped(latest, tag):
                raise Refusal(78, f"{tag} is stopped: a stop is recorded", "stop")
            if opened(latest) != line:
                raise Refusal(78, f"{tag} was announced again during this departure")
            for fault in (*self.announced_files(line)[1], self.record_changed(line), self.off_branch(one),
                          *self.release_held(line, latest, mark=True)):
                if fault:
                    raise fault
            self.candidate_still(one)
        sent = self.send(commit, record, tag, release["notes"], line["notes"]["sha256"], body, intent, still)
        self.finish_public(tag, commit, sent, body)

    def complete(self, line, intent, public, faults):
        """The release of a version that is public: whatever turned red, was stopped or changed in the evidence since.
        It is never made from another text than the announced one."""
        tag, commit = line["tag"], line["commit"]
        if intent["commit"] != commit:
            raise Refusal(78, f"number already published: {tag}", "difference")
        data = self.announced_files(line)[0]
        differs = [label for key, label in (("notes", "notes"), ("release_file", "upcoming release file")) if key not in data]
        if line["copy"] != [self.script, self.laid]:
            differs.append("frozen copy")
        if differs:
            release = "missing" if self.view(tag)[0] == "absent" else "not checked"
            raise Refusal(78, f"{tag} is public and its release is {release}: {', '.join(differs)} changed since the announcement: "
                              "finish by hand with publish", "difference")
        around, unknown = self.surroundings(tag, commit, intent, public)
        faults.extend(Refusal(78, gap) for gap in around)
        faults.extend(Refusal(78, f"{item} not verified") for item in unknown)
        if faults:
            return
        body = data["notes"].decode("utf-8")   # an announced record holds no reserve: the notes are the whole text
        failures = self.text_failures(body, tag)
        if failures:   # as publish: a text that the check refuses is not published, the announcement stays
            raise Refusal(13, f"{tag} is public, its release is not finished: " + "; ".join(failures))
        self.finish_public(tag, commit, public, body)

    def finish_public(self, tag, commit, public, body):
        """finish(), its failures told as those of a version that is public."""
        try:
            self.finish(tag, commit, public, body)
        except Exception as problem:   # the version is public: what remains is to finish it
            code, said = (problem.code, str(problem)) if isinstance(problem, Refusal) else \
                (15, f"sent; not finished: {type(problem).__name__}")
            if "run again to finish" not in said:
                said += ": run again to finish"
            raise Refusal(code, said, "sent") from None

    # --- The start by the last delivered ticket ---

    def statuses(self):
        return self.departure()["trigger"].get("statuses", STATUSES)

    def export(self):
        """(title of the current release or None, {number: ticket}), read from the ticket export of the project."""
        code, out, _ = run(self.departure()["trigger"]["read_command"], TICKET_SECONDS)
        unreadable = Refusal(78, "tickets not readable")
        if code != 0:
            raise unreadable
        try:
            data = read_json(out)
            issues = {}
            for item in data["issues"]:
                number, reopened, milestone = item["number"], item["reopened_at"], item["milestone"]
                if type(number) is not int or not (reopened is None or isinstance(reopened, str)):
                    raise unreadable
                issues[number] = dict(state=item["state"], status=item["status"], parent=item["parent"], reopened=reopened,
                                      release=milestone["title"] if milestone else None)
            current = next((release["title"] for release in data["releases"] if release.get("current")), None)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise unreadable from None
        if not (current is None or _text(current)):
            raise unreadable
        return current, issues

    def release_held(self, line, rows, mark=False):
        """Why the release of an announcement of trigger is no longer what was prepared; mark writes that it is not."""
        title = line.get("release")
        if title is None:
            return []
        if "trigger" not in self.departure():
            return [Refusal(78, "tickets not readable: no trigger in the laid settings")]
        started = None
        for row in rows:
            if row == line:
                break
            if row["kind"] == "started" and row["release"] == title:
                started = row
        if started is None:
            return [Refusal(78, "difference: the preparation of this announcement is unknown", "difference")]
        try:
            issues = self.export()[1]
        except Refusal as refusal:
            return [refusal]
        found = (moved_since(issues, title, started["tickets"], self.statuses())
                 + unfinished(release_tickets(issues, title), title, self.statuses()))
        if found and mark:
            self.incomplete(line["tag"], title)
        return [Refusal(78, reason, "difference") for reason in found]

    def incomplete(self, tag, title):
        """Written once: what was prepared before no longer counts."""
        if since_incomplete(self.departures()[0], title):
            self.add_departure(kind="incomplete", tag=tag, release=title)

    def upcoming_tag(self):
        try:
            return self.release_data()["tag"]
        except Refusal:
            return ""

    def trigger(self):
        """Prepare then announce a complete release. It never sends."""
        if "trigger" not in self.departure():
            raise Refusal(4, "the automatic start is not set (no departure.trigger in the settings)")
        self.network = NETWORK_SECONDS
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / TRIGGER_LOCK, "a", encoding="utf-8") as handle:
            try:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)   # its own lock: a preparation may last hours
                except BlockingIOError:
                    raise Refusal(78, "another trigger is running") from None
                return self.start_or_judge()
            except Refusal as refusal:
                self.journal("refused", code=refusal.code, reason=str(refusal))
                raise

    def start_or_judge(self):
        with self.sending() as alone:
            rows, damaged = self.departures()
            if damaged:
                raise Refusal(78, f"line {damaged[0]} of the announcements and stops cannot be read")
            if alone:
                self.tell_again(rows)
            rows = self.departures()[0]
            line = opened(rows)
            if line and self.waits_for_y():
                if not alone:
                    raise Refusal(78, "another sending is running")
                return self.judge_ready(line, rows)
        if line:
            self.journal("trigger", result=f"{line['tag']} is announced: nothing to do")
            return 0
        return self.start_release(rows)

    def judge_ready(self, line, rows):
        """End the announcement of a version that is published, stopped or no longer what was announced."""
        tag = line["tag"]
        state = self.public_state(tag)
        if state is None:
            raise Refusal(78, "public repository not verified: the announcement stays")
        if state[1]:
            if self.pending(tag):
                raise Refusal(78, f"{tag} is public, its release is not finished: run publish again")
            self.add_departure(kind="ended", tag=tag, reason="sent", reasons=[])
            self.journal("trigger", result=f"{tag} is published")
            return 0
        if stopped(rows, tag):
            return self.held(line, [Refusal(78, f"{tag} is stopped: a stop is recorded", "stop")])
        if line["copy"] != [self.script, self.laid]:
            return self.held(line, [Refusal(78, "difference: the frozen copy was laid again since the announcement", "difference")])
        faults = self.release_held(line, rows, mark=True)
        if any(fault.kind == "difference" for fault in faults):
            return self.held(line, [*faults, Refusal(78, f"{tag} is no longer ready", "difference")])
        if faults:
            raise faults[0]
        self.journal("trigger", result=f"{tag} is ready")
        return 0

    def not_ready(self, title, commit, reasons, again=False):
        """Write a failed preparation and tell it, once for the same reasons on the same release and commit."""
        known = any(row["kind"] == "not_ready" and (row["commit"], row["reasons"]) == (commit, reasons)
                    for row in since_incomplete(self.departures()[0], title))
        if again or not known:
            end = dict(tag=self.upcoming_tag(), date=now().isoformat(timespec="microseconds"))
            self.add_departure(kind="not_ready", release=title, commit=commit, reasons=reasons, **end)
            if self.reach(dict(end, commit=commit or None), reasons, "not_ready"):
                self.add_told(end)
        raise Refusal(78, "not ready: " + "; ".join(reasons))

    def start_release(self, rows):
        try:
            current, issues = self.export()
        except Refusal as refusal:
            return self.not_ready("", "", [str(refusal)])
        if since_incomplete(rows, ""):   # the tickets are readable again: a next failure is told again
            self.add_departure(kind="incomplete", tag="", release="")
        if current is None:
            raise Refusal(78, "no release is marked current")
        tag = self.upcoming_tag()
        sent = {row["tag"] for row in rows if row["kind"] == "ended" and row["reason"] == "sent"}
        if tag in sent or any(row["kind"] == "announced" and row.get("release") == current and row["tag"] in sent for row in rows):
            self.journal("trigger", result=f"release {current} is already sent")
            return 0
        statuses, tickets = self.statuses(), release_tickets(issues, current)
        if not tickets:
            raise Refusal(78, f"release {current} holds no ticket")
        faults = unfinished(tickets, current, statuses)
        if faults:
            self.incomplete(tag, current)
            raise Refusal(78, f"release {current} is not complete: " + "; ".join(faults))
        state = since_incomplete(rows, current)
        last = next((row for row in reversed(state) if row["kind"] == "started"), None)
        if last and moved_since(issues, current, last["tickets"], statuses):
            self.incomplete(tag, current)
            state = []
        commit = self.git(self.repo, "rev-parse", "--verify", "--quiet", LAST_PASS + "^{commit}")[1].strip()
        if not commit:
            return self.not_ready(current, "", ["no green pass is recorded"])
        if stopped(rows, tag):
            raise Refusal(78, f"{tag} is stopped: a stop is recorded")
        same = [row for row in state if row.get("commit") == commit]
        if any(row["kind"] in ("announced", "not_ready") for row in same):
            raise Refusal(78, f"{commit[:12]} is already prepared: nothing until a new green pass")
        started = next((row for row in reversed(same) if row["kind"] == "started"), None)
        if started is None:
            started = dict(kind="started", tag=tag or "-", release=current, commit=commit,
                           date=now().isoformat(timespec="microseconds"),
                           tickets={str(number): ticket["reopened"] for number, ticket in tickets.items()})
            self.add_departure(**started)
        return self.prepare_and_announce(current, commit, started)

    def prepare_and_announce(self, title, commit, started):
        # named after the line "started": the proofs of a former preparation never serve a new one
        stamp = re.sub(r"[^0-9T]", "", started["date"])
        audit, trial = self.records / f"audit-{commit}-{stamp}.md", self.records / f"trial-{commit}-{stamp}.json"
        if not all(commit.encode() in (contents(path) or b"") for path in (audit, trial)):
            program = self.departure()["trigger"]["prepare"]
            code = run(fill(program["command"], commit=commit, audit=audit, trial=trial), program["time_limit"])[0]
            if code is None:
                return self.not_ready(title, commit, ["preparation: the program is absent or exceeded its time limit"])
            if code != 0:
                return self.not_ready(title, commit, [f"preparation: the program ended with code {code}"])
        found = self.readiness(audit, trial)
        proofs = list(found["proofs"])
        if found["commit"] != commit:
            proofs.append(f"the last green pass {commit[:12]} is not the commit the dry run finds publishable")
        red = any(red_gap(gap) or red_check(gap) or gap.startswith("private folder") for gap in found["gaps"])
        passing = all(gap.startswith(("precondition not met", "refused variable")) or re.match(r"check .*: broken$", gap)
                      for gap in found["gaps"])
        if proofs or red or (not found["unknown"] and not passing):
            return self.not_ready(title, commit, found["reasons"] + proofs[len(found["proofs"]):])
        if found["reasons"]:   # an obstacle that passes: nothing is written, the next run tries again
            raise Refusal(78, "not announced: " + "; ".join(found["reasons"]))
        issues = self.export()[1]   # read again just before the announcement
        moved = (moved_since(issues, title, started["tickets"], self.statuses())
                 + unfinished(release_tickets(issues, title), title, self.statuses()))
        if moved:
            try:
                self.not_ready(title, commit, moved, again=True)
            finally:
                self.incomplete(found["release"]["tag"], title)
        self.make_announcement(found, release=title)
        return 0


def frozen(home):
    """Refuse unless the laid folder is exactly what fingerprints.tsv says, the journal aside."""
    differs = Refusal(12, "the frozen copy differs from its fingerprint")
    try:
        text = (home / FINGERPRINTS).read_text(encoding="utf-8")
        listed = dict(line.split("\t") for line in text.split("\n")[:-1])
        if text != "".join(f"{name}\t{digest}\n" for name, digest in sorted(listed.items())):
            raise differs
        present = {path.name for path in home.iterdir()} - {JOURNAL, FINGERPRINTS}
        if present != set(listed) or not {SCRIPT, SETTINGS} <= present:
            raise differs
        for name, digest in listed.items():
            path = home / name
            if path.is_symlink() or sha(path.read_bytes()) != digest:
                raise differs
    except (OSError, ValueError):
        raise differs from None


def main(argv):
    try:
        command, args = (argv[0], argv[1:]) if argv else (None, [])
        if (command not in ("record", "note", "dry-run", "publish", "announce", "stop", "depart", "trigger")
                or (command in ("dry-run", "publish", "depart", "trigger") and args) or (command == "stop" and len(args) != 1)):
            raise Refusal(2, USAGE)
        if command == "publish" and "CLAUDECODE" in os.environ:
            raise Refusal(3, "publishing is the author's gesture: refused in a session")
        if command == "depart" and "CLAUDECODE" in os.environ:
            raise Refusal(3, "the scheduled departure is refused in a session")
        if command == "depart" and sys.stdin is not None and sys.stdin.isatty():
            raise Refusal(3, "depart is for the scheduled task only: by hand, use publish")
        if command == "trigger" and "CLAUDECODE" in os.environ:
            raise Refusal(3, "the automatic start is refused in a session")
        if command == "trigger" and sys.stdin is not None and sys.stdin.isatty():
            raise Refusal(3, "trigger is for the scheduled task only")
        home = Path(__file__).resolve().parent
        frozen(home)
        release = Release(home, parse_settings((home / SETTINGS).read_text(encoding="utf-8")))
        if command == "record":
            release.record(args)
        elif command == "note":
            release.note(args)
        elif command == "dry-run":
            return release.dry_run()
        elif command == "announce":
            release.announce(args)
        elif command == "stop":
            release.stop(args[0])
        elif command == "depart":
            return release.depart()
        elif command == "trigger":
            return release.trigger()
        else:
            try:
                with release.sending() as alone:
                    if not alone:
                        raise Refusal(78, "another sending is running")
                    return release.publish()
            except Refusal as refusal:
                release.journal("refused", code=refusal.code, reason=str(refusal))
                raise
        return 0
    except Refusal as refusal:
        print(f"publish_release: {refusal}")
        return refusal.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
