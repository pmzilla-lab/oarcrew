"""
Heavy suites put off, on the fictitious project: scopes, marks of a group, suites never put off.

    python3 -m unittest discover -s tests/suite_search -v
"""
import unittest

from search_case import SearchCase, scope

HEAVY = "full_tour"


class Scopes(SearchCase):
    def test_a_path_is_in_a_scope_by_name_folder_pattern_or_prefix_unless_excluded(self):
        self.configure()
        group = scope([HEAVY], folders=("checks/full_tour/",), patterns=(r"data/[a-z]+\.csv",), prefixes=("bin/heavy_",),
                      excluded=("bin/heavy_but_light.sh",))
        for path in ("lib/a.py", "checks/full_tour/x.py", "data/prices.csv", "bin/heavy_load.sh"):
            self.assertTrue(self.search._in_scope(path, HEAVY, group, {"lib/a.py"}), path)
        for path in ("lib/b.py", "data/prices.csv.old", "bin/heavy_but_light.sh"):
            self.assertFalse(self.search._in_scope(path, HEAVY, group, {"lib/a.py"}), path)

    def test_the_doubt_rule_needs_a_path_named_by_the_group_alone(self):
        self.suite("panel", "open('data/shared.csv'); open('data/own.csv')\n")
        self.suite("desk", "open('data/shared.csv')\n")
        self.suite("apart", "open('data/own.csv')\n")
        self.configure(is_isolated_suite=lambda name, families=None: name == "apart")
        texts = self.search.suite_texts(self.root)
        self.assertTrue(self.search._named_only_by_doubt_group("data/own.csv", texts, ["panel"]))
        self.assertFalse(self.search._named_only_by_doubt_group("data/shared.csv", texts, ["panel"]))
        self.assertFalse(self.search._named_only_by_doubt_group("guide/own.csv", texts, ["panel"]))
        self.assertFalse(self.search._named_only_by_doubt_group("data/none.csv", texts, ["panel"]))

    def test_the_doubt_rule_leaves_a_path_the_entry_maps_to_a_package_suite(self):
        self.suite("panel", "open('web/view.csv')\n")

        def mapped(path, suites, package_suites):
            return {name: "package" for folder, name in package_suites.items() if path.startswith(folder + "/")}

        for packages, alone in (({}, True), ({"web": "web_suite"}, False)):
            with self.subTest(packages=packages):
                self.configure(mapped_suites=mapped, package_suites=packages)
                texts = self.search.suite_texts(self.root)
                self.assertIs(self.search._named_only_by_doubt_group("web/view.csv", texts, ["panel"]), alone)


class PutOff(SearchCase):
    def setUp(self):
        super().setUp()
        self.suite(HEAVY)
        self.suite("counter")

    def heavy(self, **more):
        return {"tour": scope([HEAVY], exact=("lib/route.py",), chosen_when_touched=True, **more)}

    def defer(self, *paths, reasons=None, **changed):
        changed.setdefault("scopes", self.heavy())
        self.configure(**changed)
        return self.search.defer_heavy_suites(self.root, list(paths), {} if reasons is None else reasons)

    def test_a_heavy_suite_is_put_off_then_kept_with_its_reason(self):
        self.assertEqual(self.defer("lib/other.py"), [HEAVY])
        reasons = {}
        self.assertEqual(self.defer("lib/other.py", "lib/route.py", reasons=reasons), [])
        self.assertEqual(reasons, {HEAVY: ["scope touched (lib/route.py)"]})

    def test_a_module_imported_by_the_scope_is_in_the_scope(self):
        self.add("lib/route.py", "import grade\n")
        self.add("lib/grade.py")
        self.assertEqual(self.defer("lib/grade.py"), [])

    def test_a_suite_never_put_off_stays(self):
        self.assertEqual(self.defer("lib/other.py", never_deferred={HEAVY}), [])

    def test_unknown_kept_suites_put_nothing_off_and_an_empty_set_does_not(self):
        self.assertEqual(self.defer("lib/other.py", never_deferred=None), [])
        self.assertEqual(self.defer("lib/other.py", never_deferred=set()), [HEAVY])

    def test_imports_not_followed_put_nothing_off(self):
        self.assertEqual(self.defer("lib/other.py", module_rules=None), [])

    def test_empty_scopes_put_nothing_off(self):
        self.assertEqual(self.defer("lib/other.py", scopes={}), [])

    def test_a_group_without_any_path_is_refused_like_a_missing_value(self):
        with self.assertRaises(self.search.SettingError) as refused:
            self.configure(scopes={"tour": scope([HEAVY])})
        self.assertIn("scopes", str(refused.exception))

    def test_a_group_with_a_missing_or_unknown_key_is_refused(self):
        complete = self.heavy()["tour"]
        missing = {key: value for key, value in complete.items() if key != "excluded"}
        for case, group in (("missing", missing), ("unknown", {**complete, "colour": "red"})):
            with self.subTest(case), self.assertRaises(self.search.SettingError) as refused:
                self.configure(scopes={"tour": group})
            self.assertIn("scopes", str(refused.exception))

    def test_a_suite_whose_test_names_a_path_outside_every_scope_is_kept(self):
        self.suite(HEAVY, "open('data/map.csv')\n")
        self.assertEqual(self.defer("data/map.csv"), [])


class SafetyNet(SearchCase):
    def setUp(self):
        super().setUp()
        self.suite("counter")

    def defer(self, path):
        self.configure(scopes={"tour": scope([HEAVY], exact=("lib/route.py",))})
        return self.search.defer_heavy_suites(self.root, [path], {})

    def test_a_suite_whose_test_imports_a_module_outside_every_scope_is_kept(self):
        self.add("lib/grade.py")
        self.suite(HEAVY, "import grade\n")
        self.assertEqual(self.defer("lib/grade.py"), [])

    def test_the_path_without_a_net_is_not_kept_by_a_test_that_names_it(self):
        self.suite(HEAVY, "open('lists/elsewhere.txt')\n")
        self.assertEqual(self.defer("lists/elsewhere.txt"), [HEAVY])


class WorkshopGroup(SearchCase):
    MEMBERS = ["panel", "panel_web"]

    def setUp(self):
        super().setUp()
        self.suite("panel", "open('data/map.csv')\n")
        self.suite("panel_web")

    def group(self, **more):
        more.setdefault("exact", ("lib/panel.py",))
        return {"panel": scope(self.MEMBERS, workshop_group=True, member_folder="checks/{suite}/", **more)}

    def defer(self, *paths, reasons=None, scopes=None):
        self.configure(scopes=scopes or self.group())
        return self.search.defer_heavy_suites(self.root, list(paths), {} if reasons is None else reasons)

    def test_it_has_no_safety_net_from_a_test_that_names_the_path(self):
        self.assertEqual(self.defer("data/map.csv"), self.MEMBERS)

    def test_the_other_groups_keep_their_net_on_a_path_it_alone_holds(self):
        self.suite("full_tour", "open('lib/panel.py')\n")
        scopes = self.group()
        scopes["tour"] = scope(["full_tour"], exact=("lib/route.py",))
        self.assertEqual(self.defer("lib/panel.py", scopes=scopes), [])
        scopes = self.group(exact=("lib/else.py",))
        scopes["tour"] = scope(["full_tour"], exact=("lib/route.py",))
        self.assertEqual(self.defer("lib/panel.py", scopes=scopes), self.MEMBERS)

    def test_the_test_folder_of_a_family_member_just_deleted_counts(self):
        self.add("lists/families.txt", "panel panel_gone\n")
        self.assertEqual(self.defer("checks/panel_gone/check.py"), [])

    def test_a_group_the_repository_holds_in_part_announces_no_unchosen_member(self):
        del self.suites["panel_web"]
        self.assertEqual(self.defer("lib/other.py"), [])
        self.assertEqual(self.defer("lib/other.py", reasons={"panel_web": ["x"], "panel": ["x"]}), ["panel"])

    def test_a_learnt_link_to_one_member_keeps_the_whole_group(self):
        self.assertEqual(self.defer("lib/other.py", reasons={"panel": ["lib/other.py (learnt link)"]}), [])

    def test_kept_in_doubt_only_when_no_scope_holds_the_path(self):
        self.assertEqual(self.defer("data/map.csv", scopes=self.group(kept_in_doubt=True)), [])


class Settings(SearchCase):
    def test_each_value_of_the_closed_list_is_required_and_named(self):
        for name in self.values():
            values = self.values()
            del values[name]
            with self.subTest(name), self.assertRaises(self.search.SettingError) as refused:
                self.search.configure(**values)
            self.assertIn(name, str(refused.exception))

    def test_a_value_of_another_type_is_refused_and_named(self):
        wrong = {"label": None, "suites": ["counter"], "read_suffixes": 3, "scopes": None, "never_deferred": "counter",
                 "is_documentation": "guide/", "package_suites": None, "list_error": "ListError"}
        for name, value in wrong.items():
            with self.subTest(name), self.assertRaises(self.search.SettingError) as refused:
                self.configure(**{name: value})
            self.assertIn(name, str(refused.exception))

    def test_a_value_outside_the_list_is_refused_and_named(self):
        with self.assertRaises(self.search.SettingError) as refused:
            self.configure(extra_setting=1)
        self.assertIn("extra_setting", str(refused.exception))


if __name__ == "__main__":
    unittest.main()
