#!/usr/bin/env python3
"""Run `python -m unittest` and write how long each test file takes. Standard library only.

    file_times.py discover [-v] -s <folder> [...]      same tests, output and exit code as "python -m unittest discover"
    file_times.py --help

The lines go to the file named by TEST_RECORDER_OUT, appended, so that several processes add up. TEST_RECORDER and TEST_RECORDER_OUT
are removed from the environment before the tests start. Without the variable, or when the file cannot be written, the tests run all the same.
Lines, tab separated: "file, tests, seconds, ok|fail" as soon as a test file has ended; "interpreter, path"; "running, test, time"
and "ran, test, time" around each test, so that a suite stopped at its time limit names the test in progress; "skipped, reason" for
each skipped test.
"""
import os
import sys
import time
import unittest

__unittest = True   # unittest leaves the frames of this module out of its tracebacks

# Bound at import: a suite may patch them, and the recorder neither reads the double nor calls it.
_open, _now, _monotonic = open, time.time, time.monotonic


def one_line(text):
    return text.replace("\t", " ").replace("\n", " ").replace("\r", " ")


def quiet(method):
    """No error of the recorder reaches the run it measures."""
    def guarded(*arguments):
        try:
            method(*arguments)
        except Exception:
            pass
    return guarded


class Times:
    """The lines written, and the test file being timed."""

    def __init__(self, path):
        self.path = path
        self.folder = os.getcwd()
        self.module = self.file = None
        self.failed = set()
        self.tests = 0
        self.since = self.until = _monotonic()

    def write(self, *fields):
        if not self.path:
            return
        try:
            with _open(self.path, "a", encoding="utf-8", errors="replace") as out:
                out.write("\t".join(map(str, fields)) + "\n")
        except OSError:
            self.path = None

    def file_of(self, module):
        found = getattr(sys.modules.get(module), "__file__", None)
        try:
            return one_line(os.path.relpath(found, self.folder)) if found else None
        except ValueError:
            return None

    @quiet
    def start(self, test):
        module = type(test).__module__
        if module != self.module:
            self.close()
            self.module, self.file = module, self.file_of(module)
        self.write("running", one_line(test.id()), f"{_now():.3f}")

    @quiet
    def stop(self, test):
        self.tests += 1
        self.until = _monotonic()
        self.write("ran", one_line(test.id()), f"{_now():.3f}")

    @quiet
    def skip(self, reason):
        # On one line, without control characters: a reason never makes a line of its own.
        self.write("skipped", "".join(filter(str.isprintable, " ".join(str(reason).split()))))

    @quiet
    def fail(self, test):
        """The file of this test failed. A class or module setup or teardown arrives as a holder that only describes it."""
        module = type(test).__module__
        if module == "unittest.suite":
            module = test.description.partition("(")[2].rstrip(")")
            while module and module not in sys.modules:
                module = module.rpartition(".")[0]
            if not module:
                return
            if module != self.module:   # its setup failed: no test of this file has started
                self.close()
                self.module, self.file = module, self.file_of(module)
                self.until = _monotonic()
        self.failed.add(module)

    @quiet
    def close(self):
        """The line of the file that has just ended."""
        ran = self.tests or self.module in self.failed
        if ran and self.file and not self.module.startswith("unittest."):
            result = "fail" if self.module in self.failed else "ok"
            self.write(self.file, self.tests, f"{self.until - self.since:.3f}", result)
        if ran:
            self.since = self.until
        self.module, self.tests = None, 0


def result_class(times):
    class Recording(unittest.TextTestResult):
        def startTest(self, test):
            times.start(test)
            super().startTest(test)

        def stopTest(self, test):
            super().stopTest(test)
            times.stop(test)

        def stopTestRun(self):
            times.close()
            super().stopTestRun()

        def addSkip(self, test, reason):
            times.skip(reason)
            super().addSkip(test, reason)

        def addError(self, test, err):
            times.fail(test)
            super().addError(test, err)

        def addFailure(self, test, err):
            times.fail(test)
            super().addFailure(test, err)

        def addSubTest(self, test, subtest, err):
            if err is not None:
                times.fail(test)
            super().addSubTest(test, subtest, err)

        def addUnexpectedSuccess(self, test):
            times.fail(test)
            super().addUnexpectedSuccess(test)

    return Recording


def main(argv):
    if argv[:1] == ["--help"]:
        print(__doc__)
        return
    os.environ.pop("TEST_RECORDER", None)
    times = Times(os.environ.pop("TEST_RECORDER_OUT", None))
    if not getattr(sys.flags, "safe_path", sys.flags.isolated):   # as "-m unittest" (no safe_path before 3.11): current folder first
        sys.path[0] = os.getcwd()
    times.write("interpreter", one_line(sys.executable))

    class Runner(unittest.TextTestRunner):
        resultclass = result_class(times)

    name = os.path.basename(sys.executable) + " -m unittest"
    sys.argv = [name, *argv]
    unittest.main(module=None, argv=sys.argv, testRunner=Runner)


if __name__ == "__main__":
    main(sys.argv[1:])
