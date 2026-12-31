"""The night is dated in the time zone of the project; an unreadable source of the measure is never an absence. Invented settings only.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from night_helper import Banc  # noqa: E402
import invented_settings  # noqa: E402

DAY = "2026-12-10"


class Night(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def night(self, instant):
        result = self.b.nuit("jour-de-nuit", "--instant", instant)
        self.assertEqual(result.code, 0, result.texte)
        return result.sortie.strip()

    def deadline(self, *args):
        result = self.b.nuit("configuration", "--jour", DAY, "--json", *args)
        self.assertEqual(result.code, 0, result.texte)
        return result.json()

    def test_night_that_ends_the_next_day(self):
        self.assertEqual((self.night(1796954340), self.night(1796954400)), ("2026-12-10", "2026-12-11"))

    def test_other_time_zone(self):
        values = invented_settings.settings()
        values["time_zone"] = "Asia/Tokyo"
        (self.b.tool.parent / invented_settings.NAME).write_text(json.dumps(values), encoding="utf-8")
        self.assertEqual(self.night(1796954340), "2026-12-11")

    def test_deadline_without_its_file(self):
        got = self.deadline()
        self.assertEqual((got["echeance"], got["echeance_s"], got["echeance_par_defaut"]), ("05:00", 1796896800, True))

    def test_deadline_just_passed(self):
        self.assertEqual(self.deadline("--apres", 1796898000)["echeance_s"], 1796898000)
        self.assertEqual(self.deadline("--apres", 1796900400)["echeance_s"], 1796983200)


class Measure(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)
        self.file = self.b.donnees / "nuit" / "mesure.tsv"

    def measure(self, *args):
        return self.b.nuit("mesure", "--donnees", self.b.donnees, "--jour", DAY, *args)

    def morning(self):
        return self.b.nuit("ligne-matin", "--donnees", self.b.donnees, "--jour", DAY)

    def assert_unreadable(self, result, source):
        self.assertEqual((result.code, result.sortie, result.erreur), (4, "", "nuit_trunk: unreadable source (%s)\n" % source))

    def test_each_red_suite_in_one_class(self):
        result = self.measure("--suites", "brakes,bell,wheel", "--connues", "bell", "--instables", "wheel")
        self.assertEqual(result.sortie.splitlines(), ["new reds: 1", "reds already known: 1", "unstable: 1"], result.texte)

    def test_green_pass_after_a_red_one(self):
        self.assertEqual(self.measure("--suites", "brakes", "--ecrire").code, 0)
        self.assertEqual(self.measure("--verte", "--ecrire").code, 0)
        self.assertIn("new reds: 1", self.morning().sortie.splitlines())

    def test_line_of_eight_columns(self):
        self.b.ecrire(self.file, DAY + "\t\t1\t0\t0\t0\t1\t5\n")
        before = self.file.read_bytes()
        self.assert_unreadable(self.measure("--suites", "brakes", "--ecrire"), "mesure")
        self.assert_unreadable(self.morning(), "mesure")
        self.assertEqual(self.file.read_bytes(), before)

    def test_closed_measure_folder_is_not_an_absence(self):
        self.assertEqual(self.measure("--suites", "brakes", "--ecrire").code, 0)
        before = self.file.read_bytes()
        self.file.parent.chmod(0)
        self.addCleanup(self.file.parent.chmod, 0o700)
        self.assert_unreadable(self.morning(), "mesure")
        self.assert_unreadable(self.measure("--suites", "bell", "--ecrire"), "mesure")
        self.file.parent.chmod(0o700)
        self.assertEqual(self.file.read_bytes(), before)

    def test_configuration_in_a_closed_folder_is_not_an_absence(self):
        conf = self.b.ecrire(self.b.tmp / "closed" / "nuit-trunk.conf", "trunk_echeance=04:15\n")
        conf.parent.chmod(0)
        self.addCleanup(conf.parent.chmod, 0o700)
        self.assert_unreadable(self.b.nuit("configuration", "--jour", DAY, "--fichier", conf), "configuration")


if __name__ == "__main__":
    unittest.main()
