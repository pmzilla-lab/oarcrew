"""The models as delivered: one per requested document, true, short, and holding every section that a sheet cites.

    python3 -I -B -m unittest discover -s tests/document_models -q
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_case import (  # noqa: E402
    APPLICATION_INSTRUCTIONS, CLAUDE_TITLES, DOCUMENT_MODELS, PROJECT_INSTRUCTIONS, SETTINGS_MODEL, TOOL_SETTINGS_MODEL, WORKSHOP, Case,
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(WORKSHOP / "tools"))
import install_sheets  # noqa: E402

RULES = "docs/process/rules.md"
ORCHESTRATION = "docs/process/orchestration.md"
# Every Markdown model that a project adapts: all of them but the process rules.
ADAPTED = sorted({*DOCUMENT_MODELS.values(), PROJECT_INSTRUCTIONS, APPLICATION_INSTRUCTIONS} - {RULES})
ALL_MODEL_FILES = sorted(p for p in (*ADAPTED, SETTINGS_MODEL, TOOL_SETTINGS_MODEL) if p.startswith("models/"))


def without_fences(text):
    kept, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            kept.append(line)
    return kept


def section(text, wanted):
    """The body of the section `wanted` (a number or a title), or None. A bold lead holds its own line."""
    lines = without_fences(text)
    for index, line in enumerate(lines):
        heading = re.match(r"(#+)\s+(.*?)\s*$", line)
        if heading:
            title = heading.group(2)
            if wanted.isdigit():
                found = re.match(rf"{wanted}\.?(\s|$)", title)
            else:
                found = title.casefold() == wanted.casefold()
            if found:
                body = []
                for following in lines[index + 1:]:
                    other = re.match(r"(#+)\s", following)
                    if other and len(other.group(1)) <= len(heading.group(1)):
                        break
                    body.append(following)
                return "\n".join(body)
        elif not wanted.isdigit() and re.match(rf"(- )?\*\*{re.escape(wanted)}([.:*]| \()", line, re.I):
            return line
    return None


def flat(text):
    return " ".join(text.split()).casefold()


# A citation: `section` (or `line`, `bullet`) with a number or a quoted title, near the name of a modelled document.
DOCUMENT = re.compile(
    r"(?:\{\{)?(?P<setting>process\.rules|documents\.(?!common_block|consumer_section)[a-z_]+)(?:\}\})?"
    r"|(?P<orchestration>orchestration\.md)|(?P<application>\{\{project\.application\}\}/CLAUDE\.md)"
    r"|(?P<claude>(?:the `CLAUDE\.md` of the application)|CLAUDE\.md)"
)
TITLE = r"(?:\"(?P<dq{n}>[^\"{{}}\n]+)\"|`(?P<bt{n}>[A-Z][^`{{}}\n]*)`)"
AFTER = re.compile(
    r"(?:\b[Ss]ections? \(?|\b(?:line|bullet) )(?:(?P<numbers>\d+(?:(?:, | and )\d+)*)\b|" + TITLE.format(n=1) + r")"
)
BEFORE = re.compile(TITLE.format(n=2) + r" (?:section|line|bullet)\b")
COMMA = re.compile(r"CLAUDE\.md`?, \"(?P<title>[^\"\n]+)\"(?: and \"(?P<second>[^\"\n]+)\")?")
PHRASES = {"section 13 tools": ("documents.orchestration", "13"), "switchover bullet of `CLAUDE.md`": ("CLAUDE.md", "Switchover")}


def document_of(match):
    if match.group("setting"):
        return match.group("setting")
    if match.group("orchestration"):
        return "documents.orchestration"
    if match.group("application") or match.group("claude").startswith("the "):
        return "application CLAUDE.md"
    return "CLAUDE.md"


def citations(text):
    """{(document, section)} cited in text; a section that two documents claim from the same distance is ("ambiguous", it)."""
    found = set()
    for line in text.splitlines():
        phrased = []
        for phrase, cited in PHRASES.items():
            for match in re.finditer(re.escape(phrase), line):
                found.add(cited)
                phrased.append(match.span())
        for match in COMMA.finditer(line):
            found |= {("CLAUDE.md", title) for title in match.group("title", "second") if title}
        documents = [(m.start(), m.end(), document_of(m)) for m in DOCUMENT.finditer(line)]
        for match in [*AFTER.finditer(line), *BEFORE.finditer(line)]:
            if any(start <= match.start() < end or match.start() <= start < match.end() for start, end in phrased):
                continue
            groups = match.groupdict()
            cited = re.findall(r"\d+", groups.get("numbers") or "") or [v for k, v in groups.items() if k != "numbers" and v]
            near = sorted(
                (max(start - match.end(), match.start() - end, 0), name) for start, end, name in documents
                if max(start - match.end(), match.start() - end) <= 60
            )
            if not near:
                continue
            closest = {name for distance, name in near if distance == near[0][0]}
            name = closest.pop() if len(closest) == 1 else "ambiguous"
            found |= {(name, wanted) for wanted in cited}
    return found


def citing_files():
    files = [p for folder in install_sheets.TEMPLATE_FOLDERS for p in (WORKSHOP / folder).rglob("*.md")]
    return {p.relative_to(WORKSHOP).as_posix(): p.read_text(encoding="utf-8") for p in sorted([*files, WORKSHOP / RULES])}


def missing_sections(files):
    """One line per cited section that the model of the document lacks: `file: document: section`."""
    models = {**DOCUMENT_MODELS, "CLAUDE.md": PROJECT_INSTRUCTIONS, "application CLAUDE.md": APPLICATION_INSTRUCTIONS}
    lines = []
    for name, text in files.items():
        for document, wanted in sorted(citations(text)):
            path = WORKSHOP / models.get(document, "no such model")
            if not path.is_file() or section(path.read_text(encoding="utf-8"), wanted) is None:
                lines.append(f"{name}: {document}: {wanted}")
    return lines


def requested_documents(tool_settings):
    return {
        name for name, kind in tool_settings.items() if kind == "document" and not name.startswith("tools.")
    }


def without_model(tool_settings):
    return sorted(requested_documents(tool_settings) - set(DOCUMENT_MODELS))


class CitationForms(unittest.TestCase):
    """The extraction itself, one case per form."""

    def test_number_after_section_near_a_mark(self):
        self.assertEqual(citations("(`{{documents.orchestration}}`, section 12)."), {("documents.orchestration", "12")})

    def test_number_before_the_setting_name(self):
        self.assertEqual(citations("section 2 of `{{documents.test_strategy}}`"), {("documents.test_strategy", "2")})

    def test_quoted_title_after_section(self):
        self.assertEqual(citations('`CLAUDE.md`, section "Switchover".'), {("CLAUDE.md", "Switchover")})

    def test_quoted_title_before_section(self):
        self.assertEqual(
            citations("a line of the `Confidentiality` section of the root `CLAUDE.md`"), {("CLAUDE.md", "Confidentiality")})

    def test_line_and_bullet_count_as_section(self):
        self.assertEqual(
            citations("see line 14 of orchestration.md; see bullet 17 of orchestration.md"),
            {("documents.orchestration", "14"), ("documents.orchestration", "17")})

    def test_comma_and_title(self):
        self.assertEqual(
            citations('(CLAUDE.md, "What goes back to the user")'), {("CLAUDE.md", "What goes back to the user")})

    def test_section_13_tools(self):
        self.assertEqual(citations("the sandbox signal before section 13 tools;"), {("documents.orchestration", "13")})

    def test_switchover_bullet(self):
        self.assertEqual(citations("(switchover bullet of `CLAUDE.md`)"), {("CLAUDE.md", "Switchover")})

    def test_a_quoted_word_in_brackets_after_line_is_no_citation(self):
        self.assertEqual(citations('`{{documents.front_checklist}}`, one verdict per line ("passe")'), set())

    def test_another_use_of_the_word_is_no_citation(self):
        self.assertEqual(citations("the action goes to section 1 of the report."), set())


class EveryCitedSection(Case):
    def test_every_cited_section_is_in_its_model(self):
        self.assertEqual(missing_sections(citing_files()), [])

    def test_a_sheet_citing_section_99_is_named_with_the_document(self):
        files = citing_files()
        before = missing_sections(files)
        files["agents/janus.md"] += "\nRead section 99 of `{{documents.orchestration}}`.\n"
        self.assertEqual(
            [line for line in missing_sections(files) if line not in before], ["agents/janus.md: documents.orchestration: 99"])

    def test_orchestration_has_the_five_numbered_sections_with_a_sentence(self):
        text = self.model_text(ORCHESTRATION)
        for number in ("12", "13", "14", "17", "19"):
            with self.subTest(number):
                self.assertRegex(section(text, number) or "", r"\w[^.\n]*\.")

    def test_test_strategy_section_2_holds_the_label_the_review_sheet_cites(self):
        self.assertIn("Pyramide par feature", section(self.model_text("models/test-strategy.md"), "2") or "")

    def test_project_instructions_have_the_cited_titles(self):
        text = self.model_text(PROJECT_INSTRUCTIONS)
        self.assertEqual([title for title in CLAUDE_TITLES if section(text, title) is None], [])

    def test_rule_td1_names_the_setting_and_no_path(self):
        text = self.model_text(RULES)
        self.assertNotIn(ORCHESTRATION, text)
        rule = [line for line in text.splitlines() if re.match(r"\W*TD1\b", line)]
        self.assertEqual(len(rule), 1, rule)
        self.assertIn("documents.orchestration", rule[0])


class OneModelPerDocument(Case):
    def test_the_nine_requested_documents_each_have_one_model(self):
        requested = requested_documents({**install_sheets.SETTINGS, **install_sheets.OPTIONAL})
        self.assertEqual(sorted(requested), sorted(DOCUMENT_MODELS))
        self.assertEqual(len(DOCUMENT_MODELS), 9)
        for relative in DOCUMENT_MODELS.values():
            self.model_bytes(relative)

    def test_the_models_folder_holds_these_files_and_no_other(self):
        found = sorted(p.relative_to(WORKSHOP).as_posix() for p in (WORKSHOP / "models").rglob("*") if p.is_file())
        self.assertEqual(found, ALL_MODEL_FILES)

    def test_a_new_document_setting_without_a_model_is_named(self):
        self.assertEqual(without_model({**install_sheets.SETTINGS, **install_sheets.OPTIONAL}), [])
        self.assertEqual(without_model({**install_sheets.OPTIONAL, "documents.zz": "document"}), ["documents.zz"])


class SettingsModel(Case):
    def test_it_holds_the_mandatory_settings_and_the_audit_checks_only(self):
        model = json.loads(self.model_text(SETTINGS_MODEL))
        names = sorted(f"{name}.{key}" for name, values in model.items() for key in values)
        self.assertEqual(len(install_sheets.SETTINGS), 18)
        self.assertEqual(names, sorted([*install_sheets.SETTINGS, "documents.audit_checks"]))

    def test_its_paths_agree_with_the_workshop_documents(self):
        model = json.loads(self.model_text(SETTINGS_MODEL))
        self.assertEqual(model["process"]["rules"], RULES)
        self.assertEqual(model["documents"]["orchestration"], ORCHESTRATION)

    def test_it_is_accepted_as_delivered(self):
        self.run_tool("--lay", "settings", code=0)
        self.run_tool("--lay", "documents", code=0)
        unset = self.run_tool("--unset", code=0).stdout.splitlines()
        self.assertEqual(sorted(unset), sorted(set(install_sheets.OPTIONAL) - {"documents.audit_checks"}))


class TrueAsDelivered(Case):
    def body(self, relative, wanted):
        found = section(self.model_text(relative), wanted)
        if found is None:
            self.fail(f"{relative} has no section {wanted}")
        return flat(found)

    def assert_says(self, text, *words):
        for word in words:
            with self.subTest(word):
                self.assertIn(word.casefold(), text)

    def test_section_19_without_an_envelope_no_session_pushes(self):
        self.assert_says(
            self.body(ORCHESTRATION, "19"), "tools.push_envelope", "no session pushes", "user's own gesture", "91", "92", "94", "95")

    def test_section_13_lists_no_tool_yet_and_stops_on_96_and_97(self):
        self.assert_says(self.body(ORCHESTRATION, "13"), "sandbox", "no tool is listed yet", "96", "97", "stop")

    def test_section_14_without_the_edition_suite_is_not_passed(self):
        self.assert_says(self.body(ORCHESTRATION, "14"), "build_edition", "not passed")

    def test_section_12_and_17_say_what_the_sheets_need(self):
        self.assert_says(self.body(ORCHESTRATION, "12"), "yes", "weeding")
        self.assert_says(self.body(ORCHESTRATION, "17"), "Janus", "envelope", ".claude/", "CLAUDE.md")

    def test_commands_reserved_to_the_user(self):
        self.assert_says(
            self.body(PROJECT_INSTRUCTIONS, "Commands the user alone runs"), "limits.reserved_commands", "real data", "secret")

    def test_closed_paths(self):
        self.assert_says(
            self.body(PROJECT_INSTRUCTIONS, "Closed and readable paths"), "limits.closed_paths", "secret", "real data")

    def test_closed_paths_grants_no_reading_of_the_rest(self):
        # limits.audit_closed_paths, limits.structure_only_files and the sheets close more than limits.closed_paths.
        text = self.body(PROJECT_INSTRUCTIONS, "Closed and readable paths")
        self.assertNotRegex(text, r"(everything|anything|all) (else|other)\b|\b(is|are) readable\b")

    def test_confidentiality(self):
        self.assert_says(
            self.body(PROJECT_INSTRUCTIONS, "Confidentiality"), "roles", "names of people", "secret", "real data")

    def test_what_goes_back_to_the_user(self):
        self.assert_says(
            self.body(PROJECT_INSTRUCTIONS, "What goes back to the user"),
            "real data", "secret", "publi", ".claude/", "CLAUDE.md", "lower", "protection")

    def test_switchover(self):
        self.assert_says(
            self.body(PROJECT_INSTRUCTIONS, "Switchover"), "no session pushes", "tools.push_envelope", "--no-verify",
            "user's own gesture")

    def test_what_a_session_never_does_in_the_application(self):
        self.assert_says(
            self.body(APPLICATION_INSTRUCTIONS, "What a session never does"), "real data", "secret", "weaken", "protection")

    def test_the_features_table_has_no_row(self):
        text = self.model_text("models/features.md")
        table = [line.strip() for line in without_fences(text) if line.strip().startswith("|")]
        self.assertEqual(len(table), 2, table)
        self.assertRegex(table[1], r"^\|[\s:|-]+\|$")
        self.assertIn("No feature is listed yet.", text)

    def test_the_step_medians_tables_have_no_row(self):
        text = self.model_text("models/step-medians.md")
        table = [line.strip() for line in without_fences(text) if line.strip().startswith("|")]
        # Two tables, each a header and its separator: a measure copied into the model would pass for the project's own.
        self.assertEqual(len(table), 4, table)
        for separator in (table[1], table[3]):
            self.assertRegex(separator, r"^\|[\s:|-]+\|$")
        self.assertIn("No measure yet", text)

    def test_the_front_checklist_has_its_eight_checks(self):
        text = flat(self.model_text("models/front-checklist.md"))
        self.assert_says(
            text, "keyboard", "focus", "contrast", "label", "empty state", "loading state", "error state", "design file")

    def test_the_other_models_state_what_is_absent(self):
        for relative, sentence in (
            ("models/installation.md", "Nothing is needed yet"),
            ("models/application-slices.md", "No slice is defined yet"),
            ("models/application-slices.md", "end to end"),
            ("models/audit-checks.md", "No own check yet"),
        ):
            with self.subTest(sentence):
                self.assert_says(flat(self.model_text(relative)), sentence)

    def test_the_test_strategy_has_its_three_sections(self):
        self.assert_says(self.body("models/test-strategy.md", "2"), "unit", "integration", "end to end")
        self.body("models/test-strategy.md", "1")
        self.assert_says(self.body("models/test-strategy.md", "3"), "real data")

    def test_each_model_opens_by_saying_it_is_a_model_to_adapt(self):
        for relative in ADAPTED:
            with self.subTest(relative):
                prose = [l for l in self.model_text(relative).splitlines() if l.strip() and not l.startswith("#")]
                self.assertRegex(prose[0] if prose else "", r"(?i)\bmodel\b.*\badapt|\badapt.*\bmodel\b")

    def test_each_model_is_short(self):
        for relative in ADAPTED:
            with self.subTest(relative):
                limit = 100 if relative == ORCHESTRATION else 60
                self.assertLessEqual(len(self.model_text(relative).splitlines()), limit)

    def test_no_mark_no_placeholder_and_no_name(self):
        # The names to keep out are read where the version already states them, not written here.
        title = (WORKSHOP / "README.md").read_text(encoding="utf-8").splitlines()[0].lstrip("# ").split()[0]
        holder = re.search(r"Copyright[^\d\n]*\d{4}(?:-\d{4})?,? +(.+)", (WORKSHOP / "LICENSE").read_text(encoding="utf-8"))
        names = [title] + ([holder.group(1).strip()] if holder else [])
        for relative in sorted({*ALL_MODEL_FILES, ORCHESTRATION}):
            with self.subTest(relative):
                text = self.model_text(relative)
                for word in ("{{", "TODO"):
                    self.assertNotIn(word, text)
                for name in names:
                    self.assertNotIn(name.casefold(), text.casefold())
                self.assertNotRegex(text, r"<(your|fill|name|project name|todo)[^>\n]*>")


if __name__ == "__main__":
    unittest.main()
