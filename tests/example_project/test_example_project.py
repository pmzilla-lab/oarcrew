"""Each tool of an installed version of the workshop, run on a small fictitious bike rental project.

    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/example_project -q

Standard library, PyYAML (for yaml_strict.py alone), git, bash and the standard Unix commands only. Every command gets a built environment, never the caller's: only the
place of git comes from it. The test needs no repository around it, so it also runs from an installed version.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402

WORKSHOP = Path(__file__).resolve().parents[2]
# Closed list: a new file of tools/ needs a step in this example before it is added here.
TOOLS = ["after_push.py", "author_measures.py", "author_measures_messages.py", "check_names.py", "composants.py", "composants.py.lock", "container_cleanup.py", "delivery_lead_times.py", "edition_trial.py", "etapes/corps-poussee.zsh", "etapes/modele-geste.zsh", "etapes/modele-piege-fin.sh", "file_times.py", "guide_suites.py", "install_sheets.py", "install_version.py", "lab_paths.py", "lab_paths.sh", "loosened_tests.py", "messages.py", "night_file.py", "night_file_messages.py", "night_settings.py", "nuit_trunk.py", "open_announcement.py", "pilot.py", "pilot_messages.py", "publish_release.py", "push_install.py", "push_workshop.py", "queue_check.py", "relais_session.py", "release_answers.py", "release_install.py", "return_code_pattern.py", "run_suites.sh", "settings_assemble.py", "simulation_geste.py", "spec_drift.py", "suite_engine.sh", "suite_search.py", "test_dashboard.py", "test_runs.py", "third_party_skill_check.py", "ticket_life.py", "tickets_export.py", "workshop_key.py", "workshop_settings.py", "yaml_strict.py"]
LAUNCHER = "tests/suite_engine/fictitious_launcher.sh"
# The folders of the workshop that install_sheets reads.
SHEET_FOLDERS = ("agents", "commands", "skills", "docs/agents")
LAB_SETTINGS = "tests/example_project/lab_paths.tsv"

BASE_SPEC = """# bike-rental Specification

## Purpose
Renting a bike.

## Requirements
### Requirement: Deposit
The system SHALL ask for a deposit of 50.

#### Scenario: Bike taken
- **WHEN** a customer takes a bike
- **THEN** a deposit is asked
"""

CHANGE_SPEC = """## MODIFIED Requirements
### Requirement: Deposit
The system SHALL ask for a deposit of 80.

#### Scenario: Bike taken
- **WHEN** a customer takes a bike
- **THEN** a deposit is asked
"""

# The settings of the agent sheets, all invented.
SHEET_SETTINGS = {
    "process": {"rules": "handbook/rules.md"},
    "sandbox": {"signal": "/opt/bike-rental/sandbox-signal.json"},
    "documents": {
        "common_block": "handbook/agents/common.md", "features": "handbook/features.md", "orchestration": "handbook/sequencing.md",
        "test_strategy": "handbook/testing.md", "installation": "handbook/setup-steps.md", "front_checklist": "handbook/front-list.md",
        "application_slices": "handbook/slices.md",
        "consumer_section": "What the counter will consume",
    },
    "folders": {"workshop": "~/Bike-Lab", "data": "~/.bike-data", "local": ".bike", "security_method": "~/Bike-Lab/method-copy"},
    "project": {"application": "counter", "workshop_label": "bike", "variable_prefix": "BIKE", "agent_tag": "Bike"},
}

RENTAL_SUITE = """passed=0; failed=0
check() { if [ "$2" -eq 0 ]; then passed=$((passed + 1)); else failed=$((failed + 1)); echo "BAD $1"; fi; }
[ -f workshop.json ]; rc=$?; OUT="settings"; check "settings file" $rc
[ -d openspec/specs/bike-rental ]; rc=$?; OUT="spec"; check "spec folder" $rc
echo "$passed passed, $failed failed"
[ "$failed" -eq 0 ]
"""

PROJECT = {
    "workshop.json": json.dumps({"launcher": {"timeout": 30}, **SHEET_SETTINGS}) + "\n",
    "openspec/specs/bike-rental/spec.md": BASE_SPEC,
    "openspec/changes/raise-deposit/specs/bike-rental/spec.md": CHANGE_SPEC,
    "tests/rental.sh": RENTAL_SUITE,
}

NIGHT_SETTINGS = {
    "time_zone": "America/New_York", "place": "New York", "night_start": 21, "deadline": "05:00", "late_until": "05:45", "morning_hour": "04:00",
    "code_branches": ["feature/", "repair/"], "proof_phases": ["unit", "web"], "lane_days": {"A": 1, "B": 4}, "push_target": 300,
    "files": {"steps": "steps", "deliveries": "steps/deliveries.tsv", "heavy_proof": "ci/heavy.tsv", "night_conf": "steps/night.conf",
              "pass_reports": "ci", "push_records": "ci/before-push", "push_journal": "ci/push.jsonl"},
    "notes": {"fr": {"proofs_note": "Preuves des vélos.", "wt_lane": "Voie des vélos."}, "en": {"proofs_note": "Bike proofs.", "wt_lane": "Bike lane."}},
}
READ_DELAYS = """
import datetime, json, sys
sys.path.insert(0, sys.argv[1])
import delivery_lead_times
limits = [datetime.datetime.fromisoformat(text) for text in ("2026-12-09T00:00:00+00:00", "2026-12-10T00:00:00+00:00")]
found = delivery_lead_times.delais(".", limits)
print(json.dumps([[one["change"], one["spec_fusion"]] for one in found["fusions"]]))
"""

READ_MESSAGES = """
import json, sys
sys.path.insert(0, sys.argv[1])
import messages
catalogs = {"fr": {"greeting": "Bonjour {name}"}, "en": {}}
print(json.dumps([messages.Messages(catalogs, "en")("greeting", name="A"), messages.check_catalogs(catalogs)]))
"""
READ_SETTING = 'import sys; sys.path.insert(0, sys.argv[1]); import workshop_settings as w; print(w.read(".", "launcher", "timeout", int))'
READ_PRICE_LIST = (
    'import sys; sys.path.insert(0, sys.argv[1]); import lab_paths as p; '
    'print(p.local_file("price_list", p.resolve_or_exit()["content_root"]))'
)
READ_PATTERN = 'import sys; sys.path.insert(0, sys.argv[1]); import return_code_pattern as m; print(m.fichiers_fautifs(".", "check"))'
READ_YAML = (
    'import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; import yaml_strict as y; '
    'p = Path("rates.yaml"); print(y.charger(p.read_text(encoding="utf-8"), p.name))'
)
# The tracker of the example: the two commands of the ticket settings, on a JSON file of the project.
TRACKER = """
import json, sys
with open("tickets.json", encoding="utf-8") as stream:
    data = json.load(stream)
if sys.argv[1] == "read":
    print(json.dumps(data))
else:
    change = json.load(sys.stdin)
    [ticket] = [one for one in data["issues"] if one["number"] == change.pop("number")]
    if "comment" in change:
        ticket["comments"].append(change.pop("comment"))
    ticket.update(change)
    with open("tickets.json", "w", encoding="utf-8") as stream:
        json.dump(data, stream)
"""
# What the two controls of a gesture call outside the project, and the notification of the end block: fakes, so nothing of this Mac is read or shown.
FAKES = {"pgrep": "#!/bin/sh\nexit 1\n", "docker": "#!/bin/sh\nexit 0\n", "osascript": "#!/bin/sh\nexit 0\n"}
SEARCH_SUITES = """
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import suite_search as s
s.configure(
    label="pick : ", suites={"pricing": ["tests/pricing.sh"], "rental": ["tests/rental.sh"]}, read_suffixes=None, module_rules=None,
    families_list=None, learnt_table="tests/learnt.tsv", exact_only={"pattern": "workshop.json", "suites": [], "reason": "settings"},
    scopes={}, no_net_path="none", is_documentation=lambda path: False, mapped_suites=lambda path, suites, package_suites: {},
    is_isolated_suite=lambda name: False, isolated_reason="kept apart", package_suites={}, list_error=ValueError, never_deferred=None,
)
found = s.suites_for_path("app/pricing.py", s.suite_texts(Path(".")))
reasons = {name: [reason] for name, reason in found.items()}
s.add_learnt_links(Path("."), ["app/pricing.py"], reasons)
print(json.dumps(reasons))
"""


def make_writable(root):
    """An installed version is read-only: it becomes writable again before the temporary folder is removed."""
    for folder, _, files in os.walk(root):
        for path in [folder] + [os.path.join(folder, name) for name in files]:
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o200)


def snapshot(root):
    return {
        str(path.relative_to(root)): (path.stat().st_mode, path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
        for path in sorted(root.rglob("*"))
    }


def tools_on_disk(root):
    """The files of tools/ under `root`, caches aside, and in a checkout the files Git ignores aside (local links, for one)."""
    tools = root / "tools"
    ignored = set()
    # Only a checkout has a .git here; an installed version has none, and a repository around it is not asked.
    if (root / ".git").exists():
        listed = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", "tools"],
            check=True, capture_output=True, encoding="utf-8", timeout=60,
        )
        ignored = set(listed.stdout.split("\0"))
    return sorted(
        path.relative_to(tools).as_posix()
        for path in tools.rglob("*")
        if not path.is_dir() and "__pycache__" not in path.parts and path.relative_to(root).as_posix() not in ignored
    )


class ToolList(unittest.TestCase):
    def checkout(self, with_git):
        """A folder with a delivered tool, a local file that .gitignore names, and a new tool that nothing names."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        (root / "tools" / "hooks").mkdir(parents=True)
        (root / ".gitignore").write_text("/tools/hooks/local-*\n", encoding="utf-8")
        (root / "tools" / "delivered.py").write_text("", encoding="utf-8")
        (root / "tools" / "hooks" / "local-hook").symlink_to(root / "tools" / "delivered.py")
        (root / "tools" / "new_tool.py").write_text("", encoding="utf-8")
        if with_git:
            for command in (["init", "--quiet"], ["add", ".gitignore", "tools/delivered.py"]):
                subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True, timeout=60)
        return root

    def test_in_a_checkout_an_ignored_file_is_left_aside_and_a_new_tool_is_still_seen(self):
        self.assertEqual(tools_on_disk(self.checkout(with_git=True)), ["delivered.py", "new_tool.py"])

    def test_without_git_every_file_of_tools_is_seen(self):
        self.assertEqual(
            tools_on_disk(self.checkout(with_git=False)), ["delivered.py", "hooks/local-hook", "new_tool.py"]
        )

    def test_no_tool_is_left_out_of_the_example(self):
        found = tools_on_disk(WORKSHOP)
        difference = sorted(set(found) ^ set(TOOLS))
        self.assertEqual(found, TOOLS, f"tools/ differs from the tools the example runs: {', '.join(difference)}")


class ExampleProject(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        # Cleanups run last in, first out: the installed version becomes writable before removal.
        self.addCleanup(make_writable, self.tmp)

        self.project = self.tmp / "project"
        for name, content in PROJECT.items():
            self.add(name, content)

        self.home = self.tmp / "home"
        self.home.mkdir()
        (self.tmp / "tmp").mkdir()
        git = shutil.which("git")
        self.assertIsNotNone(git, "git is needed")
        self.environment = {
            "PATH": os.pathsep.join([os.path.dirname(git), "/usr/bin", "/bin", "/usr/sbin", "/sbin"]),
            "HOME": str(self.home),
            "TMPDIR": str(self.tmp / "tmp"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }

        self.workshop = self.tmp / "workshop"
        copy_tracked(WORKSHOP / "tools", self.workshop / "tools")
        (self.workshop / LAUNCHER).parent.mkdir(parents=True)
        shutil.copyfile(WORKSHOP / LAUNCHER, self.workshop / LAUNCHER)
        for name in SHEET_FOLDERS:
            copy_tracked(WORKSHOP / name, self.workshop / name)
        self.git("init", "--quiet")
        self.git("add", "--all")
        self.git("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid", "commit", "--quiet", "-m", "workshop")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.versions = self.tmp / "versions"
        self.version = self.versions / self.commit

    def tearDown(self):
        # "Nothing from the account": no command wrote in the home folder it was given.
        self.assertEqual(sorted(path.name for path in self.home.iterdir()), [], "the home folder is no longer empty")

    def add(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def run_command(self, *command, cwd=None, extra=None):
        return subprocess.run(
            [str(word) for word in command],
            cwd=cwd or self.project,
            env=dict(self.environment, **(extra or {})),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    def git(self, *args):
        result = self.run_command("git", *args, cwd=self.workshop)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def lines(self, result, code):
        """The lines of the standard output, after checking the return code."""
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def install(self):
        return self.run_command(
            sys.executable, "-I", "-B", self.workshop / "tools" / "install_version.py", self.commit, "--into", self.versions, cwd=self.tmp
        )

    def installed_tools(self):
        self.lines(self.install(), 0)
        return self.version / "tools"

    def python(self, code, tools):
        return self.run_command(sys.executable, "-I", "-B", "-c", code, tools)

    def test_version_installed_then_already_there(self):
        self.assertEqual(self.lines(self.install(), 0), [f"install_version : version installée : {self.commit}"])
        before = snapshot(self.version)
        self.assertEqual(self.lines(self.install(), 0), [f"install_version : version déjà installée : {self.commit}"])
        self.assertEqual(snapshot(self.version), before)

    def test_a_run_recorded_then_summed_up(self):
        script = self.installed_tools() / "test_runs.py"
        records = self.tmp / "records"

        def runs(*args):
            return self.lines(self.run_command(sys.executable, "-I", "-B", script, *args), 0)

        said = runs("record", "--records", records, "--root", self.project, "--project", "bike-rental", "--launcher", "counter",
                    "--pass", "p1", "--suite", "rental", "--result", "red", "--code", "1", "--seconds", "90")
        self.assertEqual(said, ["recorded: 1"])
        self.assertEqual(runs("summary", "--records", records), [
            "lost: 1.5 minutes, 1 red suite run", "unknown cause: 1.5 minutes (100 %)", "by cause: unknown 1.5",
            "by suite: rental 1.5", "unknown without a test summary: rental 1.5"])

    def test_page_of_the_recorded_runs_written(self):
        tools = self.installed_tools()
        records = self.tmp / "records"
        self.lines(self.run_command(sys.executable, "-I", "-B", tools / "test_runs.py", "record", "--records", records, "--root", self.project,
                                    "--project", "bike-rental", "--launcher", "counter", "--pass", "p1", "--suite", "rental",
                                    "--result", "red", "--code", "1", "--seconds", "90"), 0)
        said = self.lines(self.run_command(sys.executable, "-I", "-B", tools / "test_dashboard.py", "--records", records,
                                           "--project", "bike-rental"), 0)
        page = records / "dashboard-bike-rental.html"
        self.assertEqual(said, [f"dashboard: {page}"])
        self.assertIn("rental", page.read_text(encoding="utf-8"))

    def test_each_test_file_of_the_project_timed(self):
        script = self.installed_tools() / "file_times.py"
        self.add("tests/unit/test_bell.py",
                 "import unittest\n\n\nclass Bell(unittest.TestCase):\n    def test_rings(self):\n        pass\n")
        times = self.tmp / "file-times.tsv"
        done = self.run_command(sys.executable, "-I", "-B", script, "discover", "-s", "tests/unit",
                                extra={"TEST_RECORDER_OUT": str(times)})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        found = [line.split("\t") for line in times.read_text(encoding="utf-8").splitlines()]
        [measured] = [fields for fields in found if fields[0] == "tests/unit/test_bell.py"]
        self.assertEqual([measured[1], measured[3]], ["1", "ok"])

    def test_settings_read_then_absent(self):
        tools = self.installed_tools()
        self.assertEqual(self.lines(self.python(READ_SETTING, tools), 0), ["30"])
        (self.project / "workshop.json").unlink()
        result = self.python(READ_SETTING, tools)
        self.assertEqual(self.lines(result, 1), [])
        self.assertTrue(result.stderr.splitlines()[-1].endswith("SettingsError: workshop.json is missing"), result.stderr)

    def test_message_missing_in_the_second_language(self):
        [line] = self.lines(self.python(READ_MESSAGES, self.installed_tools()), 0)
        self.assertEqual(json.loads(line), ["Bonjour A", ['en: key "greeting" is missing']])

    def test_specification_stamped_then_changed(self):
        script = self.installed_tools() / "spec_drift.py"

        def drift(*args):
            return self.run_command(sys.executable, "-I", "-B", script, *args)

        stamped = self.lines(drift("stamp", "raise-deposit"), 0)
        self.assertEqual(stamped[-1:], ["spec_drift: base recorded: raise-deposit: 1 requirement(s)"])
        self.assertEqual(self.lines(drift("check"), 0), ["spec_drift: no difference in the parts read"])
        self.add("openspec/specs/bike-rental/spec.md", BASE_SPEC.replace("deposit of 50", "deposit of 60"))
        self.assertEqual(
            self.lines(drift("check"), 1),
            [
                'spec_drift: drift: raise-deposit: bike-rental: "Deposit": the requirement of main has changed since the recorded base',
                "spec_drift: 1 difference(s)",
            ],
        )

    def test_loosened_test_listed_between_two_commits(self):
        script = self.installed_tools() / "loosened_tests.py"
        name = "tests/test_price.py"
        refusing = (
            "import unittest\n\n\nclass Price(unittest.TestCase):\n"
            "    def test_unknown_bike(self):\n"
            "        code = price(\"unicycle\")\n"
            "        self.assertEqual(code, 2)\n"
        )

        def commit(text):
            self.add(name, text)
            for words in (("add", "--all"), ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid", "commit", "--quiet", "-m", "price")):
                self.lines(self.run_command("git", *words), 0)
            [tip] = self.lines(self.run_command("git", "rev-parse", "HEAD"), 0)
            return tip

        self.lines(self.run_command("git", "init", "--quiet"), 0)
        base = commit(refusing)
        tip = commit(refusing.replace("assertEqual(code, 2)", "assertEqual(code, 0)"))
        self.assertEqual(
            self.lines(self.run_command(sys.executable, "-I", "-B", script, self.project, base, tip), 0),
            [f"{name}::Price.test_unknown_bike : refusal no longer expected (codes [2] -> [0])", "loosened=1"],
        )

    def test_suite_green_then_one_red_beside_it(self):
        tools = self.installed_tools()
        [limit] = self.lines(self.python(READ_SETTING, tools), 0)

        def launch(*suites):
            return self.run_command("/bin/bash", self.version / LAUNCHER, *suites, extra={"MINI_TIMEOUT": limit})

        def line_of(suite, lines):
            found = [line for line in lines if line.startswith(f"{suite} (shell)")]
            self.assertEqual(len(found), 1, lines)
            return found[0]

        green = self.lines(launch("rental:shell"), 0)
        self.assertIn("2 tests · OK", line_of("rental", green))
        self.assertEqual(green[-1], "TOTAL suites=1 red=0")
        self.add("tests/late.sh", 'echo "0 passed, 1 failed"; exit 1\n')
        red = self.lines(launch("rental:shell", "late:shell"), 1)
        self.assertIn("ÉCHEC (code 1, 1 failure(s))", line_of("late", red))
        self.assertEqual(red[-1], "TOTAL suites=2 red=1")

    def test_suites_declared_and_run_by_following_the_setup_guide(self):
        tools = self.installed_tools()
        guide = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")

        def blocks(language):
            found = re.findall(rf"^([ \t]*)```{language}[ \t]*\n(.*?)^\1```[ \t]*$", guide, re.M | re.S)
            return [re.sub(rf"^{indent}", "", body, flags=re.M) for indent, body in found]

        [settings] = [body for body in blocks("json") if '"launcher"' in body]
        self.add("workshop.json", settings)
        for body in blocks("sh"):
            self.add(re.match(r"# \S+ model: (\S+)\n", body).group(1), body)
        [python_test] = blocks("python")
        self.add("tests/unit/test_exemple.py", python_test)
        [shell_test] = re.findall(r"test_exemple\.sh`:\n\n  ```\n(.*?)  ```", guide, re.S)
        self.add("tests/shell/test_exemple.sh", re.sub(r"^  ", "", shell_test, flags=re.M))
        path = os.pathsep.join([os.path.dirname(sys.executable), self.environment["PATH"]])

        def launch():
            return self.run_command("/bin/bash", tools / "run_suites.sh", extra={"PATH": path})

        green = self.lines(launch(), 0)
        self.assertEqual(green[-1], "run_suites: 2 asked of 2 declared, 2 shown, 0 red: VERT")
        self.add("tests/shell/test_exemple.sh", 'echo "0 passed, 0 failed, 1 skipped"\n')
        red = self.lines(launch(), 1)
        self.assertEqual(red[-1], "run_suites: 2 asked of 2 declared, 2 shown, 1 red: ROUGE")

    def test_suites_of_the_guide_played_from_a_worktree_of_the_checked_commit(self):
        tools = self.installed_tools()
        worktree = self.tmp / "checked"
        identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
        path = os.pathsep.join([os.path.dirname(sys.executable), self.environment["PATH"]])

        def git(*args, cwd=None):
            return self.lines(self.run_command("git", *identity, *args, cwd=cwd), 0)

        def play():
            return self.run_command(sys.executable, "-I", "-B", tools / "guide_suites.py", cwd=worktree, extra={"PATH": path})

        # The settings of the main clone are ignored by Git; the guide of the project names its suites.
        self.add(".gitignore", "workshop.json\n")
        self.add("workshop.json", json.dumps({"launcher": {"timeout": 30, "records": "none"}}) + "\n")
        self.add("tests/bell/run.sh", "echo rung\n")
        self.add("tests/brake/run.sh", "echo held\n")
        self.add("docs/setup.md", "# Bike rental\n\n## Test Oarcrew itself\n\n    sh tests/bell/run.sh\n    sh tests/brake/run.sh\n")
        git("init", "--quiet", "-b", "main")
        git("add", "--all")
        git("commit", "--quiet", "-m", "start")
        git("worktree", "add", "--quiet", "--detach", worktree)

        green = self.lines(play(), 0)
        self.assertEqual(green[-1], "run_suites: 2 asked of 2 declared, 2 shown, 0 red: VERT")
        (worktree / "tests" / "brake" / "run.sh").write_text("exit 1\n", encoding="utf-8")
        git("commit", "--quiet", "-a", "-m", "worn brake", cwd=worktree)
        red = self.lines(play(), 1)
        self.assertEqual(red[-1], "run_suites: 2 asked of 2 declared, 2 shown, 1 red: ROUGE")

    def test_sheets_filled_for_the_project_then_one_changed(self):
        script = self.installed_tools() / "install_sheets.py"
        documents = {name: value for name, value in SHEET_SETTINGS["documents"].items() if name not in ("common_block", "consumer_section")}
        for name in [SHEET_SETTINGS["process"]["rules"], *documents.values()]:
            self.add(name, "bike rental\n")

        def sheets(*args):
            return self.run_command(sys.executable, "-I", "-B", script, self.project, *args)

        rendered = self.tmp / "rendered"
        self.assertEqual(self.lines(sheets("--into", rendered), 0), [])
        filled = [path for path in rendered.rglob("*") if path.is_file()]
        self.assertEqual(len(filled), sum(path.is_file() for name in SHEET_FOLDERS for path in (WORKSHOP / name).rglob("*")))
        self.assertEqual([str(path) for path in filled if "{{" in path.read_text(encoding="utf-8")], [])
        shutil.copytree(rendered, self.project, dirs_exist_ok=True)
        self.assertEqual(self.lines(sheets("--check"), 0), [])
        self.add(".claude/agents/penelope.md", "changed by hand\n")
        self.assertEqual(self.lines(sheets("--check"), 1), ["different: .claude/agents/penelope.md"])

    def lay_night_tools(self):
        """The night tools are laid in the tools/ folder of the project, with its settings beside them."""
        tools = self.installed_tools()
        own = self.project / "tools"
        own.mkdir()
        for name in ("nuit_trunk.py", "delivery_lead_times.py", "night_settings.py"):
            shutil.copyfile(tools / name, own / name)
        self.add("tools/night_settings.json", json.dumps(NIGHT_SETTINGS))
        return own

    def test_night_measured_with_one_new_red_suite(self):
        script = self.lay_night_tools() / "nuit_trunk.py"
        data = self.tmp / "data"

        def night(*args):
            return self.run_command(sys.executable, "-I", "-B", script, *args)

        self.assertEqual(self.lines(night("jour-de-nuit", "--instant", "1796954400"), 0), ["2026-12-11"])
        day = ["--donnees", data, "--jour", "2026-12-11"]
        self.lines(night("mesure", *day, "--suites", "brakes", "--ecrire"), 0)
        self.assertEqual(self.lines(night("ligne-matin", *day), 0), ["new reds: 1", "reds already known: 0", "unstable: 0"])

    def test_delay_of_a_change_of_the_project(self):
        own = self.lay_night_tools()

        def git(date, *args):
            identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
            result = self.run_command("git", *identity, *args, extra={"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
            self.assertEqual(result.returncode, 0, result.stderr)

        def merge(branch, name, date):
            git(date, "checkout", "--quiet", "-b", branch)
            self.add(name, branch + "\n")
            git(date, "add", name)
            git(date, "commit", "--quiet", "-m", "work")
            git(date, "checkout", "--quiet", "main")
            git(date, "merge", "--quiet", "--no-ff", "-m", f"Merge branch '{branch}'", branch)

        git("2026-12-07T09:00:00+00:00", "init", "--quiet", "-b", "main")
        git("2026-12-07T09:00:00+00:00", "commit", "--quiet", "--allow-empty", "-m", "start")
        merge("spec/bell", "openspec/changes/bell/proposal.md", "2026-12-08T09:00:00+00:00")
        merge("feature/bell", "bell.txt", "2026-12-09T15:00:00+00:00")
        [line] = self.lines(self.python(READ_DELAYS, own), 0)
        self.assertEqual(json.loads(line), [["bell", 30.0]])

    def lay_more_night_tools(self):
        """The morning measures and the night file, with the places of the project and the two companions it gives."""
        own = self.lay_night_tools()
        tools = self.version / "tools"
        for name in ("author_measures.py", "author_measures_messages.py", "night_file.py", "night_file_messages.py", "lab_paths.py", "messages.py", "workshop_settings.py"):
            shutil.copyfile(tools / name, own / name)
        for name in ("backlog", "echappements"):
            shutil.copyfile(WORKSHOP / "tests" / "night_file" / "companions" / f"{name}.py", own / f"{name}.py")
        (own / "hooks").mkdir()
        shutil.copyfile(WORKSHOP / LAB_SETTINGS, own / "hooks" / "lab_paths.tsv")
        self.lines(self.run_command("git", "init", "--quiet", "-b", "main"), 0)
        identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
        self.lines(self.run_command("git", *identity, "commit", "--quiet", "--allow-empty", "-m", "start"), 0)
        return own

    def test_morning_measures_of_the_project(self):
        script = self.lay_more_night_tools() / "author_measures.py"
        (self.tmp / "steps").mkdir()
        done = self.run_command(sys.executable, "-I", "-B", script, "bilan", "--jour", "2026-12-05", "--language", "en", extra={"BIKE_DATA": str(self.tmp / "data")})
        self.assertEqual(
            self.lines(done, 0),
            [
                "Merges since yesterday's watch: 0 (automatic 0, by the author 0)",
                "Spec to production delay over 14 days: no measured merge",
                "scripts launched by the author: not measured",
            ],
        )

    def test_night_file_of_the_project(self):
        own = self.lay_more_night_tools()
        data = {"BIKE_DATA": str(self.tmp / "data")}
        day = ["--donnees", self.tmp / "data", "--jour", "2026-12-11"]
        self.lines(self.run_command(sys.executable, "-I", "-B", own / "nuit_trunk.py", "mesure", *day, "--suites", "brakes", "--ecrire"), 0)
        output = self.tmp / "night.md"
        night = ["--from", "2026-12-10 21:00", "--until", "2026-12-11 06:00", "--output", output]
        for language, line in (((), "- new reds: 1"), (("--language", "fr"), "- rouges nouveaux : 1")):
            self.lines(self.run_command(sys.executable, "-I", "-B", own / "night_file.py", *night, *language, extra=data), 0)
            self.assertIn(line, output.read_text(encoding="utf-8").splitlines())

    def test_places_of_the_project_from_its_own_settings(self):
        tools = self.installed_tools()
        own = self.project / "tools"
        (own / "hooks").mkdir(parents=True)
        for name in ("lab_paths.py", "lab_paths.sh"):
            shutil.copyfile(tools / name, own / name)
        shutil.copyfile(WORKSHOP / LAB_SETTINGS, own / "hooks" / "lab_paths.tsv")
        self.lines(self.run_command("git", "init", "--quiet"), 0)
        prices = str(self.project / "private" / "prices.txt")

        folders = self.lines(self.run_command(sys.executable, "-I", "-B", own / "lab_paths.py"), 0)
        paths = dict(line.split("=", 1) for line in folders)
        self.assertEqual(paths["content_root"], str(self.project))
        self.assertEqual(self.lines(self.python(READ_PRICE_LIST, own), 0), [prices])
        sourced = 'lab_paths_print && lab_paths_local_file price_list'
        shell = self.lines(self.run_command("/bin/bash", "-c", f'. "{own / "lab_paths.sh"}" && {sourced}'), 0)
        self.assertEqual(shell, folders + [prices])
        outside = [path for path in paths.values() if path != str(self.tmp) and not path.startswith(str(self.tmp) + os.sep)]
        self.assertEqual(outside, [])

    def test_rates_read_then_a_key_written_twice(self):
        tools = self.installed_tools()
        self.add("rates.yaml", "day: 12\nweek: 60\n")
        self.assertEqual(self.lines(self.python(READ_YAML, tools), 0), ["{'day': 12, 'week': 60}"])
        self.add("rates.yaml", "day: 12\nweek: 60\nday: 15\n")
        result = self.python(READ_YAML, tools)
        self.assertEqual(self.lines(result, 1), [])
        self.assertIn('rates.yaml: "day" is written twice (L1 and L3)', result.stderr)

    def test_skill_of_a_third_party_checked_then_one_file_changed(self):
        script = self.installed_tools() / "third_party_skill_check.py"
        files = self.tmp / "quarantine" / "files"
        files.mkdir(parents=True)
        skill = "# Repairing a bike\n"
        (files / "SKILL.md").write_text(skill, encoding="utf-8")

        def git(*args):
            identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
            return self.lines(self.run_command("git", *identity, *args, cwd=files), 0)

        git("init", "--quiet")
        git("add", "--all")
        git("commit", "--quiet", "-m", "skill")
        listing = git("ls-tree", "-r", "HEAD")
        shutil.rmtree(files / ".git")
        quarantine = files.parent
        (quarantine / "upstream-tree.txt").write_text("\n".join(listing) + "\n", encoding="utf-8")
        (quarantine / "SHA256SUMS").write_text(f"{hashlib.sha256(skill.encode()).hexdigest()}  SKILL.md\n", encoding="utf-8")
        (quarantine / "set-aside.tsv").write_text("", encoding="utf-8")

        def checked(code):
            return self.lines(self.run_command(sys.executable, "-I", "-B", script, "--quarantine", quarantine), code)

        self.assertEqual(checked(0), ["third-party skill check: OK, 1 files identical, 0 set aside"])
        (files / "SKILL.md").write_text("# Selling a bike\n", encoding="utf-8")
        self.assertEqual(checked(1), ["third-party skill check: REFUSED, 0 missing, 0 extra, 1 different, 0 unlisted", "different: SKILL.md"])

    def test_tickets_of_the_project_exported_and_counted(self):
        script = self.installed_tools()
        own = self.project / "tools"
        own.mkdir(parents=True)
        for name in ("tickets_export.py", "workshop_settings.py"):
            shutil.copyfile(script / name, own / name)
        ticket = {"number": 1, "state": "open", "title": "Repair a bike"}
        self.add("list.json", json.dumps({"issues": [ticket]}))
        self.add("count.json", json.dumps({"total": 1, "open": 1, "closed": 0}))
        reader = "import sys; print(open(sys.argv[1]).read())"
        commands = {f"{name}_command": [sys.executable, "-I", "-c", reader, f"{name}.json"] for name in ("list", "count")}
        self.add("workshop.json", json.dumps({"tickets_export": commands}))
        result = self.run_command(sys.executable, "-I", "-B", own / "tickets_export.py", "export", "--into", self.tmp / "tickets.json")
        self.assertEqual(self.lines(result, 0), ["tickets export: matches: 1 ticket(s): 1 open, 0 closed, comments not exported"])

    def test_queue_checked_then_a_subject_placed_before_its_dependency(self):
        script = self.installed_tools() / "queue_check.py"
        settings = {
            "file": "queue.md", "tickets": "tickets.json", "statuses": ["Todo", "Doing", "Done"],
            "ready": ["Todo"], "started": ["Doing"], "max_age_days": 1,
        }
        self.add("workshop.json", json.dumps({"queue": settings}))
        issues = [
            {
                "number": number, "title": f"R-{number} · {subject}", "state": "open", "status": "Todo",
                "parent": None, "blocked_by": blocked_by, "milestone": {"title": "Spring"},
            }
            for number, subject, blocked_by in ((1, "Repair the brakes", []), (2, "Rent the bike again", [1]))
        ]
        self.add("tickets.json", json.dumps({"date": datetime.date.today().isoformat(), "issues": issues}))

        def checked(code, queue):
            self.add("queue.md", queue)
            return self.lines(self.run_command(sys.executable, "-I", "-B", script, self.project), code)

        self.assertEqual(checked(0, "## Spring\nR-1\nR-2\n"), ["queue_check: 2 entries, no gap"])
        self.assertEqual(checked(1, "## Spring\nR-2\nR-1\n"), ["placed before its dependency: R-2 needs R-1"])

    def test_no_announcement_line_for_a_project_that_names_no_laid_copy(self):
        result = self.run_command(sys.executable, "-I", self.installed_tools() / "open_announcement.py", self.project)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def fake_path(self):
        for name, text in FAKES.items():
            path = self.tmp / "bin" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            path.chmod(0o755)
        return os.pathsep.join([str(path.parent), self.environment["PATH"]])

    def lay_gesture_tools(self):
        """The tools of a gesture are laid in the project as the setup guide says, with the settings it shows."""
        tools = self.installed_tools()
        own = self.project / "tools"
        (own / "etapes").mkdir(parents=True)
        for name in ("simulation_geste.py", "settings_assemble.py", "workshop_settings.py", "etapes/modele-geste.zsh", "etapes/modele-piege-fin.sh"):
            shutil.copyfile(tools / name, own / name)
        guide = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")
        [settings] = [body for body in re.findall(r"^```json\n(.*?)^```$", guide, re.M | re.S) if '"simulation_geste"' in body]
        self.add("workshop.json", settings)
        return own, json.loads(settings)["simulation_geste"]

    def test_gesture_tried_dry_then_a_command_outside_the_door(self):
        own, settings = self.lay_gesture_tools()
        header = f"STEP_PASSWORD_PREFIX=({settings['password_prefix']}); STEP_PASSWORD_NAMES=({' '.join(settings['password_variables'])})"
        template = (own / "etapes" / "modele-geste.zsh").read_text(encoding="utf-8").split("# ===== CORPS DU FICHIER =====")[0]
        template = template.replace("STEP_PASSWORD_PREFIX=(); STEP_PASSWORD_NAMES=()", header)
        path = self.fake_path()

        def simulate(body):
            self.add("steps/repair.zsh", template + "# ===== CORPS DU FICHIER =====\n" + body)
            return self.run_command(sys.executable, "-I", "-B", own / "simulation_geste.py", self.project / "steps" / "repair.zsh", extra={"PATH": path})

        green = self.lines(simulate("faire true\nsortir 0\n"), 0)
        self.assertEqual(green[-1], "simulation : verte (1 commande(s) en écho)")
        [refusal] = self.lines(simulate("touch repaired\nsortir 0\n"), 3)
        self.assertRegex(refusal, r"^simulation: command outside faire, line \d+: touch$")
        self.assertFalse((self.project / "repaired").exists())

    def test_end_block_of_a_step_then_a_failing_body(self):
        own, _ = self.lay_gesture_tools()
        template = (own / "etapes" / "modele-piege-fin.sh").read_text(encoding="utf-8").split("# ===== CORPS DU FICHIER =====")[0]
        (self.tmp / "steps").mkdir()
        extra = {"PATH": self.fake_path(), "ETAPE_DIR": str(self.tmp / "steps")}

        def finish(code):
            self.add("steps.sh", template + f"# ===== CORPS DU FICHIER =====\nsortir {code}\n")
            return self.lines(self.run_command("/bin/bash", self.project / "steps.sh", extra=extra), code)

        self.assertIn("code 0 (OK)", finish(0))
        self.assertIn("code 3 (ÉCHEC)", finish(3))

    def test_push_of_a_branch_then_its_worktree_removed_and_its_ticket_delivered_by_the_pass(self):
        """The step file, the settings and the copies are those the setup guide says; the remote is a local bare repository."""
        tools = self.installed_tools()
        own = self.project / "tools"
        (own / "etapes").mkdir(parents=True)
        for name in ("after_push.py", "ticket_life.py", "workshop_settings.py", "etapes/modele-geste.zsh", "etapes/corps-poussee.zsh"):
            shutil.copyfile(tools / name, own / name)
        guide = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")
        [settings] = [body for body in re.findall(r"^```json\n(.*?)^```$", guide, re.M | re.S) if '"after_push"' in body]
        self.add("workshop.json", settings)
        self.add("ci/ticket.py", TRACKER)
        self.add("tickets.json", json.dumps({"date": "2026-12-11", "releases": [], "issues": [
            {"number": 4, "title": "R-4 repair the bell", "state": "open", "status": "Code", "milestone": None, "parent": None,
             "blocked_by": [], "rank": None, "expected": None, "comments": [], "reopened_at": None, "status_changed_at": None}]}))
        identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
        worktree = self.tmp / "repair"

        def git(*args, cwd=None):
            return self.lines(self.run_command("git", *identity, *args, cwd=cwd), 0)

        git("init", "--quiet", "--bare", self.tmp / "remote.git")
        git("init", "--quiet", "-b", "main")
        git("add", "--all")
        git("commit", "--quiet", "-m", "start")
        git("remote", "add", "origin", self.tmp / "remote.git")
        git("push", "--quiet", "origin", "main")
        git("worktree", "add", "--quiet", "-b", "repair", worktree)
        (worktree / "bell.txt").write_text("repaired\n", encoding="utf-8")
        git("add", "bell.txt", cwd=worktree)
        git("commit", "--quiet", "-m", "R-4 bell", cwd=worktree)
        [tip] = git("rev-parse", "repair")

        head = (own / "etapes" / "modele-geste.zsh").read_text(encoding="utf-8").split("# ===== CORPS DU FICHIER =====")[0]
        head = head.replace(
            "STEP_PASSWORD_PREFIX=(); STEP_PASSWORD_NAMES=()",
            "STEP_PASSWORD_PREFIX=(BIKE_PASSWORD); STEP_PASSWORD_NAMES=(BIKE_PASSWORD)",
        )
        body = (own / "etapes" / "corps-poussee.zsh").read_text(encoding="utf-8")
        for name, value in (("REPO", self.project), ("BR", "repair"), ("TIP", tip), ("TICKET", "R-4")):
            body = body.replace(f'{name}=""', f'{name}="{value}"', 1)
        self.add("steps/push.zsh", head + "# ===== CORPS DU FICHIER =====\n" + body)
        path = os.pathsep.join([self.fake_path().split(os.pathsep)[0], os.path.dirname(sys.executable), self.environment["PATH"]])
        extra = {"PATH": path, "ETAPE_DIR": str(self.project / "steps")}
        self.lines(self.run_command(shutil.which("zsh") or "/bin/zsh", "-f", self.project / "steps" / "push.zsh", extra=extra), 0)

        self.assertEqual(git("rev-parse", "main", cwd=self.tmp / "remote.git"), [tip])
        self.assertFalse(worktree.exists())
        self.assertEqual(git("rev-parse", "archive/repair"), [tip])
        self.assertEqual(git("for-each-ref", "refs/heads/repair"), [])

        def ticket():
            """Status, state and comments of the ticket, the hidden mark of each comment left out."""
            [found] = json.loads((self.project / "tickets.json").read_text(encoding="utf-8"))["issues"]
            return found["status"], found["state"], [re.sub(r"^<!--.*?-->\s*", "", text, flags=re.S) for text in found["comments"]]

        self.assertEqual(ticket(), ("Code", "open", [f"On main: {tip[:7]}"]))
        self.lines(self.run_command(sys.executable, "-I", "-B", own / "ticket_life.py", "passed", "--commit", tip, extra=extra), 0)
        self.assertEqual(ticket(), ("Delivered", "closed", [f"On main: {tip[:7]}"]))

    def test_refusal_rules_assembled_then_one_written_twice(self):
        own, _ = self.lay_gesture_tools()
        self.add(".claude/settings.base.json", json.dumps({"permissions": {"deny": []}}) + "\n")
        self.add(".claude/deny/08-keys.txt", "Read(./keys)\n")
        self.add(".claude/deny/ORDRE", "08-keys.txt\n")

        def assemble(*args):
            return self.run_command(sys.executable, "-I", "-B", own / "settings_assemble.py", *args)

        self.lines(assemble("--write"), 0)
        self.assertEqual(self.lines(assemble("--check"), 0), ["settings_assemble : identique (1 règles deny)"])
        [rule] = json.loads(self.lines(assemble("--list", "--json"), 0)[0])
        self.assertEqual(rule["marques"], ["gardes"])
        self.add(".claude/deny/08-keys.txt", "Read(./keys)\nRead(./keys)\n")
        [refusal] = self.lines(assemble("--check"), 2)
        self.assertIn("08-keys.txt line 2", refusal)

    def test_debris_of_the_project_listed_then_removed(self):
        script = self.installed_tools() / "container_cleanup.py"
        stopped = {"Id": "c1", "Name": "/bike-check", "Image": "i1", "Config": {"Image": "bike-ci:old", "Labels": {"bike-ci": "1"}},
                   "State": {"Status": "exited", "FinishedAt": "2026-01-01T00:00:00Z"}}
        built = {"Id": "i1", "RepoTags": ["bike-ci:old"], "RepoDigests": [], "Size": 1, "Config": {"Labels": {"bike.ci.key": "old"}}}
        current = {"Id": "i2", "RepoTags": ["bike-ci:current"], "RepoDigests": [], "Size": 1,
                   "Config": {"Labels": {"bike.ci.key": "current"}}}
        # Fakes only, and nothing else on the PATH of the tool: no engine of this Mac can be reached.
        fakes = {
            "docker": (
                'printf "%s\\n" "$*" >> "${0%/*}/calls"\n'
                'case "$1 $2" in\n'
                '"ps -a") echo c1 ;;\n'
                '"images -q") echo i1; echo i2 ;;\n'
                f"\"container inspect\") echo '{json.dumps([stopped])}' ;;\n"
                f"\"image inspect\") echo '{json.dumps([built, current])}' ;;\n"
                "esac\n"
            ),
            "keys": "echo current\n",
            "space": "echo header\necho 'disk 100 50 52428800 50% /engine'\n",
        }
        folder = self.tmp / "engine"
        folder.mkdir()
        for name, text in fakes.items():
            (folder / name).write_text("#!/bin/sh\n" + text, encoding="utf-8")
            (folder / name).chmod(0o755)
        self.add("workshop.json", json.dumps({"container_cleanup": {
            "disposable_labels": ["bike-ci"], "image_label": "bike.ci.key", "open_keys_command": [str(folder / "keys")],
            "protected_names": ["bike-db"], "protected_images": ["vendor/database"], "free_space_command": [str(folder / "space")],
            "min_stopped_hours": 24, "alert_free_gib": 20,
        }}))

        def clean(*args):
            return self.run_command(sys.executable, "-I", "-B", script, "--root", self.project, *args, extra={"PATH": str(folder)})

        def removals():
            calls = (folder / "calls").read_text(encoding="utf-8").splitlines()
            return [call for call in calls if call.startswith(("rm ", "image rm ", "builder "))]

        self.assertIn("cleanup: to remove: container bike-check", self.lines(clean(), 0))
        self.assertEqual(removals(), [])
        self.assertIn("cleanup: removed: image bike-ci:old", self.lines(clean("--apply"), 0))
        self.assertEqual(removals(), ["rm c1", "image rm --no-prune i1", "builder prune -f"])

    def test_push_command_laid_by_the_owner_stays_off(self):
        tools = self.installed_tools()
        programs = dict.fromkeys(("git", "security", "ssh", "ssh_agent", "ssh_add", "gh"), "/usr/bin/true")
        settings = {
            "active": False, "remote_url": "ssh://bike.invalid/rental.git", "anonymous_url": "https://bike.invalid/rental.git",
            "control_url": "https://bike.invalid/public.git", "workshop_repository": str(self.project), "reviews_folder": str(self.project),
            "masked_address": "rental@example.invalid", "keychain_service": "bike-push", "suite_path": "/usr/bin:/bin",
            "copies_folder": str(self.tmp / "copies"), "suites_time_limit": 60, "refused_commits": [],
            "installed_versions": str(self.versions),
            "scan_command": ["/usr/bin/true"], "scan_environment": {}, "programs": programs,
        }
        for name, text in (("push.json", json.dumps(settings)), ("suites.json", "{}"), ("pre-push", "#!/bin/sh\nexit 0\n"), ("hosts", "none\n")):
            self.add(name, text)
        folder = self.tmp / "push"
        options = ["--settings", self.project / "push.json", "--suites", self.project / "suites.json",
                   "--hook", self.project / "pre-push", "--known-hosts", self.project / "hosts", "--control", "/usr/bin/true"]
        laid = self.run_command(sys.executable, "-I", "-B", tools / "push_install.py", "lay", folder, *options)
        self.assertEqual(self.lines(laid, 0), ["push_install: laid, not in service"])
        checked = self.run_command(sys.executable, "-I", "-B", folder / "push_workshop.py", "--check", "0" * 40)
        self.assertEqual(self.lines(checked, 95), ["push_workshop: not in service yet (code 95)"])
        self.assertFalse((self.tmp / "copies").exists())

    def test_publication_key_dry_run_lists_the_keys_and_creates_nothing(self):
        """The author's key step, from the installed version; the release service is a fake that lists one read-only key."""
        tools = self.installed_tools()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "gh").write_text(
            '#!/bin/sh\n[ "$2" = view ] && exit 0\n[ "$3" = list ] || exit 1\necho \'[{"id": 1, "title": "reader", "readOnly": true}]\'\n', encoding="utf-8")
        (outside / "gh").chmod(0o755)
        programs = dict.fromkeys(("git", "security", "ssh", "ssh_agent", "ssh_add", "ssh_keygen"), "/usr/bin/false")
        programs["gh"] = str(outside / "gh")
        settings = {"remote_url": "ssh://bike.invalid/bike/rental.git", "keychain_service": "bike-push", "programs": programs}
        (outside / "key.json").write_text(json.dumps(settings), encoding="utf-8")
        done = self.run_command(sys.executable, "-I", "-B", tools / "workshop_key.py", "--dry-run", "--settings", outside / "key.json",
                                "--other", "ssh://bike.invalid/bike/other.git")
        listed, said = self.lines(done, 0)
        self.assertEqual(listed, "workshop_key: key reader: read-only")
        self.assertIn("dry run: would create the write key", said)


    def test_release_candidate_proven_then_a_frozen_file_changed(self):
        """The frozen copy is laid from the installed version; both repositories are local and the release service is a fake."""
        tools = self.installed_tools()
        identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
        remote, public = self.tmp / "public.git", self.tmp / "public"

        def git(*args, cwd=None):
            return self.lines(self.run_command("git", *identity, *args, cwd=cwd), 0)

        git("init", "--quiet", "--bare", "-b", "main", remote)
        git("clone", "--quiet", remote, public)
        git("commit", "--quiet", "--allow-empty", "-m", "former release", cwd=public)
        git("push", "--quiet", "origin", "HEAD:main", cwd=public)
        git("init", "--quiet", "-b", "main")
        git("add", "--all")
        git("commit", "--quiet", "-m", "bikes")
        git("init", "--quiet", "--bare", "-b", "main", self.tmp / "private.git")
        git("remote", "add", "origin", self.tmp / "private.git")
        git("push", "--quiet", "origin", "main")
        [commit] = git("rev-parse", "HEAD")

        outside = self.tmp / "outside"
        outside.mkdir()
        programs = {"build": 'git -C "$1" archive "$2" | tar -x -C "$3"\n', "github": "echo 'release not found' >&2\nexit 1\n"}
        for name, text in programs.items():
            (outside / name).write_text("#!/bin/sh\n" + text, encoding="utf-8")
            (outside / name).chmod(0o755)
        check = {"name": "bike check", "command": ["/usr/bin/true", "{tree}"], "codes": {"0": "green"},
                 "finding": r"^(?P<path>.+):(?P<line>\d+)$", "time_limit": 30}
        settings = {
            "repository": str(self.project), "branch": "main", "private_remote": "origin", "public_copy": str(public),
            "public_url": str(remote), "public_branch": "main", "public_slug": "bike/rental", "identity_file": str(outside / "identity.json"),
            "registry": str(outside / "registry.jsonl"), "records_folder": str(outside / "records"),
            "pass_journal": str(outside / "pass.tsv"), "release_file": str(outside / "release.json"),
            "hours": {"from": "00:00", "to": "23:59"}, "private_folders": ["private"], "refused_variables": [], "mac_replay_required": False,
            "known_limits_heading": "## Known limits", "title": "Bikes {tag}", "commit_message": "Bikes {tag}", "tag_message": "Bikes {tag}",
            "build": {"command": [str(outside / "build"), str(self.project), "{commit}", "{output}"], "time_limit": 30},
            "checks": [check], "text_check": {**check, "name": "text check", "command": ["/usr/bin/true", "{folder}"]}, "preconditions": [],
            "programs": {"git": shutil.which("git"), "github": str(outside / "github")},
        }
        results = {"commit": commit, "verdict": "green", "e2e_green": 1, "mac_replay": "not_run", "reserves": []}
        release = {"tag": "v1.0.0", "notes": str(outside / "notes.md"), "ships": ["Bikes"], "postponed": []}
        for name, value in (("settings", settings), ("results", results), ("release", release),
                            ("identity", {"name": "Bike Rental", "email": "rental@example.invalid"})):
            (outside / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
        (outside / "notes.md").write_text("# Bikes\n", encoding="utf-8")
        (outside / "pass.tsv").write_text(f"2026-01-01T00:00:00\t{commit}\tgreen\n", encoding="utf-8")
        edition = self.tmp / "edition"
        edition.mkdir()
        self.lines(self.run_command(outside / "build", self.project, commit, edition), 0)

        frozen = self.tmp / "frozen"
        laid = self.run_command(sys.executable, "-I", "-B", tools / "release_install.py", "lay", frozen, "--settings", outside / "settings.json")
        self.lines(laid, 0)

        def publication(*args):
            return self.run_command(sys.executable, "-I", "-B", frozen / "publish_release.py", *args)

        self.lines(publication("record", "--results", outside / "results.json", "--edition", edition), 0)
        [gap] = self.lines(publication("dry-run"), 78)[-1:]
        self.assertRegex(gap, r"^not publishable: 1 gap: .*full audit")
        self.lines(publication("note", "audit", "--commit", commit, "--scope", "tree", "edition", "history", "git-metadata",
                               "--edition", edition), 0)
        self.assertEqual(self.lines(publication("dry-run"), 0)[-1], f"publishable: {commit}")
        (frozen / "settings.json").chmod(0o644)
        with open(frozen / "settings.json", "a", encoding="utf-8") as settings_file:
            settings_file.write("\n")
        self.lines(publication("dry-run"), 12)
        self.assertEqual(git("tag", "-l"), [])

    def test_answers_on_a_release_added_then_shown(self):
        script = self.installed_tools() / "release_answers.py"
        # A full path outside the home folder, which the example keeps empty.
        folder = self.tmp / "bike-lab"
        folder.mkdir()
        self.add("workshop.json", json.dumps({"folders": {"workshop": str(folder)}}))

        def answers(*words):
            return self.lines(self.run_command(sys.executable, "-I", "-B", script, self.project, "v1.0.0", *words), 0)

        said = ["v1.0.0: 1 answer; used it 1, changed a decision 0, would miss it 1"]
        self.assertEqual(answers("yes", "no", "yes"), said)
        self.assertEqual(answers(), said)
        self.assertEqual(json.loads((folder / "release-answers.json").read_text(encoding="utf-8")),
                         {"v1.0.0": {"answers": 1, "used": 1, "decision": 0, "miss": 1}})

    def test_edition_trial_green_then_a_demo_that_stops_halfway(self):
        script = self.installed_tools() / "edition_trial.py"
        edition, result = self.tmp / "edition", self.tmp / "trial.json"
        edition.mkdir()
        (edition / "install.sh").write_text("echo ready > installed\n", encoding="utf-8")
        demo = edition / "demo.sh"
        demo.write_text("[ -f installed ] || exit 7\necho 'demo: bike rented'\n", encoding="utf-8")
        self.add("workshop.json", json.dumps({"edition_trial": {
            "install": ["/bin/sh", "install.sh"], "demo": ["/bin/sh", "demo.sh"], "demo_done": "demo: bike rented",
            "path": "/usr/bin:/bin", "time_limit": 30,
        }}))

        def trial():
            return self.run_command(sys.executable, "-I", "-B", script, "--root", self.project, "--commit", self.commit,
                                    "--edition", edition, "--result", result)

        green = self.lines(trial(), 0)
        self.assertEqual(green, ["demo: bike rented", "edition_trial: green: install green, demo green"])
        found = json.loads(result.read_text(encoding="utf-8"))
        self.assertEqual(sorted(found), ["commit", "edition", "verdict"])
        self.assertEqual((found["commit"], found["verdict"]), (self.commit, "green"))
        self.assertEqual(sorted(path.name for path in edition.iterdir()), ["demo.sh", "install.sh"])

        demo.write_text("[ -f installed ] || exit 7\n", encoding="utf-8")
        red = self.lines(trial(), 1)
        self.assertEqual(red[-1], "edition_trial: red: install green, demo red (last line missing)")
        self.assertEqual(json.loads(result.read_text(encoding="utf-8"))["verdict"], "red")
        self.assertEqual(list((self.tmp / "tmp").iterdir()), [], "the folder of the trial is left")

    def test_return_code_kept_then_lost(self):
        tools = self.installed_tools()
        self.assertEqual(self.lines(self.python(READ_PATTERN, tools), 0), ["[]"])
        self.add("tests/faulty.sh", '[ -f missing.txt ]; OUT="file"; check "missing file" $?\n')
        self.assertEqual(self.lines(self.python(READ_PATTERN, tools), 0), ["['tests/faulty.sh:1']"])

    def test_suite_found_for_a_change_and_an_unknown_learnt_link_reported(self):
        tools = self.installed_tools()
        self.add("tests/pricing.sh", "python3 app/pricing.py\n")
        self.add("tests/learnt.tsv", "app/pricing.py\tghost\n")
        result = self.python(SEARCH_SUITES, tools)
        [line] = self.lines(result, 0)
        self.assertEqual(json.loads(line), {"pricing": ["path named by its tests"]})
        self.assertEqual(result.stderr.splitlines(), ['pick : learnt link ignored: the suite "ghost" does not exist (app/pricing.py)'])

    def test_names_check_laid_then_a_count_and_a_listed_name_refused(self):
        """Laid from the workshop's repository into the project's hooks, outside a session; the name and the addresses are invented."""
        outside = self.tmp / "outside"
        outside.mkdir()
        identity = ("-c", "user.name=Bike Rental", "-c", "user.email=rental@example.invalid")
        for args in (("init", "--quiet", "-b", "main"), ("add", "--all"), ("commit", "--quiet", "-m", "bikes")):
            self.lines(self.run_command("git", *identity, *args), 0)
        [base] = self.lines(self.run_command("git", "rev-parse", "HEAD"), 0)
        (outside / "names.txt").write_text("Zephyrine Quillfeather\n", encoding="utf-8")
        settings = dict.fromkeys(("labels", "identifiers", "workspace_paths", "secret_variables", "public_identity", "tolerated_line",
                                  "forbidden_history", "other_hooks"), "none")
        settings.update({
            "names": [str(outside / "names.txt")], "identities": [{"name": "Bike Rental", "email": "rental@example.invalid"}],
            "remote_urls": ["ssh://bike.invalid/rental.git"], "replay_url": "ssh://bike.invalid/rental.git",
            "state_file": str(outside / "state.json"), "result_file": str(outside / "result.json"),
            "python": sys.executable, "git": shutil.which("git"),
        })
        (outside / "names-check.json").write_text(json.dumps(settings), encoding="utf-8")
        laid = self.tmp / "laid"

        done = self.run_command(sys.executable, "-I", "-B", self.workshop / "tools" / "check_names.py", "lay", laid,
                                "--commit", self.commit, "--settings", outside / "names-check.json", "--base", base)
        self.assertEqual(self.lines(done, 0)[-1], f"check-names: laid in {laid}")
        self.assertTrue((self.project / ".git" / "hooks" / "pre-push").is_file())

        counted = self.run_command(sys.executable, "-I", "-B", laid / "check_names.py", "count")
        self.assertEqual(self.lines(counted, 0), [])
        self.assertIn("check-names: names list: recorded before: none, now: 1", counted.stderr.splitlines())

        def check(text):
            return subprocess.run([sys.executable, "-I", "-B", str(laid / "check_names.py"), "text"], input=text, cwd=self.project,
                                  env=self.environment, capture_output=True, encoding="utf-8", timeout=120)

        self.lines(check("the blue bike is back\n"), 0)
        found = check("lent to Zephyrine Quillfeather\n")
        self.lines(found, 1)
        self.assertNotIn("Quillfeather", found.stdout + found.stderr)


if __name__ == "__main__":
    unittest.main()
