"""La veille des composants prend les lieux du projet d'un module posé à côté d'elle : ce qu'elle fait quand il manque, est faux ou s'arrête.
Spec : « The components watch takes its places from the project », « A components module that fails stops the watch ».

    uv run --with pyyaml python -m unittest discover -s tests/components -p test_components_project.py -v
"""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import component_case as C  # noqa: E402
from node_case import with_shop_node  # noqa: E402
from verification_case import AvecSources  # noqa: E402

REFUSED = "composants: project module refused (components_project.py)"
STOPPED = "composants: project module stopped (components_project.py): data_folder"
ANSWER = "composants: project module answer refused (components_project.py): data_folder"


class OwnTools(AvecSources):
    """A copy of the tool folder for each test, so that its project module can be changed; the tool runs in a new process."""

    def setUp(self):
        super().setUp()
        self.tools = self.tmp / "own-tools"
        shutil.copytree(C.TOOLS, self.tools, ignore=shutil.ignore_patterns("__pycache__"))
        self.module = self.tools / "components_project.py"
        self.original = self.module.read_text(encoding="utf-8")
        self.ecrire_etat({"version": 1, "components": {}})
        self.state = (self.donnees / "composants-etat.json").read_bytes()

    def override(self, code):
        self.module.write_text(self.original + "\n\n" + code + "\n", encoding="utf-8")

    def launch(self, *arguments, cwd=None, extra=None, isolated=True):
        command = [sys.executable] + (["-I"] if isolated else []) + ["-B", str(self.tools / "composants.py"), *arguments,
                                                                     "--root", str(self.depot.racine)]
        if arguments[0] == "status":
            command = command[:-2]
        return subprocess.run(command, cwd=cwd or self.tmp, env=self.env(**(extra or {})), capture_output=True, text=True, timeout=60)

    def assert_stopped(self, result, line):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stderr, line + "\n")
        self.assertEqual(self.serveur.requetes, [], "no request is sent")
        self.assertEqual((self.donnees / "composants-etat.json").read_bytes(), self.state)


class PlacesOfTheProject(OwnTools):
    def test_inventory_of_an_invented_project(self):
        with_shop_node(self.depot, "24.1.0")
        code, out, errors = self.inventaire()
        self.assertEqual(code, 0, errors)
        self.assertIn("node-shop · node-runtime · 24.1.0 · shop/.node-version", out.splitlines())

    def test_label_of_the_project_in_a_message(self):
        with_shop_node(self.depot, "v24")
        code, out, errors = self.inventaire()
        self.assertEqual(code, 1, errors)
        self.assertIn("invalid Node of the shop version: v24 (expected MAJOR.MINOR.PATCH)", out + errors)

    def test_project_without_npm(self):
        self.override('NPM_ROOT = "no-such-folder"')
        result = self.launch("inventory", "--verify")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("npm ", (result.stdout + result.stderr).replace("npm registry", ""))

    def test_pyyaml_absent(self):
        script = f"import sys; sys.path.insert(0, {str(Path(C.__file__).parent)!r}); import component_case"
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No module named 'yaml'", result.stderr)


class ModuleThatFails(OwnTools):
    def test_module_absent_stops_the_three_commands(self):
        self.module.unlink()
        for command in ("inventory", "status", "check"):
            with self.subTest(command):
                self.assert_stopped(self.launch(command), f"{REFUSED}: missing")

    def test_name_missing(self):
        self.override("del INVENTORY")
        self.assert_stopped(self.launch("inventory"), f"{REFUSED}: INVENTORY is missing")

    def test_module_that_stops_while_loading_even_with_code_0(self):
        self.override("raise SystemExit(0)")
        self.assert_stopped(self.launch("check"), f"{REFUSED}: unreadable")

    def test_module_that_raises_while_loading(self):
        self.override("import bike_file_that_does_not_exist")
        self.assert_stopped(self.launch("check"), f"{REFUSED}: unreadable")

    def test_value_of_the_wrong_type(self):
        self.override("INVENTORY = 3")
        self.assert_stopped(self.launch("check"), f"{REFUSED}: INVENTORY is not as expected")

    def test_data_folder_that_stops_or_raises(self):
        for body in ("raise SystemExit(0)", "raise RuntimeError('broken')"):
            with self.subTest(body):
                self.override(f"def data_folder(env):\n    {body}")
                self.assert_stopped(self.launch("check"), STOPPED)

    def test_data_folder_that_is_not_a_path(self):
        for answer in ("None", "''", "3"):
            with self.subTest(answer):
                self.override(f"def data_folder(env):\n    return {answer}")
                self.assert_stopped(self.launch("check"), ANSWER)

    def test_interruption_by_the_keyboard_is_not_caught(self):
        self.override("raise KeyboardInterrupt")
        result = self.launch("inventory")
        self.assertNotIn(result.returncode, (0, 2))
        self.assertIn("KeyboardInterrupt", result.stderr)

    def test_module_looked_for_beside_the_tool_only(self):
        marker = self.tmp / "executed.txt"
        other = self.tmp / "elsewhere"
        other.mkdir()
        current = self.tmp / "current"
        current.mkdir()
        for folder in (other, current):
            (folder / "components_project.py").write_text(f"open({str(marker)!r}, 'w').close()\n" + self.original, encoding="utf-8")
        self.module.unlink()
        for cwd, extra in ((current, {}), (self.tmp, {"PYTHONPATH": str(other)})):
            self.assert_stopped(self.launch("inventory", cwd=cwd, extra=extra, isolated=False), f"{REFUSED}: missing")
        self.assertFalse(marker.exists(), "the module found elsewhere is not executed")


if __name__ == "__main__":
    unittest.main()
