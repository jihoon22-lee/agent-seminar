// OMP-28: 순수 ESM 9대 위험 명령 규칙 엔진 (따옴표·명령 치환 인식 오탐 방지)
// OMP 확장(.omp/extensions/danger-guard/index.ts)과 단위 테스트(tests/rules.test.mjs)가 동일 모듈을 import합니다.

const SEG = "[^;&|\\n]*";
const DANGEROUS_ROOT_TARGET =
  "[\"']?(?:\\/\\*?|~\\/?\\*?|\\$HOME\\/?\\*?|\\$\\{HOME\\}\\/?\\*?|\\*|\\.(?:\\/\\*?)?)[\"']?";
const BOUNDARY = "(?=\\s|$|[;&|)])";

// 파이프 뒤에서 표준 입력을 코드로 실행하는 단계: sh, /bin/bash, sudo -E bash, env bash, python3(인자 없음) 등
const WRAPPERS = "(?:(?:sudo|env|command|exec|nohup|time)\\s+|-[ugCDhpT]\\s+\\S+\\s+|-\\S+\\s+|\\w+=\\S*\\s+)*";
const SHELL = "(?:\\S*\\/)?(?:ba|z|da|k)?sh(?![\\w.-])";
const STDIN_EXEC =
  `\\|&?\\s*${WRAPPERS}(?:${SHELL}|(?:\\S*\\/)?(?:python[\\d.]*|node|perl|ruby|php)\\s*(?:-(?:\\s|$)|(?=$|[|)"'])))`;
// 내려받은 내용을 인자로 실행하는 형태의 앞부분: <(curl …), $(curl …), `curl …`
const FETCHED = "\\s+(?:<\\s+|<<<\\s*)?[\"']?(?:<\\(|\\$\\(|`)\\s*(?:curl|wget)\\b";

// 인자를 글자로만 다루는 명령. 치환이나 파이프가 없으면 인자에 위험한 문구가 있어도 실행되지 않습니다.
const DATA_ONLY = /^(?:\S*\/)?(?:echo|printf|grep|egrep|fgrep|rg|git\s+commit)(?=\s|$)/;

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
        `\\b(?:curl|wget|echo|printf)\\b[^\\n]*${STDIN_EXEC}` +
          `|(?:^|[\\s(/])(?:ba|z|da|k)?sh(?:\\s+-\\S+)*${FETCHED}` +
          `|(?:^|[\\s(])(?:eval|source|\\.)${FETCHED}`,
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
      wholeCommand: true,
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
 * s[i]에서 시작하는 덩어리(이스케이프, 따옴표, 명령·프로세스 치환)를 건너뛴 위치를 반환합니다.
 * 덩어리가 아니면 i + 1입니다. 닫히지 않은 덩어리는 s.length보다 큰 값을 반환합니다.
 */
function skipUnit(s, i, inDouble = false) {
  const ch = s[i];
  const next = s[i + 1];
  if (ch === "\\") return i + 2;
  if (isSubstitution(s, i, inDouble)) return skipUntil(s, i + 2, ")");
  if (ch === "`") return skipRaw(s, i + 1, "`");
  if (inDouble) return i + 1;
  if (ch === '"') return skipUntil(s, i + 1, '"', true);
  if (ch === "$" && next === "'") return skipRaw(s, i + 2, "'");
  if (ch === "'") {
    const end = s.indexOf("'", i + 1);
    return end < 0 ? s.length + 1 : end + 1;
  }
  return i + 1;
}

/** $( … ) 는 큰따옴표 안에서도 실행되고, <( … ) 와 >( … ) 는 따옴표 밖에서만 실행됩니다. */
function isSubstitution(s, i, inDouble) {
  return s[i + 1] === "(" && (s[i] === "$" || (!inDouble && (s[i] === "<" || s[i] === ">")));
}

/** 중첩을 따라가며 닫는 문자 다음 위치를 찾습니다. */
function skipUntil(s, i, close, inDouble = false) {
  while (i < s.length && s[i] !== close) {
    i = close === ")" && s[i] === "(" ? skipUntil(s, i + 1, ")") : skipUnit(s, i, inDouble);
  }
  return i + 1;
}

/** 백슬래시 이스케이프만 해석하며 닫는 문자 다음 위치를 찾습니다. */
function skipRaw(s, i, close) {
  while (i < s.length && s[i] !== close) i += s[i] === "\\" ? 2 : 1;
  return i + 1;
}

/**
 * 따옴표와 치환을 존중하며 명령을 &&, ||, ;, &, 줄바꿈 단위로 나눕니다. 주석은 버립니다.
 * unclosed가 true면 이 파서가 명령을 끝까지 이해하지 못했다는 뜻입니다.
 */
function splitCommands(s) {
  const parts = [];
  let start = 0;
  let i = 0;
  let prev = "\n"; // 바로 앞의 일반 문자. 따옴표나 이스케이프 덩어리 뒤에서는 ""
  const cut = (nextStart) => {
    const part = s.slice(start, i).trim();
    if (part) parts.push(part);
    start = i = nextStart;
    prev = "\n";
  };

  while (i < s.length) {
    const ch = s[i];
    const next = s[i + 1];
    if (ch === "#" && /[\s;&|(]/.test(prev)) {
      const eol = s.indexOf("\n", i);
      cut(eol < 0 ? s.length : eol);
    } else if (ch === "\n" || ch === ";") {
      cut(i + 1);
    } else if ((ch === "&" || ch === "|") && next === ch) {
      cut(i + 2);
    } else if (ch === "&" && next !== ">" && !/[<>|]/.test(prev)) {
      cut(i + 1); // 백그라운드 실행. 2>&1, &>, |& 는 구분자가 아닙니다.
    } else {
      const end = skipUnit(s, i);
      prev = end === i + 1 ? ch : "";
      i = end;
    }
  }
  const unclosed = i > s.length;
  cut(s.length);
  return { parts, unclosed };
}

/** 따옴표 밖의 파이프가 있는지 확인합니다. */
function hasPipe(s) {
  for (let i = 0; i < s.length; i = skipUnit(s, i)) {
    if (s[i] === "|") return true;
  }
  return false;
}

/** 따옴표로 묶인 글자를 빈 문자열로 바꿉니다. */
function withoutQuotedText(s) {
  let out = "";
  for (let i = 0; i < s.length; ) {
    const end = skipUnit(s, i);
    out += /["']/.test(s[i]) ? '""' : s.slice(i, end);
    i = end;
  }
  return out;
}

/** 실제로 실행되는 $( … ), <( … ), >( … ), ` … ` 안의 명령을 꺼냅니다. */
function substitutions(s, inDouble = false) {
  const found = [];
  for (let i = 0; i < s.length; ) {
    const end = skipUnit(s, i, inDouble);
    if (isSubstitution(s, i, inDouble)) found.push(s.slice(i + 2, end - 1));
    else if (s[i] === "`") found.push(s.slice(i + 1, end - 1).replace(/\\([`\\$])/g, "$1"));
    else if (s[i] === '"' && !inDouble) found.push(...substitutions(s.slice(i + 1, end - 1), true));
    i = end;
  }
  return found;
}

/** 줄 끝 백슬래시로 이어 쓴 명령을 한 줄로 합칩니다. */
function joinLines(s) {
  return s.replace(/\\\r?\n/g, "");
}

/** git과 하위 명령 사이의 전역 옵션(-C <경로>, -c <설정>, --no-pager 등)을 지웁니다. */
function withoutGitGlobals(s) {
  const value = `(?:"[^"]*"|'[^']*'|\\S+)`;
  const globals = new RegExp(
    `\\bgit(?:\\s+(?:-[Cc]\\s+${value}|--(?:git-dir|work-tree|namespace|config-env)[=\\s]\\s*${value}|-[pP]\\b|--[a-z][a-z-]*(?:=${value})?))+(?=\\s)`,
    "g",
  );
  return s.replace(globals, "git");
}

/** 셸 키워드, 환경 변수 할당, sudo/env 같은 접두어를 떼어 실제 명령부터 시작하게 합니다. */
function withoutPrefix(segment) {
  const prefix =
    /^(?:[({!]\s*|(?:if|then|else|elif|do|while|until)\s+|[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|\S*)\s+|(?:sudo|env|command|builtin|nohup|time)\s+(?:-[A-Za-z0-9]+\s+)*)/;
  let rest = segment.trim();
  while (prefix.test(rest)) rest = rest.replace(prefix, "");
  return rest;
}

/** 원문과 git 전역 옵션을 지운 문장을 모두 검사합니다. 전역 옵션 자체에 명령이 들어 있을 수 있습니다. */
function checkText(text, rules) {
  return matchAgainstRules(text, rules) || matchAgainstRules(withoutGitGlobals(text), rules);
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
  try {
    return inspect(raw, rules);
  } catch (error) {
    // 중첩이 너무 깊어 스택이 넘친 경우입니다. 검사하지 못한 명령은 통과시키지 않습니다.
    if (!(error instanceof RangeError)) throw error;
    return {
      blocked: true,
      ruleId: "uninspectable-command",
      category: "parser-limit",
      message: "중첩이 너무 깊어 검사하지 못했습니다. 명령을 나눠서 실행하세요.",
      segment: raw.slice(0, 200),
    };
  }
}

function inspect(raw, rules) {
  const { parts, unclosed } = splitCommands(raw);

  // 1. 파서가 끝까지 읽지 못한 명령은 예외 없이 원문 전체를 검사합니다.
  //    포크 폭탄처럼 ; 와 & 를 포함하는 규칙은 따옴표 안의 글자만 지우고 전체를 봅니다.
  const whole = unclosed
    ? checkText(joinLines(raw), rules)
    : matchAgainstRules(withoutQuotedText(raw), rules.filter((rule) => rule.wholeCommand));
  if (whole) return whole;

  const queue = [...parts];
  const visited = new Set();
  while (queue.length > 0) {
    const seg = queue.shift();
    if (visited.has(seg)) continue;
    visited.add(seg);

    // 2. 치환 안의 명령은 따옴표 안이더라도 실행되므로 똑같이 검사합니다.
    for (const inner of substitutions(seg)) queue.push(...splitCommands(inner).parts);

    // 3. echo / grep 등이 파이프 없이 실행되면 인자는 글자일 뿐이므로 건너뜁니다.
    const text = joinLines(seg);
    if (DATA_ONLY.test(withoutPrefix(text)) && !hasPipe(text)) continue;

    const hit = checkText(text, rules);
    if (hit) return hit;
  }

  return { blocked: false, ruleId: null, category: null, message: null, segment: null };
}
