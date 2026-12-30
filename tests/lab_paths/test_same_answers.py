"""Python, bash and zsh give the same answer for an oddly written place or default, and the same order of variables."""
import unittest

from lab_case import LabCase, SHELLS, folder, install, local, replaced, settings_text

ODD = ("private//prices.txt", "./private/prices.txt", "private/./prices.txt", "private/prices.txt/")


class OddlyWritten(LabCase):
    def assert_same(self, results):
        answer = lambda r: (r.returncode, r.stdout, r.stderr.splitlines())
        for shell in SHELLS:
            with self.subTest(shell=shell):
                self.assertEqual(answer(results[shell]), answer(results["python"]))

    def test_place_of_a_local_file(self):
        for place in ODD:
            with self.subTest(place=place):
                install(self.lab.main, settings_text(replaced(9, local("price_list", place))))
                self.assert_same(self.lab.ask("price_list", self.lab.main))

    def test_default_of_a_folder(self):
        for default in ("run/", "./run", "a//run", "a/./run"):
            with self.subTest(default=default):
                install(self.lab.main, settings_text(replaced(5, folder("run", "BIKE_RUN", default))))
                results = {"python": self.lab.python(self.lab.main)}
                results.update({shell: self.lab.shell(shell, self.lab.main) for shell in SHELLS})
                self.assert_same(results)


class OddlyWrittenIsRefused(LabCase):
    """An empty element or "." is refused with its line number, not merely answered alike by the three languages."""

    def assert_refused(self, results, line):
        expected = (78, "", [f"lab paths: lab_paths.tsv unreadable, line {line}"])
        for language, result in results.items():
            with self.subTest(language=language):
                self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()), expected)

    def test_place_of_a_local_file(self):
        for place in ODD:
            with self.subTest(place=place):
                install(self.lab.main, settings_text(replaced(9, local("price_list", place))))
                self.assert_refused(self.lab.ask("price_list", self.lab.main), 9)

    def test_default_of_a_folder(self):
        for default in ("run/", "./run", "a//run", "a/./run"):
            with self.subTest(default=default):
                install(self.lab.main, settings_text(replaced(5, folder("run", "BIKE_RUN", default))))
                results = {"python": self.lab.python(self.lab.main)}
                results.update({shell: self.lab.shell(shell, self.lab.main) for shell in SHELLS})
                self.assert_refused(results, 5)


class Priority(LabCase):
    def test_first_variable_wins(self):
        first, second = str(self.lab.tmp / "first.txt"), str(self.lab.tmp / "second.txt")
        self.assert_answers("price_list", self.lab.main, first, BIKE_PRICES=first, BIKE_PRICES_OLD=second)

    def test_empty_first_variable_leaves_the_second(self):
        second = str(self.lab.tmp / "second.txt")
        self.assert_answers("price_list", self.lab.main, second, BIKE_PRICES="", BIKE_PRICES_OLD=second)


if __name__ == "__main__":
    unittest.main()
