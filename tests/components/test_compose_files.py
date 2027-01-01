"""The component inventory reads every compose file that the project module lists (setting COMPOSE_FILES).
Spec: compose-file-list, "Every listed compose file is read", "A listed file that cannot be read is named".

    uv run --with pyyaml python -m unittest discover -s tests/components -p test_compose_files.py -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from component_case import entree, inventaire_complet  # noqa: E402
from test_components_project import REFUSED, OwnTools  # noqa: E402
from verification_case import routes_a_jour  # noqa: E402

FIRST = "compose.yml"
SECOND = "deploy/compose.test.yml"
BOTH = f'COMPOSE_FILES = ("{FIRST}", "{SECOND}")'
UNREADABLE = f"Compose file missing or unreadable: {SECOND}"
DIGEST_PHRASE = "Image digest to update together with the tag"


def digest(letter):
    return "sha256:" + letter * 64


def compose(image, noted=None):
    """A compose file with one image; noted = letter of the digest written in its comments, with the tag of the image."""
    comments = f"# Version {image.rpartition(':')[2]}, checked.\n# Digest of the index: {digest(noted)}\n" if noted else ""
    return f"{comments}services:\n  one:\n    image: {image}\n"


def image_entry(name, pinned_in):
    return entree(name, "docker-image", pinned_in, "Docker Hub tags", "Update the database image")


class ComposeCase(OwnTools):
    """The two files of the spec; docker-compose.yml stays in the tree, not listed."""

    def setUp(self):
        super().setUp()
        self.override(BOTH)
        self.depot.ecrire(FIRST, compose("example/base:1.2.0", "a"))
        self.depot.ecrire(SECOND, compose("example/cache:7.0", "c"))

    def images(self, *entries):
        others = [e for e in inventaire_complet() if e["kind"] != "docker-image"]
        self.depot.ecrire_inventaire(others + [image_entry(*e) for e in entries])

    def run_tool(self, *arguments):
        result = self.launch(*arguments)
        return result.returncode, result.stdout.splitlines(), result.stdout + result.stderr


class EveryListedFileIsRead(ComposeCase):
    def test_two_files_the_image_of_the_second_is_asked_for_then_shown_with_its_tag(self):
        self.images(("example/base", FIRST))
        code, lines, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 1, output)
        self.assertIn(f"Component to add to the inventory: example/cache (declared in {SECOND})", lines)
        self.assertNotIn("exemple/base", output, "a file that is not listed is not read")
        self.images(("example/base", FIRST), ("example/cache", SECOND))
        code, lines, output = self.run_tool("inventory")
        self.assertEqual(code, 0, output)
        self.assertIn(f"example/cache · docker-image · 7.0 · {SECOND}", lines)
        self.assertIn(f"example/base · docker-image · 1.2.0 · {FIRST}", lines)
        code, _, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 0, output)

    def test_default_file_is_not_an_accepted_place_when_it_is_not_listed(self):
        self.images(("example/base", "docker-compose.yml"), ("example/cache", SECOND))
        code, lines, output = self.run_tool("inventory")
        self.assertEqual(code, 1, output)
        self.assertIn("Unknown value: example/base, pinned_in", lines)

    def test_same_image_with_two_tags_is_reported_once_with_both_places(self):
        self.depot.ecrire(FIRST, compose("example/cache:7.0", "a"))
        self.depot.ecrire(SECOND, compose("example/cache:7.2", "c"))
        self.images(("example/cache", SECOND))
        code, lines, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 1, output)
        self.assertIn(f"Image with different tags: example/cache (7.0 in {FIRST}, 7.2 in {SECOND})", lines)
        self.assertIn(f"example/cache · docker-image · 7.2 · {SECOND}", lines)

    def test_digest_noted_in_another_file_does_not_count(self):
        self.depot.ecrire(FIRST, compose("example/base:7.0", "a"))
        self.depot.ecrire(SECOND, compose("example/cache:7.0"))
        self.images(("example/base", FIRST), ("example/cache", SECOND))
        code, lines, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 1, output)
        self.assertEqual([line for line in lines if line.startswith(DIGEST_PHRASE)],
                         [f"{DIGEST_PHRASE}: example/cache (digest missing) in {SECOND}"])

    def test_watch_compares_each_image_with_the_digest_of_its_own_file(self):
        self.depot.ecrire(FIRST, compose("example/base:1.2.0-pg18", "a"))
        self.depot.ecrire(SECOND, compose("example/cache:7.0.0-pg18", "c"))
        self.images(("example/base", FIRST), ("example/cache", SECOND))
        self.serveur.routes = routes_a_jour()
        for name, tag, letter in (("example/base", "1.2.0-pg18", "a"), ("example/cache", "7.0.0-pg18", "c")):
            self.serveur.routes[f"/hub/repositories/{name}/tags"] = {"results": [{"name": tag}], "next": None}
            self.serveur.routes[f"/hub/repositories/{name}/tags/{tag}"] = {"name": tag, "digest": digest(letter)}
        code, _, output = self.run_tool("check")
        self.assertEqual(code, 0, output)
        self.assertNotIn("(republished tag)", output)
        self.assertEqual({name: self.etat()["components"][name]["used"] for name in ("example/base", "example/cache")},
                         {"example/base": "1.2.0-pg18", "example/cache": "7.0.0-pg18"}, output)
        self.serveur.routes["/hub/repositories/example/cache/tags/7.0.0-pg18"] = {"digest": digest("d")}
        code, lines, output = self.run_tool("check")
        self.assertEqual(code, 1, output)
        self.assertIn("example/cache 7.0.0-pg18@cccccccccccc → 7.0.0-pg18@dddddddddddd (republished tag)", lines)

    def test_listed_file_without_an_image_is_not_named(self):
        self.depot.ecrire(SECOND, "services: {}\n")
        self.images(("example/base", FIRST))
        code, _, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 0, output)
        self.assertIn("Inventory up to date: ", output)
        self.assertNotIn(SECOND, output)


class ImagePinnedInTheWrongListedFile(ComposeCase):
    """The image has moved from the first file to the second; the inventory still says the first. Both files are readable."""

    NOT_THERE = f"Image not found in its pinned_in file: example/base ({FIRST})"

    def setUp(self):
        super().setUp()
        self.depot.ecrire(FIRST, "services: {}\n")
        both = compose("example/cache:7.0", "c") + "  two:\n    image: example/base:7.0\n"
        self.depot.ecrire(SECOND, both)
        self.images(("example/base", FIRST), ("example/cache", SECOND))

    def test_verify_names_the_image_absent_from_its_file_and_exits_1(self):
        code, lines, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 1, output)
        self.assertIn(self.NOT_THERE, lines)
        self.assertNotIn("Inventory up to date", output)
        self.assertNotIn(f"pinned_in file: example/cache", output)

    def test_watch_names_it_too(self):
        self.serveur.routes = routes_a_jour()
        self.serveur.routes["/hub/repositories/example/cache/tags"] = {"results": [{"name": "7.0"}], "next": None}
        self.serveur.routes["/hub/repositories/example/cache/tags/7.0"] = {"name": "7.0", "digest": digest("c")}
        _, lines, output = self.run_tool("check")
        self.assertIn(self.NOT_THERE, lines, output)


class SameFileListedTwice(ComposeCase):
    def test_no_message_is_given_twice(self):
        self.override(f'COMPOSE_FILES = ("{FIRST}", "./{FIRST}")')
        self.depot.ecrire(FIRST, compose("example/base:7.0"))
        self.images(("example/base", FIRST))
        code, lines, output = self.run_tool("inventory", "--verify")
        self.assertEqual(code, 1, output)
        self.assertEqual([line for line in lines if line.startswith(DIGEST_PHRASE)],
                         [f"{DIGEST_PHRASE}: example/base (digest missing) in {FIRST}"], output)


class SettingAbsent(OwnTools):
    """Pins today's behaviour (green before the code); the existing tests of the suite cover the rest."""

    def test_other_compose_files_are_ignored_with_the_default_file_present_or_absent(self):
        self.depot.ecrire(FIRST, compose("example/cache:7.0"))
        result = self.launch("inventory", "--verify")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("example/cache", result.stdout)
        (self.depot.racine / "docker-compose.yml").unlink()
        result = self.launch("inventory", "--verify")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Component to remove from the inventory: exemple/base", result.stdout.splitlines())
        self.assertNotIn("Compose file", result.stdout + result.stderr)


class SettingBadlyWritten(OwnTools):
    def test_each_bad_value_refuses_the_project_module(self):
        values = ('"compose.yml"', '["compose.yml"]', "()", '("",)', '("/compose.yml",)', '("../compose.yml",)',
                  '("deploy/../compose.yml",)', '("compose.yml", "compose.yml")')
        for value in values:
            for command in (("inventory",), ("inventory", "--verify"), ("check",), ("status",)):
                with self.subTest(value=value, command=command):
                    self.module.write_text(f"{self.original}\nCOMPOSE_FILES = {value}\n", encoding="utf-8")
                    self.assert_stopped(self.launch(*command), f"{REFUSED}: COMPOSE_FILES is not as expected")


class ListedFileThatCannotBeRead(ComposeCase):
    def setUp(self):
        super().setUp()
        self.images(("example/base", FIRST), ("example/cache", SECOND))
        self.second = self.depot.racine / SECOND

    def assert_named(self):
        for options in ((), ("--verify",)):
            with self.subTest(options=options):
                code, lines, output = self.run_tool("inventory", *options)
                self.assertEqual(code, 1, output)
                self.assertIn(UNREADABLE, lines)
                self.assertIn(f"example/cache · docker-image · not found · {SECOND}", lines)
                self.assertIn(f"example/base · docker-image · 1.2.0 · {FIRST}", lines)
                self.assertNotIn("to remove from the inventory: example/cache", output)

    def test_missing_file_is_named_and_the_others_are_read(self):
        self.second.unlink()
        self.assert_named()

    def test_folder_in_place_of_the_file(self):
        self.second.unlink()
        self.second.mkdir()
        self.assert_named()

    def test_file_without_the_right_to_read_it(self):
        self.second.chmod(0)
        self.addCleanup(self.second.chmod, 0o600)
        self.assert_named()

    def test_file_that_is_not_utf_8(self):
        self.second.write_bytes(b"services:\n  one:\n    image: \xff\xfe\n")
        self.assert_named()

    def test_watch_stops_without_a_request_or_a_change_of_state(self):
        self.second.unlink()
        for options in ((), ("--if-due",)):
            with self.subTest(options=options):
                code, lines, output = self.run_tool("check", *options)
                self.assertEqual(code, 2, output)
                self.assertEqual(lines, [UNREADABLE, "Component watch impossible: compose file missing or unreadable"])
                self.assertEqual(self.serveur.requetes, [], "no request is sent")
                self.assertEqual((self.donnees / "composants-etat.json").read_bytes(), self.state)


if __name__ == "__main__":
    unittest.main()
