"""tools/yaml_strict.py: a key written "=" is read as text, as yaml.safe_load reads it.

    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/yaml_strict -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from yaml_strict import ErreurConfig, charger  # noqa: E402


class ValueKey(unittest.TestCase):
    def test_read_as_text(self):
        self.assertEqual(charger("=: 1\nb: 2\n", "bikes.yaml"), {"=": 1, "b": 2})

    def test_written_twice_is_refused(self):
        for text in ("=: 1\n=: 2\n", "=: 1\n'=': 2\n"):
            with self.subTest(text=text):
                with self.assertRaises(ErreurConfig) as raised:
                    charger(text, "bikes.yaml")
                self.assertIn("L1 and L2", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
