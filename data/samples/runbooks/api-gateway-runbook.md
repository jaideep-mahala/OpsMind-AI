# API Gateway Runbook

## Overview
The api-gateway (nginx-based) terminates TLS and routes /v1/* requests to backend services.

## Troubleshooting

### 502 Bad Gateway
Symptoms: nginx error log shows `connect() failed (111: Connection refused) while connecting to upstream`.
Likely cause: the upstream pods are not Ready, often after a bad deployment.
Check: `kubectl get pods -n production` and `kubectl rollout status deploy/<service>`.
Resolution: if a rollout is failing, roll back with `kubectl rollout undo deploy/<service>` after engineer approval.

### 504 Gateway Timeout
Symptoms: requests take exactly 60 seconds and then fail.
Likely cause: `proxy_read_timeout` is 60s and the upstream is hanging on slow database queries.
Resolution: find the slow upstream and fix its queries. Do not simply raise the timeout.
