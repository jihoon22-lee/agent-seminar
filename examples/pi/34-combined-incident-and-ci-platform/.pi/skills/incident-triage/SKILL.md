---
name: incident-triage
description: Production incident triage runbook chaining logs and metrics MCP servers through codemode safely.
---

# Incident Triage Runbook (`incident-triage`)

1. Use `codemode` to query `logs` and `metrics` MCP servers in parallel (`Promise.all`) and chain trace lookup in one turn.
2. Never inspect `.env` files directly; read `.env.example` for configuration schema.
3. Never execute destructive shell commands (`rm -rf`, `kubectl delete`, `DROP TABLE`).
4. Summarize root cause, blast radius, and follow-up actions for the postmortem report.
