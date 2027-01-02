"""Delivered texts name the event and the role of a machine, never a time of day, a brand or one user's language.

    python3 -I -B -m unittest discover -s tests/generic_texts -q
"""
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402

WORKSHOP = Path(__file__).resolve().parents[2]
FOLDERS = ("agents", "commands", "docs/agents", "docs/process", "models", "skills")
SINGLE_FILES = ("docs/queue.md",)
# Names that hold one of the words: a skill, a setting and the Ids of measures. They are kept, so that projects that use them
# do not break.
NAMES = re.compile(r"morning-report|tools\.morning_summary|NIGHT-(?:[0-9]+|\*)")
TIME_OF_DAY = re.compile(r"\b(?:night|nights|nightly|morning|mornings|evening|evenings|noon|noons)\b", re.IGNORECASE)
CLOCK_HOUR = re.compile(r"(?<![\w:/.-])(?:[01]?[0-9]|2[0-3]):[0-5][0-9](?![\w:])|\b(?:1[0-2]|[1-9]) ?[ap]\.?m\.?(?!\w)", re.IGNORECASE)
MACHINE = re.compile(r"\b(?:mac|macos|launchd|colima|keychain)\b|/(?:Users|home)/[A-Za-z0-9._-]+", re.IGNORECASE)
LANGUAGE = re.compile(r"\bfrench\b", re.IGNORECASE)
UNSET_HOURS = re.compile(r"the (?:quiet )?hours? the project sets", re.IGNORECASE)


def delivered(root):
    """The delivered texts under `root`, licence files left out, as paths relative to it."""
    files = [path for folder in FOLDERS for path in (root / folder).rglob("*") if path.is_file()]
    files += [root / name for name in SINGLE_FILES]
    return sorted(path.relative_to(root) for path in files if not path.name.upper().startswith("LICENSE"))


def search(root, pattern):
    """One "file:line: word" for each match of `pattern` in the delivered texts, the listed names left aside."""
    found = []
    for name in delivered(root):
        for number, line in enumerate((root / name).read_text(encoding="utf-8").splitlines(), 1):
            found += [f"{name.as_posix()}:{number}: {match.group(0)}" for match in pattern.finditer(NAMES.sub("_", line))]
    return found


class DeliveredTexts(unittest.TestCase):
    def assert_none(self, pattern):
        found = search(WORKSHOP, pattern)
        self.assertFalse(found, f"{len(found)} found:\n" + "\n".join(found))

    def test_no_time_of_day(self):
        self.assert_none(TIME_OF_DAY)

    def test_no_clock_hour(self):
        self.assert_none(CLOCK_HOUR)

    def test_a_machine_is_named_by_its_role(self):
        self.assert_none(MACHINE)

    def test_no_language_is_written_as_a_default(self):
        self.assert_none(LANGUAGE)

    def test_no_hour_that_the_project_sets_without_a_setting(self):
        self.assert_none(UNSET_HOURS)


class PlantedCases(unittest.TestCase):
    """The search itself, on a copy of the delivered texts."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = Path(folder.name)
        for name in FOLDERS:
            copy_tracked(WORKSHOP / name, self.copy / name, dirs_exist_ok=True)
        for name in SINGLE_FILES:
            shutil.copy(WORKSHOP / name, self.copy / name)

    def planted(self, line, pattern, name="agents/iris.md"):
        """What the search finds once `line` is added at the end of `name`, and not before; then the number of that line."""
        before = set(search(self.copy, pattern))
        path = self.copy / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(text + "\n" + line + "\n", encoding="utf-8")
        number = len(path.read_text(encoding="utf-8").splitlines())
        return sorted(set(search(self.copy, pattern)) - before), number

    def test_a_planted_time_of_day_is_named_with_its_file_and_line(self):
        for pattern, word in ((TIME_OF_DAY, "night"), (CLOCK_HOUR, "05:00")):
            with self.subTest(word=word):
                found, number = self.planted("Run it every night at 05:00", pattern)
                self.assertEqual(found, [f"agents/iris.md:{number}: {word}"])

    def test_each_planted_word_is_found(self):
        cases = [(TIME_OF_DAY, word) for word in ("Nights", "nightly", "Morning", "evenings", "noon")]
        cases += [(CLOCK_HOUR, word) for word in ("9:30", "23:59", "5 am")]
        cases += [(MACHINE, word) for word in ("Mac", "macOS", "launchd", "Colima", "Keychain", "/Users/name")]
        cases += [(LANGUAGE, "French")]
        for pattern, word in cases:
            with self.subTest(word=word):
                found, number = self.planted(f"Zz {word} zz", pattern)
                self.assertEqual(found, [f"agents/iris.md:{number}: {word}"])

    def test_the_listed_names_pass(self):
        line = "Skill `morning-report`, `{{tools.morning_summary}}`, NIGHT-1, NIGHT-*, `night_settings.json`, `mac_replay`."
        for pattern in (TIME_OF_DAY, MACHINE):
            with self.subTest(pattern=pattern.pattern):
                self.assertEqual(self.planted(line, pattern)[0], [])

    def test_a_licence_file_is_left_out(self):
        self.assertEqual(self.planted("Every night at 05:00", TIME_OF_DAY, "skills/zz/LICENSE-zz.txt")[0], [])


if __name__ == "__main__":
    unittest.main()
