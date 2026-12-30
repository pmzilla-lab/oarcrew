"""No text of the tools nor of the tests points at something this repository does not hold.

    python3 -I -m unittest discover -s tests/messages -q
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Written in two pieces so that this file does not find itself.
DEAD = (r"\bdesign " + r"D\d+\b", "SANS_" + "CHEVAUCHEMENT")


class DeadReferences(unittest.TestCase):
    def test_none(self):
        found = []
        for top in ("tools", "tests"):
            for path in sorted((ROOT / top).rglob("*")):
                if path.suffix not in (".py", ".sh"):
                    continue
                for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if any(re.search(pattern, line) for pattern in DEAD):
                        found.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
