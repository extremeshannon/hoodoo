# Database migrations

## New revision

`f4c2a8e91b06` revises `ae215337cda0`.

Upgrade creates only:

- `forge_agents`
- `forge_documents`
- `forge_events`
- `forge_screenshots`
- `forge_action_resolutions`
- `forge_notification_prefs`

Downgrade drops those tables and nothing else. Screenshot files, if any, stay in the private storage root until a separate cleanup.

The revision has been applied only to the disposable database on `127.0.0.1:5437`. It has not been applied to production. Do not downgrade the production database.

## Do not apply

`d4a8c1e72b06` is from the earlier accounts branch and is not in `cursor/forge-monitor`. The disposable database was still stamped with it, so that database was dropped and recreated before the tests. Production was not dropped. Do not stamp production to this Forge revision until the branch is the deployed code.

Production remains at `ae215337cda0` from the manufacturing handoff that is already live. The Forge migration is the next revision after that, so a future authorized deploy has one head.
