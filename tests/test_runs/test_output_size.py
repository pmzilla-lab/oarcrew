"""Requirement "A kept red output has a size limit and keeps its error".

    python3.15 -I -B -m unittest discover -s tests/test_runs -q

One test per scenario, and one for the setting the launcher gives to `record`. The exact layouts go through `record`,
which adds no line to an output.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import RecordCase  # noqa: E402

START, END = 4096, 12288   # the first quarter and the last three quarters of 16 KiB
MIDDLE = 500_000
TOTAL = 1_000_000


def filler(size):
    """`size` bytes of lines that hold no error."""
    lines, rest = divmod(size, 64)
    return (b"f" * 63 + b"\n") * lines + (b"f" * (rest - 1) + b"\n" if rest else b"")


def padded(head, size, last):
    """`head`, indented lines, then `last`: `size` bytes in all."""
    lines, rest = divmod(size - len(head) - len(last), 64)
    body = (b"  " + b"p" * 61 + b"\n") * lines + (b" " * (rest - 1) + b"\n" if rest else b"")
    return head + body + last


def block(name, size):
    """One failing-test block of unittest, of `size` bytes."""
    head = b"=" * 70 + f"\nFAIL: {name} (test_a.Case.{name})\n".encode() + b"-" * 70 + b"\n"
    return padded(head + b"Traceback (most recent call last):\n", size, b"AssertionError: no\n")


def ran(count):
    return b"-" * 70 + f"\nRan {count} tests in 0.100s\n\nFAILED (failures={count})\n".encode()


def output_with(before, error, after=b""):
    """An output of TOTAL bytes: filler, the error at `before`, what follows it, filler."""
    return filler(before) + error + after + filler(TOTAL - before - len(error) - len(after))


def mark(cut, ending=""):
    return f"[test_runs: {cut} bytes cut{ending}]"


def layout(*parts):
    """The kept copy: bytes as they are, each mark (a str) on a line of its own."""
    kept = b""
    for part in parts:
        if isinstance(part, str):
            if not kept.endswith(b"\n"):
                kept += b"\n"
            part = part.encode() + b"\n"
        kept += part
    return kept


class OutputSize(RecordCase):
    def kept(self, suite, output, *extra):
        self.record("p", "--suite", suite, "--result", "red", "--code", "1", "--seconds", "1", *extra, output=output)
        return (self.records / self.only_run(suite)["output_file"]).read_bytes()

    def kept_16(self, suite, output):
        return self.kept(suite, output, "--red-output-kb", "16")

    def assert_copy(self, found, expected):
        # A short message: the two texts can hold hundreds of thousands of bytes.
        if found != expected:
            at = next((i for i, (a, b) in enumerate(zip(found, expected)) if a != b), min(len(found), len(expected)))
            marks = re.findall(rb"\[test_runs: [^\]]*\]", found)
            self.fail(f"{len(found)} bytes kept, {len(expected)} expected; first difference at byte {at}; marks {marks[:8]}")

    def test_at_the_limit_and_just_above(self):
        at_limit, above = filler(16_384), filler(16_385)
        self.assert_copy(self.kept_16("at", at_limit), at_limit)
        self.assert_copy(self.kept_16("above", above), layout(above[:START], mark(1), above[-END:]))

    def test_the_error_is_in_the_cut_middle(self):
        error = block("test_x", 3000)
        output = output_with(MIDDLE, error, ran(3))
        self.assert_copy(self.kept_16("a", output),
                         layout(output[:START], mark(495904), error, mark(484712), output[-END:]))
        run = self.only_run("a")
        self.assertEqual((run["cause"], run["tests"]), ("assertion", 3))
        self.assertEqual(self.failing(run), [("test_a.Case.test_x", "AssertionError")])

    def test_a_traceback_outside_unittest(self):
        error = padded(b"Traceback (most recent call last):\n", 800, b"ValueError: no\n")
        output = output_with(MIDDLE, error)
        self.assert_copy(self.kept_16("a", output),
                         layout(output[:START], mark(495904), error, mark(486912), output[-END:]))

    def test_the_error_touches_the_start(self):
        output = output_with(3000, block("test_x", 3000), ran(1))
        self.assert_copy(self.kept_16("a", output), layout(output[:6000], mark(981712), output[-END:]))

    def test_the_error_alone_is_over_the_limit(self):
        error = block("test_x", 100_000)
        output = output_with(MIDDLE, error, ran(1))
        self.assert_copy(self.kept_16("a", output),
                         layout(output[:START], mark(495904), error[:START], mark(83616, " inside an error"),
                                error[-END:], mark(387712), output[-END:]))

    def test_more_errors_than_the_limit_can_hold(self):
        errors = [block(f"test_{number:02d}", 2000) for number in range(20)]
        output = output_with(MIDDLE, b"".join(errors), ran(20))
        served = []
        for error in errors[:16]:
            served += [error[:256], mark(976, " inside an error"), error[-768:]]
        self.assert_copy(self.kept_16("a", output),
                         layout(output[:START], mark(495904), *served, mark(455712, ", 4 errors among them"),
                                output[-END:]))
        self.assertEqual(sorted(test for test, _ in self.failing(self.only_run("a"))),
                         [f"test_a.Case.test_{number:02d}" for number in range(20)])

    def test_blocks_are_served_before_earlier_tracebacks(self):
        traces = [padded(b"Traceback (most recent call last):\n", 800, b"ValueError: no\n") for _ in range(3)]
        errors = [block(f"test_{number:02d}", 2000) for number in range(16)]   # 32,000 bytes, over the limit
        output = output_with(MIDDLE, b"".join(traces + errors), ran(16))
        served = []
        for error in errors:
            served += [error[:256], mark(976, " inside an error"), error[-768:]]
        self.assert_copy(self.kept_16("a", output),
                         layout(output[:START], mark(498304, ", 3 errors among them"), *served, mark(453312),
                                output[-END:]))

    def test_another_launcher(self):
        output = filler(3_145_728)
        for suite, extra, start, end, cut in (("default", (), 262_144, 786_432, 2_097_152),
                                              ("small", ("--red-output-kb", "16"), START, END, 3_129_344)):
            with self.subTest(suite=suite):
                self.assert_copy(self.kept(suite, output, *extra), layout(output[:start], mark(cut), output[-end:]))
                given = self.tmp / f"output-{self.outputs}.txt"
                self.assertTrue(given.read_bytes() == output, "the file given by --output is unchanged")

    def test_the_launcher_gives_its_setting(self):
        big = self.tmp / "big.txt"
        big.write_bytes(filler(100_000))
        self.declare(("bad", f"cat '{big}'; exit 1"), red_output_kb=16)
        self.launch(code=1)
        kept = (self.records / self.only_run("bad")["output_file"]).read_bytes()
        self.assertLess(len(kept), 17_000)
        self.assertTrue(kept.startswith(filler(100_000)[:START] + b"[test_runs: "), "start, then the mark")

    def test_wrong_size(self):
        for value in (0, 15, "1024", True):
            with self.subTest(value=value):
                self.declare(("unit", f"touch '{self.tmp}/launched'; echo ok"), red_output_kb=value)
                result = self.launch(code=2)
                self.assertIn("launcher.red_output_kb", result.stdout + result.stderr)
                self.assertFalse((self.tmp / "launched").exists())
        call = [*self.base_args("p"), "--suite", "a", "--result", "green", "--seconds", "1", "--red-output-kb"]
        refused = self.tool(*call, "15")
        self.assertEqual(refused.returncode, 0, refused.stdout + refused.stderr)
        self.assertTrue(refused.stdout.startswith("not recorded: "), refused.stdout)
        self.assertIn("--red-output-kb", refused.stdout)
        self.assertNotIn("unrecognized", refused.stdout)
        self.assertEqual(self.tool(*call, "16").stdout.strip()[:10], "recorded: ")


if __name__ == "__main__":
    unittest.main()
