"""tools/yaml_strict.py: two spellings that PyYAML builds into the same key are one key written twice.

    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/yaml_strict -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from yaml_strict import ErreurConfig, charger  # noqa: E402


class SameBuiltKey(unittest.TestCase):
    def test_refused(self):
        for text in ("yes: 1\ntrue: 2\n", "1: a\n0x1: b\n"):
            with self.subTest(text=text):
                with self.assertRaises(ErreurConfig) as raised:
                    charger(text, "bikes.yaml")
                self.assertIn("L1 and L2", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
