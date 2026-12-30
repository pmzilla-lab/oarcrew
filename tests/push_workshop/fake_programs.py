"""Fake git, security, ssh-agent, ssh-add and control scan of the push tests: each records its call in calls.jsonl.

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
         agent="GIT_SSH_COMMAND" in os.environ, ssh=os.environ.get("GIT_SSH_COMMAND"), home=os.environ.get("HOME"))
    if command == "push":
        return push(state, argv, rest, hooks[-1])
    if addresses:
        entry = state["remotes"][addresses[0]]
        if entry["folder"] is None:
            print(entry["error"], file=sys.stderr)
            return 128
        argv = [entry["folder"] if part == addresses[0] else part for part in argv]
    return subprocess.run([REAL_GIT, *argv]).returncode


def push(state, argv, rest, hooks):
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
    note(program="security", argv=argv, home=os.environ.get("HOME"))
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
    programs = {"git": git, "security": security, "ssh-agent": ssh_agent, "ssh-add": ssh_add, "scan": scan}
    sys.exit(programs[name](sys.argv[1:]))
