# Workshop versions

The commit that writes the number in `VERSION` is the version: a project names it by its identifier.

## Version 2.0.2

The first public version. What held for one product only is now a setting or generic text.

1. **New optional settings** of `workshop.json`: `limits.reserved_actions`, `limits.closed_paths`, `limits.audit_closed_paths`, `limits.audit_readable_files`, `limits.structure_only_files`, `limits.protective_suites`, `limits.masking_threshold`, `limits.required_settings`, `documents.demo_journey` and `documents.readme_sections` (see the [guide](setup.md#the-optional-settings)).
2. **Generic text.** The sheets, commands, common block and process rules say "the real tracker", "the paid evaluation set", "the project's assistants" and "the push envelope".

What to know when changing version:

- Fill the new settings in the same change that adopts this version: an earlier version refuses a key it does not know in the sections `tools` and `limits`.
- List in `limits.required_settings` the optional settings your project cannot do without: the install then fails when one is missing or empty.
- Without `limits.protective_suites`, the control of the protective suites counts as NOT PASSED.
- The own checks of `/audit` no longer name any item of one product: add yours to the file of `documents.audit_checks`.
- Run `install_sheets.py <project> --unset`, then copy the rendered sheets, commands, skills and common block again.

Tested with Python 3.14 and 3.15.
