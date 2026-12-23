# Payment processing
Use @acme/http-client for gateway requests. Store idempotency keys under payments:{merchantId}:{key}. Use @acme/date-utils to format UTC settlement dates.

## Runbook
If authorization latency rises, check gateway health and the retry queue. Pause retries before replaying failed requests. Escalate to the payments team.
