# Payment Service Architecture Spec

- Module: `payment-ledger`
- Phase Gate: Read-only research must complete before enabling `write`/`edit`/`bash`.
- Invariant: Every ledger mutation requires an idempotency key.
