"""Fixtures of the tests of #467 (2-3-0-short-branches): an invented project with three suites and no guide.

Interfaces fixed by these tests:
- settings of the laid push command (settings.json): required_suites, floor, selector, guide_section, after_push_command, and
  command_time_limit (seconds, for the selector, the floor tool, a refusal check, the database start and stop, the call after);
- workshop.json of the project, read on the remote main: section "push" with refusal_checks and database_pass, beside the sections
  launcher, ticket_life and after_push;
- a refusal check gets the folder it judges in PUSH_COPY; suites and checks get PUSH_BASE;
- the check of main records its passes with the trigger "check".
"""
import json

from test_push_workshop import TOOLS, PushCase  # noqa: F401

SUITES = ("alpha", "beta", "gamma")
BRANCH = "feature/x"


class ProjectCase(PushCase):
    on_a_branch = False   # its tests make their branches themselves, and some need a commit that none holds
    guide_section = None

    def suite(self, name):
        """The script of a suite: it notes that it ran, covers src/<name>.txt and is green while that file says "fine"."""
        return f"echo {name} >> '{self.ran}'\n# covers src/{name}.txt\ngrep -q fine src/{name}.txt && echo checked\n"

    def declared(self, *names, **more):
        suites = [{"name": n, "folder": f"tests/{n}", "command": f"sh tests/{n}/run.sh", **more.get(n, {})} for n in names]
        return {"timeout": 30, "suites": suites}

    def project(self, files=None, names=SUITES, launcher=None, sections=None, drop=(), tracked=True, **settings):
        """Lays the command for a project whose main holds `files`, one suite per name and its workshop.json; sets self.base."""
        self.ran = self.tmp / "ran"
        content = {"launcher": {**self.declared(*names), **(launcher or {})}, **(sections or {})}
        everything = {f"tests/{n}/run.sh": self.suite(n) for n in names}
        everything.update({f"src/{n}.txt": "fine\n" for n in names})
        if tracked:
            everything["workshop.json"] = json.dumps(content, indent=1) + "\n"
        else:
            everything[".gitignore"] = "workshop.json\n"
        everything.update(files or {})
        self.git(self.repo, "rm", "--quiet", "-r", "tests/unit", "docs/setup.md", *drop)
        self.base = self.commit(everything)
        if not tracked:
            (self.repo / "workshop.json").write_text(json.dumps(content), encoding="utf-8")
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", self.base)
        self.lay(**settings)
        self.lay_copy(json.dumps(content))
        return content

    def lay_copy(self, text):
        """The laid copy of workshop.json, with its fingerprint."""
        (self.installed / "workshop.json").write_text(text, encoding="utf-8")
        self.switch_on()

    def branch(self, files=None, removed=(), reviewer=None, name=BRANCH):
        """A reviewed commit on a branch of its own, one step ahead of self.base; the workshop folder stays on main."""
        self.git(self.repo, "checkout", "--quiet", "-B", name, self.base)
        if removed:
            self.git(self.repo, "rm", "--quiet", "-r", *removed)
        tip = self.commit(files or {})
        self.git(self.repo, "checkout", "--quiet", "main")
        self.line(tip, reviewer)
        return tip

    def line(self, commit, reviewer=None, name="review.md"):
        more = "" if reviewer is None else f" ; reviewer={reviewer}"
        (self.reviews / name).write_text(
            f"revue : push ; sha={commit} ; base={self.base} ; verdict=passe ; bloquants=0{more}\n", encoding="utf-8")

    def played(self):
        return sorted(self.ran.read_text(encoding="utf-8").split()) if self.ran.exists() else []

    def forget_runs(self):
        self.ran.unlink(missing_ok=True)

    def pushed(self, done, tip, *suites):
        """Pushed, and exactly these suites ran."""
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), tip)
        if suites:
            self.assertEqual(self.played(), sorted(suites), done.all)

    def held_back(self, done, *texts, code=95):
        """Refused: this code, these texts, main unmoved."""
        self.assertEqual(done.returncode, code, done.all)
        for text in texts:
            self.assertIn(text, done.all)
        self.assertEqual(self.remote_main(), self.base)
        self.assertEqual(self.main_pushes(), [])

    def again(self):
        """A fresh world, for the next case of a loop."""
        self.doCleanups()
        self.setUp()
