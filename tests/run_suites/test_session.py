"""Requirement "A session launches the full pass and nothing more".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_session.py -q

"What stays refused" is held by the tests in force of the project push (tests/after_push/test_push_in_session.py), of the
write key (tests/push_workshop/test_workshop_key.py) and of the laying of instructions (tests/install_sheets).
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402
from project_case import WORKSHOP  # noqa: E402

RESERVED = ("real database", "pinned copy", "real data", "real ticket tracker", "migration", "paid evaluation", "project push",
            "write key", "machine settings")


class Session(LockCase):
    def test_full_pass_in_a_session(self):
        project = self.make_project("demo", {"unit": "echo ok", "web": "echo ok"})
        results = [self.run_pass(project, **environment) for environment in ({"CLAUDECODE": "1"}, {})]
        self.assertEqual([code for code, _ in results], [0, 0], results)
        suites = [[line.split()[0] for line in output.splitlines() if " tests · " in line] for _, output in results]
        self.assertEqual(suites, [["unit", "web"], ["unit", "web"]])
        self.assertEqual(self.passes('"trigger"'), [("session",), (None,)])

    def test_the_guide_lists_what_stays_reserved(self):
        guide = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")
        found = re.search(r"(?ms)^## Run your project's tests$(.*?)^## ", guide)
        self.assertIsNotNone(found)
        section = " ".join(found.group(1).split()).lower()
        for words in ("session may launch the full pass", "reserved command", *RESERVED):
            with self.subTest(words):
                self.assertIn(words, section)
        self.assertNotRegex(found.group(1), r"\bR-\d{8}|\brule [A-Z]\d+\b|\b[RW]-?\d{2,}\b")


if __name__ == "__main__":
    unittest.main()
