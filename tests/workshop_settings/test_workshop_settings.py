"""tools/workshop_settings.py.

    python3 -I -m unittest discover -s tests/workshop_settings -q
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import workshop_settings  # noqa: E402


class Settings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def put(self, text):
        (self.root / "workshop.json").write_text(text, encoding="utf-8")

    def read(self, kind=str, section="launcher", key="name"):
        return workshop_settings.read(self.root, section, key, kind)

    def refused(self, kind=str):
        with self.assertRaises(workshop_settings.SettingsError) as raised:
            self.read(kind)
        return str(raised.exception)

    def test_values_of_each_kind(self):
        self.put('{"launcher": {"name": "a", "ceiling": 480, "series": ["x", "y"]}}')
        self.assertEqual(self.read(), "a")
        self.assertEqual(self.read(int, key="ceiling"), 480)
        self.assertEqual(self.read(list, key="series"), ["x", "y"])

    def test_no_file(self):
        self.assertEqual(self.refused(), "workshop.json is missing")

    def test_no_search_in_parent_folders(self):
        self.put('{"launcher": {"name": "a"}}')
        inner = self.root / "inner"
        inner.mkdir()
        with self.assertRaises(workshop_settings.SettingsError):
            workshop_settings.read(inner, "launcher", "name", str)

    def test_file_not_readable_as_json(self):
        for text in ("{", "", "[1]", '"a"'):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(self.refused(), "workshop.json is unreadable")

    def test_file_not_in_utf8(self):
        (self.root / "workshop.json").write_bytes(b"\xff\xfe{")
        self.assertEqual(self.refused(), "workshop.json is unreadable")

    def test_folder_in_place_of_the_file(self):
        (self.root / "workshop.json").mkdir()
        self.assertEqual(self.refused(), "workshop.json is unreadable")

    def test_missing_section_or_key(self):
        for text in ("{}", '{"launcher": {}}', '{"launcher": 3}'):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(self.refused(), "workshop.json: setting launcher.name is missing")

    def test_wrong_type(self):
        for kind, value in ((str, "3"), (int, '"3"'), (int, "true"), (int, "3.5"), (list, '"a"'), (list, "[1]")):
            with self.subTest(kind=kind, value=value):
                self.put('{"launcher": {"name": %s}}' % value)
                self.assertEqual(self.refused(kind), "workshop.json: setting launcher.name has an unexpected type")

    def test_link_in_place_of_the_file(self):
        (self.root / "other.json").write_text('{"launcher": {"name": "a"}}', encoding="utf-8")
        (self.root / "workshop.json").symlink_to(self.root / "other.json")
        self.assertEqual(self.refused(), "workshop.json is a link")

    def test_key_written_twice(self):
        for text, key in (('{"launcher": {"name": "a", "name": "b"}}', "name"), ('{"launcher": {}, "launcher": {}}', "launcher")):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(self.refused(), f"workshop.json: duplicate key {key}")

    def test_kind_not_offered(self):
        self.put('{"launcher": {"name": {}}}')
        for kind in (dict, bool, float):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(kind)

    def optional(self, kind=str, default="fallback"):
        self.assertTrue(hasattr(workshop_settings, "read_optional"), "workshop_settings.read_optional is missing")
        return workshop_settings.read_optional(self.root, "tools", "name", kind, default)

    def test_optional_value_is_the_default_only_when_the_section_or_key_is_absent(self):
        for text, expected in (("{}", "fallback"), ('{"tools": {}}', "fallback"), ('{"tools": {"name": "a"}}', "a")):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(self.optional(), expected)

    def test_optional_value_refused_as_a_mandatory_one_is(self):
        cases = (
            ('{"tools": {"name": 3}}', "workshop.json: setting tools.name has an unexpected type"),
            ('{"tools": {"name": null}}', "workshop.json: setting tools.name has an unexpected type"),
            ('{"tools": {"name": "a", "name": "b"}}', "workshop.json: duplicate key name"),
            ("{", "workshop.json is unreadable"),
        )
        self.assertTrue(hasattr(workshop_settings, "read_optional"), "workshop_settings.read_optional is missing")
        for text, message in cases:
            with self.subTest(text=text):
                self.put(text)
                with self.assertRaises(workshop_settings.SettingsError) as raised:
                    self.optional()
                self.assertEqual(str(raised.exception), message)
        with self.subTest(case="section that is not an object"):
            self.put('{"tools": 3}')
            with self.assertRaises(workshop_settings.SettingsError):
                self.optional()
        with self.subTest(case="no file"):
            (self.root / "workshop.json").unlink()
            with self.assertRaises(workshop_settings.SettingsError):
                self.optional()
        with self.subTest(case="link"):
            (self.root / "other.json").write_text('{"tools": {"name": "a"}}', encoding="utf-8")
            (self.root / "workshop.json").symlink_to(self.root / "other.json")
            with self.assertRaises(workshop_settings.SettingsError) as raised:
                self.optional()
            self.assertEqual(str(raised.exception), "workshop.json is a link")

    def test_texts_replace_their_default_one_by_one_and_refuse_an_unknown_name_or_an_empty_text(self):
        default = {"code": "Code", "waiting": "Waiting"}

        self.assertTrue(hasattr(workshop_settings, "read_texts"), "workshop_settings.read_texts is missing")

        def texts():
            return workshop_settings.read_texts(self.root, "tools", "names", default)

        for text, expected in (("{}", default), ('{"tools": {}}', default), ('{"tools": {"names": {}}}', default),
                               ('{"tools": {"names": {"waiting": "On hold"}}}', {"code": "Code", "waiting": "On hold"})):
            with self.subTest(text=text):
                self.put(text)
                self.assertEqual(texts(), expected)
        self.assertEqual(default, {"code": "Code", "waiting": "Waiting"})
        where = "workshop.json: setting tools.names"
        cases = (
            ('{"tools": {"names": {"wating": "On hold"}}}', f"{where}: unknown name wating"),
            ('{"tools": {"names": {"waiting": ""}}}', f"{where}.waiting: a non-empty text is expected"),
            ('{"tools": {"names": {"waiting": "  "}}}', f"{where}.waiting: a non-empty text is expected"),
            ('{"tools": {"names": {"waiting": 3}}}', f"{where}.waiting: a non-empty text is expected"),
            ('{"tools": {"names": ["waiting"]}}', f"{where} has an unexpected type"),
            ('{"tools": 3}', "workshop.json: section tools has an unexpected type"),
        )
        for text, message in cases:
            with self.subTest(text=text):
                self.put(text)
                with self.assertRaises(workshop_settings.SettingsError) as raised:
                    texts()
                self.assertEqual(str(raised.exception), message)

    def test_unknown_keys_are_ignored(self):
        self.put('{"later": {"x": 1}, "launcher": {"name": "a", "later": 2}}')
        self.assertEqual(self.read(), "a")


if __name__ == "__main__":
    unittest.main()
