"""The result file of a trial, read by the real `announce` of publish_release.py (the edition trial, on the scheduled departure)."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "publish_release"))
from release_case import TOOLS, ReleaseCase  # noqa: E402


class ResultAccepted(ReleaseCase):
    def test_result_of_a_green_trial_is_accepted_by_the_announcement(self):
        tell = self.fakes / "tell"
        tell.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tell.chmod(0o755)
        self.lay(departure={"tell": {"command": [str(tell), "{file}"], "time_limit": 20}})
        self.audit(self.start)
        candidate = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, candidate)
        self.record(candidate)
        self.audit(candidate)
        review = self.tmp / "outside/review.md"
        review.write_text(f"revue : forme=code ; modele=opus ; sommet={candidate} ; verdict=passe ; bloquants=0\n",
                          encoding="utf-8")
        project, result = self.tmp / "outside/project", self.tmp / "outside/trial.json"
        project.mkdir()
        (project / "workshop.json").write_text(json.dumps({"edition_trial": {
            "install": ["/bin/sh", "-c", "true"], "demo": ["/bin/sh", "-c", "echo played"], "demo_done": "played",
            "path": "/usr/bin:/bin", "time_limit": 20}}), encoding="utf-8")
        trial = self.python(TOOLS / "edition_trial.py", "--root", project, "--commit", candidate,
                            "--edition", self.edition(candidate), "--result", result)
        self.expect(trial, 0, "edition_trial: green")
        done = self.tool("announce", "--audit", review, "--trial", result)
        self.assertNotIn("trial:", done.all)
        self.expect(done, 0, "Announced: ")


if __name__ == "__main__":
    unittest.main()
