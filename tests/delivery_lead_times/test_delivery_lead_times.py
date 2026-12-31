"""The delay of a change, from the merge of its specification to its first commit and to the merge of its code, read from a throwaway Git repository.
tools/delivery_lead_times.py is laid in a throwaway tools/ folder with invented settings: the code branches start with feature/ or repair/.

    uv run python -I -B -m unittest discover -s tests/delivery_lead_times -q
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "night_settings"))
import invented_settings  # noqa: E402

# 26 November 22:00 to 27 November 07:00 in New York
RANGE = ("2026-11-26T22:00:00-05:00", "2026-11-27T07:00:00-05:00")

MEASURE = """
import datetime, json, sys
sys.path.insert(0, sys.argv[1])
import delivery_lead_times
try:
    print(json.dumps(delivery_lead_times.delais(sys.argv[2], [datetime.datetime.fromisoformat(text) for text in sys.argv[3:5]])))
except delivery_lead_times.DelaisImpossible:
    print(json.dumps("DelaisImpossible"))
"""
PREFIXES = """
import json, sys
sys.path.insert(0, sys.argv[1])
import delivery_lead_times
print(json.dumps([isinstance(delivery_lead_times.TYPES_DE_CODE, tuple), list(delivery_lead_times.TYPES_DE_CODE)]))
"""


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.tools = invented_settings.lay(self.tmp / "tools", "delivery_lead_times.py")
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt", "2026-11-20T10:00:00-05:00", "initial")

    def environment(self, date=None):
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.tmp), "TZ": "Pacific/Auckland", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_AUTHOR_NAME": "invented", "GIT_AUTHOR_EMAIL": "invented@example.invalid",
               "GIT_COMMITTER_NAME": "invented", "GIT_COMMITTER_EMAIL": "invented@example.invalid"}
        if date:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        return env

    def git(self, *args, date=None):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, env=self.environment(date))

    def commit(self, name, date, message):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(message + "\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, date=date)

    def work(self, branch, first, files=()):
        """A branch started from main with one dated commit; back on main."""
        self.git("checkout", "-q", "-b", branch)
        for name in files or (branch.replace("/", "-") + ".txt",):
            self.commit(name, first, "work " + branch + " " + name)
        self.git("checkout", "-q", "main")

    def merge(self, branch, date):
        self.git("merge", "-q", "--no-ff", "-m", f"Merge branch '{branch}'", branch, date=date)

    def code(self, branch, first, merged, files=()):
        self.work(branch, first, files)
        self.merge(branch, merged)

    def specification(self, change, date):
        self.work("spec/" + change, date, (f"openspec/changes/{change}/proposal.md",))
        self.merge("spec/" + change, date)

    def run_python(self, code, *args):
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.tools), *args], capture_output=True, text=True,
                                env=self.environment(), cwd=str(self.tmp), timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def measure(self, repo=None, limits=RANGE):
        return self.run_python(MEASURE, str(repo or self.repo), *limits)


class Delays(Bench):
    def test_change_measured_and_reworked_branch_keeps_its_delays(self):
        limits = ("2026-12-09T00:00:00-05:00", "2026-12-10T00:00:00-05:00")
        self.specification("bell", "2026-12-08T09:00:00-05:00")
        self.work("feature/bell", "2026-12-09T09:00:00-05:00")
        self.code("repair/other", "2026-12-09T13:00:00-05:00", "2026-12-09T13:30:00-05:00")
        self.git("checkout", "-q", "feature/bell")
        self.git("rebase", "-q", "main", date="2026-12-09T14:00:00-05:00")
        self.git("checkout", "-q", "main")
        self.merge("feature/bell", "2026-12-09T15:00:00-05:00")
        [found] = [one for one in self.measure(limits=limits)["fusions"] if one["change"] == "bell"]
        self.assertEqual((found["spec_premier"], found["premier_fusion"], found["spec_fusion"]), (24.0, 6.0, 30.0))

    def test_match_by_branch_name(self):
        self.specification("alpha", "2026-11-25T10:00:00-05:00")
        self.code("feature/alpha", "2026-11-26T12:00:00-05:00", "2026-11-27T00:00:00-05:00")
        data = self.measure()
        self.assertEqual(data["sans_change"], 0)
        self.assertEqual(len(data["fusions"]), 1)
        found = data["fusions"][0]
        self.assertEqual((found["change"], found["branche"]), ("alpha", "feature/alpha"))
        self.assertEqual((found["spec_premier"], found["premier_fusion"], found["spec_fusion"]), (26.0, 12.0, 38.0))

    def test_branch_with_a_slice_suffix(self):
        self.specification("beta", "2026-11-26T08:00:00-05:00")
        self.code("feature/beta-t2", "2026-11-26T10:00:00-05:00", "2026-11-26T23:00:00-05:00")
        data = self.measure()
        self.assertEqual([one["change"] for one in data["fusions"]], ["beta"])
        self.assertEqual(data["fusions"][0]["spec_fusion"], 15.0)

    def test_match_by_the_folder_of_the_change_and_archive_left_out(self):
        self.specification("delta", "2026-11-25T22:00:00-05:00")
        self.code("repair/unrelated-name", "2026-11-26T22:00:00-05:00", "2026-11-27T01:00:00-05:00", ("openspec/changes/delta/tasks.md",))
        self.specification("epsilon", "2026-11-25T22:00:00-05:00")
        self.code("feature/epsilon", "2026-11-26T22:30:00-05:00", "2026-11-27T02:00:00-05:00", ("openspec/changes/archive/2026-01-01-other/x.md",))
        data = self.measure()
        self.assertEqual(sorted(one["change"] for one in data["fusions"]), ["delta", "epsilon"])
        self.assertEqual(data["sans_change"], 0)

    def test_merge_without_a_change_counted_and_specification_merge_ignored(self):
        self.code("repair/lamp", "2026-11-26T22:30:00-05:00", "2026-11-27T02:00:00-05:00")
        self.specification("eta", "2026-11-27T03:00:00-05:00")
        data = self.measure()
        self.assertEqual((data["fusions"], data["sans_change"]), ([], 1))

    def test_branch_of_another_form(self):
        self.code("feat/bell", "2026-11-26T22:30:00-05:00", "2026-11-27T02:00:00-05:00")
        data = self.measure()
        self.assertEqual((data["fusions"], data["sans_change"]), ([], 0))

    def test_negative_delay_keeps_its_sign(self):
        self.work("feature/iota", "2026-11-24T10:00:00-05:00")
        self.specification("iota", "2026-11-25T10:00:00-05:00")
        self.merge("feature/iota", "2026-11-27T00:00:00-05:00")
        found = self.measure()["fusions"][0]
        self.assertEqual((found["spec_premier"], found["spec_fusion"]), (-24.0, 38.0))

    def test_medians_and_merge_outside_the_range(self):
        self.specification("kappa", "2026-11-25T10:00:00-05:00")
        self.code("feature/kappa", "2026-11-26T12:00:00-05:00", "2026-11-27T00:00:00-05:00")   # 26.0 / 12.0 / 38.0
        self.specification("lambda", "2026-11-26T10:00:00-05:00")
        self.code("feature/lambda", "2026-11-26T14:00:00-05:00", "2026-11-27T06:00:00-05:00")   # 4.0 / 16.0 / 20.0
        self.specification("mu", "2026-11-20T10:00:00-05:00")
        self.code("feature/mu", "2026-11-20T12:00:00-05:00", "2026-11-20T14:00:00-05:00")   # outside
        data = self.measure()
        self.assertEqual(sorted(one["change"] for one in data["fusions"]), ["kappa", "lambda"])
        self.assertEqual(data["medianes"], {"spec_premier": 15.0, "premier_fusion": 14.0, "spec_fusion": 29.0, "n": 2})

    def test_folder_of_a_change_whose_proposal_never_reached_main(self):
        self.code("feature/omega", "2026-11-26T22:30:00-05:00", "2026-11-27T01:00:00-05:00", ("openspec/changes/omega/tasks.md",))
        data = self.measure()
        self.assertEqual((data["fusions"], data["sans_change"]), ([], 1))

    def test_git_fails(self):
        self.assertEqual(self.measure(repo=self.tmp / "absent"), "DelaisImpossible")
        (self.tmp / "plain").mkdir()
        self.assertEqual(self.measure(repo=self.tmp / "plain"), "DelaisImpossible")


class Settings(Bench):
    def test_prefixes_of_the_project(self):
        self.assertEqual(self.run_python(PREFIXES), [True, ["feature/", "repair/"]])

    def test_refused_settings(self):
        (self.tools / invented_settings.NAME).unlink()
        self.assertEqual(self.measure(), "DelaisImpossible")


if __name__ == "__main__":
    unittest.main()
