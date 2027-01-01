#!/usr/bin/env python3
"""Tell whether a publication announcement is still open after its scheduled time. Reads only: no file, network or program.

    python3 -I <version>/tools/open_announcement.py <project>

The setting `publication.laid_copy` of `workshop.json` names the folder that release_install.py lays; its settings.json gives the
records folder, the sending hours and the departure, and departures.jsonl the open announcement. The scheduled time is the first
moment, from the announcement plus the delay, that is inside the sending hours; times are local. Codes: 0 nothing to show, 1 one line
printed, 2 usage, 3 laid copy or announcements unreadable, 78 workshop.json or its setting refused.
"""
import datetime
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # the imports below must not write beside the tool
sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish_release  # noqa: E402
import workshop_settings  # noqa: E402

USAGE = "open_announcement: usage: open_announcement.py <project>"


class Failure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def laid_copy(project):
    """The folder of the laid copy, None when the project names none."""
    try:
        written = workshop_settings.read_optional(project, "publication", "laid_copy", str, None)
    except workshop_settings.SettingsError as error:
        raise Failure(78, str(error)) from None
    if written is None:
        return None
    folder = Path(written).expanduser() if written.startswith("~/") else Path(written)
    if not folder.is_absolute():
        raise Failure(78, "workshop.json: publication.laid_copy is not an absolute path")
    return folder


def laid_settings(folder):
    """(records folder, first and last minute of the sending hours, delay); None when no version leaves on its own.

    Only these keys are read: a key added by another version of the publication tool must not stop this one.
    """
    try:
        settings = publish_release.read_json((folder / "settings.json").read_text(encoding="utf-8"))
        if not isinstance(settings, dict):
            raise ValueError("not an object")
        if "departure" not in settings:
            return None
        departure = settings["departure"]
        waits, delay = departure.get("wait_for_y", False), departure.get("delay_hours", publish_release.DELAY_HOURS)
        records = settings["records_folder"]
        start, end = (datetime.datetime.strptime(settings["hours"][key], "%H:%M").time() for key in ("from", "to"))
        if type(waits) is not bool or type(delay) is not int or delay <= 0 or not isinstance(records, str) or not records:
            raise ValueError("wrong setting")
        delay = datetime.timedelta(hours=delay)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise Failure(3, "settings of the laid copy missing or unreadable") from None
    if waits:
        return None
    records = Path(records)
    if not records.is_absolute() or not records.is_dir():
        raise Failure(3, "records folder of the laid copy missing or not an absolute path")
    return records, start, end, delay


def announcements(records):
    """The lines of the announcements and stops; a line that was cut off cannot be read."""
    try:
        text = (records / publish_release.DEPARTURES).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise Failure(3, "announcements and stops unreadable") from None
    parts = text.split("\n")
    cut = parts.pop()
    rows = [publish_release.departure_line(raw) for raw in parts] + ([None] if cut else [])
    for number, row in enumerate(rows, 1):
        if row is None:
            raise Failure(3, f"line {number} of the announcements and stops cannot be read")
    return rows


def scheduled(announced, start, end, delay):
    """The local time from which the announced version may leave on its own."""
    due = (datetime.datetime.fromisoformat(announced) + delay).astimezone().replace(tzinfo=None)
    minute = due.time().replace(second=0, microsecond=0)
    if start > end or start <= minute <= end:   # hours that never allow a sending leave the delay alone
        return due
    day = due.date() + datetime.timedelta(days=1 if minute > end else 0)
    return datetime.datetime.combine(day, start)


def open_line(project):
    """The line to show, None when there is none."""
    folder = laid_copy(project)
    settings = laid_settings(folder) if folder else None
    if settings is None:
        return None
    records, start, end, delay = settings
    rows = announcements(records)
    announcement = publish_release.opened(rows)
    if announcement is None:
        return None
    due = scheduled(announcement["date"], start, end, delay)
    late = datetime.datetime.now().timestamp() - due.timestamp()
    if late <= 0:
        return None
    hours = int(late // 3600)
    stop = ", stop recorded" if publish_release.stopped(rows, announcement["tag"]) else ""
    return (f"publication: {announcement['tag']} announced, still open {f'{hours} h' if hours else 'less than 1 h'} "
            f"after its scheduled time ({due:%Y-%m-%d %H:%M}){stop}")


def main(args):
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        line = open_line(args[0])
    except Failure as failure:
        print(f"open_announcement: {failure}", file=sys.stderr)
        return failure.code
    if line is None:
        return 0
    print(line)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
