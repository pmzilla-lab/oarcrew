"""The body of a step file is admitted form by form (#337): anything else is refused with its line number, before the dry run.

    python3 -I -B -m unittest discover -s tests/simulation_geste -k test_admitted_forms -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_simulation_geste as base  # noqa: E402

tool = base.simulation_geste


def check(body: str):
    return tool.check_forms(body.split("\n"), 1)


class TicketForms(unittest.TestCase):
    def refused(self, body, line=1):
        found = check(body)
        self.assertIsNotNone(found, body)
        self.assertEqual(found[1], line, (body, found))

    def test_case_on_one_line(self):
        self.assertEqual(check("case x in x) rm x ;; esac"), ("commande", 1, "rm"))
        self.assertEqual(check("case x in a) echo a ;; (b|c) rm x ;; esac"), ("commande", 1, "rm"))

    def test_group_after_a_case_pattern(self):
        for body in ("case x in x) { rm x } ;; esac", "case x in x) ( rm x ) ;; esac", "case x in x) ! rm x ;; esac", "case x in x) case y in y) rm x ;; esac ;; esac"):
            with self.subTest(body=body):
                self.assertEqual(check(body), ("commande", 1, "rm"))

    def test_short_for(self):
        self.refused("for n (1) rm x")

    def test_braced_if(self):
        self.refused("if [[ -n x ]] { rm x }")

    def test_always_block(self):
        self.refused("{ : } always { rm x }")

    def test_function_defined_after_an_operator(self):
        self.refused("[ -n x ] || apply() {\n  faire true\n}")

    def test_arithmetic_condition_without_then(self):
        self.refused("if (( a && b )) record")

    def test_other_structures(self):
        for body in ("repeat 2 rm x", "select n in a; do :; done", "foreach n (a)\n:\nend", "coproc rm x", "(( x++ ))", "for ((i=0;i<1;i++)); do :; done",
                     "while [[ -n x ]] rm x", "if [[ -n x ]] rm x", "if true { rm x }", "for n in a { rm x }", "() { rm x }", "function { rm x }", "f() rm x",
                     "if [[ -n x ]]; rm x", "(true) rm x", "for a b in c d; do :; done", "{ echo a}", "until [[ -n x ]]"):
            with self.subTest(body=body):
                self.refused(body)

    def test_words(self):
        for body in ("echo =(rm x)", "ls *(e:'rm x':)", 'echo ${(e)x}', 'echo "${(e)x}"', "echo $'a\\'' ; rm x '", "echo 'open", 'echo "open',
                     "a=( *(e:'rm x':) )", "echo $(ls *(e:'rm x':))", "[[ a == *(e:'rm x':) ]] && echo a"):
            with self.subTest(body=body):
                self.refused(body)

    def test_hidden_continuation(self):
        self.refused("# note \\\nrm x")
        self.refused("echo a\\\\\nrm x")


class AdmittedForms(unittest.TestCase):
    def test_shapes_of_a_real_step_file(self):
        body = """give_back() {
  :
}
keep() {
  local line
  for line in "${(@f)1}"; do
    [[ "$line" =~ '^((A|B) : )' && "$line" != *://* ]] && print -r -- "$line"
  done
  return 0
}
function other {
  [[ "|${(j:|:)pending}|" == *"|x|"* ]] || return 1
}
sortir() { give_back; code="$1"; exit "$1"; }
for sig in INT:130 TERM:143; do
  faire trap "give_back; exit ${sig#*:}" "${sig%%:*}" > /dev/null
done
faire true > /dev/null 2>&1 || { print -r -- "no"; sortir 4; }
pending=("${pending[@]}" "$(date +%H)")
n="${#pending[@]}"
[ "$n" -gt 0 ] || [ "$A_BLANC" = "1" ] || sortir 0
if [ "$A_BLANC" != "1" ]; then
  { [ -n "$c" ] && [ "${c:A}" = "$r" ]; } || sortir 4
elif [[ -n x ]]
then
  content="$(<$file)"
else :
fi
case "$x" in
  a|b) echo a ;;
  *) echo b
esac
while false; do ( echo a ); done
ok="${${line#The }%% *}" # note
echo a \\
  b"""
        self.assertIsNone(check(body), check(body))

    def test_template_body(self):
        lines, first = tool.corps_du_script(base.GABARIT.read_text(encoding="utf-8"))
        self.assertIsNone(tool.check_forms(lines, first))


class ClosingReviewForms(unittest.TestCase):
    """One test per writing: the reader checks every command, every redirection target, every write and every call by itself."""

    def refused(self, *bodies, kind=None):
        for body in bodies:
            with self.subTest(body=body):
                found = check(body)
                self.assertIsNotNone(found, body)
                if kind:
                    self.assertEqual(found[0], kind, (body, found))

    def admitted(self, *bodies):
        for body in bodies:
            with self.subTest(body=body):
                self.assertIsNone(check(body), (body, check(body)))

    def test_every_command_is_checked(self):
        self.refused("(./deploy.sh)", "({rm,x})", "[[ (-n x)]] && rm x", """echo "${x:-"l'un"}" ; rm x ; echo "l'autre\"""",
                     "a=1 rm x", ">/dev/null rm x", "echo $(rm x)", "git push", "command rm x", "\"rm\" x", "functions[echo]='rm x'", kind="commande")
        self.admitted("( echo a )", "command -v git", "git -C d status", "! true", ">/dev/null echo a")

    def test_nested_backticks(self):
        self.refused(r"echo `echo \`rm x\`` echo \`", kind="forme")

    def test_apostrophe_in_a_quoted_expansion(self):
        self.refused("""echo "${z:-"'"}" "${x:-'}" ; rm x ; echo "${x:-'}\"""", kind="forme")

    def test_glued_continuation(self):
        self.refused("ls\\\nof", "echo $\\\n(rm x)")
        self.admitted("echo a \\\n  b")

    def test_redirection_targets(self):
        self.refused("echo a>fichier", "faire true>fichier", "echo a <>fichier", 'echo a > "$ETAPE_DIR/../x"', 'echo a > "$ETAPE_DIR/."."/x"',
                     "echo a >& fichier", "true &>>fichier", "{ :; } > fichier", "[[ -n x ]] > fichier", "case x in x) echo a>fichier ;; esac",
                     "echo $(echo a>fichier)", "echo <<< x", kind="redirection")
        self.refused("ETAPE_DIR=/elsewhere", "local ETAPE_DIR=/elsewhere", "for ETAPE_DIR in /elsewhere; do :; done", "echo ${ETAPE_DIR::=/x}")
        self.admitted('echo a > "$ETAPE_DIR/x"', 'echo a >> ${ETAPE_DIR}/x', "faire true >/dev/null 2>&1", "echo a >&2", 'echo "$(<$file)"', "[[ a > b ]]")

    def test_dry_run_switch_is_read_only(self):
        self.refused("A_BLANC=0", "A_BLANC+=0", "local A_BLANC=0", "local A_BLANC", "for A_BLANC in 0; do :; done", "printf -v A_BLANC 0",
                     "print -v A_BLANC 0", "printf -vA_BLANC 0", "printf '-v' x 0", "n=x; local $n=0", 'echo "${A_BLANC:=0}"',
                     "echo ${A_BLANC::=0}", 'n=x; echo "${(P)n::=0}"', "echo $((A_BLANC=0))", "[[ A_BLANC=0 -eq 0 ]]",
                     "true && A_BLANC=0", "echo $(A_BLANC=0)")
        self.admitted('[ "$A_BLANC" = "1" ]', 'echo "${A_BLANC}" # A_BLANC', "printf '%s' x", "print -r -- -v", 'echo "${=x}" "${x:-a=b}"', "local -a x=(a b)")

    def test_values_that_evaluate_a_command(self):
        self.refused("echo ${~x}", "echo $~x", "x='a[$(rm x)]'", "[[ 'a[$(rm x)]' -eq 0 ]]")

    def test_name_of_the_block_redefined_lower(self):
        self.admitted('sortir 3\ng() {\n:\n}\nsortir() { g; exit "$1"; }\nsortir 0')
        self.refused('sortir() { g; exit "$1"; }\nsortir 0\ng() {\n:\n}', kind="commande")

    def test_call_before_or_without_its_definition(self):
        self.refused("rm x\nrm() {\n:\n}", "if false; then\nrm() {\n:\n}\nfi\nrm x", "false ||\nrm() {\n:\n}\nrm x",
                     "(\nrm() {\n:\n}\n)\nrm x", "rm() {\n:\n} | true\nrm x", "echo $(rm x)\nrm() {\n:\n}",
                     "a() {\nrm x\n}\nif false; then\nrm() {\n:\n}\nfi\na",
                     "a() {\nrm x\n}\na\nrm() {\n:\n}",
                     "a() {\nrm x\n}\nSTEPS=(a)\nplay_steps\nrm() {\n:\n}",
                     "avant_fin() {\nrm x\n}\nsortir 0\nrm() {\n:\n}", kind="commande")
        self.admitted("a() {\nb\n}\nb() {\n:\n}\na", "a() {\na\n}\na", "a() {\n:\n}\nSTEPS=(a)\nplay_steps", "a() {\n:\n}\necho $(a)")


class Simulated(base.AvecDossier):
    def test_refusal_message_and_code(self):
        result = self.simuler(base.construire(self.base, "for n (1) rm x\nsortir 0"))
        self.assertEqual(result.returncode, 3, result.stdout)
        self.assertRegex(result.stdout, r"simulation: form not admitted, line \d+: ")

    def test_redirection_message(self):
        result = self.simuler(base.construire(self.base, "faire true>written\nsortir 0"))
        self.assertEqual(result.returncode, 3, result.stdout)
        self.assertRegex(result.stdout, r"simulation: redirection outside faire, line \d+")


if __name__ == "__main__":
    unittest.main()
