# Payments architecture
The payments service owns payment authorization. Call POST /v1/payments with an idempotency key. Verify the caller's bearer token at the gateway before dispatch. Never log card data.

## Caching
Use @acme/redis-client for caching short-lived checkout sessions. The wrapper enforces TLS and service authentication. Keep the ledger in PostgreSQL as the source of truth.
