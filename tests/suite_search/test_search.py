"""
The search of suites (tools/suite_search.py) alone, on a fictitious project: names, families, learnt links and imports.

    python3 -m unittest discover -s tests/suite_search -v

Standard library only, temporary folders: no network, no repository, no database, no home.
"""
import contextlib
import io
import unittest

from search_case import ListError, SearchCase

NAMED_PATH = "path named by its tests"


class TextsAndNames(SearchCase):
    def test_the_texts_of_a_suite_hold_every_place_folder_and_script(self):
        self.suite("backup", "# FROM_FOLDER\n")
        self.add("checks/backup/data.json", "FROM_DATA\n")
        self.script("backup", "# FROM_SCRIPT\n")
        self.configure()
        texts = self.search.suite_texts(self.root)
        self.assertEqual(set(texts), {"backup"})
        self.assertIn("FROM_FOLDER", texts["backup"])
        self.assertIn("FROM_SCRIPT", texts["backup"])
        self.assertNotIn("FROM_DATA", texts["backup"])

    def test_without_suffixes_every_file_of_a_suite_is_read(self):
        self.suite("backup")
        self.add("checks/backup/data.json", "FROM_DATA\n")
        self.configure(read_suffixes=None)
        self.assertIn("FROM_DATA", self.search.suite_texts(self.root)["backup"])

    def test_the_name_searched_drops_the_suffix_of_a_program_only(self):
        self.configure()
        self.assertEqual(self.search.searched_name("lib/rental.py"), "rental")
        self.assertEqual(self.search.searched_name("bin/close.sh"), "close")
        self.assertEqual(self.search.searched_name("data/prices.csv"), "prices.csv")


class SuitesOfAPath(SearchCase):
    def found(self, path):
        return self.search.suites_for_path(path, self.search.suite_texts(self.root))

    def test_a_suite_is_found_by_the_whole_path_or_by_the_name_alone(self):
        self.suite("counter", "open('lib/rental.py')\n")
        self.suite("desk", "import rental\n")
        self.suite("shop", "import rentals, pre_rental\n")
        self.configure()
        self.assertEqual(self.found("lib/rental.py"), {"counter": NAMED_PATH, "desk": "\"rental\" named by its tests"})

    def test_a_suite_with_a_folder_and_a_script_is_found_in_the_four_cases(self):
        self.suite("backup", "import from_folder\n")
        self.script("backup", "python3 lib/from_script.py\n")
        self.configure()
        self.assertEqual(self.found("lib/from_folder.py"), {"backup": "\"from_folder\" named by its tests"})
        self.assertEqual(self.found("lib/from_script.py"), {"backup": NAMED_PATH})
        self.assertEqual(self.found("checks/backup/check_backup.py"), {"backup": "path in the suite"})
        self.assertEqual(self.found("scripts/backup.sh"), {"backup": "listed shell test script"})

    def test_an_exact_only_path_is_searched_whole_and_takes_the_declared_suites(self):
        self.suite("counter", "open('sites/north/manifest.cfg')\n")
        self.suite("desk", "open('manifest.cfg')\n")
        self.suite("billing")
        self.configure(exact_only={"pattern": r"sites/[^/]+/manifest\.cfg", "suites": ["billing", "gone"], "reason": "manifest of one site"})
        self.assertEqual(self.found("sites/north/manifest.cfg"), {"counter": NAMED_PATH, "billing": "manifest of one site"})


class Families(SearchCase):
    FAMILIES = {"counter": ["counter_slow"]}

    def test_the_families_are_read_with_comments_and_repeated_lines(self):
        self.add("lists/families.txt", "# note\n\ncounter counter_slow # split\ncounter counter_slow counter_web\n")
        self.configure()
        self.assertEqual(self.search.read_families(self.root), {"counter": ["counter_slow", "counter_web"]})

    def test_no_list_of_families_means_no_family(self):
        self.configure()
        self.assertEqual(self.search.read_families(self.root), {})
        self.add("lists/families.txt", "counter counter_slow\n")
        self.configure(families_list=None)
        self.assertEqual(self.search.read_families(self.root), {})

    def test_a_wrong_line_of_families_is_refused_and_numbered(self):
        self.add("lists/families.txt", "counter counter_slow\nalone\n")
        self.configure()
        with self.assertRaises(ListError) as refused:
            self.search.read_families(self.root)
        self.assertIn("lists/families.txt, line 2", str(refused.exception))

    def test_the_origin_of_a_member_and_of_the_origin(self):
        self.configure()
        self.assertEqual(self.search.family_origin("counter_slow", self.FAMILIES), "counter")
        self.assertEqual(self.search.family_origin("counter", self.FAMILIES), "counter")
        self.assertIsNone(self.search.family_origin("desk", self.FAMILIES))

    def test_a_chosen_suite_brings_its_known_family(self):
        self.configure()
        reasons = {"counter_slow": ["its own reason"]}
        self.search.add_families(reasons, {"counter": ["counter_slow", "counter_gone"]}, {"counter", "counter_slow"})
        self.assertEqual(reasons, {"counter_slow": ["its own reason"], "counter": ["family of counter"]})

    def test_in_the_fallback_list_a_suite_kept_apart_brings_no_family(self):
        self.configure()
        fallback = {"counter": "kept apart (lib/x.py)"}
        self.search.add_fallback_families(fallback, self.FAMILIES, {"counter", "counter_slow"})
        self.assertEqual(fallback, {"counter": "kept apart (lib/x.py)"})
        fallback = {"counter": "named", "counter_slow": "kept apart (lib/x.py)"}
        self.search.add_fallback_families(fallback, self.FAMILIES, {"counter", "counter_slow"})
        self.assertEqual(fallback, {"counter": "named", "counter_slow": "family of counter"})


class LearntLinks(SearchCase):
    def test_a_path_brings_the_suites_the_table_links_to_it(self):
        self.suite("billing")
        self.add("lists/learnt.tsv", "# note\n\nlib/rental.py\tbilling\n")
        self.configure()
        self.assertEqual(self.search.read_learnt_table(self.root), {"lib/rental.py": ["billing"]})
        reasons = {"billing": ["first"]}
        self.search.add_learnt_links(self.root, ["lib/rental.py", "lib/other.py"], reasons)
        self.assertEqual(reasons, {"billing": ["first", "lib/rental.py (learnt link)"]})

    def test_a_link_to_an_unknown_suite_is_ignored_and_named_with_the_label(self):
        self.add("lists/learnt.tsv", "lib/rental.py\tgone\n")
        self.configure()
        reasons, errors = {}, io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.search.add_learnt_links(self.root, ["lib/rental.py"], reasons)
        self.assertEqual(reasons, {})
        self.assertIn("pick : learnt link ignored", errors.getvalue())
        self.assertIn("gone", errors.getvalue())

    def test_a_wrong_line_of_the_table_is_refused_and_numbered(self):
        self.add("lists/learnt.tsv", "lib/rental.py billing\n")
        self.configure()
        with self.assertRaises(ListError) as refused:
            self.search.read_learnt_table(self.root)
        self.assertIn("lists/learnt.tsv, line 1", str(refused.exception))

    def test_no_table_means_no_link(self):
        self.add("lists/learnt.tsv", "lib/rental.py\tbilling\n")
        self.configure(learnt_table=None)
        self.assertEqual(self.search.read_learnt_table(self.root), {})


class NameFamilyAndLink(SearchCase):
    def test_a_changed_file_gives_three_suites_each_with_its_reason(self):
        self.suite("counter", "import rental\n")
        self.suite("counter_slow")
        self.suite("billing")
        self.add("lists/families.txt", "counter counter_slow\n")
        self.add("lists/learnt.tsv", "lib/rental.py\tbilling\n")
        self.configure()
        path = "lib/rental.py"
        found = self.search.suites_for_path(path, self.search.suite_texts(self.root))
        reasons = {name: [f"{path} ({reason})"] for name, reason in found.items()}
        self.search.add_learnt_links(self.root, [path], reasons)
        self.search.add_families(reasons, self.search.read_families(self.root), set(self.suites))
        self.assertEqual(reasons, {"counter": ["lib/rental.py (\"rental\" named by its tests)"],
                                   "billing": ["lib/rental.py (learnt link)"],
                                   "counter_slow": ["family of counter"]})


class Imports(SearchCase):
    def test_only_a_file_of_the_declared_folder_is_a_module(self):
        self.configure()
        self.assertEqual(self.search._module_name("lib/rental.py"), "rental")
        for path in ("lib/sub/rental.py", "other/rental.py", "lib/rental.txt", "lib/.py"):
            self.assertIsNone(self.search._module_name(path), path)

    def test_an_import_counts_and_a_mention_does_not(self):
        self.configure()
        self.assertTrue(self.search._imports("x = 1\nimport rental\n", "rental"))
        self.assertTrue(self.search._imports("from rental import price\n", "rental"))
        self.assertFalse(self.search._imports("# the rental desk\nimport rentals\n", "rental"))

    def test_the_closure_follows_the_imports_from_file_to_file(self):
        self.add("lib/rental.py", "import price\n")
        self.add("lib/price.py", "from tax import rate\n")
        self.add("lib/tax.py")
        self.add("lib/unused.py")
        self.configure()
        self.assertEqual(self.search._import_closure(self.root, {"lib/rental.py", "data/x.csv"}),
                         {"lib/rental.py", "lib/price.py", "lib/tax.py", "data/x.csv"})


if __name__ == "__main__":
    unittest.main()
