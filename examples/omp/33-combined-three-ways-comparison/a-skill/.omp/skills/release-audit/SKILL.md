---
name: release-audit
description: Run deterministic 4-check release readiness audit (version_semver, changelog_entry, tests_passed, no_secrets) via bundled Python script.
---
# Release Readiness Audit Skill

Run the deterministic Python audit script for each target release under `../fixture/`:

```bash
python3 .omp/skills/release-audit/scripts/release_audit.py --release <release-name>
```

The script outputs structured JSON containing:
- `version_semver`: GA SemVer (`X.Y.Z`) check on `package.json`
- `changelog_entry`: matching heading in `CHANGELOG.md`
- `tests_passed`: `failed == 0` and `passed == total` in `test-report.json`
- `no_secrets`: zero hardcoded secret patterns (`sk-live-*`, `ghp_*`, `AKIA*`) under `src/`
