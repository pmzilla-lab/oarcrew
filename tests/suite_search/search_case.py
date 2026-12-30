"""What the files of this suite share: a fictitious project (a climbing gym) in a temporary folder, and the values its entry gives the search.

configure(**values) takes the closed list and raises SettingError, which names the value at fault. The forms of the values are those of
`values()` and `scope()` below; the functions take the arguments the tests pass.
"""
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSHOP / "tools"))


class ListError(Exception):
    """The error class the fictitious entry gives for a list it declares."""


def scope(suites, *, exact=(), folders=(), patterns=(), prefixes=(), excluded=(), member_folder=None, **marks):
    group = {"suites": list(suites), "exact": tuple(exact), "folders": tuple(folders), "patterns": tuple(patterns),
             "prefixes": tuple(prefixes), "excluded": tuple(excluded), "member_folder": member_folder,
             "chosen_when_touched": False, "kept_in_doubt": False, "workshop_group": False}
    group.update(marks)
    return group


class SearchCase(unittest.TestCase):
    def setUp(self):
        import suite_search   # imported here: its absence fails each test, not the discovery

        self.search = suite_search
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.suites = {}

    def add(self, relative, text="pass\n"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return relative

    def suite(self, name, text="pass\n"):
        self.add(f"checks/{name}/check_{name}.py", text)
        self.suites.setdefault(name, []).append(f"checks/{name}/")

    def script(self, name, text="true\n"):
        relative = self.add(f"scripts/{name}.sh", text)
        self.suites.setdefault(name, []).append(relative)

    def values(self, **changed):
        values = {
            "label": "pick : ",
            "suites": self.suites,
            "read_suffixes": (".py", ".sh"),
            "module_rules": {"folder": "lib", "suffix": ".py", "pattern": r"^[ \t]*(?:from|import)[ \t]+{module}\b"},
            "families_list": "lists/families.txt",
            "learnt_table": "lists/learnt.tsv",
            "exact_only": {"pattern": r"sites/[^/]+/manifest\.cfg", "suites": [], "reason": "manifest of one site"},
            "scopes": {},
            "no_net_path": "lists/elsewhere.txt",
            "is_documentation": lambda path: path.startswith("guide/"),
            "mapped_suites": lambda path, suites, package_suites: {},
            "is_isolated_suite": lambda name, families=None: False,
            "isolated_reason": "kept apart",
            "package_suites": {},
            "list_error": ListError,
            "never_deferred": set(),
        }
        values.update(changed)
        return values

    def configure(self, **changed):
        """Call it after the suites are declared."""
        self.search.configure(**self.values(**changed))
