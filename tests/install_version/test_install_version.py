"""tools/install_version.py on throwaway repositories.

    python3 -I -m unittest discover -s tests/install_version -q
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402

WORKSHOP = Path(__file__).resolve().parents[2]
SCRIPT = WORKSHOP / "tools" / "install_version.py"
USAGE = "install_version: usage: install_version.py <commit> --into <folder>"
REFUSED = "install_version: version refused: 40 hexadecimal characters expected"


def snapshot(root):
    return {
        str(p.relative_to(root)): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
        for p in sorted(root.rglob("*"))
    }


def git_environment():
    """No inherited GIT_ variable, which could point git to a real repository, and no configuration or hook of the user."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    return dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def make_writable(root):
    for folder, _, files in os.walk(root):
        for path in [folder] + [os.path.join(folder, f) for f in files]:
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o200)


class Installation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        # Cleanups run last in, first out: installed versions become writable before removal.
        self.addCleanup(make_writable, self.tmp)
        self.repo = self.tmp / "repo"
        self.into = self.tmp / "versions"
        (self.repo / "tools").mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.repo / "tools" / "install_version.py")
        # Throwaway content: these tests do not depend on the tool of the workshop.
        self.git("init", "--quiet")
        # Sorts first in the archive and is larger than one tar record.
        (self.repo / "a_large.bin").write_bytes(os.urandom(200_000))
        (self.repo / "tools" / "spec_drift.py").write_text("first\n", encoding="utf-8")
        self.commit = self.commit_all()

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, encoding="utf-8", env=git_environment(),
        ).stdout.strip()

    def commit_all(self):
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "state")
        return self.git("rev-parse", "HEAD")

    def start(self, *args, env=None, **options):
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(self.repo / "tools" / "install_version.py"), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=env, **options,
        )
        self.addCleanup(lambda: process.poll() is None and process.kill())
        return process

    def finish(self, process):
        out, err = process.communicate(timeout=60)
        self.assertEqual(err, "")
        return process.returncode, out.splitlines()

    def install(self, commit=None, into=None, env=None):
        return self.finish(self.start(commit or self.commit, "--into", str(into or self.into), env=env))

    def names(self):
        return sorted(p.name for p in self.into.iterdir()) if self.into.is_dir() else []

    def installed_line(self):
        return f"install_version : version installée : {self.commit}"

    def already_line(self):
        return f"install_version : version déjà installée : {self.commit}"

    def git_shim(self, on_archive):
        """An environment whose `git` runs the shell lines `on_archive` for `git archive`."""
        folder = self.tmp / "shim"
        folder.mkdir()
        shim = folder / "git"
        shim.write_text(
            "#!/bin/sh\n"
            f"REAL='{shutil.which('git')}'\n"
            f"HERE='{folder}'\n"
            'case " $* " in\n*" archive "*)\n' + on_archive + '\n;;\n*) exec "$REAL" "$@" ;;\nesac\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        return folder, dict(os.environ, PATH=f"{folder}{os.pathsep}{os.environ['PATH']}")

    def assert_executable_bit_is_compared(self, committed, archived):
        """The archive gives tools/spec_drift.py the same name and bytes, with another executable bit."""
        (self.repo / "tools" / "spec_drift.py").chmod(committed)
        # --allow-empty: with the committed mode 644 nothing changes.
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "mode")
        commit = self.git("rev-parse", "HEAD")
        folder, env = self.git_shim(f'"$REAL" "$@" | \'{sys.executable}\' -I "$HERE/mode.py"')
        (folder / "mode.py").write_text(
            "import sys, tarfile\n"
            "with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as source, "
            "tarfile.open(fileobj=sys.stdout.buffer, mode='w|') as copy:\n"
            "    for member in source:\n"
            "        if member.name == 'tools/spec_drift.py':\n"
            f"            member.mode = {archived}\n"
            "        copy.addfile(member, source.extractfile(member) if member.isfile() else None)\n",
            encoding="utf-8",
        )
        line = "install_version: installation impossible (content differs from the commit: tools/spec_drift.py)"
        self.assertEqual(self.install(commit, env=env), (3, [line]))
        self.assertEqual(self.names(), [])

    def test_lost_executable_bit_is_refused(self):
        self.assert_executable_bit_is_compared(0o755, 0o644)

    def test_gained_executable_bit_is_refused(self):
        self.assert_executable_bit_is_compared(0o644, 0o755)

    def test_attributes_of_the_machine_are_ignored(self):
        # The system attributes file cannot be written by a test: this git stands for a machine that has one,
        # and fails the archive unless it is told to ignore it.
        _, env = self.git_shim('[ "$GIT_ATTR_NOSYSTEM" = 1 ] || exit 7\nexec "$REAL" "$@"')
        env.pop("GIT_ATTR_NOSYSTEM", None)
        self.assertEqual(self.install(env=env), (0, [self.installed_line()]))

    def test_inherited_git_variables_do_not_reach_the_tests(self):
        other = self.tmp / "other"
        other.mkdir()
        subprocess.run(["git", "-C", str(other), "init", "--quiet"], check=True, env=git_environment())
        before = snapshot(other)
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git")}):
            (self.repo / "tools" / "spec_drift.py").write_text("second\n", encoding="utf-8")
            self.commit_all()
        self.assertEqual(snapshot(other), before)

    def test_installation(self):
        self.assertEqual(self.install(), (0, [self.installed_line()]))
        self.assertEqual((self.into / self.commit / "tools" / "spec_drift.py").read_text(encoding="utf-8"), "first\n")
        self.assertEqual(self.names(), [self.commit])

    def test_installed_version_is_not_writable(self):
        self.install()
        version = self.into / self.commit
        for path in [version, *version.rglob("*")]:
            self.assertEqual(path.stat().st_mode & 0o222, 0, path)

    def test_uncommitted_edit_is_not_installed(self):
        (self.repo / "tools" / "spec_drift.py").write_text("edited\n", encoding="utf-8")
        self.install()
        self.assertEqual((self.into / self.commit / "tools" / "spec_drift.py").read_text(encoding="utf-8"), "first\n")

    def test_replaced_objects_are_ignored(self):
        (self.repo / "tools" / "spec_drift.py").write_text("second\n", encoding="utf-8")
        second = self.commit_all()
        self.git("replace", self.commit, second)
        self.install()
        self.assertEqual((self.into / self.commit / "tools" / "spec_drift.py").read_text(encoding="utf-8"), "first\n")

    def test_short_or_symbolic_version_is_refused(self):
        self.git("tag", "v1")
        for given in ("main", "v1", self.commit[:9], self.commit.upper(), self.commit + "\n"):
            with self.subTest(given=given):
                self.assertEqual(self.install(given), (2, [REFUSED]))
        self.assertFalse(self.into.exists())

    def test_link_in_the_commit_is_refused(self):
        (self.repo / "outside").symlink_to(self.tmp)
        commit = self.commit_all()
        line = "install_version: installation impossible (archive entry refused: outside)"
        self.assertEqual(self.install(commit), (3, [line]))
        self.assertEqual(self.names(), [])

    def test_unknown_commit(self):
        unknown = "0" * 40
        self.assertEqual(self.install(unknown), (3, [f"install_version: unknown commit: {unknown}"]))
        self.assertFalse(self.into.exists())

    def test_tree_identifier_is_not_a_commit(self):
        tree = self.git("rev-parse", "HEAD^{tree}")
        self.assertEqual(self.install(tree), (3, [f"install_version: unknown commit: {tree}"]))

    def test_usage(self):
        for args in ((), (self.commit,), (self.commit, "--into"), (self.commit, str(self.into))):
            with self.subTest(args=args):
                self.assertEqual(self.finish(self.start(*args)), (2, [USAGE]))

    def test_version_already_installed(self):
        self.install()
        before = snapshot(self.into)
        self.assertEqual(self.install(), (0, [self.already_line()]))
        self.assertEqual(snapshot(self.into), before)

    def test_link_in_place_of_a_version_is_refused(self):
        self.into.mkdir()
        (self.into / self.commit).symlink_to(self.repo)
        self.assertEqual(self.install(), (3, ["install_version: installation impossible (the version is a link)"]))

    def test_second_version_beside_the_first(self):
        self.install()
        first = snapshot(self.into / self.commit)
        (self.repo / "tools" / "spec_drift.py").write_text("second\n", encoding="utf-8")
        second = self.commit_all()
        self.assertEqual(self.install(second)[0], 0)
        self.assertEqual(self.names(), sorted([self.commit, second]))
        self.assertEqual(snapshot(self.into / self.commit), first)

    def test_interrupted_installation(self):
        folder, env = self.git_shim('"$REAL" "$@" | head -c 20000\n: > "$HERE/stopped"\nexec sleep 30')
        process = self.start(self.commit, "--into", str(self.into), env=env, start_new_session=True)
        limit = time.monotonic() + 30
        while not ((folder / "stopped").exists() and list(self.into.glob(".*/a_large.bin"))):
            self.assertLess(time.monotonic(), limit, "the extraction never started")
            time.sleep(0.05)
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate(timeout=60)
        self.assertNotIn(self.commit, self.names())
        self.assertEqual(self.install(), (0, [self.installed_line()]))
        self.assertEqual(self.names(), [self.commit])
        self.assertEqual((self.into / self.commit / "a_large.bin").stat().st_size, 200_000)

    def test_partial_folder_of_a_running_process_is_kept(self):
        partial = self.into / f".{self.commit}.partial-{os.getpid()}"
        partial.mkdir(parents=True)
        self.assertEqual(self.install()[0], 0)
        self.assertTrue(partial.is_dir())

    def test_link_named_as_a_partial_folder_is_not_followed(self):
        self.install()
        first = snapshot(self.into / self.commit)
        (self.repo / "tools" / "spec_drift.py").write_text("second\n", encoding="utf-8")
        second = self.commit_all()
        ended = subprocess.Popen([sys.executable, "-I", "-c", ""])
        ended.wait()
        link = self.into / f".{second}.partial-{ended.pid}"
        link.symlink_to(self.into / self.commit)
        self.assertEqual(self.install(second)[0], 0)
        self.assertEqual(snapshot(self.into / self.commit), first)
        self.assertTrue(link.is_symlink())

    def test_partial_folder_with_an_impossible_number_is_kept(self):
        partials = [self.into / f".{self.commit}.partial-{suffix}" for suffix in ("9" * 30, "²")]
        for partial in partials:
            partial.mkdir(parents=True)
        self.assertEqual(self.install(), (0, [self.installed_line()]))
        for partial in partials:
            self.assertTrue(partial.is_dir())

    def test_two_installations_at_once(self):
        # Both processes reach the extraction before either one continues.
        wait = (
            ': > "$HERE/arrived.$$"\nn=0\n'
            'while [ "$(ls "$HERE" | grep -c arrived)" -lt 2 ]; do\n'
            '[ $n -lt 600 ] || exit 1; n=$((n+1)); sleep 0.05\ndone\nexec "$REAL" "$@"'
        )
        _, env = self.git_shim(wait)
        processes = [self.start(self.commit, "--into", str(self.into), env=env) for _ in range(2)]
        results = [self.finish(p) for p in processes]
        self.assertEqual(sorted(results), sorted([(0, [self.installed_line()]), (0, [self.already_line()])]))
        self.assertEqual(self.names(), [self.commit])
        self.assertEqual((self.into / self.commit / "a_large.bin").stat().st_size, 200_000)

    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_versions_folder_not_writable(self):
        self.into.mkdir()
        self.into.chmod(0o500)
        code, lines = self.install()
        self.assertEqual(code, 3)
        self.assertTrue(lines[-1].startswith("install_version: installation impossible ("), lines)
        self.assertEqual(self.names(), [])

    def test_suite_run_from_the_version(self):
        shutil.copyfile(WORKSHOP / "tools" / "spec_drift.py", self.repo / "tools" / "spec_drift.py")
        copy_tracked(WORKSHOP / "tests" / "spec_drift", self.repo / "tests" / "spec_drift")
        commit = self.commit_all()
        self.install(commit)
        version = self.into / commit
        before = snapshot(version)
        run = subprocess.run(
            [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests/spec_drift", "-q"],
            cwd=version, capture_output=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(snapshot(version), before)


if __name__ == "__main__":
    unittest.main()
