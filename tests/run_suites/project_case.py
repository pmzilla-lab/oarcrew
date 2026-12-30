"""What the two test files of the launcher share: a fictitious project in a temporary folder, and a built environment."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.project = self.tmp / "project"
        self.run_folder = self.tmp / "tmp"
        for path in (self.project, self.run_folder, self.tmp / "home"):
            path.mkdir()
        self.environment = {
            "PATH": os.pathsep.join([os.path.dirname(sys.executable), "/usr/bin", "/bin", "/usr/sbin", "/sbin"]),
            "HOME": str(self.tmp / "home"),
            "TMPDIR": str(self.run_folder),
            "LANG": "en_US.UTF-8",
        }
        self.tools = WORKSHOP / "tools"

    def add(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def launch(self, *names, typed=""):
        return subprocess.run(
            ["/bin/bash", str(self.tools / "run_suites.sh"), *names],
            cwd=self.project, env=self.environment, input=typed,
            capture_output=True, encoding="utf-8", errors="replace", timeout=90,
        )
