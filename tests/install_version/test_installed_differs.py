"""An installed version that differs from its commit is refused (2-3-0-short-branches, "installed version that differs").

    python3.15 -I -B -m unittest discover -s tests/install_version -p test_installed_differs.py -q
"""
import os
import unittest

import test_install_version as base


class InstalledDiffers(unittest.TestCase):
    setUp, git, commit_all, start, finish, install = (base.Installation.setUp, base.Installation.git,
                                                      base.Installation.commit_all, base.Installation.start,
                                                      base.Installation.finish, base.Installation.install)

    def refused_and_unchanged(self, change, named="tools/spec_drift.py"):
        self.assertEqual(self.install()[0], 0)
        version = self.into / self.commit
        base.make_writable(version)
        change(version)
        before = base.snapshot(self.into)
        code, lines = self.install()
        self.assertEqual(code, 3, lines)
        self.assertIn(named, " ".join(lines))
        self.assertEqual(base.snapshot(self.into), before)

    def test_one_byte_changed(self):
        self.refused_and_unchanged(lambda v: (v / "tools/spec_drift.py").write_text("First\n", encoding="utf-8"))

    def test_executable_bit_changed(self):
        self.refused_and_unchanged(lambda v: os.chmod(v / "tools/spec_drift.py", 0o755))

    def test_file_missing(self):
        self.refused_and_unchanged(lambda v: (v / "tools/spec_drift.py").unlink())

    def test_file_added(self):
        self.refused_and_unchanged(lambda v: (v / "tools/extra.py").write_text("x\n", encoding="utf-8"), "tools/extra.py")


if __name__ == "__main__":
    unittest.main()
