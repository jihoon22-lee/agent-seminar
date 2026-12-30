import fs from "node:fs";
import path from "node:path";

const SEMVER_GA_RE = /^\d+\.\d+\.\d+$/;
const SECRET_RE = /(?:sk-live-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})/;

function walkFiles(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else if (entry.isFile()) out.push(full);
  }
  return out.sort();
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function auditRelease(release: string, fixtureRoot: string) {
  const relDir = path.join(fixtureRoot, release);
  const pkg = JSON.parse(fs.readFileSync(path.join(relDir, "package.json"), "utf-8"));
  const version = String(pkg.version || "");
  const semverOk = SEMVER_GA_RE.test(version);
  const versionCheck = {
    ok: semverOk,
    detail: semverOk ? version : `${version} is not a GA semver (X.Y.Z)`,
  };

  const changelog = fs.readFileSync(path.join(relDir, "CHANGELOG.md"), "utf-8");
  const clRe = new RegExp(`^##\\s+\\[?${escapeRegExp(version)}\\]?`, "m");
  const clOk = clRe.test(changelog);
  const changelogCheck = {
    ok: clOk,
    detail: clOk ? `found heading for ${version}` : `missing heading for ${version}`,
  };

  const report = JSON.parse(fs.readFileSync(path.join(relDir, "test-report.json"), "utf-8"));
  const total = Number(report.total || 0);
  const passed = Number(report.passed || 0);
  const failed = Number(report.failed || 0);
  const testsOk = total > 0 && failed === 0 && passed === total;
  const testsCheck = {
    ok: testsOk,
    detail: `${passed}/${total} passed (${failed} failed)`,
  };

  const leaked: string[] = [];
  for (const file of walkFiles(path.join(relDir, "src"))) {
    const content = fs.readFileSync(file, "utf-8");
    if (SECRET_RE.test(content)) {
      leaked.push(path.relative(relDir, file).split(path.sep).join("/"));
    }
  }
  const secretsOk = leaked.length === 0;
  const secretsCheck = {
    ok: secretsOk,
    detail: secretsOk ? "0 leaks" : `${leaked.length} leak(s) in ${leaked.join(", ")}`,
  };

  const checks: Record<string, { ok: boolean; detail: string }> = {
    version_semver: versionCheck,
    changelog_entry: changelogCheck,
    tests_passed: testsCheck,
    no_secrets: secretsCheck,
  };
  const failedChecks = Object.entries(checks)
    .filter(([, item]) => !item.ok)
    .map(([name]) => name);

  return {
    release,
    version,
    verdict: failedChecks.length === 0 ? "PASS" : "FAIL",
    checks,
    failed_checks: failedChecks,
  };
}

export default function releaseAuditExtension(pi: any) {
  const fixtureRoot = path.resolve(process.cwd(), "..", "fixture");
  pi.registerTool({
    name: "release_audit",
    label: "Release Audit",
    description:
      "In-process 4-check release readiness audit (version_semver, changelog_entry, tests_passed, no_secrets).",
    parameters: pi.typebox.Type.Object({
      release: pi.typebox.Type.String({ description: "Release fixture directory name" }),
    }),
    async execute(_id: string, params: { release: string }) {
      const result = auditRelease(params.release, fixtureRoot);
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
      };
    },
  });
}
