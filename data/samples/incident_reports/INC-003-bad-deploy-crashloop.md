# INC-003: Checkout outage caused by a bad deployment (CrashLoopBackOff)

- Date: 2026-11-05
- Severity: SEV-1
- Services affected: payment-service, api-gateway

## Summary
Release 1.15.0 of payment-service crashed on startup and the api-gateway returned 502 for all checkout requests for 18 minutes.

## Timeline
- 09:02 payment-service 1.15.0 rolled out
- 09:04 pods entered CrashLoopBackOff, 502 errors began
- 09:10 logs showed `KeyError: 'PAYMENT_API_KEY'`
- 09:20 rolled back to 1.14.2 with `kubectl rollout undo`

## Root cause
Release 1.15.0 required a new environment variable PAYMENT_API_KEY that was missing from the production deployment config.

## Resolution
Rolled back to 1.14.2, then added the secret and redeployed 1.15.0 the next day.

## Follow-ups
- Add a startup config validation step to CI
- Use a canary rollout for payment-service
