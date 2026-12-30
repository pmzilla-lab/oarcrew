"""A script that stops at the first error or unset variable (`set -eu`) can use the shell module."""
import unittest

from lab_case import LabCase, SHELLS


class StrictShell(LabCase):
    def test_local_file_with_its_variables_unset(self):
        call = 'lab_paths_init; place=$(lab_paths_local_file price_list); printf "%s" "$place"'
        script = self.lab.main / "tools" / "lab_paths.sh"
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.run([shell, "-c", f'set -eu; . "{script}"; {call}'])
                self.assertEqual((result.returncode, result.stdout), (0, str(self.lab.main / "private" / "prices.txt")), result.stderr)


if __name__ == "__main__":
    unittest.main()
