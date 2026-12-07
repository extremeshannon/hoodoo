# Final performance acceptance — 2026-12-07 (post sync recovery)

**Status: accepted** for Forge UI and API targets, with manufacturing sync now operating without multi-minute page stalls.

Measurements: authenticated production via temporary account (deactivated after test; credential not stored). Desktop 1440×900 and iPhone 13 emulation. **While corrected Dropbox sync was running** (~24 min elapsed, ~1,750 files linked).

## Results vs targets (cold settled ms, production)

| Page | Desktop | iPhone 13 | Target | vs Phase 1 prod (stuck sync) |
|---|---|---|---|---|
| Forge home | 1,124 | 910 | &lt; 2 s dashboard-class | 12,586 → **1.1 s** |
| Design Library | 1,639 | 1,377 | &lt; 2 s | 8,082 → **1.6 s** |
| Manufacturing Files | 1,270 | 1,183 | &lt; 2 s | 11,508 → **1.3 s** |
| Products (forge) | 922 | 705 | &lt; 1 s nav | 30,210 → **0.9 s** |
| Command Center | 2,088 | 732 | &lt; 2 s | 2,523 (similar) |
| Computers | 862 | 748 | &lt; 1 s | ~1.2 s |
| AI Agents | 777 | 719 | &lt; 1 s | ~1.0 s |
| Manufacturing dashboard | 621 | 611 | &lt; 2 s | 7,546 → **0.6 s** |

Phase 1 **clone** baselines (worst offenders): Command Center 23.6 s; Forge monitor 29.3 s; Products 5.2 s — all addressed in commits `00e8617` + `7b59218`.

## Concurrent sync

With batch commits active, DB probes during browsing stayed **2–8 ms** on file tables; Forge pages above remained sub-2 s. Synchronization **can run concurrently** without the previous order-of-magnitude regression.

## Regression safety

- Full pytest suite: **192 passed** (includes `test_performance_guards.py`).
- Browser budget tool: `tools/forge-perf/check_budget.py` (clone).

## Residual items

- Command Center desktop cold ~2.1 s (first overview API ~1.5 s); warm loads ~0.8 s.
- Hourly full Dropbox crawl remains heavy operationally but no longer blocks readers via a single transaction.

