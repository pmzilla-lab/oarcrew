"""One command writes the page; the page stays on the machine."""
import os
import sqlite3
import stat
import unittest

from dashboard_case import HEADINGS, REDS, DashboardCase, Page


class OneCommandWritesThePage(DashboardCase):
    def test_the_page_is_written_beside_the_record_which_is_unchanged(self):
        self.old_run()
        self.run_of()
        record = self.records / "runs.sqlite3"
        before = record.read_bytes()
        page = self.page()
        self.assertEqual([heading for heading in page.headings if heading in HEADINGS], HEADINGS)
        self.assertIn("Tests: demo", page.headings)
        self.assertRegex(page.text, r"Last 14 days, compared with the 14 days before\. Made \d{4}-\d\d-\d\d \d\d:\d\d\.")
        self.assertEqual(record.read_bytes(), before)

    def test_each_table_has_header_cells_and_a_caption(self):
        self.old_run()
        self.red()
        page = self.page()
        tables = [table for section in page.sections.values() for table in section.tables]
        self.assertTrue(tables)
        self.assertEqual(page.captions, len(tables))
        for table in tables:
            self.assertTrue(table[0][1], table[0])

    def test_no_record_or_no_run_of_the_project_writes_nothing(self):
        for step in ("no record", "another project only"):
            if step == "another project only":
                self.run_of(project="other")
            with self.subTest(step):
                before = sorted(os.listdir(self.records))
                result = self.command()
                self.assertEqual((result.returncode, result.stdout), (0, "no run recorded\n"), result.stderr)
                self.assertEqual(sorted(os.listdir(self.records)), before)

    def test_no_run_in_the_period_still_writes_the_page(self):
        self.old_run()
        self.assertTrue(self.page().sections[REDS].answer.startswith("Red suite runs: 0 of 0, "))

    def unreadable(self, expected):
        result = self.command()
        self.assertEqual((result.returncode, result.stdout), (1, expected + "\n"), result.stderr)
        self.assertEqual(self.path.read_text(), "former page")

    def test_a_damaged_record_leaves_the_former_page(self):
        (self.records / "runs.sqlite3").write_bytes(b"not a database" * 100)
        self.path.write_text("former page")
        self.unreadable("record unreadable")

    def test_a_record_of_a_later_format_leaves_the_former_page(self):
        self.run_of()
        connection = self.connect()
        connection.execute("PRAGMA user_version = 2")
        connection.close()
        self.path.write_text("former page")
        self.unreadable("record of a later format")

    def test_a_busy_record_leaves_the_former_page(self):
        self.run_of()
        self.path.write_text("former page")
        writer = sqlite3.connect(self.records / "runs.sqlite3", isolation_level=None)
        self.addCleanup(writer.close)
        writer.execute("BEGIN EXCLUSIVE")
        self.unreadable("record unreadable")

    @unittest.skipIf(os.geteuid() == 0, "root writes in a read-only folder")
    def test_a_folder_that_cannot_be_written_is_named_and_left_clean(self):
        self.run_of()
        before = sorted(os.listdir(self.records))
        self.records.chmod(0o500)
        self.addCleanup(self.records.chmod, 0o700)
        result = self.command()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertRegex(result.stdout, r"\Apage not written: \S.*\n\Z")
        self.assertEqual(sorted(os.listdir(self.records)), before)

    def test_a_wrong_argument_is_named_and_no_page_is_written(self):
        self.run_of()
        cases = [(("--days", "0"), "demo", "--days"), (("--days", "two"), "demo", "--days"), ((), None, "--project")]
        for args, project, named in cases:
            with self.subTest(args=args, project=project):
                result = self.command(*args, project=project)
                said = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, said)
                self.assertIn("usage:", said)
                self.assertIn(named, said.split("error:")[-1])
                self.assertFalse(self.path.exists())

    def test_rows_known_as_lost_end_the_page(self):
        self.old_run()
        self.run_of(not_recorded=3)
        self.assertEqual(self.page().blocks[-1], "Rows not recorded: 3. The figures above are too low.")

    def test_no_line_on_lost_rows_when_none_was_lost(self):
        self.run_of()
        self.assertNotIn("Rows not recorded", self.page().text)

    def test_the_name_of_the_file_keeps_only_safe_characters(self):
        self.run_of(project="de/mo:x.y-z_1")
        result = self.command(project="de/mo:x.y-z_1")
        written = self.records / "dashboard-de_mo_x.y-z_1.html"
        self.assertEqual((result.returncode, result.stdout), (0, f"dashboard: {written}\n"), result.stderr)
        self.assertTrue(written.is_file())


class ThePageStaysOnTheMachine(DashboardCase):
    def test_the_page_is_readable_by_its_owner_alone_each_time(self):
        self.run_of()
        for turn in ("written", "written again"):
            with self.subTest(turn):
                self.page()
                self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
                self.path.chmod(0o644)

    def test_the_page_loads_nothing_and_forbids_it(self):
        self.red(files=[("test_a.py", 60.0)])
        page = self.page()
        for mark in ("<script", "<link", "<img", "src=", "href=", "url("):
            self.assertNotIn(mark, page.source.lower())
        self.assertEqual(len(page.policies), 1)
        self.assertTrue(page.policies[0].startswith("default-src 'none'"), page.policies[0])

    def test_no_line_of_a_kept_output_nor_its_file_name_is_on_the_page(self):
        (self.records / "outputs").mkdir()
        (self.records / "outputs" / "kept-9137.txt").write_text("Zorblat\n")
        self.red(output_file="outputs/kept-9137.txt")
        source = self.page().source
        self.assertNotIn("Zorblat", source)
        self.assertNotIn("kept-9137", source)

    def test_names_that_hold_html_are_escaped(self):
        self.red(suite="<i>s</i>", branch="<b>x</b>", files=[("<u>f</u>", 60.0)])
        source = self.page().source
        for name in ("b>x</b", "i>s</i", "u>f</u"):
            self.assertNotIn("<" + name + ">", source)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", source)
        self.assertIn("&lt;i&gt;s&lt;/i&gt;", source)


if __name__ == "__main__":
    unittest.main()
