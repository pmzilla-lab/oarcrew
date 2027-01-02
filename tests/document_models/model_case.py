"""Shared parts of the suite `document_models`: the table of models as the spec gives it, a copy of this version laid out as an
installed one (folder named after a commit, read-only files), and a synthetic project."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402

WORKSHOP = Path(__file__).resolve().parents[2]
COMMIT = "0123456789abcdef0123456789abcdef01234567"
VERSION_PARTS = ("tools", "docs", "agents", "commands", "skills", "models")

# Setting or file -> model, as the table of the proposal gives it.
DOCUMENT_MODELS = {
    "process.rules": "docs/process/rules.md",
    "documents.orchestration": "docs/process/orchestration.md",
    "documents.test_strategy": "models/test-strategy.md",
    "documents.features": "models/features.md",
    "documents.installation": "models/installation.md",
    "documents.front_checklist": "models/front-checklist.md",
    "documents.application_slices": "models/application-slices.md",
    "documents.audit_checks": "models/audit-checks.md",
    "documents.step_medians": "models/step-medians.md",
}
SETTINGS_MODEL = "models/workshop.json"
# The settings of one tool, not asked for by a sheet.
TOOL_SETTINGS_MODEL = "models/names-check.json"
PROJECT_INSTRUCTIONS = "models/project-instructions.md"
APPLICATION_INSTRUCTIONS = "models/application-instructions.md"

# Where the synthetic project puts each document.
PATHS = {
    "process.rules": "docs/rules.md",
    "documents.orchestration": "docs/orchestration.md",
    "documents.test_strategy": "docs/test-strategy.md",
    "documents.features": "docs/features.md",
    "documents.installation": "docs/installation.md",
    "documents.front_checklist": "docs/front-checklist.md",
    "documents.application_slices": "docs/slices.md",
    "documents.audit_checks": "docs/audit-checks.md",
    "documents.step_medians": "docs/step-medians.md",
}
CLAUDE_TITLES = (
    "Commands the user alone runs", "Closed and readable paths", "Confidentiality", "What goes back to the user", "Switchover",
)


def settings():
    documents = {name.split(".")[1]: path for name, path in PATHS.items() if name.startswith("documents.")}
    documents.update({"common_block": "docs/agents/common.md", "consumer_section": "What Acme will consume"})
    return {
        "process": {"rules": PATHS["process.rules"]},
        "sandbox": {"signal": "/Library/Application Support/Acme/sandbox.json"},
        "documents": documents,
        "folders": {"workshop": "~/Acme-Lab", "data": "~/.acme-data", "local": ".acme", "security_method": "~/Acme-Lab/method"},
        "project": {"application": "app", "workshop_label": "acme", "variable_prefix": "ACME", "agent_tag": "Acme-Tag"},
    }


def headings(*titles):
    return "".join(f"## {title}\n\nA sentence.\n\n" for title in titles)


def complete_contents():
    """A text for each modelled file, with every section cited in it."""
    texts = {path: "Present.\n" for path in PATHS.values()}
    texts[PATHS["process.rules"]] = headings("10. Ten")
    texts[PATHS["documents.orchestration"]] = headings("12. A", "13. B", "14. C", "17. D", "19. E")
    texts[PATHS["documents.test_strategy"]] = headings("1. A", "2. Levels") + "Pyramide par feature\n"
    texts["CLAUDE.md"] = headings(*CLAUDE_TITLES)
    texts["app/CLAUDE.md"] = headings("What a session never does")
    return texts


def snapshot(root):
    """Every entry under root: the target of a link, the bytes of a file, None for a folder."""
    found = {}
    for folder, folders, files in os.walk(root):
        for name in folders + files:
            path = Path(folder, name)
            key = str(path.relative_to(root))
            if path.is_symlink():
                found[key] = ("link", os.readlink(path))
            else:
                found[key] = path.read_bytes() if path.is_file() else None
    return found


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.version = self.tmp / "versions" / COMMIT
        for part in VERSION_PARTS:
            if (WORKSHOP / part).is_dir():
                copy_tracked(WORKSHOP / part, self.version / part)
        for path in self.version.rglob("*"):
            if path.is_file():
                path.chmod(0o444)
        self.tool = self.version / "tools" / "install_sheets.py"
        self.project = self.tmp / "project"
        self.project.mkdir()
        self.environment = dict(os.environ, HOME=str(self.tmp), PYTHONDONTWRITEBYTECODE="1")
        self.environment.pop("CLAUDECODE", None)

    def write(self, name, text):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_settings(self, values=None):
        self.write("workshop.json", json.dumps(values or settings()))

    def write_complete(self):
        self.write_settings()
        (self.project / "app").mkdir(exist_ok=True)
        for name, text in complete_contents().items():
            self.write(name, text)

    def run_tool(self, *args, code=None):
        result = subprocess.run(
            [sys.executable, "-I", str(self.tool), str(self.project), *args],
            cwd=self.tmp, env=self.environment, capture_output=True, text=True, timeout=30,
        )
        if code is not None:
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def model_bytes(self, relative):
        path = WORKSHOP / relative
        if not path.is_file():
            self.fail(f"model missing: {relative}")
        return path.read_bytes()

    def model_text(self, relative):
        return self.model_bytes(relative).decode("utf-8")
