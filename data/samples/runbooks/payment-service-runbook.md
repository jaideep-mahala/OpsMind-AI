# Payment Service Runbook

## Overview
The payment service handles card authorization and talks to payment-db (PostgreSQL).

## Troubleshooting

### Connection timeouts (HTTP 503)
Symptoms: error rate above 5%, log lines containing `connection timeout` or `QueuePool limit reached`.
Likely cause: database connection pool exhaustion.
Check: active connections on payment-db, `DB_POOL_SIZE` in the service config (recommended: 20).
Resolution: raise the pool size, restart the affected pods, investigate slow queries holding connections.

### Redis unavailable
Symptoms: `ERR_CONNECTION_REFUSED` to redis:6379. The service degrades to uncached mode.
