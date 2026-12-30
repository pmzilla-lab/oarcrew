"""
Tests of tools/loosened_tests.py.

    python3 -I -m unittest discover -s tests/loosened_tests -t . -q

Each test builds a throwaway Git repository with invented content; no file of this repository is written.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "loosened_tests.py"

# Inherited GIT_* variables (a hook sets GIT_DIR) would point Git at another repository.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

PY = "tests/demo/test_demo.py"
SH = "tests/demo/test_demo.sh"

REFUSES = """
    def test_refuses(self):
        code, out = run("bad")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
"""
ACCEPTS = """
    def test_accepts(self):
        code, out = run("good")
        self.assertEqual(code, 0)
        self.assertEqual(out, "ok")
"""


def module(*methods):
    return "import unittest\n\n\nclass T(unittest.TestCase):" + "".join(methods)


def run_tool(*args):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(TOOL), *args], capture_output=True, text=True, env=ENV
    )


class Repo:
    """Throwaway repository; the review file lives beside it, not inside."""

    def __init__(self, testcase):
        tmp = tempfile.TemporaryDirectory()
        testcase.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "repo"
        self.path.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Tester")
        self.git("config", "user.email", "tester@example.invalid")
        self.git("config", "core.hooksPath", os.devnull)
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        done = subprocess.run(
            ["git", "-C", str(self.path), *args], capture_output=True, text=True, check=True, env=ENV
        )
        return done.stdout.strip()

    def commit(self, files):
        """Writes each file, or deletes it when its text is None; returns the commit id."""
        for name, text in files.items():
            target = self.path / name
            if text is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "step")
        return self.git("rev-parse", "HEAD")

    def review(self, text):
        target = self.dir / "review.md"
        target.write_text(text, encoding="utf-8")
        return str(target)


class Base(unittest.TestCase):
    def compare(self, before, after):
        """Commits both states and runs the tool without a review; returns the printed lines."""
        repo = Repo(self)
        base = repo.commit(before)
        tip = repo.commit(after)
        done = run_tool(str(repo.path), base, tip)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()


class TestPythonTests(Base):
    def test_refusal_turned_into_success_is_listed(self):
        lines = self.compare(
            {PY: module(REFUSES)},
            {PY: module(REFUSES.replace("(code, 2)", "(code, 0)"))},
        )
        self.assertEqual(
            lines,
            [f"{PY}::T.test_refuses : refusal no longer expected (codes [2] -> [0])", "loosened=1"],
        )

    def test_refusal_in_a_tuple_turned_into_success_is_listed(self):
        body = """
    def test_refuses(self):
        self.assertEqual((rc, out), (1, ""))
"""
        lines = self.compare({PY: module(body)}, {PY: module(body.replace("(1,", "(0,"))})
        self.assertEqual(
            lines,
            [f"{PY}::T.test_refuses : refusal no longer expected (codes [1] -> [0])", "loosened=1"],
        )

    def test_removed_test_is_listed(self):
        lines = self.compare({PY: module(ACCEPTS, REFUSES)}, {PY: module(ACCEPTS)})
        self.assertEqual(
            lines, [f"{PY}::T.test_refuses : test removed, or renamed and changed", "loosened=1"]
        )

    def test_renamed_test_is_shown_and_not_counted(self):
        lines = self.compare(
            {PY: module(ACCEPTS, REFUSES)},
            {PY: module(ACCEPTS, REFUSES.replace("test_refuses", "test_rejects"))},
        )
        self.assertEqual(
            lines,
            [
                f"renamed, same code apart from its texts: {PY}::T.test_refuses -> T.test_rejects",
                "loosened=0",
            ],
        )

    def test_fewer_assertions_is_listed(self):
        lines = self.compare(
            {PY: module(REFUSES)},
            {PY: module(REFUSES.replace('        self.assertEqual(out, "")\n', ""))},
        )
        self.assertEqual(
            lines, [f"{PY}::T.test_refuses : fewer assertions (2 -> 1)", "loosened=1"]
        )

    def test_unchanged_test_is_not_listed(self):
        lines = self.compare(
            {PY: module(ACCEPTS, REFUSES)}, {PY: module(ACCEPTS, REFUSES) + "\n# touched\n"}
        )
        self.assertEqual(lines, ["loosened=0"])

    def test_stricter_test_is_only_listed_as_to_be_read(self):
        stricter = ACCEPTS.replace("(code, 0)", "(code, 3)") + '        self.assertIn("o", out)\n'
        lines = self.compare(
            {PY: module(ACCEPTS, REFUSES)}, {PY: module(stricter, REFUSES) + "\n# touched\n"}
        )
        self.assertEqual(lines, [f"{PY}::T.test_accepts : code changed, to be read", "loosened=1"])

    def test_deleted_test_file_lists_each_of_its_tests(self):
        lines = self.compare({PY: module(ACCEPTS, REFUSES)}, {PY: None})
        self.assertEqual(
            lines,
            [
                f"{PY}::T.test_accepts : test removed, or renamed and changed",
                f"{PY}::T.test_refuses : test removed, or renamed and changed",
                "loosened=2",
            ],
        )

    def test_not_equal_zero_turned_into_equal_zero_is_listed(self):
        for args in ("(code, 0)", "(0, code)"):
            body = REFUSES.replace("assertEqual(code, 2)", "assertNotEqual" + args)
            with self.subTest(args=args):
                lines = self.compare(
                    {PY: module(body)},
                    {PY: module(body.replace("assertNotEqual", "assertEqual"))},
                )
                self.assertEqual(
                    lines,
                    [f"{PY}::T.test_refuses : refusal no longer expected (codes [1] -> [0])", "loosened=1"],
                )

    def test_newly_skipped_test_is_listed(self):
        variants = {
            "skip decorator": module(REFUSES.replace("    def ", '    @unittest.skip("later")\n    def ')),
            "conditional skip": module(REFUSES.replace("    def ", '    @unittest.skipIf(True, "later")\n    def ')),
            "expected failure": module(REFUSES.replace("    def ", "    @unittest.expectedFailure\n    def ")),
            "skip in the body": module(REFUSES.replace('run("bad")\n', 'run("bad")\n        self.skipTest("later")\n')),
            "skipped class": module(REFUSES).replace("class T(", '@unittest.skip("later")\nclass T('),
        }
        for label, after in variants.items():
            with self.subTest(label):
                lines = self.compare({PY: module(REFUSES)}, {PY: after})
                self.assertEqual(lines, [f"{PY}::T.test_refuses : newly skipped", "loosened=1"])

    def test_already_skipped_test_is_not_listed(self):
        body = module(REFUSES.replace("    def ", '    @unittest.skip("later")\n    def '))
        lines = self.compare({PY: body}, {PY: body + "\n# touched\n"})
        self.assertEqual(lines, ["loosened=0"])

    def test_rename_with_new_texts_is_still_a_plain_rename(self):
        renamed = REFUSES.replace("test_refuses(self):\n", 'test_rejects(self):\n        """New words."""\n')
        renamed = renamed.replace('run("bad")', 'run("worse")')
        lines = self.compare({PY: module(REFUSES)}, {PY: module(renamed)})
        self.assertEqual(
            lines,
            [
                f"renamed, same code apart from its texts: {PY}::T.test_refuses -> T.test_rejects",
                "loosened=0",
            ],
        )

    def test_unrelated_new_test_does_not_hide_a_removal(self):
        unrelated = """
    def test_other(self):
        code, out = build(7)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
"""
        lines = self.compare({PY: module(REFUSES)}, {PY: module(unrelated)})
        self.assertEqual(
            lines, [f"{PY}::T.test_refuses : test removed, or renamed and changed", "loosened=1"]
        )

    def test_renamed_and_newly_skipped_test_is_listed(self):
        after = REFUSES.replace("test_refuses", "test_rejects")
        after = after.replace("    def ", '    @unittest.skip("later")\n    def ')
        lines = self.compare({PY: module(REFUSES)}, {PY: module(after)})
        self.assertEqual(
            lines, [f"{PY}::T.test_refuses : test removed, or renamed and changed", "loosened=1"]
        )

    def test_variable_named_like_a_skip_is_not_reported_as_a_skip(self):
        after = REFUSES.replace("out", "skipped")
        lines = self.compare({PY: module(REFUSES)}, {PY: module(after)})
        self.assertEqual(lines, [f"{PY}::T.test_refuses : code changed, to be read", "loosened=1"])


class TestToBeRead(Base):
    """What the tool cannot judge: a test or a helper whose code changed apart from its texts."""

    HELPERS = """
    def refused(self, arg):
        run = start(arg)
        self.assertEqual(run.returncode, 1)

    def accepted(self, arg):
        run = start(arg)
        self.assertEqual(run.returncode, 0)
"""
    CALLS = """
    def test_guard(self):
        self.refused("bad")
"""
    CHANGED = f"{PY}::T.test_guard : code changed, to be read"

    def test_call_to_a_helper_that_expects_success_is_listed(self):
        after = self.CALLS.replace("self.refused(", "self.accepted(")
        lines = self.compare(
            {PY: module(self.HELPERS, self.CALLS)}, {PY: module(self.HELPERS, after)}
        )
        self.assertEqual(lines, [self.CHANGED, "loosened=1"])

    def test_changed_number_given_to_a_helper_is_listed(self):
        body = """
    def test_guard(self):
        self.lines(start("bad"), 1)
"""
        lines = self.compare({PY: module(body)}, {PY: module(body.replace(", 1)", ", 0)"))})
        self.assertEqual(lines, [self.CHANGED, "loosened=1"])

    def test_expected_code_changed_inside_a_helper_is_listed(self):
        after = self.HELPERS.replace("(run.returncode, 1)", "(run.returncode, 0)")
        lines = self.compare(
            {PY: module(self.HELPERS, self.CALLS)}, {PY: module(after, self.CALLS)}
        )
        self.assertEqual(lines, [f"{PY}::T.refused : helper changed or gone, to be read", "loosened=1"])

    def test_flipped_assertion_is_listed(self):
        cases = {
            "assertIn to assertNotIn": (
                '        self.assertIn("refused", out)\n',
                '        self.assertNotIn("refused", out)\n',
            ),
            "assertRaises to assertEqual": (
                '        with self.assertRaises(ValueError):\n            start("bad")\n',
                '        self.assertEqual(start("bad"), None)\n',
            ),
        }
        head = "\n    def test_guard(self):\n"
        for label, (before, after) in cases.items():
            with self.subTest(label):
                lines = self.compare({PY: module(head + before)}, {PY: module(head + after)})
                self.assertEqual(lines, [self.CHANGED, "loosened=1"])

    def test_changed_set_up_and_module_helper_are_listed(self):
        set_up = "\n    def setUp(self):\n        self.strict = True\n"
        helper = "\n\ndef start(arg):\n    return run(arg, check=True)\n"
        before = module(set_up, self.CALLS) + helper
        cases = {
            "T.setUp": module(set_up.replace("True", "False"), self.CALLS) + helper,
            "start": module(set_up, self.CALLS) + helper.replace("True", "False"),
        }
        for name, after in cases.items():
            with self.subTest(name):
                lines = self.compare({PY: before}, {PY: after})
                self.assertEqual(
                    lines, [f"{PY}::{name} : helper changed or gone, to be read", "loosened=1"]
                )

    def test_removed_helper_is_listed(self):
        kept = self.HELPERS.split("\n    def accepted")[0]
        lines = self.compare(
            {PY: module(self.HELPERS, self.CALLS)}, {PY: module(kept, self.CALLS)}
        )
        self.assertEqual(
            lines, [f"{PY}::T.accepted : helper changed or gone, to be read", "loosened=1"]
        )

    def test_unchanged_helper_is_not_listed(self):
        added = "\n    def test_other(self):\n        self.accepted(1)\n"
        lines = self.compare(
            {PY: module(self.HELPERS, self.CALLS)}, {PY: module(self.HELPERS, self.CALLS, added)}
        )
        self.assertEqual(lines, ["loosened=0"])

    def test_translation_of_texts_only_is_not_listed(self):
        before = '''
    def refused(self, arg):
        """Attend un refus."""
        self.assertEqual(start(arg), "refus", "pas de refus")

    def test_guard(self):
        """Un mauvais nom est refusé."""
        self.refused("mauvais")
        self.assertIn("liste vide", output())
'''
        after = (
            before.replace("Attend un refus.", "Expects a refusal.")
            .replace('"refus", "pas de refus"', '"refusal", "no refusal"')
            .replace("Un mauvais nom est refusé.", "A bad name is refused.")
            .replace('"mauvais"', '"bad"')
            .replace("liste vide", "empty list")
        )
        lines = self.compare({PY: module(before)}, {PY: module(after)})
        self.assertEqual(lines, ["loosened=0"])


class TestShellTests(Base):
    BEFORE = """#!/bin/sh
set -eu
dir=$(mktemp -d)
cd "$dir"
verifie "first" 0 true
check "second" 1 false
assert_refused "third" false
echo done
"""

    def test_removed_check_lines_are_listed(self):
        after = self.BEFORE.replace('check "second" 1 false\n', "").replace(
            'assert_refused "third" false\n', ""
        )
        lines = self.compare({SH: self.BEFORE}, {SH: after})
        self.assertEqual(lines, [f"{SH} : 2 check lines removed", "loosened=1"])

    def test_added_check_line_is_not_listed(self):
        lines = self.compare({SH: self.BEFORE}, {SH: self.BEFORE + 'check "fourth" 0 true\n'})
        self.assertEqual(lines, ["loosened=0"])

    def test_deleted_shell_file_lists_its_check_lines(self):
        lines = self.compare({SH: self.BEFORE}, {SH: None})
        self.assertEqual(lines, [f"{SH} : 3 check lines removed", "loosened=1"])


class TestReview(unittest.TestCase):
    """Two findings: T.test_accepts and T.test_refuses are removed."""

    ACCEPTS_KEY = f"{PY}::T.test_accepts"
    REFUSES_KEY = f"{PY}::T.test_refuses"

    def setUp(self):
        self.repo = Repo(self)
        self.base = self.repo.commit({PY: module(ACCEPTS, REFUSES)})
        self.tip = self.repo.commit({PY: module("\n    pass\n")})

    def answer(self, text):
        return run_tool(str(self.repo.path), self.base, self.tip, self.repo.review(text))

    def unanswered(self, done):
        prefix = "not answered in the review: "
        return [l[len(prefix):] for l in done.stdout.splitlines() if l.startswith(prefix)]

    def test_finding_not_named_exits_1(self):
        done = self.answer(f"- {self.ACCEPTS_KEY} : accepted\n")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(self.unanswered(done), [self.REFUSES_KEY])

    def test_longer_test_name_does_not_answer_the_shorter_one(self):
        done = self.answer(f"- {self.ACCEPTS_KEY} : accepted\n- {self.REFUSES_KEY}_twice : accepted\n")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(self.unanswered(done), [self.REFUSES_KEY])

    def test_all_findings_named_exits_0(self):
        done = self.answer(f"- {self.ACCEPTS_KEY} : accepted\n- `{self.REFUSES_KEY}`: accepted\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.unanswered(done), [])
        self.assertIn("loosened=2", done.stdout.splitlines())

    def test_finding_followed_by_a_period_is_answered(self):
        done = self.answer(f"Accepted: {self.ACCEPTS_KEY}. Also {self.REFUSES_KEY}.\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.unanswered(done), [])


class TestUnreadable(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(self)
        self.base = self.repo.commit({PY: module(ACCEPTS, REFUSES)})
        self.tip = self.repo.commit({PY: module(ACCEPTS)})

    def refused(self, *args):
        done = run_tool(*args)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("loosened_tests.py: cannot read: ", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def test_unknown_commit_exits_2(self):
        missing = "0" * 40
        for base, tip in ((missing, self.tip), (self.base, missing)):
            with self.subTest(base=base, tip=tip):
                done = self.refused(str(self.repo.path), base, tip)
                self.assertEqual(done.stdout, "")

    def test_directory_that_is_not_a_repository_exits_2(self):
        self.refused(str(self.repo.dir / "nowhere"), self.base, self.tip)

    def test_missing_review_file_exits_2(self):
        self.refused(str(self.repo.path), self.base, self.tip, str(self.repo.dir / "absent.md"))

    def test_review_file_that_is_not_utf_8_exits_2(self):
        review = self.repo.dir / "latin.md"
        review.write_bytes(b"caf\xe9\n")
        self.refused(str(self.repo.path), self.base, self.tip, str(review))

    def test_test_file_that_does_not_parse_exits_2(self):
        broken = self.repo.commit({PY: "def broken(:\n"})
        self.refused(str(self.repo.path), self.base, broken)


class TestArguments(unittest.TestCase):
    def test_wrong_number_of_arguments_exits_2(self):
        for args in ((), ("repo",), ("repo", "base"), ("repo", "base", "tip", "review", "extra")):
            with self.subTest(args=args):
                done = run_tool(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn("usage:", done.stderr)
                self.assertEqual(done.stdout, "")


if __name__ == "__main__":
    unittest.main()
