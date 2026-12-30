#!/usr/bin/env python3
"""Tests that accept what they refused before, or are gone, between two commits. Read from Git objects only.
usage: python3 -I -B tools/loosened_tests.py REPO BASE TIP [REVIEW]
Prints one line per finding, "file::Class.test : reason". With REVIEW, exits 1 unless every finding's "file::Class.test" is in that file.
A test or a helper of a test file whose code changed apart from its texts is listed too, "to be read": the tool cannot judge it.
Limits: a change of an expected text alone is not listed, nor one in setUp data outside a function, nor a module-level skip; shell
tests only lose or keep check lines ("file : N check lines removed"). "loosened=0" is not a proof: the review still reads the tests."""
import ast, re, subprocess, sys

USAGE = "usage: loosened_tests.py REPO BASE TIP [REVIEW]"

def main(*args):
    if len(args) not in (3, 4):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        return compare(*args)
    except (subprocess.CalledProcessError, SyntaxError, OSError, ValueError) as error:
        print(f"loosened_tests.py: cannot read: {type(error).__name__}", file=sys.stderr)
        return 2

def compare(repo, base, tip, review=None):
    def git(*a):
        return subprocess.run(["git", "-C", repo, *a], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    pairs = []
    for line in git("diff", "--name-status", "-M50%", base, tip, "--", "tests").splitlines():
        st, *paths = line.split("\t")
        if st[0] != "A":
            pairs.append((paths[0], None if st[0] == "D" else paths[-1]))

    def codes(fn):
        found = []
        for n in ast.walk(fn):
            kind = getattr(getattr(n, "func", None), "attr", "")
            if isinstance(n, ast.Call) and kind == "assertNotEqual" and len(n.args) >= 2:
                for x, y in ((n.args[0], n.args[1]), (n.args[1], n.args[0])):
                    name = getattr(x, "id", getattr(x, "attr", ""))
                    if re.search(r"code|status|^rc$", name) and isinstance(y, ast.Constant) and y.value == 0:
                        found.append(1)
            if isinstance(n, ast.Call) and kind == "assertEqual" and len(n.args) >= 2:
                a, b = n.args[0], n.args[1]
                if isinstance(a, ast.Tuple) and isinstance(b, ast.Tuple) and a.elts and b.elts:
                    a, b = a.elts[0], b.elts[0]
                for x, y in ((a, b), (b, a)):
                    name = getattr(x, "id", getattr(x, "attr", ""))
                    if re.search(r"code|status|^rc$", name) and isinstance(y, ast.Constant) and isinstance(y.value, int):
                        found.append(y.value)
        return found

    def skeleton(fn):
        """The test without its name, docstring and texts: equal skeletons are a plain rename."""
        copy = ast.parse(ast.unparse(fn)).body[0]
        copy.name = "t"
        if ast.get_docstring(copy) is not None:
            copy.body = copy.body[1:] or [ast.Pass()]
        for n in ast.walk(copy):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                n.value = ""
        return ast.dump(copy)

    def skips(node):
        names = {"skip", "skipIf", "skipUnless", "skipTest", "SkipTest", "expectedFailure"}
        return sum(1 for n in ast.walk(node) if getattr(n, "attr", getattr(n, "id", "")) in names)

    def tests(text):
        out, helpers = {}, {}
        def walk(node, prefix, skipped=0):
            for c in ast.iter_child_nodes(node):
                if isinstance(c, ast.ClassDef):
                    walk(c, prefix + c.name + ".", skipped + sum(skips(d) for d in c.decorator_list))
                elif isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)) and c.name.startswith("test"):
                    count = sum(1 for n in ast.walk(c) if isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and getattr(n.func, "attr", "").startswith("assert")))
                    out[prefix + c.name] = (count, codes(c), skips(c) + skipped, skeleton(c))
                elif isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    helpers[prefix + c.name] = skeleton(c)
        walk(ast.parse(text), "")
        return out, helpers

    findings, renamed = [], []
    for old, new in pairs:
        before = git("show", f"{base}:{old}")
        after = git("show", f"{tip}:{new}") if new else ""
        if old.endswith(".py"):
            (b, helpers_before), (a, helpers_after) = tests(before), tests(after)
            for name, shape in helpers_before.items():
                if new and helpers_after.get(name) != shape:
                    findings.append((f"{new}::{name}", "helper changed or gone, to be read"))
            free = [n for n in a if n not in b]
            for name, (count, was, skipped_before, shape) in b.items():
                key = f"{new or old}::{name}"
                if name not in a:
                    twin = next((n for n in free if a[n][3] == shape and a[n][2] <= skipped_before), None)
                    if twin:
                        free.remove(twin)
                        renamed.append(f"{key} -> {twin}")
                    else:
                        findings.append((key, "test removed, or renamed and changed"))
                    continue
                now_count, now, skipped_now, shape_now = a[name]
                if sum(1 for c in was if c) > sum(1 for c in now if c):
                    findings.append((key, f"refusal no longer expected (codes {was} -> {now})"))
                elif skipped_now > skipped_before:
                    findings.append((key, "newly skipped"))
                elif now_count < count:
                    findings.append((key, f"fewer assertions ({count} -> {now_count})"))
                elif shape_now != shape:
                    findings.append((key, "code changed, to be read"))
        elif old.endswith((".sh", ".zsh")):
            checks = lambda t: sum(1 for l in t.split("\n") if re.match(r"\s*(verifie|check|assert\w*)\b", l))
            lost = checks(before) - checks(after)
            if lost > 0:
                findings.append((new or old, f"{lost} check lines removed"))
    for key, why in findings:
        print(f"{key} : {why}")
    for line in renamed:
        print("renamed, same code apart from its texts:", line)
    print(f"loosened={len(findings)}")
    if review is None:
        return 0
    text = open(review, encoding="utf-8").read()
    missing = [k for k, _ in findings if not re.search(re.escape(k) + r"(?!\w|\.\w)", text)]
    for k in missing:
        print("not answered in the review:", k)
    return 1 if missing else 0

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
