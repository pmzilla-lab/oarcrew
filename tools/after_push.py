#!/usr/bin/env python3
"""The common end of a successful push: tell the tickets, then remove the worktree of the pushed branch.

    python3 -I tools/after_push.py push --branch <branch> --tip <commit>
    python3 -I tools/after_push.py main-commit
    python3 -I tools/after_push.py done --branch <branch> --ticket <key> --from <commit> --to <commit>
                                          [--gesture-left [--gesture-file <file>]]
    python3 -I tools/after_push.py ready --ticket <key> --step <step file>
    python3 -I tools/after_push.py worktrees [--remove]

Settings, section `after_push` of the `workshop.json` at the root of the tree that holds the tool: `main_ref` (the reference a successful
push moves, such as refs/remotes/origin/main). The tickets are moved by tools/ticket_life.py, beside this file, with its section
`ticket_life`: without that section, or without one of its two commands, one line says so and no ticket is written.

`push` sends exactly `--tip` (a full commit of `--branch`) to the remote branch that `main_ref` names, never forced; a `main_ref` that
names no branch of a declared remote pushes nothing. It returns 1 when nothing was pushed.
A push is the author's own gesture: inside a session (`CLAUDECODE` set) `push` pushes nothing and returns 1.
`main-commit` prints the commit of `main_ref`: read before the push, it is the `--from` of `done`.
`done` does nothing when `--to` (by default the tip of the branch) is not in `main_ref`. A failed step writes one warning line, the next step
still runs, and the exit code stays 0: the code of the push is never changed. A push closes no ticket: the green pass does. The worktree
stays while a ticket of its branch has code left; before a removal, the tag `<archive_tag_prefix><branch>` is set on the tip, and the local
branch goes with the worktree. `--gesture-left` puts `--ticket` in waiting, as `ready` does: both are gestures of the user.
`--gesture-file` gives the text of that gesture; without it, or when the file is empty or unreadable (one warning), a general text is written.
With `ticket_life.suites_command`, the full suites then run in a throwaway worktree on the pushed commit; code 0 is a green pass, code 75 says
that another run is going on and that no suite was started, any other code is red.
`ready` refuses a step file that does not declare `BR` and a full `TIP` (no review could be checked), or whose `TICKET` differs from
`--ticket`; then it runs tools/simulation_geste.py on it and puts the ticket in waiting only when it is green (else the simulation's code).
A gesture that the log cannot record gives one line and code 0, as every event of a ticket does: 1 is kept for a simulation that could not run.
`worktrees` lists each linked worktree with what would happen to it; only `--remove` removes.

A worktree is removed only when it is on a branch other than the one of `main_ref`, its tip is in `main_ref` and it has no change, tracked or
not, and its branch has a commit made on it, as its reflog says (a new worktree, or one only brought up to date, stays). A file hidden from
`git status` (assume-unchanged, skip-worktree) or a folder Git cannot read keeps it too. A worktree that holds another worktree, or a file ignored by Git other than the regenerable ones (`__pycache__/*.pyc`), is kept: the
removal would delete it. The removal is `git worktree remove`, never forced: a locked worktree stays. Everything read from the tree that holds
the tool is read before the first removal, since that tree may be the one removed.
Exit codes: 0 done (warnings included); 1 `push`, `main-commit`, `worktrees` or `ready` could not do its work; 2 usage. Standard library only.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTION = "after_push"
TICKETS = "ticket_life"
TIMEOUT = 120
OTHER_RUN = 75   # the project's suites: another run is going on, nothing was started
# A key is typed as the last argument of the project's command: never an option, never a space.
TICKET_KEY = re.compile(r"[A-Za-z0-9#][A-Za-z0-9_.#-]*")
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
REMOTES = "refs/remotes/"
# Reflog subjects that mean a commit was made on the branch; a creation, a reset or a fast-forward is not one.
OWN_WORK = ("commit", "cherry-pick", "revert", "am")
GIT_REDIRECTIONS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")


class Failed(Exception):
    """A step that could not be done; the text is the warning."""


def warn(text):
    print(f"after push: warning: {text}")


def say(text):
    print(f"after push: {text}")


def git_environment():
    return {name: value for name, value in os.environ.items() if name not in GIT_REDIRECTIONS}


def git(folder, *args, silent=False):
    """(code, output) of a Git command; with `silent`, anything Git says on its error output is a failure too."""
    env = git_environment()
    env["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        # surrogateescape: a file name that is not UTF-8 is still listed, and still keeps its worktree.
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, errors="surrogateescape", env=env,
                                timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    if silent and result.returncode == 0 and result.stderr.strip():
        return 1, ""
    return result.returncode, result.stdout


def load(name):
    """A module of the same folder: python3 -I does not add that folder to the path."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module   # a dataclass looks its module up there
    spec.loader.exec_module(module)
    return module


def setting(key, kind):
    try:
        value = load("workshop_settings").read(ROOT, SECTION, key, kind)
    except Exception:   # a missing reader or a refused setting: the step is not done
        raise Failed(f"setting {SECTION}.{key} missing or unreadable") from None
    if not value:
        raise Failed(f"setting {SECTION}.{key} is empty")
    return value


def worktrees(folder=ROOT):
    """The entries of `git worktree list`, the main one first: {"path", "head", "branch" (None when detached)}."""
    code, output = git(folder, "worktree", "list", "--porcelain", "-z")
    if code != 0:
        raise Failed("unreadable list of worktrees")
    entries = []
    for field in output.split("\0"):
        if field.startswith("worktree "):
            entries.append({"path": field[len("worktree "):], "head": None, "branch": None})
        elif field.startswith("HEAD ") and entries:
            entries[-1]["head"] = field[len("HEAD "):]
        elif field.startswith("branch ") and entries:
            entries[-1]["branch"] = field[len("branch "):].removeprefix("refs/heads/")
    if not entries:
        raise Failed("unreadable list of worktrees")
    return entries


def contains(folder, main_ref, commit):
    """True only when Git, run in `folder`, proves that `commit` is in `main_ref`."""
    return git(folder, "merge-base", "--is-ancestor", commit, main_ref)[0] == 0


def regenerable(path):
    """True when the ignored `path` holds nothing but Python's compiled files, which Python writes again."""
    def unreadable(error):
        raise error

    if path.is_symlink():
        return False
    try:
        if not path.is_dir():
            found = [path]
        else:   # os.walk would pass over a folder it cannot read: the error is raised instead
            found = [Path(folder) / name for folder, folders, files in os.walk(path, onerror=unreadable)
                     for name in [*files, *(name for name in folders if os.path.islink(os.path.join(folder, name)))]]
    except OSError:
        return False
    return all(item.suffix == ".pyc" and item.parent.name == "__pycache__" and not item.is_symlink() for item in found)


def has_own_commit(folder, branch):
    """True when the reflog of the branch shows a commit made on it; no reflog proves nothing."""
    code, output = git(folder, "log", "--walk-reflogs", "--format=%gs", f"refs/heads/{branch}", "--")
    return code == 0 and any(line.split(":")[0].split(" ")[0] in OWN_WORK for line in output.splitlines())


def kept_reason(entry, entries, main_ref, unpushed=False):
    """Why this linked worktree stays, or None when it can be removed. `entries` is every worktree, the main one first.

    `unpushed`: commits that main lacks do not keep it (a ticket set aside or dropped, whose archive tag keeps them).
    """
    branch = entry["branch"]
    if branch is None:
        return "detached head"
    if main_ref.endswith("/" + branch):
        return "main branch"
    if not os.path.isdir(entry["path"]):
        return "folder missing"
    inside = os.path.join(entry["path"], "")
    if any(other["path"].startswith(inside) for other in entries):
        return "nested worktree"
    code, output = git(entry["path"], "status", "--porcelain", "-z", "--untracked-files=all", "--ignored", silent=True)
    if code != 0:
        return "unreadable state"
    fields = [field for field in output.split("\0") if field]
    if any(not field.startswith("!! ") for field in fields):
        return "uncommitted changes"
    if not all(regenerable(Path(entry["path"]) / field[3:]) for field in fields):
        return "files ignored by Git"
    code, output = git(entry["path"], "ls-files", "-v", "-z")
    if code != 0:
        return "unreadable state"
    if any(field[0] == "S" or field[0].islower() for field in output.split("\0") if field):   # `git status` does not show their changes
        return "files hidden from git status"
    if unpushed:
        return None
    if not contains(entries[0]["path"], main_ref, f"refs/heads/{branch}"):
        return f"commits missing from {main_ref}"
    if not has_own_commit(entries[0]["path"], branch):
        return "no commit of the branch's own"
    return None


def remove(main_folder, path):
    if git(main_folder, "worktree", "remove", path)[0] != 0:
        raise Failed("worktree removal refused by Git")


def branch_tip(main_folder, name):
    """The commit of a full reference, or None."""
    code, output = git(main_folder, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    return output.strip() if code == 0 else None


def tag_refusal(main_folder, prefix, branch):
    """Why the archive tag cannot be set on the tip of the branch, or None."""
    tag = f"refs/tags/{prefix}{branch}"
    if git(main_folder, "check-ref-format", tag)[0] != 0:
        return f"archive tag {prefix}{branch} is not a valid name"
    if branch_tip(main_folder, tag) not in (None, branch_tip(main_folder, f"refs/heads/{branch}")):
        return f"archive tag {prefix}{branch} is on another commit"
    return None


def archive_and_remove(main_folder, entry, prefix, command=None):
    """Tag the tip, remove the worktree (by the command of the project, if any), then the local branch. The caller has checked `kept_reason`."""
    branch = entry["branch"]
    refusal = tag_refusal(main_folder, prefix, branch)
    if refusal:
        raise Failed(refusal)
    tip, tag = branch_tip(main_folder, f"refs/heads/{branch}"), f"refs/tags/{prefix}{branch}"
    if tip is None or (branch_tip(main_folder, tag) is None and git(main_folder, "update-ref", tag, tip, "")[0] != 0):
        raise Failed(f"archive tag {prefix}{branch} not set")
    if command:
        try:
            code = subprocess.run([*command, branch], cwd=main_folder, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL).returncode
        except (OSError, subprocess.SubprocessError):
            code = 1
        if code != 0 or os.path.isdir(entry["path"]):
            raise Failed("worktree not removed by the command of the project")
    else:
        remove(main_folder, entry["path"])
    # The tag holds the tip: a branch that moved since, or that Git refuses to delete, stays.
    if branch_tip(main_folder, f"refs/heads/{branch}") == tip and git(main_folder, "branch", "-D", "--", branch)[0] != 0:
        warn(f"local branch {branch} not deleted")


def remove_branch_worktree(entries, branch, main_ref, prefix, command=None, left=None):
    """`left` is the reason that the tickets give to keep the worktree, None when nothing is left."""
    main_folder = entries[0]["path"]
    found = [entry for entry in entries[1:] if entry["branch"] == branch]
    if not found:
        say(f"no linked worktree for {branch}")
        return
    for entry in found:
        reason = kept_reason(entry, entries, main_ref) or left
        if reason:
            raise Failed(f"worktree kept ({reason}): {entry['path']}")
        archive_and_remove(main_folder, entry, prefix, command)
        say(f"worktree removed: {entry['path']}")


def ticket_tool():
    """(module, life, judged) of ticket_life.py: `life` is None when no ticket can be written, `judged` False when a refused setting hides
    whether code is left. Without the section, a project keeps the removal it had: its commits are on main."""
    try:
        if not load("workshop_settings").keys(ROOT, TICKETS):
            print(f"ticket: setting {TICKETS} missing, no ticket written", flush=True)
            return None, None, True
        module = load(TICKETS)
    except Exception:   # a missing file or unreadable settings: the end of the push goes on
        warn(f"tools/{TICKETS}.py or the settings not readable: no ticket written")
        return None, None, False
    try:
        return module, module.Life(), True
    except (module.Stop, module.NotRead) as stop:
        module.say(str(stop))
        return module, None, isinstance(stop, module.SettingMissing)


def archive_prefix():
    """The prefix of the archive tags, read apart: it holds even when no ticket can be written."""
    try:
        return load("workshop_settings").read_optional(ROOT, TICKETS, "archive_tag_prefix", str, "") or "archive/"
    except Exception:
        return "archive/"


def run_suites(module, life, main_folder, commit):
    """The full suites of the project on the pushed commit; all green, they are the green pass."""
    with tempfile.TemporaryDirectory(prefix="after-push-") as folder:
        tree = os.path.join(folder, "suites")
        if git(main_folder, "worktree", "add", "--quiet", "--detach", tree, commit)[0] != 0:
            raise Failed("suites not started: no worktree on the pushed commit")
        try:
            sys.stdout.flush()
            code = subprocess.run(life.suites_command, cwd=tree, env=git_environment(), stdin=subprocess.DEVNULL).returncode
        except OSError:
            raise Failed(f"suites not started: command {TICKETS}.suites_command not found") from None
        finally:   # forced: this worktree is the tool's own, and holds only what the suites wrote
            git(main_folder, "worktree", "remove", "--force", tree)
    if code == OTHER_RUN:
        module.say("suites not started (another run is going on)")
    elif code != 0:
        module.say(f"suites red (code {code}), no ticket delivered")
    else:
        life.forget()
        module.guarded(life.passed, commit)


def destination(main_ref):
    """(remote, branch) that `main_ref` names: the longest declared remote that it starts with."""
    code, output = git(ROOT, "remote")
    if code == 0:
        for remote in sorted(output.splitlines(), key=len, reverse=True):
            if main_ref.startswith(f"{REMOTES}{remote}/"):
                return remote, main_ref[len(REMOTES) + len(remote) + 1:]
    raise Failed(f"setting {SECTION}.main_ref: {main_ref} does not name a branch of a remote")


def cmd_push(args):
    try:
        if "CLAUDECODE" in os.environ:   # set in a session, whatever its value
            raise Failed("refused: no session pushes, the push is a gesture of the author (docs/process/orchestration.md; rule B1 of docs/process/rules.md)")
        remote, branch = destination(setting("main_ref", str))
        if not contains(ROOT, f"refs/heads/{args.branch}", args.tip):
            raise Failed(f"{args.tip} is not a commit of {args.branch}")
        sys.stdout.flush()
        try:   # not captured and not bounded: the person who launched the step sees Git and answers it
            code = subprocess.run(["git", "-C", str(ROOT), "push", remote, f"{args.tip}:refs/heads/{branch}"], env=git_environment()).returncode
        except OSError:
            code = 1
        if code != 0:
            raise Failed(f"push refused or not made to {remote} {branch}")
    except Failed as error:
        warn(error)
        return 1
    return 0


def step_values(path):
    """The literal values of BR, TIP and TICKET that the step file assigns at the start of a line, the last one winning."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise Failed("unreadable step file") from None
    return dict(re.findall(r"""^(BR|TIP|TICKET)=["']?([^"'\n$`]*)["']?[ \t]*$""", text, re.M))


def gesture_text(path, branch):
    """What the user still has to do, from a file: a text never comes from the command line. The gesture is recorded even without its text."""
    if path:
        try:
            text = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            text = ""
        if text.strip():
            return text
        warn("gesture file empty or unreadable: general text written on the ticket")
    return f"gesture left after the push of {branch}"


def cmd_done(args):
    try:
        main_ref = setting("main_ref", str)
        end = args.end or branch_tip(ROOT, f"refs/heads/{args.branch}")
        if end is None or not contains(ROOT, main_ref, end):
            raise Failed(f"{args.branch} missing from {main_ref}: push not proved, nothing is done")
        entries = worktrees()
    except Failed as error:
        warn(error)
        return 0
    main_folder = entries[0]["path"]   # outlives the removal, unlike the folder the tool may have been run from
    # Read before the removal: the settings and the modules may live in the worktree that is removed.
    prefix = archive_prefix()
    module, life, judged = ticket_tool()
    left = None if judged else "work left not judged"
    if life:
        keys = None
        if FULL_COMMIT.fullmatch(args.start or ""):
            _, keys = module.guarded(life.pushed, args.branch, args.start, end)
        else:
            warn("start of the push unknown: no ticket judged")
        left = "work left not judged" if keys is None else f"work left on {', '.join(keys)}" if keys else None
        if args.gesture_left:
            text = gesture_text(args.gesture_file, args.branch)
            module.guarded(lambda: life.ask(life.key(args.ticket), text))
    try:
        remove_branch_worktree(entries, args.branch, main_ref, prefix, life and life.remove_command, left)
    except Failed as error:
        warn(error)
    if life and life.suites_command:
        try:
            run_suites(module, life, main_folder, end)
        except Failed as error:
            warn(error)
    return 0


def cmd_main_commit(args):
    try:
        main_ref = setting("main_ref", str)
        commit = branch_tip(ROOT, main_ref)
        if commit is None:
            raise Failed(f"reference {main_ref} not found")
    except Failed as error:
        warn(error)
        return 1
    print(commit)
    return 0


def cmd_ready(args):
    simulation = Path(__file__).resolve().parent / "simulation_geste.py"
    try:
        values = step_values(args.step)
        if not values.get("BR") or not FULL_COMMIT.fullmatch(values.get("TIP", "")):
            raise Failed(f"BR and TIP expected in the step file, review cannot be checked: ticket {args.ticket} unchanged")
        if values.get("TICKET") != args.ticket:
            raise Failed(f"TICKET of the step file missing or different from {args.ticket}: nothing is changed")
        code = subprocess.run([sys.executable, "-I", str(simulation), args.step], stdin=subprocess.DEVNULL).returncode
        if code != 0:
            warn(f"simulation not green: ticket {args.ticket} unchanged")
            return code
        sys.stdout.flush()
        module, life, _ = ticket_tool()
        if life:   # the name of the file alone: its folder may hold the name of a person
            module.guarded(lambda: life.ask(life.key(args.ticket), f"launch the push file {Path(args.step).name}"))
    except (Failed, OSError) as error:
        warn(error)
        return 1
    return 0


def cmd_worktrees(args):
    try:
        main_ref = setting("main_ref", str)
        if git(ROOT, "rev-parse", "--verify", "--quiet", f"{main_ref}^{{commit}}")[0] != 0:
            raise Failed(f"reference {main_ref} not found")
        entries = worktrees()
    except Failed as error:
        warn(error)
        return 1
    for entry in entries[1:]:
        reason = kept_reason(entry, entries, main_ref)
        name = f"{entry['path']} ({entry['branch'] or 'detached'})"
        if reason:
            say(f"kept ({reason}): {name}")
        elif not args.remove:
            say(f"to remove: {name}")
        else:
            try:
                remove(entries[0]["path"], entry["path"])
                say(f"removed: {name}")
            except Failed as error:
                warn(f"{error}: {name}")
    return 0


def ticket_key(text):
    if not TICKET_KEY.fullmatch(text):
        raise argparse.ArgumentTypeError("ticket key refused")
    return text


def commit_id(text):
    if not FULL_COMMIT.fullmatch(text):
        raise argparse.ArgumentTypeError("full commit expected (40 characters)")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(prog="after_push.py", description="Common end of a successful push.")
    commands = parser.add_subparsers(dest="command", required=True)
    push = commands.add_parser("push", help="push the reviewed commit to the branch that main_ref names")
    push.add_argument("--branch", required=True)
    push.add_argument("--tip", required=True, type=commit_id)
    commands.add_parser("main-commit", help="print the commit of main_ref, to read before the push")
    done = commands.add_parser("done", help="after a successful push: tickets told, worktree removed when nothing is left in it")
    done.add_argument("--branch", required=True)
    done.add_argument("--ticket", required=True, type=ticket_key)
    done.add_argument("--from", dest="start", help="commit of main_ref before the push")
    done.add_argument("--to", dest="end", type=commit_id, help="pushed commit; by default the tip of the branch")
    done.add_argument("--gesture-left", action="store_true")
    done.add_argument("--gesture-file", help="with --gesture-left: file that holds the text of the gesture")
    ready = commands.add_parser("ready", help="ticket pending if the simulation of the step file is green")
    ready.add_argument("--ticket", required=True, type=ticket_key)
    ready.add_argument("--step", required=True)
    listing = commands.add_parser("worktrees", help="list the linked worktrees; --remove removes the merged and clean ones")
    listing.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv)
    return {"push": cmd_push, "main-commit": cmd_main_commit, "done": cmd_done, "ready": cmd_ready, "worktrees": cmd_worktrees}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
