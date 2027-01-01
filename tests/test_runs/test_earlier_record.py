"""A record begun by an earlier version of the tool stays readable and writable.

    python3.15 -I -B -m unittest discover -s tests/test_runs -p test_earlier_record.py -q

The earlier record is loaded from format_1_record.sql: the schema of format 1 and the rows that version wrote, with no
table of file times.
"""
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import WORKSHOP, RecordCase  # noqa: E402

EARLIER = Path(__file__).resolve().parent / "format_1_record.sql"


class EarlierRecord(RecordCase):
    def earlier_record(self):
        self.records.mkdir(mode=0o700)
        connection = sqlite3.connect(self.records / "runs.sqlite3")
        try:
            connection.executescript(EARLIER.read_text(encoding="utf-8"))
        finally:
            connection.close()

    def tables(self):
        return {row["name"] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def test_the_current_tool_reads_the_earlier_rows_and_adds_to_the_same_file(self):
        self.earlier_record()
        self.assertNotIn("file_time", self.tables())
        self.assertEqual(self.summary(), [
            "lost: 1.5 minutes, 1 red suite run", "unknown cause: 1.5 minutes (100 %)", "by cause: unknown 1.5",
            "by suite: old 1.5", "unknown without a test summary: old 1.5"])

        times = self.output("test_a.py\t2\t0.5\tok\n")
        self.record("p2", "--suite", "new", "--result", "red", "--code", "1", "--seconds", "30", "--file-times", times)

        self.assertEqual([(run["pass_id"], run["suite"], run["seconds"]) for run in self.suite_runs()],
                         [("p1", "old", 90.0), ("p2", "new", 30.0)])
        self.assertEqual([row["file"] for row in self.rows("SELECT file FROM file_time")], ["test_a.py"])
        self.assertEqual(self.summary(), [
            "lost: 2.0 minutes, 2 red suite runs", "unknown cause: 2.0 minutes (100 %)", "by cause: unknown 2.0",
            "by suite: old 1.5, new 0.5", "unknown without a test summary: old 1.5, new 0.5"])


if __name__ == "__main__":
    unittest.main()
