# Database migrations

Production Alembic head is `f4c2a8e91b06`. The Forge home, the library pages, and the Config, Fit, Flow, Approve, Cost, QC, and Stitch pages did not add a migration.

Do not downgrade the populated database. The equipment notes on the dashboard were not inserted into `mfg_equipment`.

Disposable tests used `127.0.0.1:5437`. Production `127.0.0.1:5435` was not a test target. `hoodoo_db` was not recreated.
