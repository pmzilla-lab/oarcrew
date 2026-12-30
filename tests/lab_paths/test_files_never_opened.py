"""The path module opens its settings file and no local file, in Python, bash and zsh."""
import os
import sys
import unittest

from lab_case import LabCase, SHELLS, TOOLS, load

# The hook is set after the import: what the import reads is not counted.
AUDIT = """
import os, sys
sys.path.insert(0, sys.argv[1])
import lab_paths
opened = []
def hook(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        opened.append(os.path.realpath(os.fsdecode(args[0])))
sys.addaudithook(hook)
content = lab_paths.resolve_or_exit()["content_root"]
for name in lab_paths.LOCAL_FILES:
    lab_paths.local_file(name, content)
prefixes = tuple(os.path.realpath(str(p)) + os.sep for p in (content, sys.argv[1]))
seen = sorted({path for path in opened if path.startswith(prefixes)})
print("\\n".join(seen))
"""


class FilesNeverOpened(LabCase):
    def test_source_of_the_python_module(self):
        source = (TOOLS / "lab_paths.py").read_text(encoding="utf-8")
        for call in ("read_text", "read_bytes", ".exists(", "is_file("):
            self.assertNotIn(call, source)
        self.assertEqual(source.count("open("), 1)

    def test_only_the_settings_file_is_opened(self):
        (self.lab.main / "private").mkdir()
        (self.lab.main / "private" / "prices.txt").write_text("fictitious\n", encoding="utf-8")
        tools = self.lab.main / "tools"
        result = self.lab.run([sys.executable, "-B", "-c", AUDIT, tools])
        self.assertEqual((result.returncode, result.stdout.splitlines()), (0, [str(tools / "hooks" / "lab_paths.tsv")]), result.stderr)

    def test_named_pipes_are_not_opened(self):
        """Opening a pipe without a writer blocks: each answer has 10 seconds (Lab.run)."""
        names = sorted(load(self.lab.main).LOCAL_FILES)
        self.assertEqual(names, ["author", "price_list", "style_rules"])

        def answers():
            found = {}
            for name in names:
                for language, result in self.lab.ask(name, self.lab.main).items():
                    self.assertEqual(result.returncode, 0, result.stderr)
                    found[name, language] = result.stdout
            return found

        absent = answers()
        for place in ("private/prices.txt", ".bikes/style.tsv", ".bikes/author.yaml"):
            (self.lab.main / place).parent.mkdir(exist_ok=True)
            os.mkfifo(self.lab.main / place)
        self.assertEqual(answers(), absent)
        for shell in SHELLS:
            self.assertEqual(absent["price_list", shell], absent["price_list", "python"])


if __name__ == "__main__":
    unittest.main()
