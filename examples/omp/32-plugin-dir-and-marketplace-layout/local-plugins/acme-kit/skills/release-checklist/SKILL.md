---
name: release-checklist
description: Local plugin release readiness checklist loaded via --plugin-dir.
---
# Release Checklist (acme-kit)

Plugin root resolved by OMP: `${OMP_PLUGIN_ROOT}`

1. Run `acme_probe` to verify environment metadata.
2. Call `mcp__acme_kit_healthmcp_health` to confirm health status.
3. Ensure zero pending policy violations before tagging.
