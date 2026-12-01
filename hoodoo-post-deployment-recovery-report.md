# Post-deployment recovery

## Generations

| Recovery point | Contents | Verified |
| --- | --- | --- |
| `HAK-20261130T152053` | Database, website, configuration, manufacturing | Yes. This is the pre-deploy generation and it was left in place. |
| `HAK-20261130T124956` | Database only | No. It is not a complete recovery point. |
| `HAK-20261130T152709` | Database, website, configuration, manufacturing | Yes. This is the post-deploy generation. |

`HAK-20261130T152709` sizes: database 2,300,224 bytes, website 202,164,267 bytes, configuration 61,483 bytes, manufacturing 10,283 bytes. The verify job set `verified` true on all four archives. The decrypted database archive matched its stored checksum. The recovery key was not printed.

## Isolated restore

The database archive was restored into a new Postgres container on `127.0.0.1:5438`. Restore exit code was 0.

- Alembic `b5f2c7a81d64`.
- 17 products.
- 229 retail units.
- Storefront false, live payments false, email `sink`.

The deployed application was started against that database on port 8016. `/api/health` returned 401, the same staff gate as production. The plaintext dump, the isolated database, and the temporary application container were removed after the check.

## Rollback

`HAK-20261130T152709` can restore the current deployed database. `HAK-20261130T152053` can restore the database from immediately before the phase 11–15 migrations. Do not downgrade the populated production database. Offline copies of the recovery key are still unconfirmed. Fingerprint `1b2154d6bc1182a6`.
