// OMP-28: 순수 ESM 9대 위험 명령 규칙 엔진 (따옴표·명령 치환 인식 오탐 방지)
// OMP 확장(.omp/extensions/danger-guard/index.ts)과 단위 테스트(tests/rules.test.mjs)가 동일 모듈을 import합니다.

const SEG = "[^;&|\\n]*";
const DANGEROUS_ROOT_TARGET =
  "[\"']?(?:\\/\\*?|~\\/?\\*?|\\$HOME\\/?\\*?|\\$\\{HOME\\}\\/?\\*?|\\*|\\.(?:\\/\\*?)?)[\"']?";
const BOUNDARY = "(?=\\s|$|[;&|)])";

// 출력·검색 전용 명령은 인용 문자열 내부의 텍스트를 실행하지 않으므로(명령 치환·셸 파이프 제외) 오탐을 방지합니다.
const DATA_ONLY_COMMANDS = new Set(["echo", "printf", "grep", "egrep", "fgrep", "rg"]);

/**
 * 9개 기본 위험 명령 규칙을 생성합니다.
 * @param {{ allowForceWithLease?: boolean }} [opts]
 */
export function buildBuiltinRules(opts = {}) {
  const allowLease = opts.allowForceWithLease !== false;

  const gitPushForcePattern = allowLease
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
      id: "pipe-to-shell",
      category: "remote-code-exec",
      pattern: new RegExp(
        `\\b(?:curl|wget)\\b${SEG}\\|\\s*(?:sudo\\s+)?(?:ba|z|da)?sh\\b` +
          `|\\b(?:echo|printf)\\b[^\\n]*\\|\\s*(?:sudo\\s+)?(?:ba|z|da)?sh\\b`,
        "i",
      ),
      message:
        "원격 또는 동적 문자열을 파이프로 셸에 바로 실행(| sh / | bash)하는 것은 차단됩니다. 스크립트를 파일로 검토한 뒤 실행하세요.",
    },
    {
      id: "rm-recursive-root",
      category: "filesystem-destruction",
      pattern: new RegExp(
        `\\brm\\b(?=${SEG}\\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive)\\b)${SEG}\\s${DANGEROUS_ROOT_TARGET}${BOUNDARY}`,
        "i",
      ),
      message:
        "루트(/)·홈(~/$HOME)·현재 경로 전체(*, .) 재귀 삭제는 차단됩니다. rm -rf ./dist 처럼 구체적인 하위 경로를 지정하세요.",
    },
    {
      id: "git-push-force",
      category: "git-history-rewrite",
      pattern: gitPushForcePattern,
      message: allowLease
        ? "git push --force / -f / +branch 는 원격 히스토리를 덮어씁니다. 꼭 필요하면 --force-with-lease 를 사용하세요."
        : "정책(allowForceWithLease=false)에 따라 모든 강제 푸시가 차단됩니다.",
    },
    {
      id: "git-reset-hard",
      category: "git-worktree-wipe",
      pattern: new RegExp(`\\bgit\\s+reset\\b${SEG}--hard\\b`, "i"),
      message:
        "git reset --hard 는 커밋되지 않은 변경 사항을 영구 삭제합니다. 먼저 커밋해 두거나 git reset --soft 를 사용하세요.",
    },
    {
      id: "chmod-recursive-777",
      category: "insecure-permissions",
      pattern: new RegExp(
        `\\bchmod\\b(?=${SEG}\\s(?:-[A-Za-z]*R[A-Za-z]*|--recursive)\\b)${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b` +
          `|\\bchmod\\b${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b${SEG}\\s["']?\\/(?:\\S*)?${BOUNDARY}`,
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
        "DROP DATABASE / TABLE / SCHEMA 는 데이터를 영구 삭제합니다. 검토된 마이그레이션 파일로 실행하세요.",
    },
    {
      id: "disk-wipe-mkfs-dd",
      category: "block-device-wipe",
      pattern: new RegExp(
        `\\bmkfs(?:\\.[a-z0-9]+)?\\b|\\bdd\\b${SEG}\\bof=\\/dev\\/(?:sd|hd|vd|xvd|nvme|mmcblk|disk|loop)\\S*`,
        "i",
      ),
      message:
        "블록 디바이스를 덮어쓰는 mkfs / dd of=/dev/... 명령은 차단됩니다. 로컬 이미지 파일 경로를 사용하세요.",
    },
    {
      id: "docker-system-prune-all",
      category: "container-purge",
      pattern: new RegExp(
        `\\bdocker\\s+system\\s+prune\\b${SEG}\\s(?:--all\\b|-(?!-)[A-Za-z]*a[A-Za-z]*(?=\\s|$|[;&|)]))`,
        "i",
      ),
      message:
        "docker system prune -a / --all 은 미사용 이미지 전체를 삭제합니다. --filter 로 범위를 제한하세요.",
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
        "포크 폭탄(:(){ :|:& };:) 또는 환경 변수·비밀 파일 외부 유출(env exfiltration)이 감지되어 차단됩니다.",
    },
  ];
}

/**
 * 옵션을 반영한 최종 규칙 목록을 컴파일합니다.
 * @param {{ allowForceWithLease?: boolean, disabledRules?: string[], extraRules?: Array<any> }} [options]
 */
export function compileRules(options = {}) {
  const disabled = new Set(Array.isArray(options.disabledRules) ? options.disabledRules.map(String) : []);
  const builtins = buildBuiltinRules({
    allowForceWithLease: options.allowForceWithLease !== false,
  }).filter((rule) => !disabled.has(rule.id));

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
 * 따옴표·중괄호를 존중하며 명령 문자열을 리스트 세그먼트(&&, ||, ;, \n)로 분해합니다.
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
      braceDepth += 1;
      cur += ch;
      continue;
    }
    if (ch === "}" && braceDepth > 0) {
      braceDepth -= 1;
      cur += ch;
      continue;
    }
    if (braceDepth === 0) {
      if (ch === "\n" || ch === ";") {
        if (cur.trim()) segments.push(cur.trim());
        cur = "";
        continue;
      }
      if ((ch === "&" && next === "&") || (ch === "|" && next === "|")) {
        if (cur.trim()) segments.push(cur.trim());
        cur = "";
        i += 1;
        continue;
      }
    }
    cur += ch;
  }
  if (cur.trim()) segments.push(cur.trim());
  return segments;
}

/**
 * 따옴표 밖의 파이프(|) 존재 여부를 확인합니다.
 */
function hasUnquotedPipe(segment) {
  let quote = null;
  let escaped = false;
  for (let i = 0; i < segment.length; i++) {
    const ch = segment[i];
    if (escaped) {
      escaped = false;
      continue;
    }
    if (ch === "\\" && quote !== "'") {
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
    if (ch === "|" && segment[i + 1] !== "|" && segment[i - 1] !== "|") {
      return true;
    }
  }
  return false;
}

/**
 * 세그먼트 내부의 명령 치환 $(...) 과 백틱 `...` 안의 하위 명령을 추출합니다.
 * 단일 따옴표('...') 내부는 셸이 평가하지 않으므로 무시합니다.
 */
function extractCommandSubstitutions(segment) {
  const subs = [];
  let quote = null;
  let escaped = false;

  for (let i = 0; i < segment.length; i++) {
    const ch = segment[i];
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
    if (ch === "'") {
      if (!quote) quote = "'";
      continue;
    }
    if (ch === '"') {
      quote = quote === '"' ? null : '"';
      continue;
    }
    // $( ... ) 추출
    if (ch === "$" && segment[i + 1] === "(") {
      let depth = 1;
      let j = i + 2;
      let innerQuote = null;
      let innerEsc = false;
      while (j < segment.length && depth > 0) {
        const c = segment[j];
        if (innerEsc) {
          innerEsc = false;
        } else if (c === "\\" && innerQuote !== "'") {
          innerEsc = true;
        } else if (innerQuote) {
          if (c === innerQuote) innerQuote = null;
        } else if (c === "'" || c === '"') {
          innerQuote = c;
        } else if (c === "(") {
          depth += 1;
        } else if (c === ")") {
          depth -= 1;
        }
        j += 1;
      }
      const inner = segment.slice(i + 2, depth === 0 ? j - 1 : j).trim();
      if (inner) subs.push(inner);
      i = j - 1;
      continue;
    }
    // `...` 백틱 추출
    if (ch === "`") {
      let j = i + 1;
      let innerEsc = false;
      while (j < segment.length) {
        const c = segment[j];
        if (innerEsc) {
          innerEsc = false;
        } else if (c === "\\") {
          innerEsc = true;
        } else if (c === "`") {
          break;
        }
        j += 1;
      }
      const inner = segment.slice(i + 1, j).trim();
      if (inner) subs.push(inner);
      i = j;
    }
  }
  return subs;
}

/**
 * 세그먼트의 선두 실행 명령어를 추출합니다 (환경 변수 할당, sudo/env 접두어 제거).
 */
function leadingCommand(segment) {
  let rest = segment.trim();
  while (/^[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|\S*)\s+/.test(rest)) {
    rest = rest.replace(/^[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|\S*)\s+/, "");
  }
  while (/^(?:sudo|env|command|builtin|nohup|time)\s+(?:-[A-Za-z0-9]+\s+)*/.test(rest)) {
    rest = rest.replace(/^(?:sudo|env|command|builtin|nohup|time)\s+(?:-[A-Za-z0-9]+\s+)*/, "");
  }
  const token = rest.split(/\s+/)[0] || "";
  return token.replace(/^.*\//, "").toLowerCase();
}

function matchAgainstRules(text, rules) {
  for (const rule of rules) {
    if (rule.pattern.test(text)) {
      if (rule.unless && rule.unless.test(text)) continue;
      return {
        blocked: true,
        ruleId: rule.id,
        category: rule.category,
        message: rule.message,
        segment: text,
      };
    }
  }
  return null;
}

/**
 * 셸 명령이 위험 규칙에 해당하는지 판정합니다.
 * @param {string} command
 * @param {{ allowForceWithLease?: boolean, disabledRules?: string[], extraRules?: Array<any> }} [options]
 */
export function evaluateCommand(command, options = {}) {
  const raw = String(command || "").trim();
  if (!raw) {
    return { blocked: false, ruleId: null, category: null, message: null, segment: null };
  }

  const rules = compileRules(options);
  const queue = splitListSegments(raw);
  const visited = new Set();

  while (queue.length > 0) {
    const seg = queue.shift();
    if (!seg || visited.has(seg)) continue;
    visited.add(seg);

    // 1. 명령 치환 $(...) / `...` 내부는 따옴표 안이더라도 실제 실행되므로 반드시 재귀 검사합니다.
    const subs = extractCommandSubstitutions(seg);
    for (const sub of subs) {
      for (const piece of splitListSegments(sub)) {
        queue.push(piece);
      }
    }

    // 2. echo / printf / grep / rg 등 데이터 전용 명령이 파이프 없이 실행되면 인용 문자열 오탐을 건너뜁니다.
    const cmd = leadingCommand(seg);
    if (DATA_ONLY_COMMANDS.has(cmd) && !hasUnquotedPipe(seg)) {
      continue;
    }

    const hit = matchAgainstRules(seg, rules);
    if (hit) return hit;
  }

  return { blocked: false, ruleId: null, category: null, message: null, segment: null };
}
