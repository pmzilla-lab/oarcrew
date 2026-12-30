"""The pinned copy in the two path modules.

pinned_tree(content, env=None) -> Path; in shell, LAB_PINNED_TREE set by lab_paths_init. BIKE_PINNED when not empty (tilde
expanded), else the default of the settings file under the lab folder. The printed output stays at eight lines. Never created.
"""
import unittest

from lab_case import LabCase, SHELLS, load


class PinnedTree(LabCase):
    def setUp(self):
        super().setUp()
        self.content = self.lab.main
        self.default = self.lab.lab / "pinned-copy"

    def pinned(self, shell, **extra):
        return self.lab.shell(shell, self.content, 'lab_paths_init || exit $?; printf %s "$LAB_PINNED_TREE"', **extra)

    def test_default_under_the_lab_folder_in_both_languages(self):
        self.assertEqual(load(self.content).pinned_tree(self.content, {}), self.default)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.pinned(shell)
                self.assertEqual((result.returncode, result.stdout), (0, str(self.default)), result.stderr)

    def test_variable_not_empty_and_tilde_in_both_languages(self):
        module = load(self.content)
        elsewhere = self.lab.tmp / "elsewhere"
        self.assertEqual(module.pinned_tree(self.content, {"BIKE_PINNED": str(elsewhere)}), elsewhere)
        self.assertEqual(module.pinned_tree(self.content, {"BIKE_PINNED": ""}), self.default)
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertEqual(self.pinned(shell, BIKE_PINNED=str(elsewhere)).stdout, str(elsewhere))
                self.assertEqual(self.pinned(shell, BIKE_PINNED="~/pin").stdout, str(self.lab.home / "pin"))

    def test_never_created_and_printed_output_stays_at_eight_lines(self):
        load(self.content).pinned_tree(self.content, {})
        self.assertFalse(self.default.exists())
        shell = self.lab.run(["bash", self.content / "tools" / "lab_paths.sh"])
        self.assertEqual(shell.returncode, 0, shell.stderr)
        self.assertEqual(len([line for line in shell.stdout.splitlines() if line]), 8)
        python = self.lab.python(self.content)
        self.assertEqual(len([line for line in python.stdout.splitlines() if line]), 8)


if __name__ == "__main__":
    unittest.main()
