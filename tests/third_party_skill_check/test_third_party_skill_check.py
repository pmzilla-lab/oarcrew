"""tools/third_party_skill_check.py: a third-party skill compared with the file tree of its upstream commit, both ways.

Every repository and every skill here is invented in a temporary folder; no network.

    python3 -I -B -m unittest discover -s tests/third_party_skill_check -q
"""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "third_party_skill_check.py"
PREFIX = "third-party skill check: "
SKILL = "skills/demo"
UPSTREAM = {
    "LICENSE": b"licence text\n",
    "README.md": b"about the repository\n",
    "bench/run.sh": b"#!/bin/sh\necho bench\n",
    SKILL + "/SKILL.md": b"read the two files\n",
    SKILL + "/notes/method.md": b"the method\n",
}
INSTALLED = {
    "LICENSE": UPSTREAM["LICENSE"],
    "SKILL.md": UPSTREAM[SKILL + "/SKILL.md"],
    "notes/method.md": UPSTREAM[SKILL + "/notes/method.md"],
}
SET_ASIDE = ("README.md", "bench/run.sh")


def git_environment():
    kept = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    return dict(kept, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")


def git(folder, *args):
    command = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.autocrlf=false",
               "-c", "core.hooksPath=" + os.devnull, "-C", str(folder), *args]
    return subprocess.run(command, check=True, capture_output=True, env=git_environment()).stdout


def lay(folder, files):
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def snapshot(folder):
    return {str(path.relative_to(folder)): (path.lstat().st_mtime_ns, path.lstat().st_size) for path in folder.rglob("*")}


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()

    def quarantine(self, files=None, set_aside=SET_ASIDE, executable=()):
        """A finished quarantine of an invented upstream commit, its tree listing written by git."""
        files = dict(UPSTREAM if files is None else files)
        upstream = self.tmp / "upstream"
        lay(upstream, files)
        for name in executable:
            (upstream / name).chmod(0o755)
        git(upstream, "init", "-q")
        git(upstream, "add", "-f", "-A")
        git(upstream, "commit", "-q", "-m", "upstream")
        self.folder = self.tmp / "quarantine"
        shutil.copytree(upstream, self.folder / "files", symlinks=True, ignore=shutil.ignore_patterns(".git"))
        (self.folder / "upstream-tree.txt").write_bytes(git(upstream, "ls-tree", "-r", "HEAD"))
        self.record_sums()
        self.list_set_aside(set_aside)
        return self.folder

    def record_sums(self):
        root = self.folder / "files"
        lines = ["%s  ./%s\n" % (hashlib.sha256(path.read_bytes()).hexdigest(), path.relative_to(root).as_posix())
                 for path in sorted(root.rglob("*")) if path.is_file() and not path.is_symlink()]
        (self.folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")

    def list_set_aside(self, names):
        (self.folder / "set-aside.tsv").write_text("".join(name + "\tnot installed\n" for name in names), encoding="utf-8")

    def installed(self, files=None):
        folder = self.tmp / "installed"
        folder.mkdir(exist_ok=True)
        lay(folder, INSTALLED if files is None else files)
        return folder

    def run_tool(self, *args):
        done = subprocess.run([sys.executable, "-I", "-B", str(TOOL), *map(str, args)], capture_output=True,
                              encoding="utf-8", errors="replace", cwd=self.tmp)
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout.splitlines()

    def check_quarantine(self):
        return self.run_tool("--quarantine", self.folder)

    def check_installed(self, folder, *options):
        return self.run_tool("--quarantine", self.folder, "--skill-path", SKILL, "--installed", folder, *options)

    def assert_ok(self, result, identical, aside):
        code, lines = result
        self.assertEqual((code, lines[0]), (0, PREFIX + "OK, %d files identical, %d set aside" % (identical, aside)), lines)

    def assert_refused(self, result, *gaps, counts=None):
        code, lines = result
        self.assertEqual(code, 1, lines)
        self.assertTrue(lines[0].startswith(PREFIX + "REFUSED, "), lines)
        self.assertEqual([line for line in lines[1:] if not line.startswith("executable: ")], list(gaps))
        if counts:
            self.assertEqual(lines[0], PREFIX + "REFUSED, %d missing, %d extra, %d different, %d unlisted" % counts)

    def assert_unusable(self, result, part):
        code, lines = result
        self.assertEqual(code, 2, lines)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith(PREFIX + "no usable reference ("), lines)
        self.assertIn(part, lines[0])


class Quarantine(Case):
    def test_identical_trees(self):
        self.quarantine()
        self.assert_ok(self.check_quarantine(), 5, 2)

    def test_file_missing_with_fingerprints_recomputed_on_what_remains(self):
        self.quarantine()
        (self.folder / "files" / SKILL / "notes/method.md").unlink()
        self.record_sums()
        self.assert_refused(self.check_quarantine(), "missing: skills/demo/notes/method.md", counts=(1, 0, 0, 0))

    def test_extra_file(self):
        self.quarantine()
        lay(self.folder / "files", {".hidden/added.md": b"x\n"})
        self.record_sums()
        self.assert_refused(self.check_quarantine(), "extra: .hidden/added.md", counts=(0, 1, 0, 0))

    def test_one_byte_changed(self):
        self.quarantine()
        (self.folder / "files" / "README.md").write_bytes(b"About the repository\n")
        self.record_sums()
        self.assert_refused(self.check_quarantine(), "different: README.md", counts=(0, 0, 1, 0))

    def test_recorded_fingerprint_differs(self):
        self.quarantine()
        sums = self.folder / "SHA256SUMS"
        lines = sums.read_text().splitlines()
        lines[0] = "0" * 64 + lines[0][64:]
        sums.write_text("\n".join(lines) + "\n")
        self.assert_refused(self.check_quarantine(), "different: LICENSE")

    def test_file_without_a_recorded_fingerprint(self):
        self.quarantine()
        sums = self.folder / "SHA256SUMS"
        sums.write_text("".join(sums.read_text().splitlines(keepends=True)[1:]))
        self.assert_refused(self.check_quarantine(), "different: LICENSE")

    def test_link_in_the_copy(self):
        self.quarantine()
        path = self.folder / "files" / "README.md"
        path.unlink()
        path.symlink_to("LICENSE")
        self.assert_refused(self.check_quarantine(), "different: README.md")

    def test_link_upstream(self):
        self.quarantine()
        with open(self.folder / "upstream-tree.txt", "a") as listing:
            listing.write("120000 blob %s\talias\n" % ("a" * 40))
        (self.folder / "files" / "alias").symlink_to("LICENSE")
        self.assert_refused(self.check_quarantine(), "different: alias")

    def test_submodule_upstream(self):
        self.quarantine()
        with open(self.folder / "upstream-tree.txt", "a") as listing:
            listing.write("160000 commit %s\tvendor\n" % ("b" * 40))
        self.assert_refused(self.check_quarantine(), "different: vendor")

    def test_special_file_is_never_opened(self):
        self.quarantine()
        os.mkfifo(self.folder / "files" / "pipe")
        self.assert_refused(self.check_quarantine(), "extra: pipe")

    def test_paths_that_differ_only_by_case(self):
        self.quarantine()
        listing = self.folder / "upstream-tree.txt"
        line = next(line for line in listing.read_text().splitlines() if line.endswith("\tREADME.md"))
        listing.write_text(listing.read_text() + line.replace("README.md", "readme.md") + "\n")
        self.assert_refused(self.check_quarantine(), "missing: readme.md", counts=(1, 0, 0, 0))

    def test_name_that_git_quotes(self):
        self.quarantine(files=dict(UPSTREAM, **{"tab\there \"x\".md": b"x\n"}))
        self.assertIn('"tab', (self.folder / "upstream-tree.txt").read_text())
        self.assert_ok(self.check_quarantine(), 6, 2)

    def test_a_name_cannot_forge_an_output_line(self):
        self.quarantine()
        lay(self.folder / "files", {"a\nthird-party skill check: OK": b"x"})
        self.assert_refused(self.check_quarantine(), "extra: a\\nthird-party skill check: OK")

    def test_executable_bit_is_information_only(self):
        self.quarantine(executable=("bench/run.sh",))
        (self.folder / "files" / "bench/run.sh").chmod(0o644)
        code, lines = self.check_quarantine()
        self.assertEqual((code, lines[1:]), (0, ["executable: bench/run.sh"]))

    def test_nothing_is_run_nor_written(self):
        marker = self.tmp / "trace"
        trap = ("#!/bin/sh\ntouch '%s'\n" % marker).encode()
        python_trap = ("open(%r, 'w')\n" % str(marker)).encode()
        self.quarantine(files=dict(UPSTREAM, **{SKILL + "/trap.sh": trap, "json.py": python_trap}),
                        executable=(SKILL + "/trap.sh",))
        before = snapshot(self.folder)
        self.assertEqual(self.check_quarantine()[0], 0)
        self.assertFalse(marker.exists())
        self.assertEqual(snapshot(self.folder), before)


class UnusableReference(Case):
    def test_tree_listing_absent_empty_or_malformed(self):
        self.quarantine()
        listing = self.folder / "upstream-tree.txt"
        for content in (None, b"", b"\n", b"not a tree line\n", b"100644 blob abc\tshort\n",
                        b"100644 blob %s\t../out\n" % (b"a" * 40)):
            with self.subTest(content=content):
                listing.unlink(missing_ok=True)
                if content is not None:
                    listing.write_bytes(content)
                self.assert_unusable(self.check_quarantine(), "upstream-tree.txt")

    def test_tree_listing_that_names_a_path_twice(self):
        self.quarantine()
        listing = self.folder / "upstream-tree.txt"
        listing.write_text(listing.read_text() * 2)
        self.assert_unusable(self.check_quarantine(), "upstream-tree.txt")

    def test_fingerprints_absent_or_empty(self):
        self.quarantine()
        (self.folder / "SHA256SUMS").write_text("")
        self.assert_unusable(self.check_quarantine(), "SHA256SUMS")
        (self.folder / "SHA256SUMS").unlink()
        self.assert_unusable(self.check_quarantine(), "SHA256SUMS")

    def test_set_aside_list_absent_or_wrong(self):
        self.quarantine()
        path = self.folder / "set-aside.tsv"
        for content in (None, "README.md\n", "README.md\t \n", "README.md\ta\nREADME.md\tb\n", "nowhere.md\ta\n"):
            with self.subTest(content=content):
                path.unlink(missing_ok=True)
                if content is not None:
                    path.write_text(content)
                self.assert_unusable(self.check_quarantine(), "set-aside.tsv")

    def test_copy_folder_absent_or_a_link(self):
        self.quarantine()
        (self.folder / "files").rename(self.tmp / "elsewhere")
        self.assert_unusable(self.check_quarantine(), "files")
        (self.folder / "files").symlink_to(self.tmp / "elsewhere")
        self.assert_unusable(self.check_quarantine(), "files")

    def test_folder_that_cannot_be_read(self):
        if os.geteuid() == 0:
            self.skipTest("root reads every folder")
        self.quarantine()
        closed = self.folder / "files" / "bench"
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o755)
        self.assert_unusable(self.check_quarantine(), "files")

    def test_installed_folder_absent_or_inside_the_quarantine(self):
        self.quarantine()
        self.assert_unusable(self.check_installed(self.tmp / "absent"), "installed")
        self.assert_unusable(self.check_installed(self.folder / "files" / SKILL), "installed")

    def test_skill_path_unknown_upstream(self):
        self.quarantine()
        folder = self.installed()
        result = self.run_tool("--quarantine", self.folder, "--skill-path", "skills/other", "--installed", folder)
        self.assert_unusable(result, "skill path")

    def test_wrong_usage(self):
        self.quarantine()
        for args in ((), ("--quarantine", self.folder, "--installed", self.tmp), ("--quarantine", self.folder, "--skill-path", SKILL),
                     ("--quar", self.folder), ("--quarantine", self.folder, "--unknown")):
            with self.subTest(args=args):
                self.assert_unusable(self.run_tool(*args), "usage")

    def test_help(self):
        code, lines = self.run_tool("--help")
        self.assertEqual(code, 0)
        self.assertIn("--quarantine", "\n".join(lines))


class Installed(Case):
    def test_whole_skill_with_its_listed_sort(self):
        self.quarantine()
        self.assert_ok(self.check_installed(self.installed()), 3, 2)

    def test_the_whole_repository_as_the_skill(self):
        self.quarantine(set_aside=())
        result = self.run_tool("--quarantine", self.folder, "--skill-path", ".", "--installed", self.installed(UPSTREAM))
        self.assert_ok(result, 5, 0)

    def test_file_missing_from_the_installation(self):
        self.quarantine()
        folder = self.installed()
        (folder / "LICENSE").unlink()
        self.assert_refused(self.check_installed(folder), "missing: LICENSE", counts=(1, 0, 0, 0))

    def test_older_version_left_in_place(self):
        self.quarantine()
        folder = self.installed(dict(INSTALLED, **{"old.md": b"old\n"}))
        self.assert_refused(self.check_installed(folder), "extra: old.md", counts=(0, 1, 0, 0))

    def test_sort_without_its_list(self):
        self.quarantine(set_aside=("README.md",))
        self.assert_refused(self.check_installed(self.installed()), "unlisted: bench/run.sh", counts=(0, 0, 0, 1))

    def test_file_both_installed_and_set_aside(self):
        self.quarantine(set_aside=SET_ASIDE + (SKILL + "/notes/method.md",))
        self.assert_refused(self.check_installed(self.installed()), "extra: notes/method.md", counts=(0, 1, 0, 0))

    def test_gap_in_the_quarantine_stops_before_the_installation(self):
        self.quarantine()
        (self.folder / "files" / "README.md").unlink()
        self.assert_refused(self.check_installed(self.tmp / "installed"), "missing: README.md")

    def test_skill_laid_by_an_installer(self):
        self.quarantine()
        folder = self.installed(dict(INSTALLED, **{"SKILL.md": b"adapted\n", "made.md": b"generated\n"}))
        self.assert_refused(self.check_installed(folder), "extra: made.md", "different: SKILL.md", counts=(0, 1, 1, 0))
        (self.folder / "adapted.tsv").write_text("SKILL.md\tadapted by the installer\nmade.md\tgenerated\n")
        code, lines = self.check_installed(folder, "--installer")
        self.assertEqual((code, lines), (0, [PREFIX + "OK, 2 files identical, 2 set aside, 2 adapted",
                                             "adapted, added: made.md", "adapted, changed: SKILL.md"]))

    def test_adapted_list_never_excuses_a_missing_file_a_link_or_a_set_aside_file(self):
        self.quarantine(set_aside=SET_ASIDE + (SKILL + "/notes/method.md",))
        folder = self.installed()
        (folder / "LICENSE").unlink()
        (folder / "SKILL.md").unlink()
        (folder / "SKILL.md").symlink_to("notes/method.md")
        (self.folder / "adapted.tsv").write_text("LICENSE\ta\nSKILL.md\tb\nnotes/method.md\tc\n")
        self.assert_refused(self.check_installed(folder, "--installer"),
                            "missing: LICENSE", "extra: notes/method.md", "different: SKILL.md")

    def test_whole_skill_set_aside_is_never_green(self):
        self.quarantine(set_aside=tuple(UPSTREAM))
        self.assert_unusable(self.check_installed(self.installed({})), "every file of the skill is set aside")
        self.list_set_aside(SET_ASIDE + (SKILL + "/SKILL.md", SKILL + "/notes/method.md"))
        folder = self.installed({"LICENSE": UPSTREAM["LICENSE"]})
        self.assert_unusable(self.check_installed(folder), "every file of the skill is set aside")

    def test_set_aside_files_of_the_skill_are_named(self):
        self.quarantine(set_aside=SET_ASIDE + (SKILL + "/SKILL.md",))
        folder = self.installed()
        (folder / "SKILL.md").unlink()
        code, lines = self.check_installed(folder)
        self.assertEqual((code, lines), (0, [PREFIX + "OK, 2 files identical, 3 set aside", "set aside: SKILL.md"]))

    def test_root_licence_stays_expected_when_only_the_skill_copy_is_set_aside(self):
        files = dict(UPSTREAM, **{SKILL + "/LICENSE": UPSTREAM["LICENSE"]})
        self.quarantine(files=files, set_aside=SET_ASIDE + (SKILL + "/LICENSE",))
        folder = self.installed()
        (folder / "LICENSE").unlink()
        self.assert_refused(self.check_installed(folder), "missing: LICENSE")
        lay(folder, {"LICENSE": UPSTREAM["LICENSE"]})
        self.assert_ok(self.check_installed(folder), 3, 3)
        (folder / "LICENSE").unlink()
        self.list_set_aside(SET_ASIDE + (SKILL + "/LICENSE", "LICENSE"))
        self.assert_ok(self.check_installed(folder), 2, 4)

    def test_quarantine_named_in_another_case(self):
        self.quarantine(set_aside=())
        other = self.tmp / "QUARANTINE" / "files"
        if not other.is_dir():
            self.skipTest("the file system tells the cases apart")
        result = self.run_tool("--quarantine", self.folder, "--skill-path", ".", "--installed", other)
        self.assert_unusable(result, "installed folder inside the quarantine")
        self.assert_unusable(self.check_installed(other / SKILL), "installed folder inside the quarantine")

    def test_installer_regime_is_asked_for(self):
        self.quarantine()
        folder = self.installed(dict(INSTALLED, **{"SKILL.md": b"adapted\n"}))
        self.assert_unusable(self.check_installed(folder, "--installer"), "adapted.tsv")
        (self.folder / "adapted.tsv").write_text("SKILL.md\tadapted\n")
        self.assert_unusable(self.check_installed(folder), "--installer")
        self.assert_unusable(self.run_tool("--quarantine", self.folder, "--installer"), "usage")

    def test_file_set_aside_and_installed_in_another_case(self):
        self.quarantine(set_aside=SET_ASIDE + (SKILL + "/notes/method.md",))
        folder = self.installed()
        (folder / "notes/method.md").rename(folder / "notes/Method.md")
        (self.folder / "adapted.tsv").write_text("notes/Method.md\tgenerated\n")
        self.assert_refused(self.check_installed(folder, "--installer"), "extra: notes/Method.md")

    def test_adapted_entry_without_a_file(self):
        self.quarantine()
        (self.folder / "adapted.tsv").write_text("nowhere.md\tgenerated\n")
        self.assert_unusable(self.check_installed(self.installed(), "--installer"), "nowhere.md")

    def test_added_executable_file_is_reported(self):
        self.quarantine()
        folder = self.installed(dict(INSTALLED, **{"made.sh": b"echo\n"}))
        (folder / "made.sh").chmod(0o755)
        (self.folder / "adapted.tsv").write_text("made.sh\tgenerated\n")
        code, lines = self.check_installed(folder, "--installer")
        self.assertEqual((code, lines[1:]), (0, ["adapted, added: made.sh", "executable: made.sh"]))

    def test_script_named_like_a_licence_is_unlisted(self):
        self.quarantine(files=dict(UPSTREAM, **{"license.py": b"x\n", "copying-files.sh": b"y\n"}))
        self.assert_refused(self.check_installed(self.installed()), "unlisted: copying-files.sh", "unlisted: license.py")

    def test_usual_licence_names(self):
        names = ("LICENSE-MIT", "LICENSE-APACHE", "LICENSE.md", "COPYING.LESSER", "LICENCE.txt", "LICENSE-Apache-2.0")
        licences = {name: name.encode() for name in names}
        self.quarantine(files=dict(UPSTREAM, **licences))
        self.assert_ok(self.check_installed(self.installed(dict(INSTALLED, **licences))), 9, 2)

    def test_link_or_special_file_added_to_the_installation(self):
        self.quarantine()
        folder = self.installed()
        outside = self.tmp / "outside"
        lay(outside, {"secret.md": b"x\n"})
        (folder / "alias").symlink_to(outside, target_is_directory=True)
        os.mkfifo(folder / "pipe")
        self.assert_refused(self.check_installed(folder), "extra: alias", "extra: pipe")

    def test_nothing_is_run_nor_written_with_the_installation(self):
        marker = self.tmp / "trace"
        trap = ("#!/bin/sh\ntouch '%s'\n" % marker).encode()
        python_trap = ("open(%r, 'w')\n" % str(marker)).encode()
        self.quarantine(files=dict(UPSTREAM, **{SKILL + "/trap.sh": trap, SKILL + "/json.py": python_trap}),
                        executable=(SKILL + "/trap.sh",))
        folder = self.installed(dict(INSTALLED, **{"trap.sh": trap, "json.py": python_trap}))
        (folder / "trap.sh").chmod(0o755)
        before = snapshot(self.folder), snapshot(folder)
        self.assertEqual(self.check_installed(folder)[0], 0)
        self.assertFalse(marker.exists())
        self.assertEqual((snapshot(self.folder), snapshot(folder)), before)


class Comparison(Case):
    def test_recorded_sha256_counts_for_the_installed_copy(self):
        """A Git identifier collision cannot be made here: the fingerprints of the installed copy are replaced."""
        spec = importlib.util.spec_from_file_location("third_party_skill_check", TOOL)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.quarantine()
        real = tool.fingerprints

        def collided(path, identifier_length, name):
            blob, digest = real(path, identifier_length, name)
            return blob, "0" * 64 if name == "installed folder" else digest

        tool.fingerprints = collided
        report, _ = tool.check(self.folder, SKILL, self.installed())
        self.assertEqual(report.gaps["different"], set(INSTALLED))


class FreshCheckout(Case):
    """The skill is committed in a repository, then checked on a fresh checkout of that commit."""

    def checked_out(self, rules, files=None):
        product = self.tmp / "product"
        product.mkdir()
        lay(product, rules)
        git(product, "init", "-q")
        lay(product / "skill", INSTALLED if files is None else files)
        git(product, "add", "-A")
        git(product, "commit", "-q", "-m", "install")
        git(self.tmp, "clone", "-q", str(product), str(self.tmp / "fresh"))
        return self.tmp / "fresh" / "skill"

    def test_accepted_without_any_rule(self):
        self.quarantine()
        self.assert_ok(self.check_installed(self.checked_out({})), 3, 2)

    def test_file_ignored_by_git(self):
        self.quarantine()
        folder = self.checked_out({".gitignore": b"method.md\n"})
        self.assert_refused(self.check_installed(folder), "missing: notes/method.md")

    def test_line_endings_converted(self):
        crlf = b"read the two files\r\n"
        self.quarantine(files=dict(UPSTREAM, **{SKILL + "/SKILL.md": crlf}))
        folder = self.checked_out({".gitattributes": b"* text=auto eol=lf\n"}, dict(INSTALLED, **{"SKILL.md": crlf}))
        self.assert_refused(self.check_installed(folder), "different: SKILL.md")


if __name__ == "__main__":
    unittest.main()
