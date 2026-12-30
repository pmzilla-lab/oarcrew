# Depth by level

The highest criterion sets the level. State it in one line with its reason. The thresholds are a starting point.

| | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| Users | the owner or a few people | a team or an organisation | several client organisations |
| Data | low sensitivity | personal or internal | isolated per client, payments |
| Acceptable outage | a day | a few hours | under an hour |
| Default shape | local app, or app and a managed service | modular monolith and one relational database | modular monolith, isolation per client, background tasks if needed |
| Security | short check list | threats on exposed flows | threats on every flow and isolation tests |
| Rollout | simple deployment | staging and rollback | progressive rollout, migration without downtime |
| Watching | logs and an outage alert | metrics and alerts | service objectives per journey |

Splitting into separate services is never the default: each needs a measured reason (very different load, separate team, required isolation).

The depth changes how much is written, never whether a protection of real data is kept.
