"""Dry run and publication (requirements 3, 5, 6 and 8): every planted leak, every failure, a changed byte everywhere, a cut after each step.

    python3 -I -B -m unittest discover -s tests/publish_release -q

Throwaway repositories, a fake GitHub tool, invented data, no network.
"""
import hashlib
import json
import subprocess
import unittest

from fake_programs import KINDS
from release_case import IDENTITY, NOTES, TAG, ReleaseCase


class Published(ReleaseCase):
    def assert_published(self, candidate, former):
        """One new public commit, equal to the edition, both labels, one release."""
        public = self.git(self.public_remote, "rev-parse", "main")
        self.assertEqual(self.git(self.public_remote, "rev-parse", "main^"), former)
        self.assertEqual(self.git(self.public_remote, "rev-parse", TAG + "^{commit}"), public)
        for folder in (self.repo, self.private_remote):
            self.assertEqual(self.git(folder, "rev-parse", TAG + "^{commit}"), candidate)
        self.assertEqual(list(self.releases()), [TAG])
        self.assertEqual(self.git(self.copy, "rev-parse", "HEAD"), public)
        self.assertEqual(self.git(self.copy, "status", "--porcelain"), "")
        self.assertEqual(self.files_of(self.copy), self.files_of(self.edition(candidate)))

    def former(self):
        return self.git(self.public_remote, "rev-parse", "main")


class DryRun(Published):
    def written_in_the_repositories(self):
        """Every byte of the public copy and of the private repository, the index aside: git status may refresh it."""
        return {str(p): p.read_bytes() for folder in (self.copy, self.repo) for p in folder.rglob("*")
                if p.is_file() and p.name != "index"}

    def test_every_gap_is_listed(self):
        self.lay()
        self.audit(self.start)
        self.commit({"app/bikes.py": "BIKES = 4\n"})
        last = self.commit({"app/bikes.py": "BIKES = 5\n"})
        self.record(last)
        self.note("defect", "--number", 7, "--point", 2, "--commit", last)
        done = self.expect_not_ready("not publishable: 2 gaps: ", "defect 7 not fixed", "unreviewed gap: 2 commits")
        self.assertIn("; ", done.all)

    def test_nothing_changes_outside_the_journal(self):
        candidate = self.ready()
        outside, registry, records = self.outside_state(), self.registry.read_bytes(), self.record_files()
        frozen = {n: v for n, v in self.files_of(self.installed).items() if n != "journal.tsv"}
        written = self.written_in_the_repositories()
        self.expect_candidate(candidate)
        self.assertEqual(self.written_in_the_repositories(), written)   # the rehearsal commits and tags in throwaway copies only
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual((self.registry.read_bytes(), self.record_files()), (registry, records))
        self.assertEqual({n: v for n, v in self.files_of(self.installed).items() if n != "journal.tsv"}, frozen)
        self.assertIn(candidate, (self.installed / "journal.tsv").read_text(encoding="utf-8"))
        committed = [call for call in self.calls("git", "commit") if call["public"]]
        sending = [call for call in self.calls("git", "push") if "--dry-run" not in call["argv"]]   # dry pushes play the guards
        self.assertEqual(sending + committed + self.calls("github", "release create"), [])

    def test_every_leak_and_failure_is_a_gap(self):
        self.ready()
        (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        self.expect_not_ready("app/bikes.py:1")
        (self.fakes / "names.txt").unlink()
        self.expect_not_ready("whole-bike-check", "broken")

    def test_what_could_not_be_verified_is_said(self):
        self.ready()
        self.world(github="down")
        self.expect(self.dry_run(), 78, "not verified: ")

    def test_missing_notes_are_a_gap(self):
        self.ready()
        self.notes.unlink()
        self.expect_not_ready("notes")


class Checks(Published):
    """Requirement 3, just before sending."""

    def refused(self, *texts, code=13, **options):
        outside = self.outside_state()
        done = self.publish(**options)
        self.expect(done, code, *texts)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        return done

    def test_every_kind_of_leak_in_the_edition(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.world_up()
                value = f"PLANTED-{kind}-VALUE"
                self.lay()
                self.audit(self.start)
                candidate = self.commit({"app/leak.md": f"fine\n{value}\n"})
                self.review(self.start, candidate)
                self.world(check="blind")   # the check of the night did not know this value yet
                self.record(candidate)
                self.world()
                done = self.refused("app/leak.md:2")
                self.assertNotIn(value, done.all + (self.installed / "journal.tsv").read_text(encoding="utf-8"))

    def test_name_listed_since_the_night(self):
        self.ready()
        (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        done = self.refused("app/bikes.py:1")
        self.assertNotIn("BIKES", done.all + (self.installed / "journal.tsv").read_text(encoding="utf-8"))

    def test_check_that_cannot_run_is_never_green(self):
        for name, world in (("list absent", {}), ("unknown code", {"check": "unknown code"})):
            with self.subTest(name=name):
                self.world_up()
                self.ready()
                self.world(**world)
                if not world:
                    (self.fakes / "names.txt").unlink()
                self.refused("broken")

    def test_check_too_long_or_absent_is_broken(self):
        for name, change in (("slow", {"time_limit": 1}), ("absent", {"command": ["/nonexistent/check", "{tree}"]})):
            with self.subTest(name=name):
                self.world_up()
                self.lay(checks=[{**self.settings()["checks"][0], **change}])
                self.audit(self.start)
                self.world(**({"check": "slow"} if name == "slow" else {}))
                self.record(self.start)
                self.world()
                self.expect_not_ready("whole-bike-check", "broken")

    def test_red_check_is_not_replayed(self):
        self.ready()
        (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        self.refused()
        folders = [call["argv"][0] for call in self.calls("check")]
        self.assertLessEqual(len(folders), 2)   # the whole check and the text check, once each at most

    def test_leak_in_each_text(self):
        value = "PLANTED-secret-VALUE"
        for name in ("notes", "title", "commit_message", "tag_message", "reserve"):
            with self.subTest(name=name):
                self.world_up()
                if name in ("notes", "reserve"):
                    self.ready(reserves=[{"text": value, "visible": True}] if name == "reserve" else [])
                    if name == "notes":
                        self.notes.write_text(NOTES + value + "\n", encoding="utf-8")
                else:
                    self.lay(**{name: value + " {tag}"})
                    self.audit(self.start)
                    self.record(self.start)
                done = self.refused("bike-text-check")
                if name == "notes":   # the others may be shown to the owner before the question
                    self.assertNotIn(value, done.all)

    def test_private_folder_in_the_edition(self):
        self.lay()
        self.audit(self.start)
        candidate = self.commit({"published.txt": "README.md\nprivate/\n"})
        self.review(self.start, candidate, "--file", "private/plan.md")
        self.record(candidate)
        done = self.publish()
        self.assertIn(done.returncode, (13, 78), done.all)
        self.assertIn("private", done.all)
        self.assertEqual((self.public_pushes(), self.releases()), ([], {}))


class Proven(Published):
    """Requirement 6: the frozen copy, the record, the edition."""

    def refused(self, code=12, **options):
        outside = self.outside_state()
        done = self.publish(**options)
        self.expect(done, code)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        return done

    def test_one_byte_changed_in_any_frozen_file(self):
        self.ready()
        names = [n for n in self.files_of(self.installed) if n not in ("journal.tsv",)]
        self.assertIn("settings.json", names)
        for name in names:
            path = self.installed / name
            content = path.read_bytes()
            for command in ("publish", "dry-run"):
                with self.subTest(name=name, command=command):
                    self.forget_calls()
                    path.chmod(0o644)
                    path.write_bytes(content + b"\n")
                    self.expect(self.publish() if command == "publish" else self.dry_run(), 12)
                    self.assertEqual(self.calls(), [])
                    path.write_bytes(content)

    def test_frozen_file_removed_or_added(self):
        self.ready()
        (self.installed / "json.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        self.refused()
        (self.installed / "json.py").unlink()
        (self.installed / "fingerprints.tsv").unlink()
        self.refused()

    def test_rebuilt_edition_differs(self):
        for mode in ("byte", "extra file", "missing file", "right"):
            with self.subTest(mode=mode):
                self.world_up()
                self.ready()
                self.world(build=mode)
                self.refused()

    def test_build_fails(self):
        self.ready()
        self.world(build="fails")
        outside = self.outside_state()
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertEqual(self.outside_state(), outside)

    def test_record_changed_afterwards(self):
        self.ready()
        (path, content), = self.record_files().items()
        path.chmod(0o644)
        path.write_text(json.dumps(dict(json.loads(content), e2e_green=13)), encoding="utf-8")
        self.refused()
        path.unlink()
        self.refused()

    def test_pass_journal_says_otherwise(self):
        candidate = self.ready()
        with open(self.pass_journal, "a", encoding="utf-8") as sink:
            sink.write(f"2026-01-02T09:00:00\t{candidate}\tred\n")
        self.refused()

    def test_copy_replaced_since_the_record(self):
        candidate = self.ready()
        former, first = self.former(), self.record_files()
        self.lay(self.tmp / "second-copy", title="Bike rental, second copy {tag}")
        self.refused()
        self.expect_candidate(candidate)
        records = self.record_files()
        self.assertEqual(len(records), 2)
        self.assertEqual({p: c for p, c in records.items() if p in first}, first)
        self.expect(self.publish(), 0)
        self.assert_published(candidate, former)

    def test_publication_in_a_session(self):
        self.ready()
        before = self.files_of(self.installed)
        self.refused(code=3, CLAUDECODE="1")
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.files_of(self.installed), before)

    def test_usage(self):
        self.ready()
        for args in ((), ("publish", "--force"), ("publish", TAG), ("surprise",)):
            with self.subTest(args=args):
                self.expect(self.tool(*args), 2)
        self.assertEqual(self.calls(), [])


class Sending(Published):
    """Requirement 8: the go, then a sending that resumes without doubling."""

    def setUp(self):
        super().setUp()
        self.candidate = self.ready()
        self.before = self.former()

    def test_complete_publication(self):
        self.expect(self.publish(), 0)
        self.assert_published(self.candidate, self.before)
        release = self.releases()[TAG]
        self.assertEqual((release["name"], release["body"]), (f"Bike rental {TAG}", NOTES))
        self.assertEqual(self.git(self.public_remote, "log", "-1", "--format=%s|%an|%ae|%cn|%ce", "main"),
                         "|".join([f"Bike release {TAG}", *(IDENTITY[k] for k in ("name", "email")) , *IDENTITY.values()]))
        label = self.git(self.public_remote, "cat-file", "tag", TAG)
        self.assertIn(f"tagger {IDENTITY['name']} <{IDENTITY['email']}>", label)
        self.assertIn(f"Bike label {TAG}", label)

    def test_one_atomic_push_never_forced(self):
        self.expect(self.publish(), 0)
        push, = self.public_pushes()
        self.assertIn("--atomic", push["argv"])
        for call in self.calls("git", "push"):
            for part in call["argv"]:
                self.assertFalse(part.startswith(("--force", "+", "--mirror")) or part == "-f", call["argv"])

    def test_announcement_then_one_question(self):
        self.write_release(ships=[f"Ships {n}" for n in range(30)], postponed=[f"Postponed {n}" for n in range(30)])
        done = self.publish("n")
        self.expect(done, 17)
        self.assertEqual(done.stdout.count("(y / n)"), 1)
        shown = [line for line in done.stdout.split("(y / n)")[0].splitlines() if line.strip()]
        self.assertLessEqual(len(shown), 11)   # ten lines, then the question
        (record,) = map(json.loads, self.record_files().values())
        text = "\n".join(shown)
        for part in (TAG, "Ships 0", "Postponed 0", self.candidate[:12], record["edition"]["sha256"][:12],
                     hashlib.sha256(NOTES.encode()).hexdigest()[:12], str(self.notes)):
            self.assertIn(part, text)

    def test_reserves_are_announced(self):
        self.world_up()
        self.ready(reserves=[{"text": "The proof is red", "visible": False}])
        self.assertIn("The proof is red", self.publish("n").stdout)

    def test_any_other_answer(self):
        outside = self.outside_state()
        for answer in ("n", "", "Y", "yeah", "yes", None):
            with self.subTest(answer=answer):
                self.forget_calls()
                self.expect(self.publish(answer), 17)
                self.assertEqual(self.calls("build"), [])
                self.assertEqual(self.outside_state(), outside)

    def not_ready(self, *texts, code=78, **options):
        self.forget_calls()
        outside = self.outside_state()
        done = self.publish(**options)
        self.expect(done, code, *texts)
        self.assertNotIn("(y / n)", done.stdout)
        self.assertEqual(self.outside_state(), outside)

    def test_not_ready_before_the_question(self):
        self.world(ready=1)
        self.not_ready("bike-shed-open")
        self.world()
        self.not_ready("BIKES_FAKE_BUILD", BIKES_FAKE_BUILD="1")
        self.world(github="down")
        self.not_ready()
        self.world()
        notes = self.notes.read_bytes()
        self.notes.unlink()
        self.not_ready("notes")
        self.notes.write_bytes(notes)
        (self.copy / "stray.md").write_text("stray\n", encoding="utf-8")
        self.not_ready()
        (self.copy / "stray.md").unlink()
        self.git(self.copy, "remote", "set-url", "origin", str(self.private_remote))
        self.not_ready()

    def test_closed_hours(self):
        self.lay(self.tmp / "closed", hours=self.closed_window())
        self.dry_run()
        self.not_ready("hours")

    def test_number_already_published(self):
        self.expect(self.publish(), 0)
        self.not_ready(TAG)

    def test_label_of_another_publication(self):
        self.git(self.public_remote, "tag", TAG, "main")
        self.not_ready(TAG)

    def hook(self, program, command, do, nth=1, **more):
        self.world(hooks=[{"program": program, "command": command, "nth": nth, "do": do, **more}])

    def test_registry_read_again_before_sending(self):
        line = {"kind": "defect", "number": 8, "point": 1, "commit": self.candidate}
        self.hook("git", "commit", "add", file=str(self.registry), text=json.dumps(line) + "\n")
        outside = self.outside_state()
        self.expect(self.publish(), 78, "defect 8 not fixed")
        self.assertEqual(self.outside_state(), outside)

    def test_notes_changed_after_the_question(self):
        self.hook("git", "commit", "add", file=str(self.notes), text="One more line.\n")
        outside = self.outside_state()
        self.expect(self.publish(), 12)
        self.assertEqual(self.outside_state(), outside)

    def test_identity_not_masked(self):
        for command in ("commit", "tag"):
            with self.subTest(command=command):
                self.world(stranger=command)
                outside = self.outside_state()
                done = self.publish()
                self.expect(done, 13)
                self.assertNotIn("stranger@example.invalid", done.all)
                self.assertEqual(self.outside_state(), outside)

    def test_refused_push_leaves_nothing_public(self):
        self.world(push="moved")
        private, copy = self.refs(self.private_remote), self.outside_state()["copy refs"]
        self.expect(self.publish(), 15)
        self.assertNotIn(TAG, self.refs(self.public_remote))
        self.assertEqual(self.releases(), {})
        self.assertEqual((self.refs(self.private_remote), self.git(self.repo, "tag", "-l")), (private, ""))
        self.assertEqual(self.outside_state()["copy refs"], copy)
        self.assertEqual(self.git(self.copy, "status", "--porcelain"), "")

    def test_answer_of_the_push_lost(self):
        self.world(push="lost answer")
        self.expect(self.publish(), 15)
        self.assertEqual(self.git(self.repo, "tag", "-l"), TAG)
        self.world()
        self.expect(self.publish(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)

    def test_release_not_created_then_created_alone(self):
        self.world(github="create fails")
        self.expect(self.publish(), 15)
        self.world()
        self.expect(self.publish(), 0)
        self.assertEqual((len(self.public_pushes()), len([c for c in self.calls("git", "commit") if c["public"]])), (1, 1))
        self.assert_published(self.candidate, self.before)

    def test_public_reading_fails_after_the_sending(self):
        self.world(github="release vanishes")
        self.expect(self.publish(), 16)

    def test_cut_after_each_step(self):
        """A complete run gives the steps; a new world is then cut after each of them, and the command launched again."""
        self.expect(self.publish(), 0)
        steps, seen = [], {}
        for call in self.calls():
            key = (call["program"], call["command"])
            seen[key] = seen.get(key, 0) + 1
            if key[0] in ("build", "check") or key[1] in ("add", "commit", "tag", "push", "reset", "clean", "release create"):
                steps.append((*key, seen[key]))
        for wanted in (("git", "commit"), ("git", "tag"), ("git", "push"), ("github", "release create")):
            self.assertIn(wanted, [step[:2] for step in steps])
        for program, command, nth in steps:
            with self.subTest(program=program, command=command, nth=nth):
                self.world_up()
                candidate = self.ready()
                former = self.former()
                self.hook(program, command, "kill", nth)
                self.assertEqual(self.publish().returncode, -9)
                self.world()
                again = self.publish()
                self.assertIn(again.returncode, (0, 78) if command == "release create" else (0,), again.all)
                self.assertEqual(len(self.public_pushes()), 1)
                self.assert_published(candidate, former)


class Fixtures(ReleaseCase):
    """The fakes themselves: green before the code, so that a red test speaks of the code."""

    def run_fake(self, name, *args):
        return subprocess.run([str(self.fakes / name), *map(str, args)], env=self.environment(), capture_output=True, encoding="utf-8")

    def test_edition_and_check(self):
        edition = self.edition(self.start)
        self.assertEqual(sorted(self.files_of(edition)), ["README.md", "app/bikes.py", "tools/ring.sh"])
        self.assertTrue(self.files_of(edition)["tools/ring.sh"][1])
        self.assertEqual(self.run_fake("check", edition).returncode, 0)
        for kind in KINDS:
            (edition / "app/bikes.py").write_text(f"fine\nPLANTED-{kind}-VALUE\n", encoding="utf-8")
            done = self.run_fake("check", edition)
            self.assertEqual((done.returncode, done.stdout), (7, f"{kind}: app/bikes.py, line 2: PLANTED-{kind}-VALUE\n"))
        (self.fakes / "names.txt").unlink()
        self.assertEqual(self.run_fake("check", edition).returncode, 8)

    def test_push_stranger_and_releases(self):
        former = self.git(self.public_remote, "rev-parse", "main")
        (self.copy / "new.md").write_text("new\n", encoding="utf-8")
        self.world(stranger="commit", push="moved")
        self.assertEqual(self.run_fake("git", "-C", self.copy, "add", "-A").returncode, 0)
        self.assertEqual(self.run_fake("git", "-C", self.copy, "commit", "-q", "-m", "x").returncode, 0)
        self.assertEqual(self.git(self.copy, "log", "-1", "--format=%ae"), "stranger@example.invalid")
        self.assertNotEqual(self.run_fake("git", "-C", self.copy, "push", "--atomic", "origin", "main").returncode, 0)
        self.assertEqual(self.git(self.public_remote, "rev-parse", "main^"), former)
        self.assertEqual(self.run_fake("github", "release", "view", TAG).returncode, 1)
        self.run_fake("github", "release", "create", TAG, "--title", "T", "--notes-file", self.notes)
        self.assertEqual(self.releases(), {TAG: {"name": "T", "body": NOTES}})

    def test_kill_hook_stops_the_caller(self):
        self.world(hooks=[{"program": "git", "command": "tag", "nth": 1, "do": "kill"}])
        caller = "import subprocess, sys; subprocess.run(sys.argv[1:]); print('alive')"
        done = subprocess.run(["/usr/bin/env", "python3", "-c", caller, str(self.fakes / "git"), "-C", str(self.repo), "tag", "one"],
                              env=self.environment(PATH="/opt/homebrew/bin:/usr/bin:/bin"), capture_output=True, encoding="utf-8")
        self.assertEqual((done.returncode, done.stdout), (-9, ""))
        self.assertEqual(self.git(self.repo, "tag", "-l"), "one")


if __name__ == "__main__":
    unittest.main()
