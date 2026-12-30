#!/usr/bin/env python3
"""Publish one proven commit: record of the pass, publication registry, candidate, dry run and sending.

    python3 -I -B <copy>/publish_release.py record --results <json> --edition <folder>
    python3 -I -B <copy>/publish_release.py note audit --commit C --scope tree edition history git-metadata --edition <folder>
    python3 -I -B <copy>/publish_release.py note review --from S --to T [--file F] [--defect N]
    python3 -I -B <copy>/publish_release.py note defect --number N --point 1|2|3 --commit C
    python3 -I -B <copy>/publish_release.py note fix --number N --commit C
    python3 -I -B <copy>/publish_release.py dry-run | publish

It runs from the frozen copy that release_install.py lays: settings.json, fingerprints.tsv and journal.tsv stand beside it. Every value
of the project comes from the settings. Standard library only; programs are called directly, never through a shell. Codes: 0 done,
2 usage, 3 session, 4 unreadable settings, 12 differs from what is proven, 13 a check is not green or cannot run, 15 sending
incomplete, 16 sent but the public reading fails, 17 no "y", 78 not ready yet.
"""
import os
import sys

if __name__ == "__main__" and not sys.flags.isolated:   # a file planted beside the script must never be imported
    os.execv(sys.executable, [sys.executable, "-I", "-B", *sys.argv])

import datetime
import hashlib
import json
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

USAGE = "publish_release: usage: publish_release.py record|note|dry-run|publish (see the file header)"
SCOPE = ("tree", "edition", "history", "git-metadata")
STATES = ("green", "red", "broken")
SCRIPT, SETTINGS, FINGERPRINTS, JOURNAL = "publish_release.py", "settings.json", "fingerprints.tsv", "journal.tsv"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_HOUR = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
_GIT_REDIRECTS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG_COUNT",
                  "GIT_CONFIG_PARAMETERS")


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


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


def parse_settings(text):
    try:
        settings = read_json(text)
    except ValueError:
        raise Refusal(4, "unreadable settings") from None
    if not isinstance(settings, dict):
        raise Refusal(4, "unreadable settings")
    wrong = sorted(set(settings) ^ set(_SCHEMA)) or sorted(k for k, test in _SCHEMA.items() if not test(settings[k]))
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
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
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

    # --- git and journal ---

    def git(self, folder, *args, identity=None):
        return run([self.settings["programs"]["git"], "-C", str(folder), *args], identity=identity)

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
        try:
            lines = (self.home / JOURNAL).read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        for line in lines:
            try:
                _, kind, facts = line.split("\t", 2)
                facts = json.loads(facts)
            except ValueError:
                continue
            if kind == "start" and facts.get("tag") == tag:
                found = facts
            elif kind in ("done", "aborted") and facts.get("tag") == tag:
                found = None
        return found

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
        if record and fingerprint(files) != record["edition"]["sha256"]:
            yield 12, ["edition differs from the record"]
        for name in self.private(files):
            yield 13, [f"private folder in the edition: {name}"]
        failures = self.failures(folder) + (self.text_failures(body, tag) if body is not None else [])
        if failures:
            yield 13, failures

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

    def build(self, commit, folder):
        command = self.settings["build"]
        return run(fill(command["command"], commit=commit, output=folder), command["time_limit"])[0] == 0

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
            raise Refusal(12, "no record from this copy for this commit: run the dry run") from None
        if sha(content) not in hashes:
            raise Refusal(12, "record differs from the registry")
        if sha(content) != hashes[-1]:
            raise Refusal(12, "a newer record of this commit is in the registry: this one no longer counts")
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
            raise Refusal(12, "the pass journal does not hold the verdict of the record")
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

    def release_data(self):
        try:
            data = read_json(Path(self.settings["release_file"]).read_text(encoding="utf-8"))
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
        """The notes, the visible reserves added under the known limits."""
        added = ["- " + " ".join(r["text"].split()) for r in (record or {}).get("reserves", []) if r["visible"]]
        if not added:
            return notes
        heading, lines = self.settings["known_limits_heading"], notes.rstrip("\n").split("\n")
        if heading not in lines:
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

    def sent(self, intent, tag):
        """The public commit of an earlier sending, when it reached the public repository."""
        state = self.public_state(tag)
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

    def surroundings(self, tag, intent, sent):
        """(gaps, not verified) of everything that would prevent the sending."""
        settings, gaps, unknown = self.settings, [], []
        gaps += [f"refused variable present: {name}" for name in settings["refused_variables"] if name in os.environ]
        now = datetime.datetime.now().strftime("%H:%M")
        if not settings["hours"]["from"] <= now <= settings["hours"]["to"]:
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
        if (state and state[1]) or release == "present":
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
        ref = f"refs/tags/{tag}"
        private = self.remote(self.repo, settings["private_remote"], ref)
        if private is None:
            unknown.append("private repository")
        if not intent and (self.git(self.repo, "tag", "-l", tag)[1].strip() or private):
            gaps.append(f"private tag already present: {tag}")
        return gaps, unknown

    # --- Dry run ---

    def dry_run(self):
        """Everything publish does before and after its question, by the same code, except the sending; every gap in one pass."""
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
        around, unseen = self.surroundings(tag, intent, sent)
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
                            around, unseen = self.surroundings(tag, intent, None)
                            add(around, gaps)
                            add(unseen, unknown)
                            self.rehearse(folder, files, commit, tag, release["notes"], raw and sha(raw), intent, gaps, unknown)
                    except Refusal as refusal:
                        add([str(refusal)], gaps)
        for item in unknown:
            print(f"not verified: {item}")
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
        gaps = []
        if sent:
            commit = intent["commit"]
            record = self.proven(commit, self.lines())
        else:
            commit, record, gaps = self.candidate(renew=False)
        try:
            raw = Path(release["notes"]).read_bytes()
            notes = raw.decode("utf-8")
        except (OSError, ValueError):
            raw, notes = None, None
            gaps.append(f"notes missing or unreadable: {release['notes']}")
        around, unknown = self.surroundings(tag, intent, sent)
        gaps += around + [f"{item} not verified" for item in unknown]
        if gaps:
            raise Refusal(78, f"not publishable: {plural(len(gaps), 'gap')}: " + "; ".join(gaps))
        reserves = [" ".join(r["text"].split()) for r in record["reserves"]]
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
        body = self.body(notes, record)
        if sent:
            failures = self.text_failures(body, tag)
            if failures:
                raise Refusal(13, "; ".join(failures))
        else:
            sent = self.send(commit, record, tag, release["notes"], sha(raw), body, intent)
        return self.finish(tag, commit, sent, body)

    def send(self, commit, record, tag, notes_path, notes_hash, body, intent):
        with tempfile.TemporaryDirectory() as folder:
            if not self.build(commit, folder):
                raise Refusal(13, "edition build broken")
            files = edition_files(folder)
            for code, messages in self.edition_faults(folder, files, record, body, tag):
                raise Refusal(code, "; ".join(messages))
            # the world moved during the build: look again before the first write
            around, unknown = self.surroundings(tag, intent, None)
            around += [f"{item} not verified" for item in unknown]
            if around:
                raise Refusal(78, "not publishable after the build: " + "; ".join(around))
            if intent:
                self.undo(intent)
            base = self.out(self.copy, "rev-parse", "HEAD")
            facts = {"tag": tag, "commit": commit, "base": base, "files": {name: value[0] for name, value in files.items()}}
            self.journal("start", **facts)   # before the first write: a cut is then recognised
            try:
                ref = f"refs/tags/{tag}"
                public, public_label, private_label = self.assemble(folder, files, commit, tag, notes_path, notes_hash,
                                                                    self.candidate_still)
                self.out(self.repo, "push", self.settings["private_remote"], f"{private_label}:{ref}")
                code, _, _ = self.git(self.copy, "push", "--atomic", "origin", f"{public}:refs/heads/{self.settings['public_branch']}",
                                      f"{public_label}:{ref}")
            except (Refusal, OSError) as problem:
                self.undo(facts)
                self.journal("aborted", tag=tag)
                raise problem if isinstance(problem, Refusal) else Refusal(15, "sending interrupted before it was done")
        if code != 0:
            state = self.public_state(tag)
            if state is None or state[1] == public:
                raise Refusal(15, "sending response lost: run again to finish")
            self.undo(facts)
            self.journal("aborted", tag=tag)
            raise Refusal(15, "sending refused by the public repository: nothing is public")
        return public

    def assemble(self, folder, files, commit, tag, notes_path, notes_hash, still):
        """Everything between the build and the push, for the sending and the dry run alike."""
        public = self.prepare(folder, files, commit, tag)
        still(commit)
        if notes_hash and sha(Path(notes_path).read_bytes()) != notes_hash:
            raise Refusal(12, "notes changed after the question")
        return (public, *self.verified(public, folder, files, commit, tag))

    def rehearse(self, folder, files, commit, tag, notes_path, notes_hash, intent, gaps, unknown):
        """assemble() and both pushes, dry, on throwaway copies of the public copy and of the private repository."""
        what, guard = "preparation of the public commit", "pre-push guard and push rights"
        if not self.identity() or not (Path(self.copy) / ".git").is_dir():
            unknown.extend((what, guard))
            return

        def still(one):
            try:
                self.candidate_still(one)
            except Refusal as refusal:
                if not gaps:   # else already listed, gap by gap
                    gaps.append(str(refusal))
        with tempfile.TemporaryDirectory() as scratch:
            stage = Release(self.home, self.settings)
            stage.copy, stage.repo = str(Path(scratch).resolve() / "copy"), str(Path(scratch).resolve() / "repository")
            try:
                shutil.copytree(self.copy, stage.copy, symlinks=True)
                if stage.out(stage.copy, "rev-parse", "--show-toplevel") != stage.copy:
                    unknown.extend((what, guard))   # a copy that works elsewhere: never write through it
                    return
                stage.out(self.repo, "clone", "--quiet", "--bare", "--shared", self.repo, stage.repo)
                self.lend_settings(stage)
                if intent:
                    stage.unwind(intent)
                if stage.git(stage.copy, "tag", "-l", tag)[1].strip():
                    stage.out(stage.copy, "tag", "-d", tag)
                label = stage.git(stage.repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")[1].strip()
                if label and (not intent or label == intent["commit"]):   # as undo(): a label of somebody else stays
                    stage.out(stage.repo, "tag", "-d", tag)
                labels = stage.assemble(folder, files, commit, tag, notes_path, notes_hash, still)
                self.dry_send(stage, *labels, tag, intent, gaps, unknown)
            except (Refusal, OSError) as problem:
                gaps.append(str(problem) if isinstance(problem, Refusal) else f"{what} impossible")
                unknown.append(guard)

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
        """The two pushes of send() with --dry-run: the pre-push guards and the rights play, nothing is sent."""
        ref, private = f"refs/tags/{tag}", self.settings["private_remote"]
        found = self.remote(self.repo, private, ref)
        if found is None or (found and not intent):
            unknown.append("pre-push guard of the private repository")
        else:
            force = "+" if found else ""   # publish first removes the label its interrupted sending left
            if self.git(self.repo, f"--git-dir={stage.repo}", f"--work-tree={self.repo}", "push", "--dry-run", private,
                        f"{force}{private_label}:{ref}")[0] != 0:
                gaps.append("git push failed")
        state = self.public_state(tag)
        if not state or state[1]:
            unknown.append("pre-push guard of the public repository")
        elif stage.git(stage.copy, "push", "--dry-run", "--atomic", "origin",
                       f"{public}:refs/heads/{self.settings['public_branch']}", f"{public_label}:{ref}")[0] != 0:
            gaps.append("sending refused by the public repository: nothing is public")

    def prepare(self, folder, files, commit, tag):
        """The public commit and both labels, identity checked."""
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
        self.out(self.repo, "tag", "-a", tag, "-m", message, commit, identity=identity)
        signature = f"{identity['name']} <{identity['email']}>"
        people = self.out(self.copy, "log", "-1", "--format=%an <%ae>%n%cn <%ce>").split("\n")
        for where in (self.copy, self.repo):
            label = self.out(where, "cat-file", "tag", f"refs/tags/{tag}")
            people += [line[7:].rsplit(" ", 2)[0] for line in label.split("\n") if line.startswith("tagger ")][:1] or [""]
        if set(people) != {signature}:
            raise Refusal(13, "an author or a signer is not the public identity of the settings")
        if edition_files(copy) != files or self.out(self.copy, "status", "--porcelain"):
            raise Refusal(12, "the public copy differs from the edition")
        return self.out(self.copy, "rev-parse", "HEAD")

    def verified(self, public, folder, files, commit, tag):
        """What is about to leave, read from the Git objects themselves: (public label, private label), else a refusal."""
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
        for where, target in ((self.copy, public), (self.repo, commit)):
            label = self.out(where, "rev-parse", ref)
            head, _, message = self.out(where, "cat-file", "tag", label).partition("\n\n")
            fields = dict(line.split(" ", 1) for line in head.split("\n"))
            if fields.get("object") != target or message.strip() != self.message("tag_message", tag).strip():
                raise Refusal(12, "a tag to send differs from what is checked")
            people.append(fields.get("tagger", "").rsplit(" ", 2)[0])
            labels.append(label)
        if people != [signature] * 4:
            raise Refusal(13, "an author or a signer is not the public identity of the settings")
        return labels

    def candidate_still(self, commit):
        """Registry, record and hours read again just before the sending."""
        lines = self.lines()
        found = self.gaps(commit, lines, self.proven(commit, lines))
        now = datetime.datetime.now().strftime("%H:%M")
        if not self.settings["hours"]["from"] <= now <= self.settings["hours"]["to"]:
            found.append("hours: sending is no longer allowed")
        if found:
            raise Refusal(78, "not publishable: " + "; ".join(found))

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
        label = self.git(self.repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")[1].strip()
        if label == facts["commit"]:
            # the local label goes only once the remote one is known to be gone: else the sending stays open
            private = self.settings["private_remote"]
            remote = self.remote(self.repo, private, ref)
            if remote:
                self.out(self.repo, "push", private, ":" + ref)
                remote = self.remote(self.repo, private, ref)
            if remote != {}:
                raise Refusal(15, "remote private tag not removed: run again when the private repository answers")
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
        if command not in ("record", "note", "dry-run", "publish") or (command in ("dry-run", "publish") and args):
            raise Refusal(2, USAGE)
        if command == "publish" and "CLAUDECODE" in os.environ:
            raise Refusal(3, "publishing is the author's gesture: refused in a session")
        home = Path(__file__).resolve().parent
        frozen(home)
        release = Release(home, parse_settings((home / SETTINGS).read_text(encoding="utf-8")))
        if command == "record":
            release.record(args)
        elif command == "note":
            release.note(args)
        elif command == "dry-run":
            return release.dry_run()
        else:
            try:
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
