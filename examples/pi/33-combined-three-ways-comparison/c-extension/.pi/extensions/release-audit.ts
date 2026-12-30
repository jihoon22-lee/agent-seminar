import fs from "node:fs";
import path from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const SEMVER_GA_RE = /^\d+\.\d+\.\d+$/;
const SECRET_RE = /sk-live-[A-Za-z0-9]{8,}/g;

function walkFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else if (entry.isFile()) out.push(full);
  }
  return out;
}

function auditRelease(fixtureRoot: string, release: string) {
  const target = path.join(fixtureRoot, release);
  const pkg = JSON.parse(fs.readFileSync(path.join(target, "package.json"), "utf-8"));
  const version = String(pkg.version ?? "");
  const versionOk = SEMVER_GA_RE.test(version);

  const changelog = fs.readFileSync(path.join(target, "CHANGELOG.md"), "utf-8");
  const heading = `## [${version}]`;
  const changelogOk = changelog.includes(heading);

  const tests = JSON.parse(fs.readFileSync(path.join(target, "test-report.json"), "utf-8"));
  const total = Number(tests.total ?? 0);
  const passed = Number(tests.passed ?? 0);
  const failed = Number(tests.failed ?? 0);
  const testsOk = total > 0 && failed === 0 && passed === total;

  const leakFiles: string[] = [];
  let leakCount = 0;
  for (const fp of walkFiles(path.join(target, "src"))) {
    const matches = fs.readFileSync(fp, "utf-8").match(SECRET_RE);
    if (matches && matches.length > 0) {
      leakCount += matches.length;
      leakFiles.push(path.relative(target, fp).replace(/\\/g, "/"));
    }
  }
  const secretsOk = leakCount === 0;

  const checks = {
    version_semver: {
      ok: versionOk,
      detail: versionOk ? version : `non-GA version: ${version}`,
    },
    changelog_entry: {
      ok: changelogOk,
      detail: changelogOk ? `found ${heading}` : `missing ${heading}`,
    },
    tests_passed: {
      ok: testsOk,
      detail: testsOk ? `${passed}/${total} passed` : `${passed}/${total} passed (${failed} failed)`,
    },
    no_secrets: {
      ok: secretsOk,
      detail: secretsOk ? "0 leaks" : `${leakCount} leak in ${leakFiles.join(", ")}`,
    },
  };
  const failedChecks = Object.entries(checks)
    .filter(([, v]) => !v.ok)
    .map(([k]) => k);

  return {
    release,
    verdict: failedChecks.length === 0 ? "PASS" : "FAIL",
    checks,
    failed_checks: failedChecks,
  };
}

export default function releaseAuditExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "release_audit",
    label: "Release Audit",
    description: "대상 릴리스의 버전·체인지로그·테스트·시크릿 유출을 검사해 결정적 PASS/FAIL 판정 JSON을 반환한다.",
    promptSnippet: "Run deterministic release readiness audit (version, changelog, tests, secrets)",
    parameters: Type.Object({
      release: Type.String({ description: "검사할 릴리스 디렉터리 이름 (예: v2.4.0-ready, v2.5.0-broken)" }),
    }),
    async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
      const fixtureRoot = path.resolve(ctx.cwd, "../fixture");
      const verdict = auditRelease(fixtureRoot, params.release);
      return {
        content: [{ type: "text", text: JSON.stringify(verdict) }],
        details: verdict,
      };
    },
  });
}
