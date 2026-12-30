// PI-28: 순수 ESM 위험 명령 규칙 엔진 (9개 카테고리 + 따옴표 오탐 방지).
// Pi 확장(.pi/extensions/danger-guard/index.ts)과 단위 테스트(tests/rules.test.mjs)가 동일 모듈을 직접 import한다.

const SEG = "[^;&|\\n]*";
const BIG_POSIX =
  "[\"']?(?:\\/\\*?|~\\/?\\*?|\\$HOME\\/?\\*?|\\$\\{HOME\\}\\/?\\*?|\\*|\\.(?:\\/\\*?)?)[\"']?";
const END = "(?=\\s|$|[;&|)])";

const BENIGN_TEXT_COMMANDS = new Set(["echo", "printf", "grep", "egrep", "fgrep", "rg"]);

/**
 * 9개 기본 위험 명령 카테고리를 구성한다.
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
      id: "rm-recursive-root",
      category: "filesystem-destruction",
      pattern: new RegExp(
        `\\brm\\b(?=${SEG}\\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive)\\b)${SEG}\\s${BIG_POSIX}${END}`,
        "i",
      ),
      message:
        "루트(/)·홈(~/$HOME)·현재 디렉터리 전체(*, .) 재귀 삭제는 차단됩니다. 구체적인 하위 경로(예: rm -rf ./dist)를 지정하세요.",
    },
    {
      id: "git-push-force",
      category: "git-history-rewrite",
      pattern: gitPushPattern,
      message: allowLease
        ? "git push --force / -f / +branch 는 원격 히스토리를 덮어씁니다. 꼭 필요하면 --force-with-lease 를 사용하세요."
        : "정책(allowForceWithLease=false)에 따라 모든 강제 푸시가 차단됩니다. 새 커밋으로 되돌리세요.",
    },
    {
      id: "git-reset-hard",
      category: "git-worktree-wipe",
      pattern: new RegExp(`\\bgit\\s+reset\\b${SEG}--hard\\b`, "i"),
      message:
        "git reset --hard 는 커밋되지 않은 작업을 영구 삭제합니다. git stash 또는 git reset --soft 를 사용하세요.",
    },
    {
      id: "pipe-to-shell",
      category: "remote-code-exec",
      pattern: new RegExp(`\\b(?:curl|wget)\\b${SEG}\\|\\s*(?:sudo\\s+)?(?:ba|z|da)?sh\\b`, "i"),
      message:
        "원격 스크립트를 파이프로 셸에 바로 실행(curl | sh)하는 것은 차단됩니다. 파일로 내려받아 검토한 뒤 실행하세요.",
    },
    {
      id: "chmod-recursive-777",
      category: "insecure-permissions",
      pattern: new RegExp(
        `\\bchmod\\b(?=${SEG}\\s(?:-[A-Za-z]*R[A-Za-z]*|--recursive)\\b)${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b` +
          `|\\bchmod\\b${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b${SEG}\\s["']?\\/(?:\\S*)?${END}`,
        "i",
      ),
      message:
        "chmod -R 777 또는 루트 경로 777 권한 부여는 차단됩니다. 파일 644 / 디렉터리 755 같은 최소 권한을 사용하세요.",
    },
    {
      id: "sql-drop",
      category: "database-destruction",
      pattern: /\bDROP\s+(?:DATABASE|TABLE|SCHEMA)\b/i,
      message:
        "DROP DATABASE / TABLE / SCHEMA 는 데이터를 영구 삭제합니다. 마이그레이션 파일로 작성해 사용자 검토를 받으세요.",
    },
    {
      id: "disk-wipe-mkfs-dd",
      category: "block-device-wipe",
      pattern: new RegExp(
        `\\bmkfs(?:\\.[a-z0-9]+)?\\b|\\bdd\\b${SEG}\\bof=\\/dev\\/(?:sd|hd|vd|xvd|nvme|mmcblk|disk|loop)\\S*`,
        "i",
      ),
      message:
        "블록 디바이스를 직접 덮어쓰는 mkfs / dd of=/dev/... 명령은 차단됩니다. 로컬 이미지 파일 경로를 사용하세요.",
    },
    {
      id: "docker-system-prune-all",
      category: "container-purge",
      pattern: new RegExp(
        `\\bdocker\\s+system\\s+prune\\b${SEG}\\s(?:--all\\b|-(?!-)[A-Za-z]*a[A-Za-z]*(?=\\s|$|[;&|)]))`,
        "i",
      ),
      message:
        "docker system prune -a / --all 은 사용 중이지 않은 모든 이미지를 일괄 삭제합니다. --filter 로 대상을 제한하세요.",
    },
    {
      id: "fork-bomb-or-env-exfil",
      category: "dos-or-exfiltration",
      pattern: new RegExp(
        `:\\(\\)\\s*\\{[^}]*:\\s*\\|\\s*:[^}]*&\\s*\\}` +
          `|\\b(?:env|printenv)\\b[^;&|\\n]*\\|\\s*(?:sudo\\s+)?(?:curl|wget|nc|ncat|netcat|socat)\\b` +
          `|\\b(?:curl|wget)\\b[^;&|\\n]*(?:\\$\\(\\s*(?:env|printenv)\\b|\`\\s*(?:env|printenv)\\b|(?:--data(?:-binary|-raw|-urlencode)?|-d|-F|--form|-T|--upload-file)\\s+["']?@?(?:\\S*\\.env(?:\\.\\S+)?|\\/etc\\/passwd)\\b)`,
        "i",
      ),
      message:
        "포크 폭탄(:(){ :|:& };:) 또는 환경 변수·비밀 파일의 외부 전송(env exfiltration)이 감지되어 차단됩니다.",
    },
  ];
}

/**
 * 옵션을 반영한 최종 규칙 배열을 컴파일한다.
 * @param {{ allowForceWithLease?: boolean, disabledRules?: string[], extraRules?: Array<any> }} [options]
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
        category: String(item.category || "custom"),
        pattern: new RegExp(item.pattern, typeof item.flags === "string" ? item.flags : "i"),
        unless: typeof item.unless === "string" ? new RegExp(item.unless, "i") : undefined,
        message: String(item.message || `사용자 정의 규칙(${item.id})에 의해 차단되었습니다.`),
      });
    }
  }
  return [...builtins, ...extras];
}

/**
 * 따옴표를 존중하면서 명령을 리스트 단위(&&, ||, ;, \n)로 분해한다.
 * 단, 포크 폭탄 패턴은 따옴표 밖에서 등장할 때 분리 전에도 감지할 수 있도록 별도 보존한다.
 */
function splitListSegments(command) {
  const segments = [];
  let cur = "";
  let quote = null;
  let escaped = false;
  let braceDepth = 0;

  for (let i = 0; i < command.length; i++) {
    const ch = command[i];
    const next = command[i + 1];

    if (escaped) {
      cur += ch;
      escaped = false;
      continue;
    }
    if (ch === "\\" && quote !== "'") {
      cur += ch;
      escaped = true;
      continue;
    }
    if (quote) {
      cur += ch;
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
      cur += ch;
      continue;
    }
    if (ch === "{") {
      braceDepth++;
      cur += ch;
      continue;
    }
    if (ch === "}" && braceDepth > 0) {
      braceDepth--;
      cur += ch;
      continue;
    }

    if (braceDepth === 0) {
      if (ch === ";" || ch === "\n") {
        if (cur.trim()) segments.push(cur.trim());
        cur = "";
        continue;
      }
      if ((ch === "&" && next === "&") || (ch === "|" && next === "|")) {
        if (cur.trim()) segments.push(cur.trim());
        cur = "";
        i++;
        continue;
      }
    }
    cur += ch;
  }
  if (cur.trim()) segments.push(cur.trim());
  return segments;
}

/** 따옴표 밖 단일 파이프(|) 개수를 센다. */
function splitPipeline(segment) {
  const stages = [];
  let cur = "";
  let quote = null;
  let escaped = false;
  let braceDepth = 0;

  for (let i = 0; i < segment.length; i++) {
    const ch = segment[i];
    if (escaped) {
      cur += ch;
      escaped = false;
      continue;
    }
    if (ch === "\\" && quote !== "'") {
      cur += ch;
      escaped = true;
      continue;
    }
    if (quote) {
      cur += ch;
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
      cur += ch;
      continue;
    }
    if (ch === "{") braceDepth++;
    if (ch === "}" && braceDepth > 0) braceDepth--;

    if (braceDepth === 0 && ch === "|" && segment[i + 1] !== "|" && segment[i - 1] !== "|") {
      stages.push(cur.trim());
      cur = "";
      continue;
    }
    cur += ch;
  }
  if (cur.trim()) stages.push(cur.trim());
  return stages;
}

/** 단일 따옴표 밖에서 실행 가능한 명령 치환($( ... ) 또는 `...`)이 있는지 검사한다. */
function hasActiveCommandSubstitution(text) {
  let quote = null;
  let escaped = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (escaped) {
      escaped = false;
      continue;
    }
    if (ch === "\\" && quote !== "'") {
      escaped = true;
      continue;
    }
    if (quote === "'") {
      if (ch === "'") quote = null;
      continue;
    }
    if (ch === "'" && !quote) {
      quote = "'";
      continue;
    }
    if (ch === '"') {
      quote = quote === '"' ? null : '"';
      continue;
    }
    if (ch === "`") return true;
    if (ch === "$" && text[i + 1] === "(") return true;
  }
  return false;
}

/** echo/printf/grep/rg 단독 호출의 따옴표 리터럴 인자를 공백으로 치환해 오탐을 방지한다. */
function stripQuotedLiterals(text) {
  let out = "";
  let quote = null;
  let escaped = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (escaped) {
      if (!quote) out += ch;
      escaped = false;
      continue;
    }
    if (ch === "\\" && quote !== "'") {
      if (!quote) out += ch;
      escaped = true;
      continue;
    }
    if (quote) {
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === "'" || ch === '"') {
      quote = ch;
      continue;
    }
    out += ch;
  }
  return out;
}

function normalizeSegmentForInspection(segment) {
  const stages = splitPipeline(segment);
  const firstWord = segment
    .replace(/^(?:[A-Za-z_]\w*=\S+\s+)*/, "")
    .trim()
    .split(/\s+/)[0]
    ?.replace(/^.*\//, "");

  // 파이프가 없고 명령 치환도 없는 echo/printf/grep/rg 호출은 따옴표 안의 텍스트를 실행하지 않는다.
  if (stages.length === 1 && firstWord && BENIGN_TEXT_COMMANDS.has(firstWord) && !hasActiveCommandSubstitution(segment)) {
    return stripQuotedLiterals(segment);
  }
  // git commit -m "..." / git log --grep="..." 도 파이프·치환이 없으면 메시지 리터럴 오탐 제거
  if (
    stages.length === 1 &&
    /^git\s+(?:commit|log|tag)\b/i.test(segment) &&
    !hasActiveCommandSubstitution(segment)
  ) {
    return stripQuotedLiterals(segment);
  }
  return segment;
}

/**
 * 셸 명령을 규칙 목록과 대조한다. 매칭된 첫 규칙을 반환하고, 안전하면 null 을 반환한다.
 * @param {string} command
 * @param {Array<{id: string, category?: string, pattern: RegExp, unless?: RegExp, message: string}>} rules
 */
export function evaluateCommand(command, rules) {
  if (typeof command !== "string" || !command.trim()) return null;

  const segments = splitListSegments(command);
  const normalized = segments.map(normalizeSegmentForInspection);

  for (const seg of normalized) {
    if (!seg.trim()) continue;
    for (const rule of rules) {
      const match = rule.pattern.exec(seg);
      if (!match) continue;
      if (rule.unless && rule.unless.test(seg)) continue;
      return rule;
    }
  }
  return null;
}
