"""tools/yaml_strict.py: a key written twice in a YAML settings file is refused, with both line numbers.

    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/yaml_strict -q

Needs PyYAML. Without it the suite fails on import; nothing is skipped. Invented data only.
"""
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from yaml_strict import ErreurConfig, charger  # noqa: E402


class KeyWrittenTwice(unittest.TestCase):
    def refused(self, text: str, source: str = "bikes.yaml") -> str:
        with self.assertRaises(ErreurConfig) as raised:
            charger(text, source)
        return str(raised.exception)

    def test_top_level_key_with_both_line_numbers(self):
        message = self.refused("color: red\nsize: 3\ncolor: blue\n")
        self.assertEqual(message, 'bikes.yaml: "color" is written twice (L1 and L3); delete one of the two lines.')

    def test_file_name_is_the_one_given(self):
        self.assertTrue(self.refused("a: 1\na: 2\n", "helmets.yaml").startswith("helmets.yaml: "))

    def test_nested_key_with_its_path(self):
        message = self.refused("frame:\n  color: [R]\n  size: [M]\n  color: [B]\n")
        self.assertIn('"frame.color" is written twice (L2 and L4)', message)

    def test_key_in_a_list_of_entries(self):
        message = self.refused("racks:\n  rows:\n    - name: a\n      dock: b\n      name: c\n")
        self.assertIn('"racks.rows.name" is written twice (L3 and L5)', message)

    def test_same_key_in_two_blocks_is_allowed(self):
        data = charger("bike:\n  color: red\nhelmet:\n  color: blue\nlist:\n  - name: x\n  - name: y\n")
        self.assertEqual(data, {"bike": {"color": "red"}, "helmet": {"color": "blue"},
                                "list": [{"name": "x"}, {"name": "y"}]})

    def test_message_shows_no_value(self):
        self.assertNotIn("Secret", self.refused("owner_code: SecretA\nowner_code: SecretB\n"))

    def test_quoted_key_counts_as_the_same_key(self):
        self.assertIn("(L1 and L2)", self.refused("'color': red\ncolor: blue\n"))

    def test_repeated_value_is_not_a_key(self):
        self.assertEqual(charger("a: [x, x]\nb: x\nc: x\n"), {"a": ["x", "x"], "b": "x", "c": "x"})

    def test_override_of_a_merge_is_not_a_duplicate(self):
        data = charger("base: &b {x: 1, y: 2}\nother:\n  <<: *b\n  x: 9\n")
        self.assertEqual(data["other"], {"x": 9, "y": 2})

    def test_default_name_is_neutral(self):
        with self.assertRaises(ErreurConfig) as raised:
            charger("color: red\nsize: 3\ncolor: blue\n")
        self.assertTrue(str(raised.exception).startswith('YAML: "color"'), str(raised.exception))


class SameResultAsSafeLoad(unittest.TestCase):
    TEXT = ("# comment\nshop_site: https://bikes.example\ncolumns:\n  kind: [Frame Size]\n"
            "list: [1, 2]\nempty:\nnothing: null\n")

    def test_same_dictionary(self):
        self.assertEqual(charger(self.TEXT), yaml.safe_load(self.TEXT))

    def test_empty_text_or_comments_only(self):
        self.assertIsNone(charger(""))
        self.assertIsNone(charger("# nothing\n"))

    def test_syntax_error_stays_a_yaml_error(self):
        with self.assertRaises(yaml.YAMLError):
            charger("a: [1, 2\n")

    def test_line_number_of_each_key(self):
        data = charger("a: 1\n\nb:\n  c: 2\n  d: 3\n")
        self.assertEqual(data.lignes, {"a": 1, "b": 3})
        self.assertEqual(data["b"].lignes, {"c": 4, "d": 5})

    def test_safe_dump_writes_a_read_dictionary_as_an_ordinary_dict(self):
        data = charger("a: 1\nb:\n  c: 2\n")
        self.assertEqual(yaml.safe_dump(data, sort_keys=False),
                         yaml.safe_dump({"a": 1, "b": {"c": 2}}, sort_keys=False))

    def test_config_error_goes_through_except_exception(self):
        """It inherits SystemExit: the `except Exception` of the scripts do not hide it."""
        self.assertTrue(issubclass(ErreurConfig, SystemExit))
        self.assertFalse(issubclass(ErreurConfig, Exception))


if __name__ == "__main__":
    unittest.main()
