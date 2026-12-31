"""The content folder is found from the location of the code, not from the Git variables a hook inherits.

    python3 -I -B -m unittest discover -s tests/lab_paths -q

The project is the lab "bikes"; "bench" is another repository whose pre-commit hook, left in place, uses the tools of the lab. The
invented name is Zorvane.
"""
import sys
import unittest

from lab_case import SHELLS, LabCase

PY_HOOK = """#!{python}
import subprocess, sys
sys.dont_write_bytecode = True
sys.path.insert(0, {tools!r})
import lab_paths
content = lab_paths.content_root()
open({seen!r}, "w").write(str(content))
names = lab_paths.local_file("price_list", content)
if not names.is_file():
    sys.exit("names list missing")
added = subprocess.run(["git", "diff", "--cached", "-U0"], capture_output=True, text=True, check=True).stdout
if any(name in added for name in names.read_text().split()):
    sys.exit("listed name")
"""
SH_HOOK = """#!/usr/bin/env {shell}
. {tools}/lab_paths.sh && lab_paths_init || exit 3
list=$(lab_paths_local_file price_list) || exit 3
printf %s "${{list%/private/prices.txt}}" > {seen}
[ -f "$list" ] || {{ echo "names list missing" >&2; exit 1; }}
if git diff --cached -U0 | grep -F -q -f "$list"; then echo "listed name" >&2; exit 1; fi
"""


class HookCase(LabCase):
    def setUp(self):
        super().setUp()
        self.shop = self.lab.main
        self.names = self.shop / "private" / "prices.txt"
        self.names.parent.mkdir()
        self.names.write_text("Zorvane\n", encoding="utf-8")
        self.bench = self.tmp / "bench"
        self.bench.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit_setup()
        self.linked = self.tmp / "bench-wt"
        self.git("worktree", "add", "-q", "-b", "side", str(self.linked))

    def git(self, *args, cwd=None):
        self.lab.git(cwd or self.bench, *args)

    def commit_setup(self):
        self.git("-c", "user.email=t@example.org", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")

    def hook(self, language):
        seen = self.tmp / f"seen-{language}"
        seen.unlink(missing_ok=True)
        tools = str(self.shop / "tools")
        if language == "python":
            text = PY_HOOK.format(python=sys.executable, tools=tools, seen=str(seen))
        else:
            text = SH_HOOK.format(shell=language, tools=tools, seen=str(seen))
        path = self.bench / ".git" / "hooks" / "pre-commit"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        return seen

    def try_commit(self, folder, text, **extra):
        (folder / "note.txt").write_text(text, encoding="utf-8")
        self.git("add", "note.txt", cwd=folder)
        return self.lab.run(["git", "-C", folder, "-c", "user.email=t@example.org", "-c", "user.name=t", "commit", "-q", "-m", "x"],
                            **extra)


class FromAHook(HookCase):
    def each(self):
        for language in ("python", *SHELLS):
            with self.subTest(language=language):
                yield self.hook(language)

    def test_commit_from_a_linked_worktree_finds_the_project_and_is_accepted(self):
        for seen in self.each():
            done = self.try_commit(self.linked, f"harmless {seen.name}\n")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(seen.read_text(), str(self.shop))

    def test_listed_name_is_refused_for_that_reason(self):
        for seen in self.each():
            done = self.try_commit(self.linked, "Zorvane\n")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("listed name", done.stderr)

    def test_names_list_missing_refuses_the_commit_of_the_project_folder(self):
        self.names.unlink()
        for seen in self.each():
            done = self.try_commit(self.linked, f"harmless {seen.name}\n")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("names list missing", done.stderr)
            self.assertEqual(seen.read_text(), str(self.shop))

    def test_commit_from_the_main_folder_is_unchanged(self):
        for seen in self.each():
            done = self.try_commit(self.bench, f"harmless {seen.name}\n")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(seen.read_text(), str(self.shop))

    def test_folder_named_by_the_project_variable_still_wins(self):
        place = self.tmp / "place"
        (place / "private").mkdir(parents=True)
        (place / "private" / "prices.txt").write_text("Zorvane\n", encoding="utf-8")
        for seen in self.each():
            done = self.try_commit(self.linked, f"harmless {seen.name}\n", BIKE_WORKSPACE=str(place))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(seen.read_text(), str(place))


class InheritedVariables(HookCase):
    def test_each_redirecting_git_variable_is_ignored_in_both_languages(self):
        for name, value in (("GIT_DIR", ".git"), ("GIT_WORK_TREE", ""), ("GIT_INDEX_FILE", ".git/index"),
                            ("GIT_COMMON_DIR", ".git")):
            for language, result in self.lab.ask("price_list", self.shop, **{name: str(self.bench / value)}).items():
                with self.subTest(variable=name, language=language):
                    self.assertEqual((result.returncode, result.stdout.strip()), (0, str(self.names)), result.stderr)


if __name__ == "__main__":
    unittest.main()
