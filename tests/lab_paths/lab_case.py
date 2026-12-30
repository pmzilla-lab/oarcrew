"""What the test files of the path module share: a fictitious bike rental lab in a temporary folder, with its settings file."""
import importlib.util
import itertools
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
TOOLS = WORKSHOP / "tools"
SHELLS = ("bash", "zsh")


def folder(name, variable, default):
    return "\t".join(("folder", name, variable, default))


def local(name, place, variables="-"):
    return "\t".join(("file", name, place, variables))


# The line numbers are those of the scenarios: comment on line 3, "run" on line 5, "price_list" on line 9.
SETTINGS = [
    folder("content", "BIKE_WORKSPACE", "-"),
    folder("data", "BIKE_DATA", ".bike-data"),
    "# folders of the bike rental lab",
    folder("backups", "BIKE_BACKUPS", "backups"),
    folder("run", "BIKE_RUN", "run"),
    folder("context", "BIKE_CONTEXT", "context"),
    folder("worktrees", "BIKE_WORKTREES", "worktrees"),
    folder("pinned", "BIKE_PINNED", "pinned-copy"),
    local("price_list", "private/prices.txt", "BIKE_PRICES,BIKE_PRICES_OLD"),
    "",
    local("style_rules", ".bikes/style.tsv"),
    local("author", ".bikes/author.yaml"),
]


def settings_text(lines=None):
    return "".join(line + "\n" for line in (SETTINGS if lines is None else lines))


def replaced(number, line):
    lines = list(SETTINGS)
    lines[number - 1] = line
    return lines


def inserted(number, line):
    lines = list(SETTINGS)
    lines.insert(number - 1, line)
    return lines


def real(path) -> str:
    return os.path.realpath(str(path))


def read_output(output: str) -> dict:
    return dict(line.split("=", 1) for line in output.strip().splitlines())


_counter = itertools.count()


def load(root: Path):
    """The Python module of one root, imported in this process: it reads the settings file of that root."""
    spec = importlib.util.spec_from_file_location(f"lab_paths_under_test_{next(_counter)}", root / "tools" / "lab_paths.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install(root: Path, text=None):
    """Copy the two modules under root/tools and write the settings file (text None: the reference one)."""
    (root / "tools" / "hooks").mkdir(parents=True, exist_ok=True)
    for name in ("lab_paths.py", "lab_paths.sh"):
        shutil.copy(TOOLS / name, root / "tools" / name)
    content = settings_text() if text is None else text
    (root / "tools" / "hooks" / "lab_paths.tsv").write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))


class Lab:
    """<tmp>/lab/{bikes (main checkout), wt (linked worktree), run (linked worktree)}, and <tmp>/copy, outside Git."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.home = tmp / "home"
        self.home.mkdir()
        self.lab = tmp / "lab"
        self.lab.mkdir()
        self.git_env = {"GIT_CONFIG_GLOBAL": str(tmp / "gitconfig"), "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}
        self.main = self.lab / "bikes"
        install(self.main)
        for command in (["init", "-q", "-b", "main"], ["add", "-A"],
                        ["-c", "user.email=t@example.org", "-c", "user.name=t", "commit", "-q", "-m", "init"]):
            self.git(self.main, *command)
        self.git(self.main, "worktree", "add", "-q", "-b", "run", str(self.lab / "run"))
        self.git(self.main, "worktree", "add", "-q", "-b", "wt", str(self.lab / "wt"))
        self.copy = tmp / "copy"
        install(self.copy)

    def git(self, cwd, *args):
        subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env={**os.environ, **self.git_env})

    def env(self, **extra) -> dict:
        base = {"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": str(self.tmp), **self.git_env}
        base.update(extra)
        return base

    def run(self, command, cwd=None, **extra):
        return subprocess.run([str(word) for word in command], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=self.env(**extra), cwd=str(cwd or self.tmp), timeout=10)

    def python(self, root: Path, *args, link=None, cwd=None, **extra):
        return self.run([sys.executable, link or root / "tools" / "lab_paths.py", *args], cwd=cwd, **extra)

    def shell(self, shell: str, root: Path, call="lab_paths_print", link=None, cwd=None, **extra):
        script = link or root / "tools" / "lab_paths.sh"
        return self.run([shell, "-c", f'. "{script}" && {call}'], cwd=cwd, **extra)

    def ask(self, name: str, root: Path, **extra):
        """The place of one local file: {language: result}."""
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import lab_paths; "
                "c = lab_paths.resolve_or_exit()['content_root']; print(lab_paths.local_file(sys.argv[2], c))")
        results = {"python": self.run([sys.executable, "-B", "-c", code, root / "tools", name], **extra)}
        for shell in SHELLS:
            results[shell] = self.shell(shell, root, f"lab_paths_init && lab_paths_local_file {name}", **extra)
        return results


class LabCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(real(temporary.name))
        self.lab = Lab(self.tmp)

    def assert_answers(self, name, root, expected, **extra):
        for language, result in self.lab.ask(name, root, **extra).items():
            with self.subTest(language=language, name=name):
                self.assertEqual((result.returncode, result.stdout.strip()), (0, str(expected)), result.stderr)
