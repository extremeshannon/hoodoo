# Website architecture

Updated 2026-12-04.

`www.hoodooak.com` is the Hoodoo Alaska storefront. `forge.hoodooak.com` is the manufacturing host. Both proxy to the same API. On the forge host, `/` redirects to `/forge` after staff sign-in.

`/forge` is the staff home. It reads stored manufacturing counts and the Forge Monitor dashboard. `/forge/monitor` is the phone monitor. `/forge/agents` issues the ingest credential. `/manufacturing` routes are unchanged.

Modules without a screen are marked not available. There is no second file vault. Production, In Work, and Archive remain the stored organization stages.

Colors are charcoal `#111318` and forge orange `#F97316`. No registered-mark symbol is used.
