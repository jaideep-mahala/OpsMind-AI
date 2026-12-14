# INC-002: Session loss caused by Redis memory eviction

- Date: 2026-10-02
- Severity: SEV-3
- Services affected: api-gateway, redis

## Summary
Users were logged out repeatedly for about 2 hours because Redis evicted session keys.

## Timeline
- 14:05 support tickets about random logouts
- 14:30 `evicted_keys` found climbing at about 800 keys per minute
- 14:52 maxmemory raised from 512mb to 1gb
- 16:00 a batch job that wrote cache keys without a TTL was identified and fixed

## Root cause
A nightly batch job wrote 3 million keys with no TTL, filling the 512mb maxmemory and forcing the allkeys-lru policy to evict live sessions.

## Resolution
Raised maxmemory to 1gb and added a 24 hour TTL to the batch job's keys.

## Follow-ups
- Alert when used_memory exceeds 80% of maxmemory
