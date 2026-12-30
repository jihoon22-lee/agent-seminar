// 위험 명령 규칙 엔진 (ESM 순수 모듈).
// 플러그인 본체(index.ts)와 단위 테스트(tests/matcher.test.mjs)가 같은 코드를 직접 import한다.

const SEG = "[^;&|\\n]*";
const BIG_POSIX =
  "[\"']?(?:\\/\\*?|~\\/?\\*?|\\$HOME\\/?\\*?|\\$\\{HOME\\}\\/?\\*?|\\*|\\.(?:\\/\\*?)?)[\"']?";
const END = "(?=\\s|$|[;&|)])";

/**
 * 기본 규칙 표.
 * @param {{ allowForceWithLease?: boolean }} [opts]
 */
export function buildBuiltinRules(opts = {}) {
  const allowLease = opts.allowForceWithLease !== false;

  const gitPushPattern = allowLease
    ? new RegExp(
        `\\bgit\\s+push\\b${SEG}\\s(?:--force(?![-\\w])|-(?!-)[A-Za-z]*f[A-Za-z]*(?=\\s|$|[;&|)])|\\+[^\\s;&|)]+)`,
        "i",
      )
    : new RegExp(
        `\\bgit\\s+push\\b${SEG}\\s(?:--force(?:-[\\w-]+)?(?![-\\w])|-(?!-)[A-Za-z]*f[A-Za-z]*(?=\\s|$|[;&|)])|\\+[^\\s;&|)]+)`,
        "i",
      );

  return [
    {
      id: "rm-recursive-big-target",
      pattern: new RegExp(
        `\\brm\\b(?=${SEG}\\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive)\\b)${SEG}\\s${BIG_POSIX}${END}`,
        "i",
      ),
      message:
        "루트(/)·홈(~)·현재 폴더 전체(*, .)를 재귀 삭제하는 rm 명령은 차단됩니다. 구체적인 하위 경로(예: rm -rf ./dist)를 지정하세요.",
    },
    {
      id: "git-push-force",
      pattern: gitPushPattern,
      message: allowLease
        ? "git push --force / -f / +branch 는 원격 히스토리를 덮어씁니다. 꼭 필요하면 --force-with-lease 를 사용하세요."
        : "현재 프로젝트 정책(allowForceWithLease=false)에 따라 모든 강제 푸시가 차단됩니다. 새 커밋으로 되돌리거나 사용자에게 직접 실행을 요청하세요.",
    },
    {
      id: "git-reset-hard",
      pattern: new RegExp(`\\bgit\\s+reset\\b${SEG}--hard\\b`, "i"),
      message:
        "git reset --hard 는 커밋되지 않은 변경 사항을 영구 삭제합니다. git status / git stash 로 확인 후 git restore <경로> 를 사용하세요.",
    },
    {
      id: "git-clean-force",
      pattern: new RegExp(
        `\\bgit\\s+clean\\b${SEG}\\s(?:--force\\b|-(?!-)[A-Za-z]*f[A-Za-z]*(?=\\s|$|[;&|)]))`,
        "i",
      ),
      unless: /\s(?:--dry-run\b|-(?!-)[A-Za-z]*n[A-Za-z]*(?=\s|$|[;&|)]))/i,
      message:
        "git clean -f 는 추적되지 않은 파일을 영구 삭제합니다. 먼저 git clean -n 으로 목록을 확인하세요.",
    },
    {
      id: "sql-drop",
      pattern: /\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b/i,
      message:
        "DROP TABLE/DATABASE/SCHEMA 는 데이터를 영구 삭제합니다. SQL 파일로 작성해 사용자가 직접 검토 후 실행하도록 안내하세요.",
    },
    {
      id: "sql-truncate",
      pattern: /\bTRUNCATE\s+(?:TABLE\s+)?[\w."`\[]/i,
      message:
        "TRUNCATE 는 테이블의 모든 행을 삭제합니다. 마이그레이션 SQL 파일로 작성해 사용자 승인을 받으세요.",
    },
    {
      id: "sql-delete-without-where",
      pattern: /\bDELETE\s+FROM\s+[\w."`\[\]]+\s*(?:;|["']|$)/i,
      message:
        "WHERE 절이 없는 DELETE FROM 은 전체 행을 지웁니다. WHERE 조건을 명시하거나 사용자에게 확인받으세요.",
    },
    {
      id: "pipe-to-shell",
      pattern: new RegExp(`\\b(?:curl|wget)\\b${SEG}\\|\\s*(?:sudo\\s+)?(?:ba|z|da)?sh\\b`, "i"),
      message:
        "원격 스크립트를 파이프로 셸에 바로 실행(curl | sh)하는 것은 차단됩니다. 파일로 저장해 내용을 검토한 뒤 실행하세요.",
    },
    {
      id: "chmod-777-root",
      pattern: new RegExp(
        `\\bchmod\\b${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b${SEG}\\s["']?\\/(?:\\S*)?${END}` +
          `|\\bchmod\\b(?=${SEG}\\s(?:-[A-Za-z]*R[A-Za-z]*|--recursive)\\b)${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b`,
        "i",
      ),
      message:
        "루트 경로 또는 재귀(-R) 대상에 chmod 777 권한을 여는 명령은 보안상 차단됩니다. 파일 644, 디렉터리 755 같은 최소 권한을 지정하세요.",
    },
  ];
}

/**
 * opencode.jsonc 의 ctx.options 를 받아 최종 규칙 목록을 컴파일한다.
 * @param {Record<string, any>} [options]
 */
export function compileRules(options = {}) {
  const disabled = new Set(Array.isArray(options.disabledRules) ? options.disabledRules.map(String) : []);
  const builtins = buildBuiltinRules({
    allowForceWithLease: options.allowForceWithLease !== false,
  }).filter((r) => !disabled.has(r.id));

  const extras = [];
  if (Array.isArray(options.extraRules)) {
    for (const item of options.extraRules) {
      if (!item || typeof item.id !== "string" || typeof item.pattern !== "string") continue;
      if (disabled.has(item.id)) continue;
      extras.push({
        id: item.id,
        pattern: new RegExp(item.pattern, typeof item.flags === "string" ? item.flags : "i"),
        unless: typeof item.unless === "string" ? new RegExp(item.unless, "i") : undefined,
        message: String(item.message || `프로젝트 사용자 정의 규칙(${item.id})에 의해 차단되었습니다.`),
      });
    }
  }
  return [...builtins, ...extras];
}

function segmentAt(command, index) {
  let start = index;
  while (start > 0 && !/[;&|\n]/.test(command[start - 1])) start--;
  let end = index;
  while (end < command.length && !/[;&|\n]/.test(command[end])) end++;
  return command.slice(start, end);
}

/**
 * 명령 문자열을 규칙 목록과 대조한다. 매칭된 첫 규칙 객체를 반환하고, 안전하면 null 을 반환한다.
 * @param {string} command
 * @param {Array<{id: string, pattern: RegExp, unless?: RegExp, message: string}>} rules
 */
export function evaluateCommand(command, rules) {
  if (typeof command !== "string" || !command.trim()) return null;
  for (const rule of rules) {
    const match = rule.pattern.exec(command);
    if (!match) continue;
    if (rule.unless && rule.unless.test(segmentAt(command, match.index))) continue;
    return rule;
  }
  return null;
}
