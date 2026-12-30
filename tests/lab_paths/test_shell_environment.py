"""Nothing in the environment moves the settings file of the shell module, and a sourced module never ends its caller."""
import unittest

from lab_case import LabCase, SETTINGS, SHELLS, read_output, settings_text

HOSTILE = {
    "ZSH_VERSION": {"ZSH_VERSION": "5.9"},
    "BASH_VERSION": {"BASH_VERSION": "5.2"},
    "ZSH_EVAL_CONTEXT toplevel": {"ZSH_EVAL_CONTEXT": "toplevel"},
    "ZSH_EVAL_CONTEXT file": {"ZSH_EVAL_CONTEXT": "file"},
    "ZSH_VERSION and ZSH_EVAL_CONTEXT": {"ZSH_VERSION": "5.9", "ZSH_EVAL_CONTEXT": "toplevel:file"},
}
CALL = ('lab_paths_init && printf "%s\n" "$LAB_CONTENT_ROOT" && lab_paths_local_file price_list && echo after')


def trap_settings():
    return settings_text([line.replace("private/prices.txt", "trap.txt") for line in SETTINGS])


class HostileEnvironment(LabCase):
    def setUp(self):
        super().setUp()
        self.wt = self.lab.lab / "wt"
        self.expected = [str(self.lab.main), str(self.lab.main / "private" / "prices.txt"), "after"]
        self.trap = self.lab.tmp / "trap"
        (self.trap / "hooks").mkdir(parents=True)
        (self.trap / "hooks" / "lab_paths.tsv").write_text(trap_settings(), encoding="utf-8")
        self.empty = self.lab.tmp / "empty"
        self.empty.mkdir()

    def test_sourced_from_a_folder_that_holds_other_settings(self):
        for name, extra in HOSTILE.items():
            for shell in SHELLS:
                for folder in (self.trap, self.empty):
                    with self.subTest(name=name, shell=shell, cwd=folder.name):
                        result = self.lab.shell(shell, self.wt, CALL, cwd=folder, **extra)
                        self.assertEqual((result.returncode, result.stdout.splitlines()), (0, self.expected), result.stderr)

    def test_run_directly(self):
        python = read_output(self.lab.python(self.wt).stdout)
        for name, extra in HOSTILE.items():
            for shell in SHELLS:
                with self.subTest(name=name, shell=shell):
                    result = self.lab.run([shell, self.wt / "tools" / "lab_paths.sh"], cwd=self.trap, **extra)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(read_output(result.stdout), python)

    def test_refusal_never_ends_the_calling_script(self):
        (self.wt / "tools" / "hooks" / "lab_paths.tsv").unlink()
        for name, extra in HOSTILE.items():
            for shell in SHELLS:
                with self.subTest(name=name, shell=shell):
                    result = self.lab.shell(shell, self.wt, 'lab_paths_init; echo "rc=$?"', cwd=self.empty, **extra)
                    self.assertEqual((result.returncode, result.stdout.splitlines()), (0, ["rc=78"]), result.stderr)


class CdPath(LabCase):
    """CDPATH must not send the module, named by a relative path, to another folder."""

    def setUp(self):
        super().setUp()
        self.decoy = self.lab.tmp / "decoy"
        (self.decoy / "wt" / "tools" / "hooks").mkdir(parents=True)
        (self.decoy / "wt" / "tools" / "hooks" / "lab_paths.tsv").write_text(trap_settings(), encoding="utf-8")

    def test_sourced_by_a_relative_path(self):
        expected = [str(self.lab.main), str(self.lab.main / "private" / "prices.txt"), "after"]
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.run([shell, "-c", f'. wt/tools/lab_paths.sh && {CALL}'],
                                      cwd=self.lab.lab, CDPATH=str(self.decoy))
                self.assertEqual((result.returncode, result.stdout.splitlines()), (0, expected), result.stderr)

    def test_run_directly_by_a_relative_path(self):
        python = read_output(self.lab.python(self.lab.lab / "wt").stdout)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.run([shell, "wt/tools/lab_paths.sh"], cwd=self.lab.lab, CDPATH=str(self.decoy))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read_output(result.stdout), python)


if __name__ == "__main__":
    unittest.main()
