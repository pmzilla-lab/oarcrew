"""docs/setup.md says what the path modules refuse and which Unix commands they need."""
import unittest

from lab_case import WORKSHOP


class SetupGuide(unittest.TestCase):
    def setUp(self):
        self.text = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")

    def test_refusals_are_written(self):
        section = self.text.split("## Saying where your project's folders are")[1].split("\n## ")[0]
        for word in ("capital", "digits", "absolute", "`..`"):
            with self.subTest(word):
                self.assertIn(word, section)

    def test_unix_commands_are_listed(self):
        for command in ("pkill", "printenv", "readlink"):
            with self.subTest(command):
                self.assertIn(f"`{command}`", self.text)


if __name__ == "__main__":
    unittest.main()
