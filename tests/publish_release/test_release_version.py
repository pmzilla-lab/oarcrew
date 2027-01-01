"""The published edition carries the number of its tag: setting version_file.

Throwaway repositories, a fake build and a fake GitHub tool, invented data, no network.
"""
import unittest

from test_scheduled_publication import Departing

NUMBER = "2.1.0"
OTHER = "VERSION says 2.0.2, the release is v2.1.0"
ABSENT = "version file missing or unreadable: VERSION"
NOT_CHECKED = "version file not checked: version_file is not set"
WITH_VERSION = "README.md\napp/\ntools/\nVERSION\n"


class VersionFile(Departing):
    def release(self, text, tag="v2.1.0", **settings):
        """A candidate green everywhere, whose edition holds VERSION = text (None: no such file)."""
        self.write_release(tag=tag)
        settings.setdefault("version_file", "VERSION")
        files = {"app/bikes.py": "BIKES = 4\n"}
        if text is not None:
            files.update({"VERSION": text, "published.txt": WITH_VERSION})
        self.lay(**settings)
        self.audit(self.start)
        candidate = self.commit(files)
        self.review(self.start, candidate)
        self.record(candidate)
        self.forget_calls()
        return candidate

    def refused_by_publish(self, *texts):
        outside = self.outside_state()
        self.expect(self.publish(), 13, *texts)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])

    def test_an_edition_of_another_version_is_a_gap_and_is_not_published(self):
        self.release("2.0.2\n")
        self.expect_not_ready(OTHER)
        self.refused_by_publish(OTHER)

    def test_a_v_written_in_the_file_is_not_the_number_of_the_tag(self):
        self.release(f"v{NUMBER}\n")
        self.expect_not_ready(f"VERSION says v{NUMBER}, the release is v{NUMBER}")

    def test_the_number_of_the_tag_passes_with_or_without_v_and_surrounding_blanks(self):
        for tag, text in (("v2.1.0", f"{NUMBER}\n"), ("2.1.0", f"\n {NUMBER} \n")):
            with self.subTest(tag=tag):
                self.world_up()
                self.expect_candidate(self.release(text, tag=tag))

    def test_an_edition_without_the_file_is_a_gap_and_is_not_published(self):
        self.release(None)
        self.expect_not_ready(ABSENT)
        self.refused_by_publish(ABSENT)

    def test_an_edition_that_changes_before_the_sending_is_not_sent(self):
        self.expect_candidate(self.release(f"{NUMBER}\n"))
        self.world(build="old version")
        outside = self.outside_state()
        done = self.publish()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])

    def test_an_upcoming_release_file_missing_or_wrong_is_a_gap_of_the_dry_run(self):
        for case, content in (("missing", None), ("wrong", "{")):
            with self.subTest(case=case):
                self.world_up()
                self.release(f"{NUMBER}\n")
                if content is None:
                    self.release_file.unlink()
                else:
                    self.release_file.write_text(content, encoding="utf-8")
                outside = self.outside_state()
                done = self.expect_not_ready("upcoming release file missing or wrong")
                self.assertNotIn("Traceback", done.all)
                self.assertEqual(self.outside_state(), outside)

    def test_without_the_setting_the_dry_run_says_that_nothing_was_checked(self):
        self.write_release(tag="v2.1.0")
        candidate = self.ready()
        done = self.dry_run()
        self.expect(done, 0, NOT_CHECKED, f"publishable: {candidate}")

    def test_a_badly_written_setting_is_refused_at_laying(self):
        self.expect(self.try_lay(self.settings(version_file="app/VERSION"), self.tmp / "right"), 0)
        for rank, value in enumerate(("../VERSION", "app/../../VERSION", "/VERSION", "", 7)):
            with self.subTest(value=value):
                folder = self.tmp / f"wrong-{rank}"
                self.expect(self.try_lay(self.settings(version_file=value), folder), 4, "version_file")
                self.assertFalse(folder.exists())

    def test_an_edition_of_another_version_is_not_announced_and_nothing_departs(self):
        self.proven(files={"VERSION": "2.0.2\n", "published.txt": WITH_VERSION}, version_file="VERSION")
        self.write_release(tag="v2.1.0")
        self.not_announced(OTHER)
        self.nothing_leaves(78)

    def test_another_number_found_at_the_departure_ends_the_announcement_as_a_red(self):
        self.write_release(tag="v2.1.0")
        self.announced(files={"VERSION": f"{NUMBER}\n", "published.txt": WITH_VERSION}, version_file="VERSION")
        self.world(build="old version")
        outside = self.outside_state()
        self.expect(self.depart(), 13)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        self.assertIn(OTHER, self.reasons())
        self.assertEqual(self.ended(), ["red"])


if __name__ == "__main__":
    unittest.main()
