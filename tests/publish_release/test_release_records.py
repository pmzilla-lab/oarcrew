"""Record, registry, candidate, reserves and settings of a publication (requirements 1, 4 and 7).

    python3 -I -B -m unittest discover -s tests/publish_release -q

Everything goes through the laid commands, on throwaway repositories and invented data. No network.
"""
import hashlib
import json
import unittest

from release_case import NOTES, SCOPE, TAG, TOOLS, COMMAND, INSTALLER, ReleaseCase


class Record(ReleaseCase):
    def setUp(self):
        super().setUp()
        self.lay()
        self.audit(self.start)

    def only_record(self):
        (path, content), = self.record_files().items()
        return path, json.loads(content)

    def test_record_holds_what_was_judged(self):
        self.record(self.start, reserves=[{"text": "A title is cut", "visible": True}])
        _, record = self.only_record()
        self.assertEqual(record["commit"], self.start)
        self.assertEqual(record["tree"], self.git(self.repo, "rev-parse", self.start + "^{tree}"))
        self.assertEqual((record["verdict"], record["e2e_green"], record["mac_replay"]), ("green", 12, "green"))
        self.assertEqual(record["reserves"], [{"text": "A title is cut", "visible": True}])
        self.assertEqual(record["checks"], {"whole-bike-check": "green"})
        self.assertEqual(record["edition"]["files"], ["README.md", "app/bikes.py", "tools/ring.sh"])
        for value in (record["edition"]["sha256"], record["script"], record["settings"]):
            self.assertRegex(value, r"^[0-9a-f]{64}$")

    def test_registry_receives_the_fingerprint_of_the_record(self):
        before = self.registry.read_bytes()
        self.record(self.start)
        after = self.registry.read_bytes()
        self.assertTrue(after.startswith(before))
        line = json.loads(after[len(before):])
        self.assertEqual((line["kind"], line["commit"]), ("record", self.start))
        self.assertRegex(line["sha256"], r"^[0-9a-f]{64}$")

    def test_record_is_never_rewritten(self):
        self.record(self.start)
        records, registry = self.record_files(), self.registry.read_bytes()
        self.assertNotEqual(self.try_record(self.start, e2e_green=99).returncode, 0)
        self.assertEqual((self.record_files(), self.registry.read_bytes()), (records, registry))

    def test_results_missing_or_unknown_write_nothing(self):
        for changes in ({"e2e_green": None}, {"e2e_green": "12"}, {"verdict": "fine"}, {"surprise": 1}, {"commit": self.start[:7]}):
            with self.subTest(changes=changes):
                self.assertNotEqual(self.try_record(self.start, **changes).returncode, 0)
                self.assertEqual(self.record_files(), {})

    def test_no_e2e_on_this_commit(self):
        self.record(self.start, e2e_green=0)
        self.expect_not_ready("e2e: no green on this commit")

    def test_green_e2e_of_an_older_commit_does_not_count(self):
        self.record(self.start)
        later = self.commit({"app/bikes.py": "BIKES = 5\n"})
        self.review(self.start, later)
        self.record(later, e2e_green=0)
        self.expect_candidate(self.start)

    def test_red_or_broken_results_are_not_publishable(self):
        for changes in ({"verdict": "red"}, {"verdict": "broken"}, {"mac_replay": "red"}, {"mac_replay": "not_run"}):
            with self.subTest(changes=changes):
                self.world_up()
                self.lay()
                self.audit(self.start)
                self.record(self.start, **changes)
                self.expect_not_ready()

    def test_mac_replay_is_asked_only_when_the_project_requires_it(self):
        self.lay(self.tmp / "without-mac", mac_replay_required=False)
        self.record(self.start, mac_replay="not_run")
        self.expect_candidate(self.start)

    def test_check_broken_or_red_at_night_is_never_green(self):
        for state, world in (("red", {}), ("broken", {"check": "unknown code"})):
            with self.subTest(state=state):
                self.world_up()
                self.lay()
                self.audit(self.start)
                if state == "red":
                    (self.fakes / "names.txt").write_text("Bikes\n", encoding="utf-8")
                self.world(**world)
                self.record(self.start)
                self.assertEqual(self.only_record()[1]["checks"], {"whole-bike-check": state})
                self.world()
                (self.fakes / "names.txt").write_text("Listedperson\n", encoding="utf-8")
                self.expect_not_ready("whole-bike-check")


class Candidate(ReleaseCase):
    def setUp(self):
        super().setUp()
        self.lay()

    def judged(self, *commits):
        for commit in commits:
            self.record(commit)

    def test_audited_and_green(self):
        self.audit(self.start)
        self.judged(self.start)
        self.expect_candidate(self.start)

    def test_most_recent_publishable_commit_while_main_goes_on(self):
        self.audit(self.start)
        second = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.commit({"app/bikes.py": "BIKES = 5\n"})
        self.review(self.start, second)
        self.judged(self.start, second)
        self.expect_candidate(second)

    def test_no_record(self):
        self.audit(self.start)
        self.expect_not_ready("no record")

    def test_commit_out_of_main(self):
        self.audit(self.start)
        self.git(self.repo, "checkout", "--quiet", "-b", "aside")
        (self.repo / "app/bikes.py").write_text("BIKES = 9\n", encoding="utf-8")
        self.git(self.repo, "commit", "--quiet", "-am", "aside")
        aside = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "checkout", "--quiet", "trunk-example")
        self.review(self.start, aside)
        self.judged(aside)
        self.expect_not_ready()

    def test_defect_without_fix_refuses_every_commit(self):
        self.audit(self.start)
        self.judged(self.start)
        later = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.note("defect", "--number", 7, "--point", 2, "--commit", later)
        self.expect_not_ready("defect 7 not fixed")
        self.expect(self.publish(), 78, "defect 7 not fixed")

    def test_fix_outside_the_candidate(self):
        self.audit(self.start)
        self.judged(self.start)
        fixed = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.note("defect", "--number", 7, "--point", 2, "--commit", self.start)
        self.note("fix", "--number", 7, "--commit", fixed)
        self.expect_not_ready("defect 7")
        self.judged(fixed)
        self.expect_not_ready("unreviewed gap: 1 commit")
        self.review(self.start, fixed)
        self.expect_candidate(fixed)

    def test_defect_seen_again_after_its_fix_is_open(self):
        self.audit(self.start)
        self.judged(self.start)
        for line in (("defect", "--number", 7, "--point", 1), ("fix", "--number", 7), ("defect", "--number", 7, "--point", 1)):
            self.note(*line, "--commit", self.start)
        self.expect_not_ready("defect 7 not fixed")

    def test_defect_named_only_by_a_review_is_open(self):
        self.audit(self.start)
        later = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, later, "--defect", 9)
        self.judged(later)
        self.expect_not_ready("defect 9 not fixed")

    def test_review_written_after_the_record(self):
        self.audit(self.start)
        later = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.judged(later)
        self.expect_not_ready("unreviewed gap: 1 commit")
        records = self.record_files()
        self.review(self.start, later)
        self.expect_candidate(later)
        self.assertEqual(self.record_files(), records)

    def test_commits_after_the_last_review(self):
        self.audit(self.start)
        seen = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, seen)
        for count in range(4):
            last = self.commit({"app/bikes.py": f"BIKES = {count + 10}\n"})
        self.judged(last)
        self.expect_not_ready("unreviewed gap: 4 commits since " + seen[:7])

    def test_hole_between_two_reviews(self):
        self.audit(self.start)
        chain = [self.commit({"app/bikes.py": f"BIKES = {count + 10}\n"}) for count in range(4)]
        self.review(self.start, chain[0])
        self.review(chain[2], chain[3])
        self.judged(chain[3])
        self.expect_not_ready("unreviewed gap: 2 commits")
        self.review(chain[0], chain[2])
        self.expect_candidate(chain[3])

    def test_audit_absent_or_partial(self):
        self.judged(self.start)
        self.expect_not_ready("full audit")
        for missing in SCOPE:
            with self.subTest(missing=missing):
                self.audit(self.start, [part for part in SCOPE if part != missing])
                self.expect_not_ready("full audit")
        self.audit(self.start)
        self.expect_candidate(self.start)

    def test_old_file_becoming_public_must_be_named(self):
        self.audit(self.start)
        later = self.commit({"published.txt": "README.md\napp/\ntools/\narchive/old.md\n"})
        self.review(self.start, later)
        self.judged(later)
        self.expect_not_ready("archive/old.md")
        self.review(self.start, later, "--file", "archive/old.md")
        self.expect_candidate(later)

    def test_registry_absent_or_unreadable(self):
        self.audit(self.start)
        self.judged(self.start)
        good = self.registry.read_bytes()
        unknown = json.dumps({"kind": "blessing", "commit": self.start}).encode() + b"\n"
        review = json.dumps({"kind": "review", "from": self.start, "to": "f" * 40, "files": [], "defects": []}).encode() + b"\n"
        for name, content in (("cut line", good + b'{"kind": "def'), ("not JSON", b"hello\n" + good), ("unknown kind", good + unknown),
                              ("unknown commit", good + review), ("empty", b""), ("absent", None)):
            with self.subTest(name=name):
                self.registry.unlink(missing_ok=True)
                if content is not None:
                    self.registry.write_bytes(content)
                self.expect_not_ready("registry" if name not in ("empty",) else "full audit")


class Notes(ReleaseCase):
    """The lines written in the registry by the agents."""

    def test_lines_are_only_added(self):
        self.lay()
        self.audit(self.start)
        for line in (("defect", "--number", 7, "--point", 1), ("fix", "--number", 7)):
            before = self.registry.read_bytes()
            self.note(*line, "--commit", self.start)
            after = self.registry.read_bytes()
            self.assertTrue(after.startswith(before))
            self.assertEqual(after.count(b"\n"), before.count(b"\n") + 1)

    def test_refused_lines_write_nothing(self):
        self.lay()
        self.audit(self.start)
        before = self.registry.read_bytes()
        whole = ("defect", "--number", 7, "--point", 2, "--commit", self.start)
        for args in ((*whole[:4], 4, *whole[5:]), (*whole, "--text", "a name"), (*whole[:-1], self.start[:7]), (*whole[:-1], "f" * 40),
                     ("fix", "--number", 8, "--commit", self.start), ("audit", "--commit", self.start, "--scope", "everything"),
                     ("review", "--from", self.start), ("blessing",)):
            with self.subTest(args=args):
                self.expect(self.tool("note", *args), 2)
                self.assertEqual(self.registry.read_bytes(), before)


class Reserves(ReleaseCase):
    """Requirement 7: out of the closed list, never a refusal."""

    def test_visible_reserve_enters_the_known_limits(self):
        self.ready(reserves=[{"text": "A title is cut on small screens", "visible": True}])
        self.expect(self.publish(), 0)
        head, limits = self.releases()[TAG]["body"].split("## Known limits")
        self.assertIn("- A title is cut on small screens", limits)
        self.assertIn("- No child seat.", limits)
        self.assertNotIn("A title is cut", head)
        self.assertEqual(self.notes.read_text(encoding="utf-8"), NOTES)

    def test_heading_is_added_when_the_notes_have_none(self):
        self.ready(reserves=[{"text": "A title is cut", "visible": True}])
        self.notes.write_text("# Bikes\n\nBaskets.\n", encoding="utf-8")
        self.expect(self.publish(), 0)
        self.assertIn("## Known limits\n\n- A title is cut", self.releases()[TAG]["body"])

    def test_added_known_limit_comes_before_the_closing_questions(self):
        self.ready(reserves=[{"text": "A title is cut", "visible": True}])
        self.notes.write_text("# Bikes\n\nBaskets.\n\n## Was it useful?\n\n- Did the baskets help?\n", encoding="utf-8")
        self.expect(self.publish(), 0)
        self.assertEqual(self.releases()[TAG]["body"], "# Bikes\n\nBaskets.\n\n## Known limits\n\n- A title is cut\n\n"
                                                      "## Was it useful?\n\n- Did the baskets help?\n")

    def test_invisible_reserve_leaves_the_notes_unchanged(self):
        candidate = self.ready(reserves=[{"text": "The mechanical proof is red", "visible": False}])
        self.expect_candidate(candidate)
        self.expect(self.publish(), 0)
        self.assertEqual(self.releases()[TAG]["body"], NOTES)


class Settings(ReleaseCase):
    def refused(self, settings):
        self.expect(self.try_lay(settings), 4)
        self.assertFalse(self.installed.exists())

    def test_missing_setting(self):
        for key in self.settings():
            with self.subTest(key=key):
                settings = self.settings()
                del settings[key]
                self.refused(settings)
        for section, key in (("build", "command"), ("text_check", "codes"), ("programs", "github"), ("hours", "to")):
            with self.subTest(section=section, key=key):
                settings = self.settings()
                del settings[section][key]
                self.refused(settings)

    def test_unknown_wrong_or_double_setting(self):
        nested = self.settings()
        nested["programs"]["surprise"] = "x"
        no_check = self.settings(checks=[])
        double = json.dumps(self.settings())[:-1] + ', "branch": "other"}'
        for name, settings in (("unknown", self.settings(surprise=1)), ("nested", nested), ("no check", no_check), ("double", double),
                               ("kind", self.settings(branch=3)), ("hours", self.settings(hours={"from": "25:00", "to": "26:00"})),
                               ("state", self.settings(checks=[dict(self.settings()["checks"][0], codes={"0": "fine"})])),
                               ("not JSON", "{")):
            with self.subTest(name=name):
                self.refused(settings)

    def test_lay_is_refused_in_a_session(self):
        self.expect(self.try_lay(CLAUDECODE="1"), 3)
        self.assertFalse(self.installed.exists())

    def test_tools_hold_no_value_of_the_example_project(self):
        values = []

        def leaves(value):
            for item in value.values() if isinstance(value, dict) else value:
                leaves(item) if isinstance(item, (dict, list)) else values.append(item)
        settings = self.settings()
        leaves([settings[key] for key in ("repository", "branch", "public_copy", "public_url", "public_slug", "identity_file",
                                         "registry", "records_folder", "pass_journal", "release_file", "refused_variables",
                                         "title", "commit_message", "tag_message")])
        values += [settings["checks"][0]["name"], settings["text_check"]["name"], settings["preconditions"][0]["name"],
                   settings["checks"][0]["finding"], TAG]
        # One more value, the name of a project, kept as (sha256, length) so that this file does not write it.
        digest, length = "d6c523e907eaee61e9c8454293bd9912d92f346974e05af23a94533297d82091", 7
        self.lay()
        sources = [TOOLS / COMMAND, TOOLS / INSTALLER, *self.installed.glob("*.py")]
        for source in sources:
            text = source.read_text(encoding="utf-8").lower()
            self.assertEqual([v for v in values if v.lower() in text], [], source.name)
            found = [i for i in range(len(text) - length + 1) if hashlib.sha256(text[i:i + length].encode()).hexdigest() == digest]
            self.assertEqual(found, [], source.name)


if __name__ == "__main__":
    unittest.main()
