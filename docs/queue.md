# Checking the queue

`tools/queue_check.py` checks the queue of a project: one file where the order of the work and the content of each release are written
and approved. It reads that file and a JSON export of the tickets, writes nothing and calls no network. It is not part of the run
before a push.

    python3 -I <version>/tools/queue_check.py <project>           # one line per gap
    python3 -I <version>/tools/queue_check.py <project> --short   # one line in all, or nothing (morning report)

Exit codes: 0 no gap, 1 gaps, 2 usage, 3 queue or export unreadable, malformed or too old, 78 settings refused.

## Settings

In `workshop.json`, at the root of the project (invented values). A path is relative to that root, absolute or `~/...`. `ready` and
`statuses` holds every status name the export can write, spelled as it writes them; `ready` and `started`, taken from it, are those of
a subject that can be started and of a subject under way. A name outside `statuses`, in the settings or in the export, stops the check.
`max_age_days` is the oldest export accepted, counted from its `date`: `0` accepts today's only.

    "queue": {"file": "docs/queue.md", "tickets": "~/exports/tickets.json", "max_age_days": 0,
              "statuses": ["Backlog", "To do", "Code", "Review", "Delivered"], "ready": ["To do"], "started": ["Code", "Review"]}

## The queue file

    # A comment: a line that starts with "#" but not with "##" or "#<number>".
    ## Alpha
    R-12
    - R-15 | ahead: urgent fix of the sign-in
    #40
    ## Beta
    R-20

The order of the lines is the order of the work, across releases. `## <name>` opens a release; the name is the milestone title of the
tickets. An entry is `R-<n>` (the start of the ticket title) or `#<number>`, with an optional `- ` before it. `| ahead: <reason>` says
on one line why a subject was started before a ready one (blocked, dependency, urgent fix). The file needs at least one `##` line.
Any other line stops the check.

## The export

`{"date": "YYYY-MM-DD", "issues": [...]}`, open **and closed** tickets, each with `number`, `title`, `state` (`open` or `closed`),
`status` (`null` when the ticket has none: neither ready nor started), `milestone` (`null` or an object with `title`), `parent`
(`null` for a subject, else its number) and `blocked_by` (ticket numbers). `R-<n>` names the ticket without parent: sub-tickets whose
title starts the same way do not take it.

## What is reported

| Gap | Rule |
|---|---|
| unknown reference | an entry, or a dependency of an entry, that the export does not hold; a `##` release no ticket carries |
| listed twice | two entries for one ticket |
| closed but still queued | the ticket of an entry is closed |
| placed before its dependency | an open blocker sits lower in the queue, or is not in it (a sub-ticket counts as its subject, however many parents up) |
| started ahead without a reason | a started subject sits below a ready one, not started and with no open blocker, and has no `ahead:` |
| started but not in the queue | an open, started ticket without parent is in no entry, whatever its release |
| in a release but not in the queue | another open ticket without parent, whose release has a `##` line, is in no entry |
| queued under another release | the entry is not under the release of its ticket, or its ticket has none |

## Limits

- "Started" is the status at the time of the export: the export holds no start date, so the order in which two subjects were started is
  unknown, and a subject started ahead and already closed only shows as closed.
- The export is dated to the day: with `0`, one made earlier the same day is accepted. Make it just before.
- A release with no `##` line is not checked for missing tickets.
- A started sub-ticket whose subject is neither started nor in the queue is not reported as started.
- An entry above the first `##` line whose ticket has no release is not reported as queued under another release.
