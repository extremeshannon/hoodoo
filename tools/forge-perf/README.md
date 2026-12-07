# Forge performance regression tooling

Pytest guards (run with the normal suite): `backend/tests/test_performance_guards.py`
(bounded document queries, lazy scripts, request dedupe, asset-cache safety, thumbnail cache).

Browser budget (run against an isolated clone, never with production credentials unless a temporary account is authorised):

    BASE=http://127.0.0.1:8770 PERF_USER=... PERF_PASS=... PRODUCT_ID=<uuid> node measure.js out.json
    python3 check_budget.py out.json
