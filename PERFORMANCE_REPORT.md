# Performance report

The baseline API came from `c1d6a57`. Both revisions used FastAPI TestClient,
the restricted runtime login and the same disposable PostgreSQL 16 dataset
with 36,000 orders, 12,000 customers and 4,000 cash postings for one business.
The baseline API was measured on the subsequently indexed schema to hold the
dataset and database constant. Each case used five warmups and 30 serial
measurements. Timings include application validation and serialization.
They exclude browser rendering and cross-region network latency. SQLAlchemy
counted explicit SQL statements including the transaction timeout setup.

| Read | SQL before → after | JSON bytes before → after | Before p50 / p95 / p99 (ms) | After p50 / p95 / p99 (ms) |
|---|---:|---:|---:|---:|
| First Orders page with customer labels | 12 → 4 | 839,336 → 11,339 | 105.65 / 139.16 / 156.74 | 6.46 / 8.65 / 10.28 |
| Next Orders page | 7 → 4 | 10,532 → 11,334 | 7.24 / 8.08 / 8.78 | 7.64 / 10.80 / 11.09 |
| Customer directory → first buyer page | 6 → 4 | 828,801 → 1,803 | 104.47 / 140.96 / 145.20 | 7.05 / 10.64 / 12.23 |
| Cash ledger → first posting page | 6 → 4 | 1,922,879 → 12,510 | 68.26 / 121.11 / 139.62 | 6.98 / 8.59 / 9.79 |
| Buyer search | — → 4 | — → 1,746 | — | 17.08 / 18.78 / 19.90 |
| Order search | — → 4 | — → 11,285 | — | 24.27 / 27.58 / 29.72 |
| Cash posting search | — → 4 | — → 7,482 | — | 16.13 / 22.00 / 52.21 |

`EXPLAIN (ANALYZE, BUFFERS)` measured 0.45 ms on the first orders data query,
0.06 ms for the buyer page and 0.24 ms for the latest cash postings. The
selective synthetic search term used in the three searches measured 10.27 ms
for buyers, 15.82 ms for orders and 9.45 ms for cash postings on the warmer run.
A prior cold order search plan took 138.25 ms. Order continuation carried buyer
names, reduced SQL count and took slightly longer locally in this sample.
Text contains search can still scan substantial portions of a large tenant.

The sample used a `needle` term placed in every 251st customer and cash-posting
reference, orders spread across 365 dates, and a 25-row page size. For
replication, sign in as the seeded business owner. Measure the original
`GET /orders` followed by `GET /customers` for the initial register, and the
new `GET /orders` alone. Capture the final statement and parameters using
SQLAlchemy `before_cursor_execute`, then explain them in a restricted
transaction with the same tenant scopes. Use the returned cursor for page two.

The committed benchmark reproduced these paths on a fresh disposable cluster
and ran 60 additional search requests at up to four concurrent requests sharing
one session. It measured p50 95.61 ms, p95 182.19 ms and p99 233.82 ms at
35.42 requests per second. Same-session activity updates still serialize under
load. The rate is local and does not establish hosted capacity.

```sh
cd backend
ORDERFIT_MOBILE_TEST_NATIVE=1 uv run --locked python tests/benchmark_register_reads.py
```

Use the native PostgreSQL tools on PATH or omit the environment flag to use
Docker. The benchmark provisions its own cluster and discards it afterward.

## Browser export

| Asset | Baseline | Candidate |
|---|---:|---:|
| Total raw web JavaScript | 2,478,149 B across 32 files | 2,506,319 B across 35 files |
| Raw entry JavaScript | 1,134,958 B | 1,144,556 B |
| Exported font assets | 8,516,032 B across 24 files | 3,417,356 B across 9 files |

The browser passed a request-count assertion that opening and paging Orders
does not fetch the customer directory. Search parameters are part of
business-scoped query keys. Obsolete fetches are cancellable, and inactive
filtered caches expire after one minute. Read retries are limited to a single
transient failure retry with jitter. Existing financial write recovery retains
its idempotency and version checks.

The cash register now loads obligation and obligation-history rows in 25-row
cursor pages. Settlement and cancellation details are queried only for the
current obligation page, and cancellation editing filters obligations to the
selected order. Legacy collection endpoints remain available for compatibility,
and forecast evaluation still scales with the business's financial history;
this change bounds register responses without closing finding F13.

On the cold sign-in route at 1366 × 768, 12 fresh Chromium contexts per build
measured median FCP of 784 → 792 ms, LCP of 796 → 808 ms, and CLS of
0.01 → 0.01. Median JS heap after the fonts loaded was 12,678 → 12,617 KiB.
Both exports used the same loopback static server on this host, with no CPU
or network throttling. These samples do not establish field Web Vitals,
interaction latency, production cache hit rates or hosted pool sizing.
[AWS Performance Efficiency](https://docs.aws.amazon.com/wellarchitected/latest/performance-efficiency-pillar/)
[TanStack Query cancellation](https://tanstack.com/query/latest/docs/framework/react/guides/query-cancellation)
