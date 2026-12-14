# Demo Platform: Architecture Overview

## Services
- api-gateway: nginx, routes traffic and terminates TLS
- payment-service: authorizes card payments, uses payment-db (PostgreSQL) and redis
- order-service: creates orders and publishes events

## Dependencies
payment-service depends on payment-db and redis. api-gateway depends on every backend service. If redis is down, payment-service degrades to uncached mode and api-gateway cannot validate sessions.

## Data stores
- payment-db: PostgreSQL 15, max_connections 100
- redis: 7.x, maxmemory 512mb originally
