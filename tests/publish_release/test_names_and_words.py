"""Requirement: One command publishes, scenario "names and words" (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/publish_release -p test_names_and_words.py -k NamesAndWords -v

"Zorblat" stands in the invented list of the fake check, which reads contents only: the path and the unchanged file of the whole
tree wait for the whole-tree form.
"""
import unittest

from release_case import NOTES, ReleaseCase


class NamesAndWords(ReleaseCase):
    def listed(self, files=None, **settings):
        """The word listed, then laid, audited, one commit, reviewed and green."""
        (self.fakes / "names.txt").write_text("Zorblat\n", encoding="utf-8")
        self.lay(**settings)
        self.audit(self.start)
        candidate = self.commit(files or {"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, candidate)
        self.record(candidate)
        self.forget_calls()

    def refused_without_the_word(self):
        outside = self.outside_state()
        done = self.dry_run()
        self.expect(done, 78, "not publishable: ")
        self.assertNotIn("Zorblat", done.all)
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])

    @unittest.skip("needs the whole-tree form of the names check (feature/names-check-limits)")
    def test_in_a_path(self):
        self.listed({"app/Zorblat.py": "BIKES = 4\n"})
        self.refused_without_the_word()

    def test_in_the_commit_message(self):
        self.listed(commit_message="Zorblat release {tag}")
        self.refused_without_the_word()

    def test_in_the_tag_message(self):
        self.listed(tag_message="Zorblat label {tag}")
        self.refused_without_the_word()

    def test_in_the_release_notes(self):
        self.notes.write_text(NOTES + "\nZorblat.\n", encoding="utf-8")
        self.listed()
        self.refused_without_the_word()

    @unittest.skip("needs the whole-tree form of the names check (feature/names-check-limits)")
    def test_in_an_unchanged_file_of_the_tree(self):
        # The file is outside the published edition and no commit of the range touches it.
        (self.fakes / "names.txt").write_text("Zorblat\n", encoding="utf-8")
        self.start = self.commit({"private/plan.md": "Zorblat\n"})
        self.listed()
        self.refused_without_the_word()


if __name__ == "__main__":
    unittest.main()
