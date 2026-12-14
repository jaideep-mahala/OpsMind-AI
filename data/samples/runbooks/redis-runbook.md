# Redis Runbook

## Overview
Redis (redis:6379) is the session cache and rate-limit store for api-gateway and payment-service.

## Troubleshooting

### Memory pressure and evictions
Symptoms: `evicted_keys` rising, `used_memory` near `maxmemory`, login sessions dropping.
Likely cause: maxmemory too low for the working set, or keys written without a TTL.
Check: `redis-cli INFO memory` and `redis-cli INFO stats | grep evicted_keys`.
Resolution: raise maxmemory (current policy is allkeys-lru), find keys without a TTL using `redis-cli --scan`, and add TTLs.

### High latency
Symptoms: p99 command latency above 50 ms, slowlog entries.
Likely cause: `KEYS *` or other O(N) commands issued by a client.
Resolution: replace KEYS with SCAN and inspect `redis-cli SLOWLOG GET 10`.
