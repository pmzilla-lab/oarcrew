"""A declared setting or source that is malformed, empty or can never match refuses: it is never ignored in silence.

Every key and every source, for a push, a range of commits, a text and "count". Invented values only.

Not refused, on purpose (limits written elsewhere or in the last class): a labels section that is present but empty beside a full one, an
identifier under three characters beside a longer one, a generic name or a common word that meets no label, comment lines.
"""

import copy
import unittest
from concurrent.futures import ThreadPoolExecutor

from nc_case import AGREED, HELPER, IDENTITIES, LOCAL_ID, MARK, PRIVATE_URL, PRIVATE_URLS, WORDS_BRANCH, CheckCase, executable

WORKSPACE = "/srv/blorvex-lab"
VARIABLE = "BLORVEX_TOKEN"
BOTH = ["referential_teams", "catalogue_teams"]
GOOD_SECTION = "referential_teams:\n- name: Grumlo Quibbles\n"

# What replaces a value, by the type that the value should have.
WRONG_TEXT = (("mapping", {"a": "b"}), ("number", 4040), ("list", ["plain"]), ("null", None), ("boolean", True), ("empty text", ""))
WRONG_LIST = (("mapping", {"a": "b"}), ("bare text", "plain"), ("number", 4040), ("nested list", [["plain"]]), ("null", None),
              ("boolean", True), ("empty list", []), ("empty text", ""), ("empty item", [""]), ("number item", [4040]), ("null item", [None]))
WRONG_RECORD = (("bare text", "plain"), ("number", 4040), ("list", ["plain"]), ("null", None), ("boolean", True), ("empty mapping", {}),
                ("empty text", ""))
WRONG_BOOLEAN = (("text", "true"), ("number", 1), ("null", None), ("mapping", {"a": True}), ("list", [True]), ("empty text", ""))
MAY_BE_NULL = (("labels", "generic_file"), ("labels", "common_words"))


def wrong_for(value):
    return (WRONG_BOOLEAN if isinstance(value, bool) else WRONG_TEXT if isinstance(value, str)
            else WRONG_LIST if isinstance(value, list) else WRONG_RECORD)


def replaced(settings, place, value):
    changed = copy.deepcopy(settings)
    holder = changed
    for step in place[:-1]:
        holder = holder[step]
    holder[place[-1]] = value
    return changed


def places_of(value, place=()):
    """Every value of the settings, at any depth: (place, value)."""
    if place:
        yield place, value
    for step, inside in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
        yield from places_of(inside, (*place, step))


class EveryCommand(CheckCase):
    def setUp(self):
        super().setUp()
        self.words_commit = self.words_branch(self.repo)
        self.add()

    def full_settings(self):
        """Every key with a value, none left to "none": each can then be damaged."""
        hook = executable(self.root / "bin" / "other-hook", "import sys\nsys.stdin.read()\n")
        return dict(
            self.default_settings(), workspace_paths=[WORKSPACE], secret_variables=[{"name": VARIABLE, "suffix": True}],
            identities=[*IDENTITIES, {"name": "Quill Fenwick", "email": HELPER}],
            public_identity={"name": "Quill Fenwick", "email": HELPER},
            tolerated_line={"file": "README.md", "sentence": "Made by " + LOCAL_ID},
            forbidden_history={"branch": WORDS_BRANCH, "commit": self.words_commit}, other_hooks=[str(hook)])

    def runs(self):
        return (("push", 1, self.run_check), ("range", 2, self.run_range), ("text", 2, lambda: self.run_text("The queue is empty\n")),
                ("count", 2, lambda: self.author(["count"])))

    def run_all(self):
        """The result of each command, on one laid folder: they run together, for the time this suite takes."""
        self.arm()
        self.arm = lambda: None
        try:
            with ThreadPoolExecutor(4) as pool:
                started = [(command, code, pool.submit(run)) for command, code, run in self.runs()]
                return [(command, code, one.result()) for command, code, one in started]
        finally:
            del self.arm

    def all_refuse(self, *reasons, **labels):
        """The four commands refuse, for one of these reasons, and the state stays as it is."""
        before = self.state_path.read_bytes()
        results = self.run_all()
        after = self.state_path.read_bytes()
        self.state_path.write_bytes(before)
        for command, code, done in results:
            with self.subTest(command=command, **labels):
                self.assertEqual(done.returncode, code, done.text)
                self.assertTrue(any(MARK + reason in done.text for reason in reasons), done.text)
        with self.subTest(command="state", **labels):
            self.assertEqual(after, before)

    def all_pass(self, **labels):
        before = self.state_path.read_bytes()
        results = self.run_all()
        self.state_path.write_bytes(before)
        for command, _, done in results:
            with self.subTest(command=command, **labels):
                self.assertEqual(done.returncode, 0, done.text)


class SettingsOfAWrongType(EveryCommand):
    def test_the_settings_these_cases_damage_are_admitted_whole(self):
        self.settings(**self.full_settings())
        self.all_pass()

    def test_each_value_at_any_depth_replaced_by_another_type_or_emptied(self):
        full = self.full_settings()
        for place, value in places_of(full):
            for case, wrong in wrong_for(value):
                if wrong is None and place in MAY_BE_NULL:
                    continue
                self.settings(**replaced(full, place, wrong))
                self.all_refuse("settings: " + place[0], place=place, case=case)

    def test_a_wrong_item_after_a_right_one(self):
        full = self.full_settings()
        for place, value in places_of(full):
            if isinstance(value, list):
                for case, wrong in (("number", 4040), ("null", None), ("nested list", [value[0]]), ("empty text", ""), ("empty mapping", {})):
                    self.settings(**replaced(full, place, [*value, wrong]))
                    self.all_refuse("settings: " + place[0], place=place, case=case)

    def test_a_record_with_a_key_left_out_or_misspelt(self):
        full = self.full_settings()
        for place, value in places_of(full):
            if not isinstance(value, dict):
                continue
            for name in value:
                left = {key: inside for key, inside in value.items() if key != name}
                for case, record in (("left out", left), ("misspelt", {**left, name + "s": value[name]}), ("one more", {**value, "note": "x"})):
                    self.settings(**replaced(full, place, record))
                    self.all_refuse("settings: " + place[0], place=place, name=name, case=case)


class SettingsThatCanNeverMatch(EveryCommand):
    def refuse_each(self, key, values):
        full = self.full_settings()
        for value in values:
            self.settings(**dict(full, **{key: value}))
            self.all_refuse("settings: " + key, value=value)

    def test_a_secret_variable_that_is_not_a_bare_name(self):
        good = {"name": VARIABLE, "suffix": True}
        names = ("TOKEN=", "TOKEN:", "$TOKEN", "$" + "{TOKEN}", "%TOKEN%", '"TOKEN"', "TOKEN*", "export TOKEN", " TOKEN", "TOKEN ",
                 "TOKEN\n", " ")
        self.refuse_each("secret_variables", [[good, {"name": name, "suffix": suffix}] for name in names for suffix in (False, True)])

    def test_a_secret_variable_with_a_suffix_whose_name_already_ends_with_its_sign(self):
        self.refuse_each("secret_variables", [[{"name": "TOKEN_", "suffix": True}]])

    def test_a_forbidden_branch_that_git_cannot_name_so(self):
        self.refuse_each("forbidden_history", [{"branch": branch, "commit": self.words_commit} for branch in (
            "refs/heads/" + WORDS_BRANCH, "refs/remotes/origin/" + WORDS_BRANCH, "/" + WORDS_BRANCH, WORDS_BRANCH + "/", "private/*",
            "private words", "private..words", "private~1", "private:words", WORDS_BRANCH + "\n", " ")])

    def test_a_forbidden_commit_that_is_not_a_full_number(self):
        self.refuse_each("forbidden_history", [{"branch": WORDS_BRANCH, "commit": commit} for commit in (
            self.words_commit[:12], self.words_commit.upper().replace("0", "A"), self.words_commit + "\n", " " + self.words_commit, "HEAD")])

    def test_a_workspace_path_that_no_text_holds(self):
        self.refuse_each("workspace_paths", [[WORKSPACE, path] for path in (
            "/", "//", "/./", "/srv/..", "/srv/quillfox/*", "/srv/quillfox\n", "/srv/quillfox ", "srv/quillfox", "~/quillfox", "$HOME/quillfox")])

    def test_a_tolerated_file_that_is_no_path_of_a_repository(self):
        self.refuse_each("tolerated_line", [{"file": path, "sentence": "Made by " + LOCAL_ID} for path in (
            "/README.md", "./README.md", "../README.md", "docs//README.md", "docs/../README.md", "docs/", ".")])

    def test_a_tolerated_sentence_of_more_than_one_line(self):
        self.refuse_each("tolerated_line", [{"file": "README.md", "sentence": sentence} for sentence in (
            "Made by\n" + LOCAL_ID, "Made by %s\n" % LOCAL_ID)])

    def test_an_identity_that_no_commit_can_hold(self):
        address = "vex@example.invalid"
        self.refuse_each("identities", [[*self.full_settings()["identities"], entry] for entry in (
            {"name": "Vex <vex>", "email": address}, {"name": "Vex\n", "email": address}, {"name": " ", "email": address},
            {"name": "Vex", "email": "<%s>" % address}, {"name": "Vex", "email": address + " "}, {"name": "Vex", "email": address + "\n"},
            {"name": "Vex", "email": " "}, {"name_prefix": " Vex", "email": address}, {"name_prefix": " ", "email": address},
            {"name_prefix": "Vex<", "email": address})])

    def test_a_public_identity_that_is_not_exactly_an_agreed_one(self):
        self.refuse_each("public_identity", [
            {"name": "quill fenwick", "email": HELPER}, {"name": "Quill Fenwick ", "email": HELPER}, {"name": "Quill Fenwick", "email": AGREED},
            {"name": "Claude", "email": HELPER}, {"name_prefix": "Claude", "email": HELPER}])

    def test_an_address_with_a_space_or_a_line_break_around_it(self):
        self.refuse_each("remote_urls", [[*PRIVATE_URLS, address] for address in (" ", " " + PRIVATE_URL, PRIVATE_URL + " ", PRIVATE_URL + "\n")])
        public = str(self.public)
        self.refuse_each("replay_url", [" ", " " + public, public + " ", public + "\n"])


class SourceFilesThatCannotBeSearched(EveryCommand):
    def files(self):
        """(source, file, reason of the refusal)"""
        return (*((kind, path, kind) for kind, path in self.sources.items()),
                ("generic names", self.generic_path, "team extract"), ("common words", self.common_path, "team extract"))

    def damaged(self, content, only=None):
        for source, path, reason in self.files():
            if only and source not in only:
                continue
            saved = path.read_bytes()
            if content is None:
                path.unlink()
            elif content == "folder":
                path.unlink()
                path.mkdir()
            else:
                path.write_bytes(content(saved) if callable(content) else content)
            # an absent or replaced common-word file is found first by its fingerprint
            self.all_refuse(reason, *(["laid file altered"] if source == "common words" else []), source=source)
            if path.is_dir():
                path.rmdir()
            path.write_bytes(saved)

    def test_absent(self):
        self.damaged(None)

    def test_a_folder_in_its_place(self):
        self.damaged("folder")

    def test_empty(self):
        self.damaged(b"")

    def test_blank_lines_only(self):
        self.damaged(b"\n   \n\t\n")

    def test_comments_only(self):
        self.damaged(b"# Zimwat\n  # Vortexia\n")

    def test_not_utf8(self):
        self.damaged(lambda saved: saved + b"\xff\xfe\n")

    def test_utf16_without_its_mark_whose_entries_no_text_holds(self):
        self.damaged(lambda saved: saved.decode("utf-8").encode("utf-16-le"))

    def test_utf16_without_its_mark_in_plain_letters(self):
        self.damaged("Zimwat\nVortexia\n".encode("utf-16-le"), only=("names list", "identifiers file"))

    def test_an_invisible_character_only(self):
        self.damaged("\N{ZERO WIDTH SPACE}\N{ZERO WIDTH SPACE}\N{ZERO WIDTH SPACE}\n".encode(), only=("names list", "identifiers file"))

    def test_the_second_of_two_files_is_read_like_the_first(self):
        second = self.lab / "second.txt"
        for key, first, reason in (("names", [str(self.sources["names list"])], "names list"),
                                   ("identifiers", [str(self.sources["identifiers file"])], "identifiers file")):
            self.settings(**{key: [*first, str(second)]})
            for case, content in (("absent", None), ("empty", ""), ("comments only", "# Zimwat\n")):
                second.unlink(missing_ok=True)
                if content is not None:
                    second.write_text(content)
                self.all_refuse(reason, key=key, case=case)


class LabelsFileOfAWrongShape(EveryCommand):
    def test_a_declared_section_that_is_not_a_list_of_labels_beside_a_right_one(self):
        self.settings(labels=self.labels(sections=BOTH))
        for case, section in (
                ("mapping", "\n  name: Vortexia Labs"), ("mapping by team", "\n  first:\n    name: Vortexia Labs"), ("empty mapping", " {}"),
                ("bare text", " Vortexia Labs"), ("one word", " Vortexia"), ("empty text", " ''"), ("number", " 4040"), ("zero", " 0"), ("boolean", " false"),
                ("nested list", "\n- - name: Vortexia Labs"), ("number item", "\n- 4040"), ("null item", "\n-"),
                ("empty item", "\n- ''"), ("item without a name", "\n- title: Vortexia Labs"), ("null name", "\n- name:"),
                ("number name", "\n- name: 4040"), ("list name", "\n- name: [Vortexia Labs]"), ("mapping name", "\n- name: {a: Vortexia Labs}"),
                ("blank name", "\n- name: '  '")):
            self.sources["team extract"].write_text(GOOD_SECTION + "catalogue_teams:" + section + "\n")
            self.all_refuse("team extract", case=case)

    def test_a_file_that_is_not_a_mapping(self):
        for case, text in (("list", "- name: Vortexia Labs\n"), ("bare text", "Vortexia Labs\n"), ("number", "4040\n"),
                           ("two documents", GOOD_SECTION + "---\n" + GOOD_SECTION), ("section written twice", GOOD_SECTION * 2)):
            self.sources["team extract"].write_text(text)
            self.all_refuse("team extract", case=case)

    def test_a_declared_section_name_that_the_file_cannot_hold(self):
        for name in ("referential_teams:", " referential_teams", "referential_teams\n", "Referential_teams", " "):
            self.settings(labels=self.labels(sections=["referential_teams", name]))
            self.all_refuse("team extract", "settings: labels", name=name)


class CaseAuthorOfAWrongShape(EveryCommand):
    def test_a_value_that_is_not_one_text(self):
        for case, text in (
                ("absent key", "writer: Quillfox\n"), ("key deeper", "case:\n  author: Quillfox\n"), ("no value", "author:\n"),
                ("empty text", "author: ''\n"), ("blank text", "author: '   '\n"), ("comment only", "author: # Quillfox\n"),
                ("mapping", "author:\n  name: Quillfox\n"), ("mapping on the line", "author: {name: Quillfox}\n"),
                ("list", "author:\n- Quillfox\n"), ("list on the line", "author: [Quillfox]\n"), ("two characters", "author: zq\n"),
                ("written twice", "author: Quillfox\nauthor: Quillfox\n")):
            self.sources["case author"].write_text(text)
            self.all_refuse("case author", case=case)

    def test_a_declared_key_that_the_file_cannot_hold(self):
        for key in ("author:", " author", "author ", "author\n", "case.author", "Author", " "):
            self.settings(identifiers=[str(self.sources["identifiers file"]), {"file": str(self.sources["case author"]), "key": key}])
            self.all_refuse("case author", "settings: identifiers", key=key)


class WhatOnlyAPushReads(EveryCommand):
    def test_another_hook_that_cannot_run_after_one_that_can(self):
        good = self.full_settings()["other_hooks"]
        folder, plain, empty = (self.root / "bin" / name for name in ("folder", "plain", "empty"))
        folder.mkdir()
        plain.write_text("#!/bin/sh\nexit 0\n")
        empty.write_text("")
        empty.chmod(0o755)
        for hook in (self.root / "bin" / "absent", folder, plain, empty):
            with self.subTest(hook=hook.name):
                self.settings(other_hooks=[*good, str(hook)])
                self.refused("other hook")

    def test_a_forbidden_commit_that_is_no_commit_of_this_repository(self):
        tree = self.git(self.repo, "rev-parse", "HEAD^{tree}")
        for case, commit in (("zeros", "0" * 40), ("unknown", "2" * 40), ("a folder", tree)):
            with self.subTest(case=case):
                self.settings(forbidden_history={"branch": WORDS_BRANCH, "commit": commit})
                self.refused("forbidden history")


class SeveralNamesFiles(EveryCommand):
    """Each names file against the count recorded for it, never against the sum."""

    def setUp(self):
        super().setUp()
        self.first, self.second = self.lab / "first.txt", self.lab / "second.txt"
        self.settings(names=[str(self.first), str(self.second)])

    def fill(self, first, second):
        for path, word, size in ((self.first, "Vorn", first), (self.second, "Quib", second)):
            path.write_text("# invented\n" + "".join("%s%dlex\n" % (word, number) for number in range(size)))

    def record(self, first, second):
        self.fill(first, second)
        done = self.author(["count"])
        self.assertEqual(done.returncode, 0, done.text)
        return done

    def checks_refuse(self, reason, **labels):
        for command, code, run in self.runs()[:3]:   # "count" is what records a new number
            with self.subTest(command=command, **labels):
                done = run()
                self.assertEqual(done.returncode, code, done.text)
                self.assertIn(MARK, done.text)
                self.assertRegex(done.text, reason)

    def test_one_file_cut_to_near_nothing_refuses_whatever_the_other_holds(self):
        self.record(20, 20)
        for case, sizes in (("second cut", (20, 1)), ("first cut", (1, 20)), ("second cut, first grown", (60, 1)),
                            ("just under half", (20, 9))):
            self.fill(*sizes)
            self.checks_refuse("names list", case=case)

    def test_a_small_file_beside_a_large_one_is_protected_too(self):
        self.record(200, 10)
        self.fill(200, 1)
        self.checks_refuse("names list")

    def test_half_of_each_file_is_admitted(self):
        self.record(20, 20)
        self.fill(10, 10)
        self.all_pass()

    def test_the_order_of_the_files_in_the_settings_does_not_matter(self):
        self.record(20, 3)
        self.settings(names=[str(self.second), str(self.first)])
        self.all_pass()

    def test_a_file_without_its_own_recorded_count_refuses_and_names_count(self):
        self.settings(names=[str(self.first)])
        self.record(20, 20)
        self.settings(names=[str(self.first), str(self.second)])
        self.checks_refuse(r"check_names\.py count", case="file added since")
        self.write_state(self.base, {"names": 40, "labels": 1})
        self.checks_refuse(r"check_names\.py count", case="only the sum recorded")

    def test_count_warns_when_one_file_got_shorter_and_the_other_longer(self):
        self.assertNotIn("warning", self.record(20, 20).text.lower())
        self.assertIn("warning", self.record(60, 1).text.lower())


class WrittenLimits(EveryCommand):
    """Forms that stay admitted: a refusal added for the cases above must not take them."""

    def test_comments_blank_lines_and_an_entry_that_only_an_exception_would_use(self):
        for path in (self.sources["names list"], self.sources["identifiers file"], self.generic_path, self.common_path):
            path.write_text("# invented\n\n" + path.read_text(encoding="utf-8") + "  # end\n", encoding="utf-8")
        self.generic_path.write_text("Unused Generic Entry\n")   # an exception that meets no label makes nothing looser
        self.all_pass()

    def test_unusual_but_usable_settings(self):
        full = self.full_settings()
        for case, changes in (
                ("a name in small letters", {"secret_variables": [{"name": "blorvex_token", "suffix": False}]}),
                ("a name with a hyphen, as a key", {"secret_variables": [{"name": "blorvex-token", "suffix": False}]}),
                ("a final _ without a suffix", {"secret_variables": [{"name": "BLORVEX_", "suffix": False}]}),
                ("a branch that no longer exists", {"forbidden_history": {"branch": "private/gone", "commit": self.words_commit}}),
                ("a prefix that ends with a space", {"identities": [*full["identities"], {"name_prefix": "Vex ", "email": HELPER}]}),
                ("a workspace that does not exist, with a final /", {"workspace_paths": ["/srv/quillfox lab/"]}),
                ("a tolerated file in a folder", {"tolerated_line": {"file": "docs/a b.md", "sentence": "Made by " + LOCAL_ID}}),
                ("no exception file", {"labels": self.labels(generic_file=None, common_words=None)})):
            self.settings(**dict(full, **changes))
            self.all_pass(case=case)


if __name__ == "__main__":
    unittest.main()
