# Hoodoo Phase 5 material and thread libraries

Recorded 30 November 2026. `hoodoo_db` was not recreated.

## Checklist assignments

The proposed process assignments were approved for all 17 products. 112 requirements that those processes do not use are now `not_applicable`. 857 requirements remain `not_started`. None were marked complete. All 17 products remain in the concept lifecycle.

## Recovery key

The key file is `/home/ubuntu/hoodoo-secrets/backup.key`. It is not text and it is not in git. To put it in a password manager, run this in a private terminal on the server:

```
/home/ubuntu/projects/hoodoo/ops/export-backup-recovery-key.sh
```

Copy the printed line into the password manager, check that the fingerprint is `1b2154d6bc1182a6`, then run `clear`. The key is not written into this report.

## Libraries

Production Alembic is `d5a1e8c04b27`. Materials and Thread are enabled in Manufacturing. Seven material categories are seeded: fabric, webbing, binding, zipper, hardware, consumable, and stabilizer. There are 0 materials and 0 thread colors. Shop products remain 17.

A material variant can be linked to a pattern piece. A thread color keeps the manufacturer number as text, so `010` and `10` stay different. A thread substitution is stored unapproved until someone approves it. Embroidery designs can record a thread step. Width, weight, composition, and spool size stay unset until they are entered.

This phase does not purchase material, store costs, or change shop inventory.
