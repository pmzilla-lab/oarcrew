"""Each launch of a step by the author leaves one line in <steps folder>/launches.tsv.

    python3 -I -B -m unittest discover -s tests/step_simulation -q

The template is run for real in a pseudo-terminal, without CLAUDECODE, in temporary folders: date, name, family, real or dry-run, code.
"""
import os
import pty
import re
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_step_simulation as tsg  # noqa: E402

BLOCK = "# ===== DEBUT DU BLOC ====="
DATE = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4}"


class LogCase(tsg.AvecDossier):
    def step(self, body="sortir 0", family="reserved", name="lay-sheets"):
        script = tsg.construire(self.base, body, nom=f"{name}.zsh")
        text = script.read_text(encoding="utf-8").replace('ETAPE_NOM="essai"', f'ETAPE_NOM="{name}"')
        if family is not None:
            text = text.replace(BLOCK, f'STEP_FAMILY="{family}"\n{BLOCK}', 1)
        script.write_text(text, encoding="utf-8")
        return script

    def environment(self, **variables):
        return {"PATH": self.chemin_faux(), "HOME": str(self.maison), "LANG": "C.UTF-8", "ETAPE_DIR": str(self.etapes),
                "TMPDIR": str(self.base), **variables}

    def start(self, script, terminal=True, **variables):
        if terminal:
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
        stdin = slave if terminal else subprocess.DEVNULL
        return subprocess.Popen([tsg.ZSH, "-f", str(script)], env=self.environment(**variables), cwd=self.base, stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)

    def launch(self, script, **options):
        child = self.start(script, **options)
        try:
            output = child.communicate(timeout=60)[0]
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
        return child.returncode, output

    def rows(self):
        path = self.etapes / "launches.tsv"
        return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def assert_rows(self, *expected):
        rows = self.rows()
        self.assertEqual([row[1:] for row in rows], [list(row) for row in expected])
        for row in rows:
            self.assertRegex(row[0], f"^{DATE}$")


class LaunchLine(LogCase):
    def test_real_launch_writes_one_line(self):
        code, output = self.launch(self.step())
        self.assertEqual(code, 0, output)
        self.assert_rows(("lay-sheets", "reserved", "real", "0"))

    def test_failing_step_writes_its_final_code(self):
        code, output = self.launch(self.step("sortir 7", family="machine"))
        self.assertEqual(code, 7, output)
        self.assert_rows(("lay-sheets", "machine", "real", "7"))

    def test_dry_run_by_the_author_is_marked(self):
        code, output = self.launch(self.step(), ETAPE_A_BLANC="1")
        self.assertEqual(code, 0, output)
        self.assert_rows(("lay-sheets", "reserved", "dry-run", "0"))

    def test_two_launches_give_two_lines(self):
        script = self.step()
        self.launch(script)
        self.launch(script)
        self.assert_rows(*[("lay-sheets", "reserved", "real", "0")] * 2)

    def test_launch_in_a_session_leaves_the_log_as_it_was(self):
        for dry in ("1", "0"):
            code, output = self.launch(self.step(), CLAUDECODE="1", ETAPE_A_BLANC=dry)
            self.assertEqual(code, 0, output)
        self.assertEqual(self.rows(), [])

    def test_launch_without_a_terminal_such_as_a_scheduled_job_leaves_no_line(self):
        code, output = self.launch(self.step(), terminal=False)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.rows(), [])

    def test_interrupted_launch_writes_code_130(self):
        mark = self.base / "started"
        child = self.start(self.step(f'faire touch "{mark}"\nfaire sleep 30\nsortir 0'))
        try:
            for _ in range(600):
                if mark.exists():
                    break
                time.sleep(0.05)
            self.assertTrue(mark.exists())
            os.killpg(child.pid, signal.SIGINT)
            output = child.communicate(timeout=30)[0]
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
        self.assertEqual(child.returncode, 130, output)
        self.assert_rows(("lay-sheets", "reserved", "real", "130"))

    def test_family_missing_writes_other_and_an_unknown_word_is_kept(self):
        self.launch(self.step(family=None, name="no-family"))
        self.launch(self.step(family="misc", name="odd-family"))
        self.assert_rows(("no-family", "other", "real", "0"), ("odd-family", "misc", "real", "0"))

    def test_log_not_writable_prints_one_warning_and_keeps_the_code(self):
        log = self.etapes / "launches.tsv"
        log.write_text("kept\n", encoding="utf-8")
        log.chmod(0o444)
        code, output = self.launch(self.step())
        self.assertEqual(code, 0, output)
        self.assertEqual(len([line for line in output.splitlines() if "launches.tsv" in line]), 1, output)
        self.assertEqual(log.read_text(encoding="utf-8"), "kept\n")


class Marker(unittest.TestCase):
    def test_the_template_block_is_version_3(self):
        self.assertIn("(marqueur : BLOC-GESTE v3)", tsg.GABARIT.read_text(encoding="utf-8"))


class Handed(tsg.AvecDossier):
    def test_script_not_from_the_template_is_refused_by_the_simulation(self):
        path = self.base / "plain.zsh"
        path.write_text("#!/bin/zsh\nprint hello\n", encoding="utf-8")
        done = self.simuler(path)
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
