"""The root requirements.txt, read by the dependency graph, pins the PyYAML that the locks of the tools pin.

    python3 -I -B -m unittest discover -s tests/components -p test_requirements_pin.py -v
"""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def locked_versions():
    """{lock file name: pyyaml version}, for every tools/*.lock that has pyyaml."""
    found = {}
    for lock in sorted((ROOT / "tools").glob("*.lock")):
        for package in tomllib.loads(lock.read_text(encoding="utf-8")).get("package", []):
            if package["name"] == "pyyaml":
                found[lock.name] = package["version"]
    return found


class RequirementsPin(unittest.TestCase):
    def test_requirements_txt_pins_the_pyyaml_version_of_every_lock(self):
        locked = locked_versions()
        self.assertIn("composants.py.lock", locked, "no lock with pyyaml: nothing would be compared")
        requirements = ROOT / "requirements.txt"
        self.assertTrue(requirements.is_file(), "requirements.txt is missing at the root")
        lines = [line.split("#")[0].strip() for line in requirements.read_text(encoding="utf-8").splitlines()]
        pins = [match.group(1) for line in lines if (match := re.fullmatch(r"(?i:pyyaml)\s*==\s*([0-9][0-9.]*)", line))]
        self.assertEqual(len(pins), 1, "requirements.txt declares PyYAML once, pinned with ==")
        self.assertEqual(locked, {name: pins[0] for name in locked}, "lock versions differ from requirements.txt")


if __name__ == "__main__":
    unittest.main()
