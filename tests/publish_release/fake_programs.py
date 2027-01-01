"""Stand-ins of the programs a publication calls: git, github, build, check, ready. Copied under each name beside world.json.

Every call is added to calls.jsonl. git is the real one on throwaway repositories; world.json says when a program misbehaves, and
its "hooks" do something right after the nth call of a command (kill the caller, add a line to a file). The git calls of the
rehearsal are counted apart: a hook aims at them only with "rehearsal": true. No network.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[0]).resolve().parent
REAL_GIT = shutil.which("git", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
KINDS = ("identifier", "name", "book-text", "context-text", "overlay-text", "library-file", "product-version", "forbidden-project",
         "secret", "local-file")
STRANGER = {"GIT_AUTHOR_NAME": "Stranger", "GIT_AUTHOR_EMAIL": "stranger@example.invalid",
            "GIT_COMMITTER_NAME": "Stranger", "GIT_COMMITTER_EMAIL": "stranger@example.invalid"}


def world():
    return json.loads((ROOT / "world.json").read_text(encoding="utf-8"))


def save(state):
    (ROOT / "world.json").write_text(json.dumps(state), encoding="utf-8")


def calls():
    path = ROOT / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def git(argv):
    folder, index = os.getcwd(), 0
    while index < len(argv) and argv[index].startswith("-"):
        if argv[index] == "-C":
            folder = argv[index + 1]
        index += 2 if argv[index] in ("-c", "-C") else 1
    command, state = argv[index], world()
    public = Path(folder).resolve() == Path(state["public_copy"])
    env = dict(os.environ)
    if public and command == state.get("stranger"):
        env.update(STRANGER)

    def run():
        if command == "ls-remote" and unanswered(state, public, argv[index + 1:]):
            print("fatal: the remote end hung up unexpectedly", file=sys.stderr)
            return 128
        if command == "push" and public and state.get("push") == "moved":
            move(state["public_remote"])
        real = "--dry-run" not in argv
        dry = None if real or command != "push" else "public" if "--atomic" in argv else "private"   # from the throwaway copies too
        if dry and dry == state.get("dry_lost"):   # the connection is lost before the guard starts
            print("fatal: the remote end hung up unexpectedly", file=sys.stderr)
            return 1
        if dry and dry == state.get("hang_dry"):
            time.sleep(30)
        def leave():   # a process of another session keeps the output open
            left = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import time; time.sleep(30)"], start_new_session=True)
            (ROOT / "left.pid").write_text(str(left.pid), encoding="utf-8")
        if command == state.get("leave_behind"):   # then no answer
            leave()
            time.sleep(30)
        if public and command == state.get("end_behind") and real:   # git ends at once, without an answer
            leave()
            return 1
        if public and command == state.get("hang") and real:
            time.sleep(30)
        silent = state.get("hang_private") if command == "push" and not public and real else None
        if silent == "before":   # nothing received, and never an answer
            time.sleep(30)
        code = subprocess.run([REAL_GIT, *argv], env=env).returncode
        if public and command == state.get("succeed_behind") and real:   # done, git ends at once
            leave()
        if silent == "after" or (public and command == state.get("hang_after") and real):   # received, answer never sent
            time.sleep(30)
        if command == "push" and public and state.get("push") == "lost answer":
            print("fatal: the remote end hung up unexpectedly", file=sys.stderr)
            return 1
        return code
    return command, public, run


def unanswered(state, public, asked):
    """World key "unanswered": the guard whose rehearsal loses its own reading of a remote, every other reading answers.

    private: the reading of the one private label (remote and ref, from the private repository).
    public: the first reading from the public copy that follows that one."""
    which, label = state.get("unanswered"), not public and len(asked) == 2
    if which == "private":
        return label
    if which != "public" or not (label or (public and state.get("armed"))):
        return False
    save({**world(), "armed": label})
    return not label


def move(remote):
    """Somebody else publishes a commit just before the push."""
    def out(*args):
        return subprocess.run([REAL_GIT, "-C", remote, *args], env={**os.environ, **STRANGER}, capture_output=True, check=True,
                              encoding="utf-8").stdout.strip()
    other = out("commit-tree", out("rev-parse", "main^{tree}"), "-p", out("rev-parse", "main"), "-m", "elsewhere")
    out("update-ref", "refs/heads/main", other)


def in_rehearsal(argv):
    """True for a git call of the rehearsal: a dry push, or any call in one of its throwaway folders."""
    if "--dry-run" in argv:
        return True
    if "-C" not in argv:
        return False
    folder = Path(argv[argv.index("-C") + 1]).resolve()
    return folder.name in ("copy", "repository") and folder.parent != ROOT.parent


def github(argv):
    command = " ".join(argv[:2])

    def run():
        state, tag = world(), argv[2]
        mode = state.get("github")
        if mode == "down":
            print("error connecting to the service", file=sys.stderr)
            return 1
        if command == "release view":
            if tag not in state["releases"]:
                print("release not found", file=sys.stderr)
                return 1
            print(json.dumps({"tagName": tag, "isDraft": False, **state["releases"][tag]}))
            return 0
        if command == "release create":
            if mode == "create fails":
                print("HTTP 500", file=sys.stderr)
                return 1
            if mode != "release vanishes":
                body = Path(argv[argv.index("--notes-file") + 1]).read_text(encoding="utf-8")
                state["releases"][tag] = {"name": argv[argv.index("--title") + 1], "body": body}
                if mode == "draft":
                    state["releases"][tag]["isDraft"] = True
                save(state)
            return 0
        print("unknown fake command", file=sys.stderr)
        return 1
    return command, True, run


def build(argv):
    """<repository> <commit> <output>: the files named by published.txt of that commit, a prefix or a path per line."""
    def run():
        repository, commit, output = argv
        mode = world().get("build")
        if mode == "fails":
            return 1

        def read(*args):
            return subprocess.run([REAL_GIT, "-C", repository, *args], capture_output=True, check=True).stdout
        published = tuple(read("show", f"{commit}:published.txt").decode().split())
        for line in read("ls-tree", "-r", commit).decode().splitlines():
            head, path = line.split("\t")
            if path.startswith(published):
                target = Path(output) / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(read("show", f"{commit}:{path}"))
                target.chmod(0o755 if head.startswith("100755") else 0o644)
        if mode == "byte":
            with open(Path(output) / "README.md", "ab") as sink:
                sink.write(b" ")
        elif mode == "old version":
            (Path(output) / "VERSION").write_text("2.0.2\n", encoding="utf-8")
        elif mode == "extra file":
            (Path(output) / "extra.md").write_text("extra\n")
        elif mode == "missing file":
            (Path(output) / "README.md").unlink()
        elif mode == "git folder":   # packed bytes that hold a listed name by chance
            (Path(output) / ".git").mkdir()
            (Path(output) / ".git/pack").write_text("Listedperson\n", encoding="utf-8")
        elif mode == "right":
            (Path(output) / "README.md").chmod(0o755)
        return 0
    return "build", False, run


def check(argv):
    """<folder>: .git left aside unless "every file"; 0 clean (always when "blind"), 7 a finding, 8 could not run, 5 a code the settings do not know. It prints the value, on purpose."""
    def run():
        mode, names = world().get("check"), ROOT / "names.txt"
        if mode == "blind":
            return 0
        if mode == "unknown code":
            return 5
        if mode == "slow":
            import time
            time.sleep(60)
        if not names.exists():
            print("names list absent", file=sys.stderr)
            return 8
        listed, code = names.read_text(encoding="utf-8").split(), 0
        for path in sorted(p for p in Path(argv[0]).rglob("*") if p.is_file() and (mode == "every file" or ".git" not in p.parts)):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                found = re.search("PLANTED-(" + "|".join(KINDS) + ")-VALUE", line)
                hits = [(found[1], found[0])] if found else []
                hits += [("name", name) for name in listed if name in line]
                for kind, value in hits:
                    print(f"{kind}: {path.relative_to(argv[0])}, line {number}: {value}")
                    print(value, file=sys.stderr)
                    code = 7
        return code
    return "check", False, run


def ready(argv):
    return "ready", False, lambda: world().get("ready", 0)


def after(program, command, rank, rehearsal):
    for hook in world().get("hooks", []):
        if (hook["program"], hook["command"], hook["nth"], hook.get("rehearsal", False)) != (program, command, rank, rehearsal):
            continue
        if hook["do"] == "kill":
            os.kill(os.getppid(), signal.SIGKILL)
        elif hook["do"] == "run":   # something changes outside while the tool works
            subprocess.run(hook["argv"], check=True, capture_output=True)
        elif hook["do"] == "commit":   # somebody else commits in that folder
            (Path(hook["folder"]) / hook["name"]).write_text("elsewhere\n", encoding="utf-8")
            for args in (("add", hook["name"]), ("commit", "--quiet", "-m", "elsewhere")):
                subprocess.run([REAL_GIT, "-C", hook["folder"], *args], env={**os.environ, **STRANGER}, check=True)
        else:
            with open(hook["file"], "a", encoding="utf-8") as sink:
                sink.write(hook["text"])


if __name__ == "__main__":
    name = Path(sys.argv[0]).name
    label, on_public, action = {"git": git, "github": github, "build": build, "check": check, "ready": ready}[name](sys.argv[1:])
    rehearsal = name == "git" and in_rehearsal(sys.argv[1:])   # nth counts the real calls and those of the rehearsal apart
    rank = 1 + sum(1 for call in calls() if (call["program"], call["command"], call["rehearsal"]) == (name, label, rehearsal))
    with open(ROOT / "calls.jsonl", "a", encoding="utf-8") as journal:
        journal.write(json.dumps({"program": name, "command": label, "public": on_public, "rehearsal": rehearsal,
                                  "argv": sys.argv[1:]}) + "\n")
    result = action()
    after(name, label, rank, rehearsal)
    sys.exit(result)
