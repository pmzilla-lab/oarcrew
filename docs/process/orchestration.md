# Orchestration
This is a model of the sequence of the work: adapt it to your project. Its sections bear the numbers that the sheets and commands cite, hence the gaps.

In a project that lays this model, a push is the author's own gesture unless a push envelope is declared (`tools.push_envelope`). The workshop repository alone also publishes through the publication command (rule B1).

## 12. Life of a ticket

The scripts move the ticket (`tools/ticket_life.py`, rule W34 of the process rules). At the opening of its worktree it takes `Spec`, while its specification is not validated, or `Code`; the validation of the specification gives `Code`; an independent review puts it in Review, and a question or a gesture asked of the user puts it in Waiting. A push comments it and closes nothing: the green pass delivers and closes it, and no session closes it after the merge. A session records only the events that rule W34 lists; any other write to the tracker waits for the user's yes. A write whose result is unknown stops further writes until the user has checked.

After the closing comes the weeding check: look for what the change replaced (files, settings, texts, commands) and is still there, and list it.

## 13. Sandbox and envelopes

The setting `sandbox.signal` names a file: present, the sandbox is active and only frozen envelopes run, each alone in its call; absent, there is no sandbox. Its absence is not a fault.

No tool is listed yet. Codes 96 and 97 of an envelope stop the point: nothing is retried in another form. Write here what each of them means when your envelope prints them.

## 14. Edition suite

After a change is archived and before its commit, run the suite named `build_edition` with the command of `tools.suites`. A red suite stops the commit. In a project that has no suite `build_edition`, the control counts as not passed: say so, and commit nothing on the strength of it.

## 17. Finishing route

The finished branch is handed to Janus, in this order: first, when the path is sensitive, the review by Argus; then the local run before the push; then the push envelope. A branch that touches the settings under `.claude/` or a `CLAUDE.md` goes to the user, who pushes it. A session runs none of these steps for another role.

## 19. Push envelope

The push envelope is the program named in `tools.push_envelope`, held by Janus, in its single form. It refuses with:

- 91: a change that loosens a protection of real data; it goes back to the user;
- 92: a path that stays with the user's own gesture, such as the settings under `.claude/` or a `CLAUDE.md`;
- 94: a push refused after the local branch moved; report it at once, with the command that reverts;
- 95: a condition not met (fast-forward, record of the run, review of a sensitive path); the point stops until the state it names has changed.

Without a push envelope (no `tools.push_envelope`), no session pushes, except through the publication command of rule B1, which serves the private workshop repository only and refuses a public one: the push is the user's own gesture.
