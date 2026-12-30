---
name: release-audit
description: Deterministic release-readiness audit checking GA semver, changelog entry, test results, and hardcoded secrets.
---

# Release Readiness Audit (`release-audit`)

Run the deterministic check script via `bash` for each target release under `../fixture`:

```bash
python3 .pi/skills/release-audit/scripts/release_audit.py --release <release-name>
```

Never guess verdicts from partial file reads; always report the exact JSON output from `release_audit.py`.
