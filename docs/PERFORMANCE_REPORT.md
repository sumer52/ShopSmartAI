# Performance baseline — 2026-12-28
Actual 45,650 product SQLite catalog. Python 3.12.16, Linux, 9 logical CPUs, in-process FastAPI TestClient, six real categories, 24 search and 24 recommendation requests per concurrency level; cold rank cache per level. 144 HTTP requests, no external provider calls. Bounded 25s criteria-only rank cache and top-result media attachment, invalidated at catalog import.

| concurrency | search p95 ms | recommendation p95 ms | error rate |
|---:|---:|---:|---:|
| 1 | 411.14 | 600.69 | 0% |
| 4 | 698.55 | 1096.29 | 0% |
| 8 | 1049.59 | 1228.43 | 0% |

See artifacts/test-results/performance.json for p50/p95/p99, CPU/RSS/throughput. Local target passed in this workload, not first-feedback timing, independent DB latency, production DB/network/provider latency or SLO. Run SQLITE_FILE=/path/to/disposable.sqlite python -m scripts.performance_v31. Previous pre-cache numbers not retained, no unsupported before/after claim.

## V3.2 repeat baseline
Core-only disposable SQLite copy: 45,650 actual products. 144 HTTP requests, 0 HTTP failures. Search p95 (1, 4, 8 concurrent requests): 400.19, 784.66, 1582.23 ms. Recommendation p95: 541.63, 1141.64, 2441.35 ms. At concurrency 8, peak RSS 204972 KiB, throughput 9.70 requests/s. These local in-process measurements meet the specified 2s/5s targets in this workload; no public network, provider or production measurements. Full measured report: artifacts/test-results/v32-performance.json.

## V3.3 repeat baseline (code 25b526ea8084246389cce895a1f055cf36300b55)
Reclassified actual 45,650-record isolated SQLite catalogue. In-process TestClient, same six category/price pairs, 48 requests per concurrency level, cold rank cache at each level. Final run began after the conversation audit completed; an earlier overlapping attempt was cancelled and excluded. No external calls or public production benchmark.

| Concurrency | Search p95 ms | Recommendations p95 ms | Errors / requests | Throughput req/s |
|---:|---:|---:|---:|---:|
| 1 | 511.23 | 598.63 | 0/48 | 4.31 |
| 4 | 984.01 | 1565.65 | 0/48 | 8.58 |
| 8 | 1317.23 | 2205.69 | 0/48 | 11.32 |

144 HTTP requests succeeded. Peak RSS 217,680 KiB. Search p95 below 2 seconds and recommendation p95 below 5 seconds within this local workload; not verified public production latency, provider latency or first visible feedback. See artifacts/test-results/v33-performance.json for environment, p50/p95/p99, CPU and throughput.
