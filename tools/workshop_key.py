#!/usr/bin/env python3
"""The author's step: create the one write key of the private repository of the publication command, and check it.

    python3 -I -B tools/workshop_key.py [--dry-run] --settings <settings.json> --other <address of another repository> [--known-hosts F]

The keys of the repository are listed first (names and rights): if one of them can write, nothing is created and the Keychain is not
opened. Otherwise one write key is created, attached to that repository alone, stored in the Keychain (given to `security` on its
standard input, never as an argument), then checked by push rehearsals: accepted on the repository, refused on the other one, which must first
be shown to be another repository of the same host. A key that
fails this check is withdrawn. The private part is never printed, and its file is removed, also when the run is interrupted (closed
terminal or kill, as with Ctrl-C). Refused inside a session.
Codes: 0 done (or dry run), 95 refused or failed.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import push_workshop as push  # noqa: E402

TITLE = "workshop-publication"
PROGRAMS = ("git", "security", "ssh", "ssh_agent", "ssh_add", "gh", "ssh_keygen")


class Refused(Exception):
    pass


def run(command, **options):
    source = {"stdin": subprocess.DEVNULL} if "input" not in options else {}
    return subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace",
                          env={"PATH": push.SAFE_PATH, "HOME": push.account_home(), "LANG": "en_US.UTF-8"}, **source, **options)


class Keys:
    """The deploy keys of the one repository, through the login of the account."""

    def __init__(self, gh, repository):
        self.gh, self.repository = gh, repository

    def call(self, *args):
        return run([self.gh, "repo", "deploy-key", *args, "--repo", self.repository])

    def listed(self):
        done = self.call("list", "--json", "id,title,readOnly")
        try:
            keys = json.loads(done.stdout.strip() or "[]")   # gh may answer nothing for a repository without keys
            if done.returncode != 0 or not all({"id", "title", "readOnly"} <= set(key) for key in keys):
                raise ValueError
        except (ValueError, TypeError):
            raise Refused("the keys of the repository cannot be read: nothing was created") from None
        return keys


ACCESS_REFUSED = ("denied", "Repository not found")


def rehearsal(key_run, folder, address):
    """A push rehearsal: nothing is ever changed on the remote."""
    return key_run.git(folder, "push", "--dry-run", "--no-follow-tags", address, "HEAD:refs/heads/key-rehearsal",
                       environment=key_run.network_environment())


def opens_only_its_repository(settings, work, known_hosts, other):
    """The key read back from the Keychain opens the repository of the settings, and not `other`."""
    key_run = push.Run(work, settings, work)
    key_run.known_hosts = known_hosts
    folder = work / "rehearsal"
    folder.mkdir()
    identity = ["-c", "user.name=key check", "-c", "user.email=key@example.invalid"]
    key_run.must(folder, "init", "--quiet", "--template=")
    key_run.must(folder, *identity, "commit", "--quiet", "--allow-empty", "-m", "rehearsal")
    try:
        key_run.load_key()
        if rehearsal(key_run, folder, settings["remote_url"]).returncode != 0:
            return False
        elsewhere = rehearsal(key_run, folder, other)   # only a refusal of access proves that the key does not open it
        said = (elsewhere.stdout or "") + (elsewhere.stderr or "")
        return elsewhere.returncode != 0 and any(word in said for word in ACCESS_REFUSED)
    finally:
        key_run.unload_key()


def store(settings, private):
    service = settings["keychain_service"]
    account = push.pwd.getpwuid(os.getuid()).pw_name
    encoded = base64.b64encode(private).decode()
    done = run([settings["programs"]["security"], "-i"],
               input=f'add-generic-password -U -a "{account}" -s "{service}" -w {encoded}\n')
    if done.returncode != 0:
        raise Refused("the key cannot be stored in the Keychain")


def check_other(gh, other, host, path):
    """A refusal on `other` proves something only if it is another repository of the same host that the login can see."""
    found = push.repository_of(other, ("ssh",))
    if found is None or found[0] != host or found[1].lower() == path.lower():
        raise Refused("--other must be the SSH address of another repository on the same host: nothing was created")
    if run([gh, "repo", "view", f"{found[0]}/{found[1]}", "--json", "name"]).returncode != 0:
        raise Refused("the repository of --other is not shown to exist: nothing was created")


def create(args):
    try:
        settings = json.loads(Path(args.settings).read_text(encoding="utf-8"))
        programs = {name: settings["programs"][name] for name in PROGRAMS}
        address, service = settings["remote_url"], settings["keychain_service"]
        host, path = push.repository_of(address, ("ssh",))
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("unreadable or incomplete settings") from None
    if not service or '"' in service or "\n" in service:
        raise Refused("unreadable or incomplete settings")
    check_other(programs["gh"], args.other, host, path)
    keys = Keys(programs["gh"], f"{host}/{path}")
    found = keys.listed()
    for key in found:
        print(f"workshop_key: key {key['title']}: {'read-only' if key['readOnly'] else 'read-write'}")
    writers = [key["title"] for key in found if not key["readOnly"]]
    if writers:
        raise Refused(f"a key can already write ({', '.join(writers)}): nothing was created")
    if args.dry_run:
        print(f"workshop_key: dry run: would create the write key {TITLE}, store it and check it; nothing was done")
        return
    with tempfile.TemporaryDirectory(prefix="key-") as temporary:
        work = Path(temporary).resolve()
        target = work / "key"
        if run([programs["ssh_keygen"], "-q", "-t", "ed25519", "-N", "", "-C", TITLE, "-f", str(target)]).returncode != 0:
            raise Refused("the key cannot be generated")
        private = target.read_bytes()
        target.unlink()
        good = added = False
        try:
            added = keys.call("add", f"{target}.pub", "--title", TITLE, "--allow-write").returncode == 0
            if added:
                store(settings, private)
                known_hosts = Path(args.known_hosts).resolve() if args.known_hosts else None
                good = opens_only_its_repository(settings, work, known_hosts, args.other)
        finally:
            if not good:   # even after a failed "add": the service may have created the key and lost its answer
                withdraw(keys, {key["id"] for key in found})
    if not added:
        raise Refused("the service answered the creation with an error")
    if not good:
        raise Refused("the key does not open the repository and it alone: do not activate the publication command")
    print("workshop_key: key created, stored and checked")


STOPPING = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)


def withdraw(keys, before):
    """Remove the key this run has just added, then say what the service shows. Nothing interrupts it."""
    for name in STOPPING:
        signal.signal(name, signal.SIG_IGN)
    def added():
        return [str(key["id"]) for key in keys.listed() if key["id"] not in before and key["title"] == TITLE]

    try:
        found = added()
        for number in found:
            keys.call("delete", number)
        left = added()
    except Refused:
        found = left = None
    if left == []:
        print("workshop_key: the new key was withdrawn and is seen gone" if found else "workshop_key: no new key is on the repository")
        return
    repository = keys.repository
    print(f"workshop_key: the new key {TITLE} may still be on the repository with write access; remove it by hand:")
    for number in left or ["<id>"]:
        print(f"    gh repo deploy-key delete {number} --repo {repository}")
    if left is None:
        print(f"    the id is given by: gh repo deploy-key list --repo {repository}")


def interrupt(signum, frame):
    """A closed terminal or a kill goes the way of Ctrl-C, so the withdrawal and the clean-up run; a repeat must not cut them."""
    for name in STOPPING:
        signal.signal(name, signal.SIG_IGN)
    raise KeyboardInterrupt


def main(argv):
    parser = argparse.ArgumentParser(prog="workshop_key.py")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--settings", required=True)
    parser.add_argument("--other", required=True, help="address of another repository, which the key must not open")
    parser.add_argument("--known-hosts")
    args = parser.parse_args(argv)
    for name in STOPPING:
        signal.signal(name, interrupt)
    try:
        if "CLAUDECODE" in os.environ:
            raise Refused("this step is run by the author, outside a session")
        create(args)
    except Refused as refused:
        print(f"workshop_key: {refused}")
        return 95
    except KeyboardInterrupt:
        print("workshop_key: interrupted")
        return 95
    except push.Stop as stop:
        print(f"workshop_key: {stop.cause}")
        return 95
    except (OSError, ValueError) as error:
        print(f"workshop_key: failed ({type(error).__name__})")
        return 95
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
