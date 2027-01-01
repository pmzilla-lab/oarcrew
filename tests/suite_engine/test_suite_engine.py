"""
The engine (tools/suite_engine.sh) as a file: what loading it does, the list of its functions, an engine absent or unusable for the
fictitious launcher, and what the engine never reads nor hands on.

    python3 -m unittest discover -s tests/suite_engine -v

Standard library only, temporary folders: no network, no container, no database, no home.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_engine_settings as base

ENGINE = base.ENGINE
REFUSAL = "mini : engine not found or incomplete"
FUNCTIONS = (
    "engine_refuse_setting", "engine_is_word", "engine_is_identifier", "engine_setting_usable", "engine_check_settings",
    "record_call", "record_suite_open", "record_suite_close", "record_interruption", "record_pass_open", "record_pass_close",
    "descend_de_ce_lanceur", "observer_concurrence", "arreter_suites", "interrompre", "ligne", "garder_rouge", "horloge", "duree",
    "duree_point", "noter_suite", "duration_words", "say_running", "say_overrun", "start_suite", "list_failures", "failed_tests_line", "show_suite", "serie_peut_partir",
    "prepare_uv_environments", "prepare_overlap", "order_starts", "boucle_des_suites",
)
# The functions the fictitious launcher asks for after loading.
ASKED_BY_THE_LAUNCHER = ("prepare_overlap", "order_starts", "start_suite", "list_failures", "failed_tests_line", "show_suite",
                         "prepare_uv_environments", "boucle_des_suites", "arreter_suites", "interrompre")


def without_function(text, name):
    """The text of the engine without the definition of the named function (one line, or closed by a brace in column 1)."""
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith(name + "() {"))
    if re.search(r"\}\s*(#.*)?$", lines[start]):
        end = start
    else:
        end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
    return "\n".join(lines[:start] + lines[end + 1:])


class ListOfFunctions(unittest.TestCase):
    def test_the_list_of_the_tests_names_every_function_of_the_engine(self):
        defined = re.findall(r"(?m)^(\w+)\(\) \{", ENGINE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(FUNCTIONS), sorted(defined))


class LoadingHasNoEffect(unittest.TestCase):
    def test_charger_le_moteur_seul_ne_fait_que_definir_des_fonctions(self):
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, True)
        vide, releves = base / "vide", base / "releves"
        vide.mkdir()
        releves.mkdir()
        script = ('set -u\n'
                  'compgen -v > "$2/variables.avant"; trap -p > "$2/pieges.avant"\n'
                  '. "$1" || exit 9\n'
                  'compgen -v > "$2/variables.apres"; trap -p > "$2/pieges.apres"\n'
                  'jobs -p > "$2/taches"; compgen -A function > "$2/fonctions"\n')
        # PATH sans aucun outil : un appel à une commande externe au chargement échouerait avec un message.
        resultat = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", script, "bash", str(ENGINE), str(releves)],
                                  env={"PATH": str(base / "aucun-outil")}, cwd=vide, capture_output=True, text=True, timeout=30,
                                  stdin=subprocess.DEVNULL)
        self.assertEqual((resultat.returncode, resultat.stdout, resultat.stderr), (0, "", ""))
        self.assertEqual(list(vide.iterdir()), [], "rien n'est écrit")
        lire = lambda nom: set((releves / nom).read_text().split("\n")) - {""}
        automatiques = {"PIPESTATUS"}
        self.assertEqual(lire("variables.apres") - automatiques, lire("variables.avant") - automatiques)
        self.assertEqual(lire("pieges.apres"), lire("pieges.avant"))
        self.assertEqual(lire("taches"), set())
        self.assertEqual(set(FUNCTIONS) - lire("fonctions"), set())
        self.assertNotIn("lancer_corps_npm", lire("fonctions"), "reste dans le lanceur")


class EngineAbsentOrUnusable(base.Mini):
    """A copy of the fictitious launcher, with the engine of the case where the launcher looks for it."""

    def setUp(self):
        super().setUp()
        self.shell_suite("gamma")
        copy = self.base / "copy"
        self.launcher = copy / base.LAUNCHER.relative_to(base.WORKSHOP)
        self.launcher.parent.mkdir(parents=True)
        shutil.copy(base.LAUNCHER, self.launcher)
        self.engine = copy / ENGINE.relative_to(base.WORKSHOP)
        self.engine.parent.mkdir(parents=True)

    def launch(self):
        return self.run_mini("gamma:shell", launcher=self.launcher, MINI_DURATIONS=self.durations)

    def refused(self):
        result = self.launch()
        self.assertEqual(self.lines(result, 2), [REFUSAL], result.stderr)
        self.assertEqual(self.witnessed(), [], "no suite starts")
        self.assertFalse(self.uv_calls.exists(), "no suite starts")
        self.assertFalse(self.durations.exists(), "no durations line")
        self.assertEqual(list(self.scratch.iterdir()), [], "no temporary folder")

    def test_witness_the_copy_runs_with_the_real_engine(self):
        """Without this witness, the refusals could come from the copy and not from the engine."""
        shutil.copy(ENGINE, self.engine)
        self.assertEqual(self.lines(self.launch(), 0)[-1], "TOTAL suites=1 red=0")

    def test_no_engine(self):
        self.refused()

    @unittest.skipIf(os.geteuid() == 0, "root reads a file with no read right")
    def test_unreadable_engine(self):
        shutil.copy(ENGINE, self.engine)
        self.engine.chmod(0)
        self.addCleanup(self.engine.chmod, 0o600)
        self.refused()

    def test_engine_that_fails_to_load(self):
        for text in ("si (\n", "return 1\n"):
            with self.subTest(text=text):
                self.engine.write_text(text)
                self.refused()

    def test_empty_engine(self):
        self.engine.write_text("")
        self.refused()

    def test_engine_without_one_function_the_launcher_asks_for(self):
        text = ENGINE.read_text(encoding="utf-8")
        for name in ASKED_BY_THE_LAUNCHER:
            with self.subTest(function=name):
                self.engine.write_text(without_function(text, name), encoding="utf-8")
                self.refused()


class WhatTheEngineNeverReadsNorHandsOn(base.Mini):
    def test_the_home_of_the_caller_is_never_read(self):
        code = "\n".join(line for line in ENGINE.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
        self.assertNotIn("$HOME", code)
        self.assertNotIn("${HOME", code)

    def test_no_suite_receives_a_setting_of_the_launcher(self):
        seen = self.base / "seen"
        self.shell_suite("gamma", f'env | grep -c "^ENGINE_" > "{seen}"\necho "1 passed, 0 failed"\n')
        self.lines(self.run_mini("gamma:shell"), 0)
        self.assertEqual(seen.read_text().strip(), "0")


if __name__ == "__main__":
    unittest.main()
