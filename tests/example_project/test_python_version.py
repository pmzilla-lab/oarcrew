""".python-version and the README and guide name the same version of Python."""
import re
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
STATED = re.compile(r"Python (\d+\.\d+) required")


class PythonVersion(unittest.TestCase):
    def test_the_file_and_the_texts_name_python_3_15(self):
        self.assertEqual((WORKSHOP / ".python-version").read_text(encoding="utf-8").strip(), "3.15")
        for name, count in (("README.md", 2), ("docs/setup.md", 1)):
            with self.subTest(file=name):
                found = STATED.findall((WORKSHOP / name).read_text(encoding="utf-8"))
                self.assertEqual(found, ["3.15"] * count)
                self.assertNotIn("3.14", (WORKSHOP / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
