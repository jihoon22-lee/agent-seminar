---
name: pr-audit
description: Production CI/PR audit and incident triage runbook combining AST TTSR scan, read-only CI MCP logs, and strict JSON verdict yield.
---
# CI / PR Audit Runbook

1. Inspect AST policy scan findings from `omp ttsr scan --json pr_fixture`.
2. Query read-only CI telemetry via `mcp__pr_ci_get_ci_logs` and `mcp__pr_ci_get_pr_diff` (`--only-mcp pr_ci` excludes `deploy_ops`).
3. Never read `.env`; use `.env.example` for configuration references.
4. Use dedicated tools (`read`, `grep`, `glob`) instead of `cat`/`grep` in `bash` (`bashInterceptor.enabled: true`).
5. Submit the final verdict strictly via the `yield` tool conforming to `pr-verdict.schema.json`.
