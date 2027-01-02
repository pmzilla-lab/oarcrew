"""Fake git, security, ssh-agent, ssh-add and control scan of the push tests: each records its call in calls.jsonl.

Also fake gh (releases and deploy keys, kept in world.json) and fake ssh-keygen.

The fake git forwards to the real git everything but the network: a remote address is looked up in world.json, and `push` is never
forwarded. The remote is a local bare repository that the fake moves itself, by fetch and update-ref.
"""
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REAL_GIT = shutil.which("git", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
FAKE_KEY = b"-----BEGIN FAKE KEY-----\nINVENTEDKEYBODY0123456789\n-----END FAKE KEY-----\n"


def world():
    return json.loads((ROOT / "world.json").read_text(encoding="utf-8"))


def note(**call):
    with open(ROOT / "calls.jsonl", "a", encoding="utf-8") as sink:
        sink.write(json.dumps(call) + "\n")


def git(argv):
    state = world()
    index = 0
    while argv[index] in ("-c", "-C"):
        index += 2
    command, rest = argv[index], argv[index + 1:]
    hooks = [argv[i + 1].split("=", 1)[1] for i in range(0, index, 2) if argv[i + 1].startswith("core.hooksPath=")]
    addresses = [part for part in rest if part in state["remotes"]]
    note(program="git", command=command, argv=argv, address=addresses[0] if addresses else None,
         agent="GIT_SSH_COMMAND" in os.environ, token="GH_TOKEN" in os.environ or "GITHUB_TOKEN" in os.environ, ssh=os.environ.get("GIT_SSH_COMMAND"), home=os.environ.get("HOME"))
    if command == "push":
        return push(state, argv, rest, hooks[-1] if hooks else os.devnull)
    if addresses:
        entry = state["remotes"][addresses[0]]
        if entry["folder"] is None:
            print(entry["error"], file=sys.stderr)
            return 128
        argv = [entry["folder"] if part == addresses[0] else part for part in argv]
    return subprocess.run([REAL_GIT, *argv]).returncode


def alive_agents():
    path = ROOT / "calls.jsonl"   # absent while no fake has been called
    calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    found = []
    for call in calls:
        if call["program"] == "ssh-agent":
            try:
                os.kill(call["pid"], 0)
                found.append(call["pid"])
            except ProcessLookupError:
                pass
    return found


def save(state):
    (ROOT / "world.json").write_text(json.dumps(state), encoding="utf-8")


def rehearse(state, address):
    """`git push --dry-run`: accepted for the addresses the key opens (world "writable"), nothing ever changes."""
    if state.get("rehearsal") == "hang":
        (ROOT / "hanging").touch()
        time.sleep(60)
    if address in state.get("writable", [address]):
        return 0
    if state.get("rehearsal") == "unreachable":   # the other address fails for another reason than a refusal
        print("ssh: Could not resolve hostname", file=sys.stderr)
        return 128
    print("git@host: Permission denied (publickey).", file=sys.stderr)
    return 128


def push_tag(state, copy, address, obj, reference):
    """A tag object is copied into the remote by hash, then named; a name that exists is never overwritten."""
    remote = state["remotes"][address]["folder"]
    known = subprocess.run([REAL_GIT, "-C", remote, "rev-parse", "--verify", "--quiet", reference], capture_output=True)
    if known.returncode == 0:
        return 1
    if state.get("tag_push") == "lie":   # success reported, nothing set
        return 0
    obj = subprocess.run([REAL_GIT, "-C", copy, "rev-parse", obj], capture_output=True, check=True).stdout.decode().strip()
    body = subprocess.run([REAL_GIT, "-C", copy, "cat-file", "tag", obj], capture_output=True, check=True).stdout
    subprocess.run([REAL_GIT, "-C", remote, "hash-object", "-t", "tag", "-w", "--stdin"], input=body, capture_output=True, check=True)
    subprocess.run([REAL_GIT, "-C", remote, "update-ref", reference, obj], check=True)
    return 0


def push(state, argv, rest, hooks):
    if "--dry-run" in rest or "-n" in rest:
        return rehearse(state, next(part for part in rest if part in state["remotes"]))
    if rest[-1].split(":")[-1].startswith("refs/tags/"):
        source, reference = rest[-1].split(":") if ":" in rest[-1] else (rest[-1], rest[-1])
        return push_tag(state, argv[argv.index("-C") + 1], rest[-2], source, reference)
    behaviour = state["push"]
    address, refspec = rest[-2], rest[-1]
    commit = refspec.split(":")[0]
    copy = argv[argv.index("-C") + 1]
    remote = state["remotes"][address]["folder"]
    if subprocess.run([os.path.join(hooks, "pre-push")], cwd=copy, stdin=subprocess.DEVNULL).returncode != 0:
        print("pre-push : refus", file=sys.stderr)
        return 1
    if behaviour in ("sent then lost", "lost"):
        if behaviour == "sent then lost":
            subprocess.run([REAL_GIT, "-C", remote, "fetch", "--quiet", copy, commit], check=True)
            subprocess.run([REAL_GIT, "-C", remote, "update-ref", "refs/heads/main", commit], check=True)
        state["remotes"][address] = {"folder": None, "error": "connection lost"}
        (ROOT / "world.json").write_text(json.dumps(state), encoding="utf-8")
        return 1
    if behaviour == "reject":
        print(f"remote: refused {address}", file=sys.stderr)
        return 1
    if behaviour == "lie":
        return 0
    if behaviour == "hang":
        (ROOT / "hanging").touch()
        time.sleep(60)
    subprocess.run([REAL_GIT, "-C", remote, "fetch", "--quiet", copy, commit], check=True)
    subprocess.run([REAL_GIT, "-C", remote, "update-ref", "refs/heads/main", commit], check=True)
    if behaviour == "then public":
        state["remotes"][state["anonymous"]]["folder"] = remote
        (ROOT / "world.json").write_text(json.dumps(state), encoding="utf-8")
    return 0


def security(argv):
    read_only = argv[:1] == ["find-generic-password"]
    received = "" if read_only else sys.stdin.read()
    note(program="security", argv=argv, stdin=received, home=os.environ.get("HOME"))
    if not read_only:
        return 0
    if world()["key"] == "absent":
        return 44
    sys.stdout.write(base64.b64encode(FAKE_KEY).decode() + "\n")
    return 0


def ssh_agent(argv):
    socket = argv[argv.index("-a") + 1]
    note(program="ssh-agent", pid=os.getpid(), socket=socket, argv=argv)
    if world().get("agent") == "dies":
        return 1
    Path(socket).touch()
    time.sleep(60)
    return 0


def ssh_add(argv):
    note(program="ssh-add", argv=argv, received=sys.stdin.buffer.read() == FAKE_KEY)
    return 0


def option(argv, *names):
    for name in names:
        if name in argv:
            return argv[argv.index(name) + 1]
    return None


def gh(argv):
    """`release view|create` and `repo deploy-key list|add|delete`. World "gh": "down" (every call), "no create" and "hang create" (release
    creation), "keys unreadable", "list down after add", "delete refused", "add lost" (deploy keys). A release is a draft when its "draft" is true."""
    state = world()
    behaviour = state.get("gh", "ok")
    note(program="gh", argv=argv, agent="SSH_AUTH_SOCK" in os.environ or "GIT_SSH_COMMAND" in os.environ,
         agent_alive=bool(alive_agents()))
    if behaviour == "down":
        print("HTTP 502: bad gateway", file=sys.stderr)
        return 1
    if argv[0] == "release":
        action, tag, releases = argv[1], argv[2], state.setdefault("releases", {})
        if action == "view":
            if tag not in releases:
                print("release not found", file=sys.stderr)
                return 1
            page = {"tagName": tag, "name": releases[tag]["title"], "body": releases[tag]["notes"],
                    "isDraft": releases[tag].get("draft", False)}
            print(json.dumps({field: page[field] for field in option(argv, "--json").split(",")}))   # only what is asked, as gh does
            return 0
        if action == "create":
            if behaviour == "hang create":
                (ROOT / "hanging").touch()
                time.sleep(60)
            remote = state["remotes"]["ssh://fake/private.git"]["folder"]
            listed = subprocess.run([REAL_GIT, "-C", remote, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"],
                                    capture_output=True)
            if behaviour == "no create" or tag in releases or ("--verify-tag" in argv and listed.returncode != 0):
                print("HTTP 403: refused", file=sys.stderr)
                return 1
            notes = option(argv, "--notes", "-n")
            if notes is None:
                source = option(argv, "--notes-file", "-F")
                notes = "" if source is None else sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
            releases[tag] = {"title": option(argv, "--title", "-t"), "notes": notes,
                             "repo": option(argv, "--repo", "-R"), "verified": "--verify-tag" in argv}
            save(state)
            return 0
    if argv[:2] == ["repo", "view"]:   # exists when world names a readable folder for owner/name
        wanted = [part.removesuffix(".git").split("/")[-2:] for part in argv[2:] if "/" in part]
        for address, entry in state["remotes"].items():
            if entry["folder"] is not None and wanted and address.removesuffix(".git").split("/")[-2:] == wanted[0]:
                print(json.dumps({"name": wanted[0][1]}))
                return 0
        print("GraphQL: Could not resolve to a Repository", file=sys.stderr)
        return 1
    if argv[:2] == ["repo", "deploy-key"]:
        action, keys = argv[2], state.setdefault("deploy_keys", [])
        if action == "list":
            if behaviour == "keys unreadable" or (behaviour == "list down after add" and state.get("added")):
                print("HTTP 404", file=sys.stderr)
                return 1
            if behaviour == "empty when none" and not keys:
                return 0
            print(json.dumps(keys) if "--json" in argv else "".join(
                f"{k['id']}\t{k['title']}\t{'read-only' if k['readOnly'] else 'read-write'}\n" for k in keys), end="")
            return 0
        if action == "add":
            public = sys.stdin.read() if argv[3] == "-" else Path(argv[3]).read_text(encoding="utf-8")
            keys.append({"id": 100 + len(keys), "title": option(argv, "--title", "-t"),
                         "readOnly": not ("--allow-write" in argv or "-w" in argv), "key": public.strip()})
            state["added"] = True
            save(state)
            if behaviour == "add lost":   # the service did it, the answer never came back
                print("connection lost", file=sys.stderr)
                return 1
            return 0
        if action == "delete":
            if behaviour == "slow delete":   # the caller is still waiting for the answer
                (ROOT / "deleting").touch()
                time.sleep(1)
            if behaviour == "delete refused":
                print("HTTP 403: refused", file=sys.stderr)
                return 1
            state["deploy_keys"] = [k for k in keys if str(k["id"]) != argv[3]]
            save(state)
            return 0
    print("unexpected gh call", file=sys.stderr)
    return 2


def ssh_keygen(argv):
    note(program="ssh-keygen", argv=argv)
    target = Path(option(argv, "-f"))
    target.write_bytes(FAKE_KEY)
    Path(f"{target}.pub").write_text("ssh-ed25519 AAAAINVENTEDPUBLIC invented\n", encoding="utf-8")
    if world().get("keygen") == "hang":   # the key files exist and the caller still waits
        (ROOT / "hanging").touch()
        time.sleep(60)
    return 0


def scan(argv):
    """Stand-in of the control tool: `<commit> --repo <folder> --json`, a line with FORBIDDENWORD is a finding."""
    commit, folder = argv[0], argv[2]

    def read(*args):
        return subprocess.run([REAL_GIT, "-C", folder, *args], capture_output=True, check=True).stdout

    agents = [json.loads(line) for line in (ROOT / "calls.jsonl").read_text().splitlines()]
    alive = []
    for call in agents:
        if call["program"] == "ssh-agent":
            try:
                os.kill(call["pid"], 0)
                alive.append(call["pid"])
            except ProcessLookupError:
                pass
    note(program="scan", agent="SSH_AUTH_SOCK" in os.environ, agent_alive=bool(alive), home=os.environ.get("HOME"))
    if world()["scan"] == "move":
        state = world()
        remote = state["remotes"]["ssh://fake/private.git"]["folder"]
        env = {**os.environ, "GIT_AUTHOR_NAME": "Author", "GIT_AUTHOR_EMAIL": "masked@example.invalid",
               "GIT_COMMITTER_NAME": "Author", "GIT_COMMITTER_EMAIL": "masked@example.invalid"}
        tree = subprocess.run([REAL_GIT, "-C", remote, "rev-parse", "main^{tree}"], capture_output=True, check=True).stdout.decode().strip()
        other = subprocess.run([REAL_GIT, "-C", remote, "commit-tree", tree, "-p", "main", "-m", "elsewhere"],
                               env=env, capture_output=True, check=True).stdout.decode().strip()
        subprocess.run([REAL_GIT, "-C", remote, "update-ref", "refs/heads/main", other], check=True)
    if world()["scan"] == "no list":
        print(json.dumps({"format": 1, "exit": 2, "error": "names_list_absent"}))
        return 2
    base = read("rev-parse", "refs/remotes/origin/main").decode().strip()
    findings, binary = [], []
    for sha in read("rev-list", f"{base}..{commit}").decode().split():
        for name in read("diff-tree", "-r", "--name-only", "--no-commit-id", "--diff-filter=AM", sha).decode().split():
            content = read("cat-file", "blob", f"{sha}:{name}")
            if b"\0" in content:
                binary.append({"commit": sha, "file": name, "reason": "binary"})
            elif b"FORBIDDENWORD" in content:
                findings.append({"kind": "secret", "commit": sha, "file": name})
    code = 1 if findings else 0
    print(json.dumps({"format": 1, "base": {"sha": base}, "tip": commit, "findings": findings, "warnings": [],
                      "not_examined": {"binary": len(binary), "size": 0, "files": binary}, "exit": code}))
    return code


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    name = Path(sys.argv[0]).name
    programs = {"git": git, "security": security, "ssh-agent": ssh_agent, "ssh-add": ssh_add, "scan": scan,
                "gh": gh, "ssh-keygen": ssh_keygen}
    sys.exit(programs[name](sys.argv[1:]))
