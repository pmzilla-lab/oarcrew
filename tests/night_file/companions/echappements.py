"""Test double of the companion that gives the learned lines of a night: the test writes <data folder>/escapes.txt; the word unreadable alone means a source that cannot be read."""
# Name kept, the one path the name search admits: the night file imports its companion by this exact module name, a fictitious one would test nothing.
from pathlib import Path


class Illisible(Exception):
    def __init__(self, source):
        super().__init__(source)
        self.source = source


def lignes_matin(donnees, jour, racine, configuration, plage):
    try:
        text = (Path(donnees) / "escapes.txt").read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    if text.strip() == "unreadable":
        raise Illisible("links")
    return text.splitlines()
