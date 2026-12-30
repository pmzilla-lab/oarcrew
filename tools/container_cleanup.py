#!/usr/bin/env python3
"""Clear the container machine of what the CI and the tests leave behind, and the build cache.

    python3 tools/container_cleanup.py [--root DIR]            list what would go (default mode, removes nothing)
    python3 tools/container_cleanup.py [--root DIR] --apply    remove it

Standard library only. The tool holds the list of what it MAY remove; everything else is kept:
- containers in state "exited" for more than `min_stopped_hours` that carry one of the labels of `disposable_labels` and hold no
  volume nor folder (one that does is kept, with its image, and reported);
- images that carry the label `image_label`, whose value (the key) is not printed by `open_keys_command`, and that no remaining
  container uses; an unreadable or empty list of open keys removes no image;
- the build cache (`docker builder prune -f`, the only prune command).
An image is removed only when at least one open key matches the label of an image of the machine: keys of another shape remove none.
It never removes a volume, never uses --force, and leaves the parents of a removed image in place (--no-prune).
Second barrier: when a selected container is named in `protected_names`, or a selected image matches `protected_images`, nothing at all is
removed, no container, no image and not the build cache. A container is protected by its name only: removing it leaves its image. Each
entry that matches nothing on the machine is a line of the report.

The tool does not know whether a build or a proof is running, and an image just built has no container yet: the caller does not run it
then.

Settings: section `container_cleanup` of `workshop.json` at the root (--root, by default the tree that holds this file):
  disposable_labels (list), image_label (text), open_keys_command (list: program and arguments, run from the root, one key per line),
  protected_names (list of container names), protected_images (list: identifier, repository, tag or digest reference; no empty entry in
  either),
  free_space_command (list: a `df -Pk` of the folder of the container engine), min_stopped_hours (number), alert_free_gib (number).

Exit code: 0 when the settings are right, whatever happens with the engine (each failure is a line of the report: this cleaning never
changes the verdict of the run that calls it); 2 for usage or a missing or wrong setting, and then nothing is run.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workshop_settings  # noqa: E402

SECTION = "container_cleanup"
SETTINGS = {
    "disposable_labels": list,
    "image_label": str,
    "open_keys_command": list,
    "protected_names": list,
    "protected_images": list,
    "free_space_command": list,
    "min_stopped_hours": int,
    "alert_free_gib": int,
}
REQUIRED_NOT_EMPTY = ("image_label", "open_keys_command", "protected_names", "protected_images", "free_space_command",
                      "min_stopped_hours")
COMMAND_TIMEOUT = 600
KIB_PER_GIB = 1024 * 1024
GIB = 1024 ** 3
FINISHED_AT = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)$")


class CommandFailed(Exception):
    pass


class CommandTimedOut(CommandFailed):
    pass


def report(line):
    print(f"cleanup: {line}", flush=True)


def run(command, root):
    """The standard output of `command`; CommandFailed when it cannot run, times out or exits other than 0."""
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True, errors="replace", timeout=COMMAND_TIMEOUT,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise CommandTimedOut(command[0]) from None
    except (OSError, subprocess.SubprocessError):
        raise CommandFailed(command[0]) from None
    if done.returncode != 0:
        raise CommandFailed(command[0])
    return done.stdout


def read_settings(root):
    settings = {key: workshop_settings.read(root, SECTION, key, kind) for key, kind in SETTINGS.items()}
    for key in REQUIRED_NOT_EMPTY:
        if not settings[key]:
            raise workshop_settings.SettingsError(f"{workshop_settings.NAME}: setting {SECTION}.{key} is empty")
    for key in ("protected_names", "protected_images"):
        if not all(isinstance(entry, str) and entry.strip() for entry in settings[key]):
            raise workshop_settings.SettingsError(f"{workshop_settings.NAME}: setting {SECTION}.{key}: empty entry or entry with no text")
    if settings["alert_free_gib"] < 0 or settings["min_stopped_hours"] < 0:
        raise workshop_settings.SettingsError(f"{workshop_settings.NAME}: setting {SECTION}: negative number")
    return settings


def inspect(kind, identifiers, root):
    if not identifiers:
        return []
    try:
        return json.loads(run(["docker", kind, "inspect", *identifiers], root))
    except ValueError:
        raise CommandFailed("docker") from None


def read_engine(root):
    """(containers, images) as the engine describes them."""
    containers = inspect("container", run(["docker", "ps", "-a", "-q", "--no-trunc"], root).split(), root)
    identifiers = list(dict.fromkeys(run(["docker", "images", "-q", "--no-trunc"], root).split()))
    return containers, inspect("image", identifiers, root)


def reference_forms(reference):
    """The names under which a reference can be protected: itself, its repository, repository:tag and repository@digest."""
    name, _, digest = reference.partition("@")
    head, colon, tail = name.rpartition(":")
    repository = head if colon and "/" not in tail else name
    forms = {reference, name, repository}
    if digest:
        forms.add(f"{repository}@{digest}")
    return forms


def protected_form(entry):
    """A setting written repository:tag@digest is compared as repository@digest: the engine lists the two apart."""
    name, at, digest = entry.partition("@")
    if not at:
        return entry
    head, colon, tail = name.rpartition(":")
    return f"{head if colon and '/' not in tail else name}@{digest}"


def image_forms(image):
    forms = {image["Id"]}
    for reference in (image.get("RepoTags") or []) + (image.get("RepoDigests") or []):
        forms |= reference_forms(reference)
    return forms


def stopped_long_enough(container, limit):
    state = container.get("State") or {}
    match = FINISHED_AT.match(state.get("FinishedAt") or "")
    if state.get("Status") != "exited" or not match:
        return False
    zone = "+00:00" if match.group(2) == "Z" else match.group(2)
    finished = datetime.datetime.fromisoformat(match.group(1) + zone)
    # The engine writes year 1 for a container that never finished.
    return finished.year > 1 and finished < limit


def disposable_containers(containers, settings):
    limit = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=settings["min_stopped_hours"])
    labels = set(settings["disposable_labels"])
    return [container for container in containers
            if labels & set((container.get("Config") or {}).get("Labels") or {}) and stopped_long_enough(container, limit)]


def open_keys(settings, root):
    keys = [line.strip() for line in run(settings["open_keys_command"], root).splitlines() if line.strip()]
    # No key at all, or a line that is not one word: a doubt, never "nothing is open".
    if not keys or any(len(key.split()) != 1 for key in keys):
        raise CommandFailed(settings["open_keys_command"][0])
    return set(keys)


def sort_images(images, used, keys, image_label):
    """(images to remove, unused images without the label). `keys` is None when the open keys are unknown."""
    removable, others = [], []
    for image in images:
        if image["Id"] in used:
            continue
        labels = (image.get("Config") or {}).get("Labels") or {}
        if image_label not in labels:
            others.append(image)
            continue
        key = labels.get(image_label)
        if keys is None or key == "" or key in keys:
            continue
        removable.append(image)
    return removable, others


def unmatched_entries(containers, images, settings):
    """The protected entries, as (setting, entry), that match nothing on the machine."""
    names = {container.get("Name", "").lstrip("/") for container in containers}
    forms = set().union(*(image_forms(image) for image in images))
    return ([("protected_names", entry) for entry in settings["protected_names"] if entry not in names]
            + [("protected_images", entry) for entry in settings["protected_images"] if protected_form(entry) not in forms])


def protected_hits(containers, images, settings):
    """The names of the selected items that the settings protect."""
    names = set(settings["protected_names"])
    protected = {protected_form(entry) for entry in settings["protected_images"]}
    hits = []
    for container in containers:
        name = container.get("Name", "").lstrip("/")
        if name in names:
            hits.append(f"container {name}")
    for image in images:
        if image_forms(image) & protected:
            hits.append(f"image {image_title(image)}")
    return hits


def image_title(image):
    return (image.get("RepoTags") or [image["Id"].partition(":")[2][:12] or image["Id"]])[0]


def remove(command, title, apply, root):
    """True when the item is gone (or would go, in list mode)."""
    if not apply:
        report(f"to remove: {title}")
        return True
    try:
        run(command, root)
    except CommandTimedOut:
        report(f"removal with no answer from Docker in time, outcome unknown: {title}")
        return False
    except CommandFailed:
        report(f"kept, removal refused by Docker: {title}")
        return False
    report(f"removed: {title}")
    return True


def clean_objects(settings, apply, root):
    """Containers then images. Nothing of either is removed when the engine cannot be read or a protected item is selected."""
    try:
        containers, images = read_engine(root)
    except CommandFailed:
        report("containers and images not read: nothing removed")
        return
    for setting, entry in unmatched_entries(containers, images, settings):
        report(f"protection with no match on the machine: {setting} \"{entry}\"")
    doomed = disposable_containers(containers, settings)
    try:
        keys = open_keys(settings, root)
    except CommandFailed:
        keys = None
        report("open keys unreadable: no image removed")
    labelled = {labels[settings["image_label"]] for labels in ((image.get("Config") or {}).get("Labels") or {} for image in images)
                if settings["image_label"] in labels}
    if keys is not None and labelled and not keys & labelled:
        keys = None
        report("no open key matches a labelled image: no image removed")
    gone = {container["Id"] for container in doomed}
    used = {container.get("Image") for container in containers if container["Id"] not in gone}
    removable, others = sort_images(images, used, keys, settings["image_label"])
    if others:
        size = sum(image.get("Size") or 0 for image in others) / GIB
        report(f"unused images without the label, kept: {len(others)}, {size:.1f} GiB in total")
    hits = protected_hits(doomed, removable, settings)
    if hits:
        report(f"protected item in the selection, no container, image or build cache removed: {', '.join(hits)}")
        return False
    for container in doomed:
        title = f"container {container.get('Name', '').lstrip('/')}"
        if container.get("Mounts"):
            report(f"kept, holds a volume or a folder: {title}")
            used.add(container.get("Image"))
            continue
        if not remove(["docker", "rm", container["Id"]], title, apply, root):
            used.add(container.get("Image"))
    for image in removable:
        if image["Id"] not in used:
            remove(["docker", "image", "rm", "--no-prune", image["Id"]], f"image {image_title(image)}", apply, root)


def free_gib(settings, root):
    """Free space in GiB (fourth field of the second line of `df -Pk`), or None."""
    try:
        return int(run(settings["free_space_command"], root).splitlines()[1].split()[3]) / KIB_PER_GIB
    except (CommandFailed, IndexError, ValueError):
        return None


def report_free_space(moment, settings, root):
    free = free_gib(settings, root)
    if free is None:
        report(f"free space {moment}: not measured")
    else:
        report(f"free space {moment}: {free:.1f} GiB")
    return free


def clean(settings, apply, root):
    report("removal" if apply else "list only, nothing is removed (--apply to remove)")
    free = report_free_space("before", settings, root)
    # A protected item in the selection stops every removal, the build cache included.
    if clean_objects(settings, apply, root) is not False:
        if not apply:
            report("to remove: build cache")
        else:
            try:
                run(["docker", "builder", "prune", "-f"], root)
                report("removed: build cache")
            except CommandTimedOut:
                report("build cache: no answer from Docker in time, outcome unknown")
            except CommandFailed:
                report("build cache kept, removal refused by Docker")
    if apply:
        free = report_free_space("after", settings, root)
    if free is not None and free < settings["alert_free_gib"]:
        report(f"ALERT: less than {settings['alert_free_gib']} GiB free")


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Remove the leftovers of CI and tests, and the build cache.")
    parser.add_argument("--apply", action="store_true", help="remove; without this option, list only")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="tree that holds workshop.json")
    options = parser.parse_args(arguments)
    root = Path(options.root)
    try:
        settings = read_settings(root)
    except workshop_settings.SettingsError as error:
        print(f"cleanup: {error}", file=sys.stderr)
        return 2
    clean(settings, options.apply, root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
