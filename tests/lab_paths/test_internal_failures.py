"""An internal failure of the shell module is a refusal: code 78, no folder."""
import os
import shutil
import unittest

from lab_case import LabCase, SHELLS


class InternalFailures(LabCase):
    def test_content_folder_that_cannot_be_entered(self):
        closed = self.lab.tmp / "closed"
        closed.mkdir()
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o755)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.main, BIKE_WORKSPACE=str(closed))
                self.assertEqual((result.returncode, result.stdout), (78, ""), result.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root enters a folder without rights")
    def test_content_folder_that_cannot_be_entered_in_python(self):
        closed = self.lab.tmp / "closed"
        closed.mkdir()
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o755)
        result = self.lab.python(self.lab.main, BIKE_WORKSPACE=str(closed))
        self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()),
                         (78, "", ["lab paths: BIKE_WORKSPACE names a missing folder"]))

    def test_awk_that_fails_while_a_local_file_is_asked(self):
        """A failed search is a refusal (78), never "name not declared" (2). awk fails only after lab_paths_init."""
        fake = self.lab.tmp / "fake-bin"
        fake.mkdir()
        counter = self.lab.tmp / "awk-calls"
        (fake / "awk").write_text(
            "#!/bin/sh\n"
            f'n=$(($(cat "{counter}" 2>/dev/null || echo 0) + 1))\n'
            f'echo "$n" > "{counter}"\n'
            f'[ "$n" -lt "$FIRST_FAILING_CALL" ] && exec "{shutil.which("awk")}" "$@"\n'
            "exit 2\n", encoding="utf-8")
        os.chmod(fake / "awk", 0o755)
        call = f'lab_paths_init && PATH="{fake}:$PATH" && lab_paths_local_file price_list'
        for first in (1, 2):
            for shell in SHELLS:
                with self.subTest(first_failing_call=first, shell=shell):
                    counter.unlink(missing_ok=True)
                    result = self.lab.shell(shell, self.lab.main, call, FIRST_FAILING_CALL=str(first))
                    self.assertEqual((result.returncode, result.stdout), (78, ""), result.stderr)

    def test_awk_that_fails_after_some_calls(self):
        """From the given call on, awk fails: the values of an earlier entry are never used for the next one."""
        fake = self.lab.tmp / "fake-bin"
        fake.mkdir()
        counter = self.lab.tmp / "awk-calls"
        (fake / "awk").write_text(
            "#!/bin/sh\n"
            f'n=$(($(cat "{counter}" 2>/dev/null || echo 0) + 1))\n'
            f'echo "$n" > "{counter}"\n'
            f'[ "$n" -lt "$FIRST_FAILING_CALL" ] && exec "{shutil.which("awk")}" "$@"\n'
            "exit 2\n", encoding="utf-8")
        os.chmod(fake / "awk", 0o755)
        path = f"{fake}{os.pathsep}{os.environ['PATH']}"
        for first in (2, 3, 6):
            for shell in SHELLS:
                with self.subTest(first_failing_call=first, shell=shell):
                    counter.unlink(missing_ok=True)
                    result = self.lab.shell(shell, self.lab.main, PATH=path, FIRST_FAILING_CALL=str(first))
                    self.assertEqual((result.returncode, result.stdout), (78, ""), result.stderr)


if __name__ == "__main__":
    unittest.main()
