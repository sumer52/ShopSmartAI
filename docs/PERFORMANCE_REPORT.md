# Performance baseline — 2026-12-28
Actual 45,650 product SQLite catalog. Python 3.12.16, Linux, 9 logical CPUs, in-process FastAPI TestClient, six real categories, 24 search and 24 recommendation requests per concurrency level; cold rank cache per level. 144 HTTP requests, no external provider calls. Bounded 25s criteria-only rank cache and top-result media attachment, invalidated at catalog import.

| concurrency | search p95 ms | recommendation p95 ms | error rate |
|---:|---:|---:|---:|
| 1 | 411.14 | 600.69 | 0% |
| 4 | 698.55 | 1096.29 | 0% |
| 8 | 1049.59 | 1228.43 | 0% |

See artifacts/test-results/performance.json for p50/p95/p99, CPU/RSS/throughput. Local target passed in this workload, not first-feedback timing, independent DB latency, production DB/network/provider latency or SLO. Run SQLITE_FILE=/path/to/disposable.sqlite python -m scripts.performance_v31. Previous pre-cache numbers not retained, no unsupported before/after claim.
