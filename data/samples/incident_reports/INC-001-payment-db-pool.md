# INC-001: Payment service 503s caused by database connection pool exhaustion

- Date: 2026-09-14
- Severity: SEV-2
- Services affected: payment-service, payment-db

## Summary
Between 10:12 and 10:51 UTC the payment service returned HTTP 503 for 42% of requests.

## Timeline
- 10:12 error rate alert fired on payment-service
- 10:20 logs show `QueuePool limit of size 5 overflow 10 reached`
- 10:31 payment-db showed 98% of max connections in use
- 10:44 DB_POOL_SIZE raised from 5 to 20 and pods restarted
- 10:51 error rate back to baseline

## Root cause
The pool was left at the default of 5 after a traffic increase. A slow reporting query held connections for up to 25 seconds, starving checkout requests.

## Resolution
Raised pool size to 20 and added a 5 second statement timeout for reporting queries.

## Follow-ups
- Alert on connection utilisation above 80%
- Add pool size to the deployment config review checklist
