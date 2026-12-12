# Benchmark

Written by `make benchmark` (ADR 0013) against the server of `make up`: gunicorn with two
workers and PostgreSQL in Docker Compose, client in a container on the same machine.

- Date: 2026-12-12
- Machine: AMD Ryzen 7 7735HS with Radeon Graphics, 16 logical CPUs, Linux 7.0.0-48-generic
- Requests: per route, one cold (the cached route removed first, so the server calls the routing service once) and 20 cached.

## Time seen by the client (ms)

| Route | Miles | Stops | Cold | Of which routing call | Cached p50 | Cached p95 |
|---|---|---|---|---|---|---|
| New York, NY to Los Angeles, CA | 2,806.3 | 7 | 2,156 | 2,093 | 59 | 105 |
| Seattle, WA to Miami, FL | 3,323.3 | 8 | 1,317 | 1,270 | 57 | 108 |
| Chicago, IL to Dallas, TX | 961.5 | 3 | 779 | 765 | 23 | 25 |
| Denver, CO to Atlanta, GA | 1,392.3 | 4 | 1,661 | 1,643 | 29 | 71 |
| Dallas, TX to Houston, TX | 238.7 | 1 | 860 | 855 | 12 | 13 |

## Server timings of the cached requests, median (ms)

| Route | resolve | route | filter | optimize | serialize |
|---|---|---|---|---|---|
| New York, NY to Los Angeles, CA | 0.0 | 12.4 | 14.4 | 22.5 | 3.8 |
| Seattle, WA to Miami, FL | 0.0 | 12.2 | 13.6 | 23.0 | 3.8 |
| Chicago, IL to Dallas, TX | 0.0 | 8.6 | 4.9 | 6.0 | 0.8 |
| Denver, CO to Atlanta, GA | 0.0 | 8.8 | 6.6 | 8.6 | 1.3 |
| Dallas, TX to Houston, TX | 0.0 | 7.7 | 1.2 | 0.3 | 0.2 |
