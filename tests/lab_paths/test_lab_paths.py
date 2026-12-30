"""Reading of the settings file by the two modules, and their answers, in Python, bash and zsh.

    python3 -I -B -m unittest discover -s tests/lab_paths -q
"""
import os
import sys
import unittest

from lab_case import LabCase, SETTINGS, SHELLS, install, load, local, read_output, real, settings_text

ABSENT = "lab paths: content folder not found; set BIKE_WORKSPACE or run from a Git clone of the repository"
ABSENT_FR = ("chemins du lab : dossier de contenu introuvable ; poser BIKE_WORKSPACE "
             "ou lancer depuis un clone Git du dépôt")
ON_MISSING = "lab paths: BIKE_WORKSPACE names a missing folder"
ON_MISSING_FR = "chemins du lab : BIKE_WORKSPACE désigne un dossier absent"


class Fixtures(LabCase):
    def cases(self):
        """The cases common to the two languages: name -> (code root, link if any, variables)."""
        lab = self.lab
        for name in ("lab_paths.py", "lab_paths.sh"):
            os.symlink(lab.lab / "run" / "tools" / name, lab.lab / name)
        elsewhere = lab.tmp / "content-by-variable"
        elsewhere.mkdir()
        return {
            "variable set": (lab.copy, None, {"BIKE_WORKSPACE": str(elsewhere)}),
            "main checkout": (lab.main, None, {}),
            "linked worktree": (lab.lab / "wt", None, {}),
            "run worktree": (lab.lab / "run", None, {}),
            "link from the lab folder": (lab.lab / "run", lab.lab / "lab_paths.py", {}),
        }

    def test_python_cases(self):
        for name, (root, link, extra) in self.cases().items():
            with self.subTest(name):
                result = self.lab.python(root, link=link, **extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                got = read_output(result.stdout)
                content = real(extra.get("BIKE_WORKSPACE", self.lab.main))
                self.assertEqual(real(got["content_root"]), content)
                self.assertEqual(real(got["code_root"]), real(root))
                self.assertEqual(real(got["lab_folder"]), os.path.dirname(content))
                self.assertEqual(real(got["run_tree"]), real(os.path.join(os.path.dirname(content), "run")))

    def test_linked_worktree_gives_the_main_checkout(self):
        result = self.lab.python(self.lab.lab / "wt")
        self.assertEqual(real(read_output(result.stdout)["content_root"]), real(self.lab.main))

    def test_parity_with_the_shell(self):
        for name, (root, link, extra) in self.cases().items():
            shell_link = None if link is None else link.with_name("lab_paths.sh")
            python = self.lab.python(root, link=link, **extra)
            for shell in SHELLS:
                with self.subTest(f"{name} / {shell}"):
                    result = self.lab.shell(shell, root, link=shell_link, **extra)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_shell_run_directly_prints_the_folders(self):
        python = self.lab.python(self.lab.lab / "wt")
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.run([shell, self.lab.lab / "wt" / "tools" / "lab_paths.sh"])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_variable_on_a_missing_folder(self):
        extra = {"BIKE_WORKSPACE": str(self.lab.tmp / "no-such-folder")}
        results = [("python", self.lab.python(self.lab.main, **extra))]
        results += [(s, self.lab.shell(s, self.lab.main, **extra)) for s in SHELLS]
        for name, result in results:
            with self.subTest(name):
                self.assertEqual(result.returncode, 78)
                self.assertEqual(result.stderr.strip(), ON_MISSING)
                self.assertNotIn("no-such-folder", result.stderr + result.stdout)
                self.assertNotIn(str(self.lab.tmp), result.stderr + result.stdout)
                self.assertEqual(result.stdout, "")
        french = self.lab.python(self.lab.main, "--lang", "fr", **extra)
        self.assertEqual((french.returncode, french.stderr.strip()), (78, ON_MISSING_FR))

    def test_empty_variable_is_not_set(self):
        result = self.lab.python(self.lab.main, BIKE_WORKSPACE="")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_folder_outside_git(self):
        results = [("python", self.lab.python(self.lab.copy))]
        results += [(s, self.lab.shell(s, self.lab.copy)) for s in SHELLS]
        for name, result in results:
            with self.subTest(name):
                self.assertEqual(result.returncode, 78)
                self.assertEqual(result.stderr.strip(), ABSENT)
                self.assertNotIn(str(self.lab.tmp), result.stderr + result.stdout)
                self.assertEqual(result.stdout, "")

    def test_messages_in_each_language(self):
        for language, expected in (("en", ABSENT), ("fr", ABSENT_FR)):
            with self.subTest(language):
                result = self.lab.python(self.lab.copy, "--lang", language)
                self.assertEqual(result.returncode, 78)
                self.assertEqual(result.stderr.strip(), expected)

    def test_no_em_dash_in_the_messages(self):
        for language in load(self.lab.main).MESSAGES.values():
            for sentence in language.values():
                self.assertNotIn(chr(0x2014), sentence)

    def test_no_fallback_on_the_code_root(self):
        result = self.lab.python(self.lab.copy)
        self.assertEqual(result.returncode, 78)
        self.assertNotIn("code_root", result.stdout)

    def test_run_and_data_folders_by_variable(self):
        extra = {"BIKE_RUN": str(self.lab.tmp / "elsewhere"), "BIKE_DATA": str(self.lab.tmp / "data")}
        python = read_output(self.lab.python(self.lab.main, **extra).stdout)
        self.assertEqual(python["run_tree"], str(self.lab.tmp / "elsewhere"))
        self.assertEqual(python["data_folder"], str(self.lab.tmp / "data"))
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertEqual(read_output(self.lab.shell(shell, self.lab.main, **extra).stdout), python)

    def test_backups_folder_in_both_modules(self):
        data = str(self.lab.tmp / "data")
        elsewhere = str(self.lab.tmp / "backups-elsewhere")
        default = str(self.lab.home / ".bike-data" / "backups")
        cases = [
            ("default", {}, default),
            ("data folder set", {"BIKE_DATA": data}, os.path.join(data, "backups")),
            ("backups variable", {"BIKE_BACKUPS": elsewhere}, elsewhere),
            ("the variable wins", {"BIKE_DATA": data, "BIKE_BACKUPS": elsewhere}, elsewhere),
            ("empty variable", {"BIKE_BACKUPS": ""}, default),
        ]
        for name, extra, expected in cases:
            python = self.lab.python(self.lab.main, **extra)
            self.assertEqual(python.returncode, 0, python.stderr)
            with self.subTest(f"python / {name}"):
                self.assertEqual(read_output(python.stdout)["backups_folder"], expected)
            for shell in SHELLS:
                with self.subTest(f"{shell} / {name}"):
                    result = self.lab.shell(shell, self.lab.main, **extra)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(read_output(result.stdout)["backups_folder"], expected)
                    self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_backups_folder_is_not_created(self):
        extra = {"BIKE_BACKUPS": str(self.lab.tmp / "never-created")}
        self.assertEqual(self.lab.python(self.lab.main, **extra).returncode, 0)
        for shell in SHELLS:
            self.assertEqual(self.lab.shell(shell, self.lab.main, **extra).returncode, 0)
        self.assertFalse((self.lab.tmp / "never-created").exists())


class LocalFiles(LabCase):
    """Local files read in place, from a worktree that holds no copy and no link of them."""

    def setUp(self):
        super().setUp()
        (self.lab.main / "private").mkdir()
        (self.lab.main / "private" / "prices.txt").write_text("fictitious\n", encoding="utf-8")
        (self.lab.main / ".bikes").mkdir()
        self.wt = self.lab.lab / "wt"
        self.prices = self.lab.main / "private" / "prices.txt"

    def test_price_list_from_a_worktree(self):
        self.assert_answers("price_list", self.wt, self.prices)
        self.assertFalse((self.wt / "private").exists())
        self.assertFalse(os.path.lexists(self.wt / "private" / "prices.txt"))
        self.assertEqual(self.prices.read_text(encoding="utf-8"), "fictitious\n")

    def test_style_rules_from_a_worktree(self):
        self.assert_answers("style_rules", self.wt, self.lab.main / ".bikes" / "style.tsv")
        self.assertFalse(os.path.lexists(self.wt / ".bikes" / "style.tsv"))

    def test_entry_of_the_register_and_its_place(self):
        self.assertEqual(load(self.lab.main).LOCAL_FILES["author"], ((".bikes", "author.yaml"), ()))
        self.assert_answers("author", self.wt, self.lab.main / ".bikes" / "author.yaml")
        self.assertFalse(os.path.lexists(self.wt / ".bikes" / "author.yaml"))

    def test_variable_set_by_the_caller(self):
        other = str(self.lab.tmp / "other.txt")
        for variable in ("BIKE_PRICES", "BIKE_PRICES_OLD"):
            self.assert_answers("price_list", self.wt, other, **{variable: other})
        self.assert_answers("price_list", self.wt, self.prices, BIKE_PRICES="")

    def test_every_name_of_the_register_agrees(self):
        names = load(self.lab.main).LOCAL_FILES
        self.assertEqual(sorted(names), ["author", "price_list", "style_rules"])
        for name in names:
            results = self.lab.ask(name, self.wt)
            with self.subTest(name):
                self.assertEqual(results["python"].returncode, 0, results["python"].stderr)
                for shell in SHELLS:
                    self.assertEqual((results[shell].returncode, results[shell].stdout), (0, results["python"].stdout))

    def test_name_that_is_not_declared(self):
        module = load(self.lab.main)
        with self.assertRaises(KeyError):
            module.local_file("unknown", self.lab.main)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.main, "lab_paths_init && lab_paths_local_file unknown")
                self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)

    def test_variable_not_exported(self):
        run = str(self.lab.tmp / "run-not-exported")
        call = 'lab_paths_init && printf "%s\n" "$LAB_RUN_TREE" && lab_paths_local_file price_list'
        for shell in SHELLS:
            with self.subTest(shell):
                script = self.lab.main / "tools" / "lab_paths.sh"
                result = self.lab.run([shell, "-c", f'BIKE_RUN="{run}"; BIKE_PRICES=/tmp/other.txt; . "{script}" && {call}'])
                self.assertEqual((result.returncode, result.stdout.splitlines()), (0, [run, str(self.prices)]), result.stderr)

    def test_last_line_without_a_line_feed(self):
        lines = [line for line in SETTINGS if "price_list" not in line] + [SETTINGS[8]]
        install(self.lab.main, settings_text(lines)[:-1])
        self.assert_answers("price_list", self.lab.main, self.prices)

    def test_same_name_for_a_folder_and_a_local_file(self):
        install(self.lab.main, settings_text(SETTINGS + [local("run", "private/run.txt")]))
        self.assert_answers("run", self.lab.main, self.lab.main / "private" / "run.txt")
        self.assertEqual(read_output(self.lab.python(self.lab.main).stdout)["run_tree"], str(self.lab.lab / "run"))

    def test_settings_of_the_module_not_of_the_current_folder(self):
        trap = self.lab.tmp / "trap"
        (trap / "hooks").mkdir(parents=True)
        (trap / "hooks" / "lab_paths.tsv").write_text(
            settings_text([line.replace("private/prices.txt", "trap.txt") for line in SETTINGS]), encoding="utf-8")
        (trap / "lab_paths.tsv").write_text("folders\n", encoding="utf-8")
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import lab_paths; "
                "c = lab_paths.resolve_or_exit()['content_root']; print(c); print(lab_paths.local_file('price_list', c))")
        results = {"python": self.lab.run([sys.executable, "-B", "-c", code, self.wt / "tools"], cwd=trap)}
        for shell in SHELLS:
            results[shell] = self.lab.shell(
                shell, self.wt, 'lab_paths_init && printf "%s\n" "$LAB_CONTENT_ROOT" && lab_paths_local_file price_list', cwd=trap)
        for language, result in results.items():
            with self.subTest(language):
                self.assertEqual((result.returncode, result.stdout.splitlines()), (0, [str(self.lab.main), str(self.prices)]),
                                 result.stderr)


if __name__ == "__main__":
    unittest.main()
