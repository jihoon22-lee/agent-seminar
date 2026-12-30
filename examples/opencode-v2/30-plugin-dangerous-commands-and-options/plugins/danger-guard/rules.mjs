// 위험 명령 규칙 엔진 (ESM 순수 모듈).
// 플러그인 본체(index.ts)와 단위 테스트(tests/matcher.test.mjs)가 같은 코드를 직접 import한다.
// echo·grep에도 예외를 두지 않고 명령 원문 전체를 검사한다. 따옴표 안의 글자까지 구분하는 방식은 PI-28과 OMP-28에 있다.

const SEG = "[^;&|\\n]*";
// 재귀 삭제를 막을 대상. 폴더 자체와 그 안 전체(/*)만 막고, 구체적인 하위 폴더는 허용한다.
const PROTECTED_PATHS = [
  "\\/[\"']?\\.{0,2}|\\*|\\.\\.?", // 루트·현재·상위 폴더
  "\\$(?:HOME|PWD)|\\$\\{(?:HOME|PWD)(?::[^}\\s]*)?\\}|(?:\\$\\(|`)\\s*pwd(?:\\s+-[LP])?\\s*(?:\\)|`)",
  "~[\\w.+-]*|(?:\\/mnt\\/[a-z])?\\/(?:home|Users)(?:[\"']?\\/(?:\\$\\([\\w -]*\\)|\\$\\{[^}\\s]*\\}|[^\\s;&|(){}<>`\\\\/])+)?", // /home/이름, WSL의 /mnt/c/Users/이름
  "\\/{1,4}(?:Applications|dev|Library|media|mnt(?:\\/[a-z])?|opt|private|root|run|srv|Volumes)",
  "\\/{1,4}(?:usr(?:\\/(?:include|libexec|local|share))?|var(?:\\/lib)?)",
].join("|");
// 운영체제가 쓰는 폴더는 그 아래까지 막는다.
const SYSTEM_PATHS = "\\/{1,4}(?:bin|boot|etc|lib(?:32|64|x32)?|proc|sbin|sys|System|usr\\/(?:s?bin|lib(?:32|64|x32)?))";
const QUOTES = "[\\\\\"']*(?![\\\\\"'])";
// 끝에 붙은 /, /*, /.. 까지 같은 대상으로 본다. "$HOME"/work 처럼 경로가 더 이어지면 하위 폴더다.
const PROTECTED_TARGET =
  `${QUOTES}(?:${SYSTEM_PATHS}(?=[\\s;&|)}<>\`"'\\\\/*]|$)` +
  `|(?:${PROTECTED_PATHS})(?:${QUOTES}\\/(?:\\.{1,2}|\\*)?)*${QUOTES}(?:\\*${QUOTES})?` +
  "(?:(?<=[\"'])(?![\\w./~-])|(?=\\s|$|[;&|)}<>`])))";
// 명령 조각마다 첫 번째 rm에서만 검사한다. rm이 수천 번 반복된 입력에서도 느려지지 않는다. docker run --rm은 제외한다.
const RM = `(?:^|[;&|\\n])(?=(${SEG}?(?<!-)\\brm\\b))\\1`;
// git과 하위 명령 사이에 전역 옵션(-C <경로>, -c <설정> 등)이 있으면 옵션을 해석하지 않고 뒤에서 하위 명령을 찾는다.
// (?=(…))\1 은 첫 번째 위치에 고정해 같은 구간을 여러 번 훑지 않게 한다.
const GIT = "(?:\\bgit\\s+|^(?=([^]*?\\bgit\\s+-))\\1[^]*?\\s)";
const BOUNDARY = "(?=\\s|$|[;&|)}<>`\"'])";

// 셸이 안쪽을 해석하지 않는 따옴표: '…' 와, $ ` 가 없는 "…"
const PLAIN = `'[^']*'|"(?:[^"$\`\\\\]|\\\\[^\\n])*"`;
const PLAIN_QUOTED = new RegExp(PLAIN, "g");

// 받은 글자를 코드로 실행하는 프로그램과 셸 기능
const RUNNER_NAMES =
  "(?:(?:ba|z|da|k|c|tc|fi|a|pw)?sh|python[\\d.]*|pypy\\d?|ipython\\d?|node|nodejs|deno|bun|perl|ruby|php|lua|osascript|Rscript|parallel|eval)";
const RUNNER = new RegExp(
  `(?<![\\w.-])(?:${RUNNER_NAMES}(?![\\w.-])|\\$\\{?(?:SHELL|BASH)\\b|system\\s*\\(|(?:source|\\.)\\s+["']?\\/(?:dev|proc)\\/)`,
);
// 실행할 코드가 명령에 그대로 보이는 호출. 이 모양과 정확히 같을 때만 안전하다고 본다.
const SCRIPT = "[\\w./][\\w./-]*";
// node -e '…' 뒤에 -i가 오면 입력까지 실행하므로, 옵션이 아닌 인자와 출력 리다이렉션만 이어질 때 인정한다.
const NODE_ARG = `(?!["']?-)(?:${PLAIN}|"?\\$\\w+"?|[\\w./:=,@%+-]+)|[12]?>>?[ \\t]*(?:&[12]|${SCRIPT})`;
const NODE_ARGS = `(?=(?:[ \\t]+(?:${NODE_ARG})){0,12}[ \\t]*(?:$|[;&|)\\n]))`;
const OWN_CODE = new RegExp(
  "(?<![\\w.-])(?:" +
    `python[\\d.]*(?:[ \\t]+-[bBdEIOPqsSuv]+)*[ \\t]+(?:-[bBdEIOPqsSuv]*c[ \\t]+(?:${PLAIN})|-m[ \\t]+json\\.tool|${SCRIPT}\\.py)` +
    `|node[ \\t]+(?:(?:-e|-p|-pe|--eval|--print)[ \\t]+(?:${PLAIN})${NODE_ARGS}|${SCRIPT}\\.(?:[cm]?js|ts))` +
    `|(?:perl|ruby)[ \\t]+(?:-[lnap]*e[ \\t]+(?:${PLAIN})|${SCRIPT}\\.(?:pl|rb))` +
    `|php[ \\t]+(?:-r[ \\t]+(?:${PLAIN})|${SCRIPT}\\.php)` +
    ")(?=[ \\t]|$|[;&|)\\n])",
  "g",
);
// 코드가 보여도 그 안에서 받은 글자를 다시 실행할 수 있으면 안전하다고 보지 않는다.
const RUNS_INPUT = /exec|eval|system|spawn|popen|subprocess|compile|Function|\bvm\b|run_|import\s*\(|\/dev\/|\/proc\/|`/;
// 받은 글자를 자료로만 다루는 명령. 인자에 sh 같은 이름이 있어도 통과시킨다.
const FILTER = /^(?:jq|grep|egrep|fgrep|cat|tee)(?=\s|$)/;
const BLOCK = /\b(?:while|until|for|if|case|select)\b|[({]/;
const SIMPLE_WORDS = "[\\w \\t./:=,@%+-]*";
const SIMPLE_LIST = new RegExp(`^(?:${SIMPLE_WORDS}(?:;|&&|\\n))*${SIMPLE_WORDS}$`);
// 리다이렉션 앞에 이런 명령이 있으면 뒤에 오는 글자는 그 명령의 인자다.
const READER =
  /^\s*(?:(?:while|until|if|!|IFS=\S*)\s+)*(?:read|mapfile|readarray|done|cat|tee|jq|grep|sed|awk|sort|uniq|head|tail|wc|cut|tr|diff|column|tar|gzip|gunzip|base64|md5sum|shasum|sha\d+sum|psql|mysql|sqlite3|python[\d.]*|node|perl|ruby|php)(?=\s|$)/;

/** 한 단계가 받은 글자를 실행할 수 있는지 본다. 안전하다고 확인된 호출을 지우고 남은 이름을 찾는다. */
function runsInput(stage) {
  const body = stage.trim();
  if (FILTER.test(body) && !/["'`$\\(){};&|\n]/.test(body.replace(PLAIN_QUOTED, ""))) return false;
  return RUNNER.test(body.replace(OWN_CODE, (call) => (RUNS_INPUT.test(call) ? call : "")));
}

/** curl·echo 등의 출력이 파이프, >( … ), < <( … ), <<< 를 거쳐 실행되는지 단계별로 확인한다. */
function runsPipedText(text) {
  const source = /\b(?:curl|wget|echo|printf|base64)\b/.exec(text);
  if (!source) return false;
  // 블록도 따옴표도 없이 단순하면 ; 나 && 너머의 명령은 이 입력과 관계가 없다. 확실하지 않으면 전부 본다.
  const hasBlock = BLOCK.test(text);
  const simpleHead = new RegExp(`^${SIMPLE_WORDS}(?=;|&&|\\n)`);
  const after = (stage) => (!hasBlock && simpleHead.exec(stage.trimStart())?.[0]) || stage;
  const before = (part) => (!BLOCK.test(part) && SIMPLE_LIST.test(part) ? part.split(/;|&&|\n/).pop() : part);
  // 마지막 리다이렉션의 앞부분에는 그 전의 리다이렉션과 명령이 모두 들어 있으므로 한 번만 검사하면 된다.
  // <<< "$(curl …)" bash 처럼 명령이 뒤에 올 수 있으면 전체를 본다.
  const redirected = () => {
    const last = Array.from(text.matchAll(/<\s*<\(|<<</g)).pop();
    if (!last) return [];
    const head = text.slice(0, last.index);
    const command = head.replace(PLAIN_QUOTED, "_").split(/[;&|\n(){}]/).pop();
    return [READER.test(command) ? before(head) : text];
  };

  const receivers = [
    ...text.slice(source.index).split(/(?<!\|)\|(?!\|)&?/).slice(1).map(after),
    ...text.split(">(").slice(1),
    ...redirected(),
  ];
  return receivers.some(runsInput);
}

// 내려받은 내용을 바로 실행하는 형태: bash <(curl …), python3 -c "$(curl …)", source <(curl …)
// jq 명령의 인자로 쓰인 점(jq -r . <(curl …))은 source가 아니라 필터이므로 제외한다.
// > jq . <(curl …) 처럼 jq가 명령 자리가 아니면 점은 source다.
const JQ_DOT =
  "(?:^|(?<!\\\\)\\(|(?<![\\\\<>])[;&|\\n])[ \\t]*(?:(?:if|while|until|then|do|else|time|!|\\w{1,32}=[\\w./:-]{0,64})[ \\t]+){0,4}" +
  "(?:[\\w./-]{0,64}\\/)?jq(?:[ \\t]+[\\w=:,/@%+-]{1,64}){0,8}[ \\t]+\\.";
const RUNS_FETCHED = new RegExp(
  `(?:^|[\\s(/])(?:${RUNNER_NAMES}|source|\\.(?<!${JQ_DOT}))(?:\\s+-\\S+)*\\s+(?:<\\s+|<<<\\s*)?["']?(?:<\\(|\\$\\(|\`)\\s*(?:curl|wget)\\b`,
);

/**
 * 기본 규칙 표.
 * @param {{ allowForceWithLease?: boolean }} [opts]
 */
export function buildBuiltinRules(opts = {}) {
  const allowLease = opts.allowForceWithLease !== false;

  const gitPushPattern = allowLease
    ? new RegExp(
        `${GIT}push\\b${SEG}\\s(?:--force(?![-\\w])|-(?!-)[A-Za-z]*f[A-Za-z]*${BOUNDARY}|\\+[^\\s;&|)]+)`,
        "i",
      )
    : new RegExp(
        `${GIT}push\\b${SEG}\\s(?:--force(?:-[\\w-]+)?(?![-\\w])|-(?!-)[A-Za-z]*f[A-Za-z]*${BOUNDARY}|\\+[^\\s;&|)]+)`,
        "i",
      );

  return [
    {
      id: "rm-recursive-big-target",
      pattern: new RegExp(
        `${RM}(?=${SEG}\\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive)\\b)${SEG}\\s${PROTECTED_TARGET}`,
        "i",
      ),
      message:
        "루트(/)·시스템 폴더(/etc 등)·홈(~, /home/이름)·상위 폴더(..)·현재 폴더 전체(*, ., $PWD)를 재귀 삭제하는 rm 명령은 차단됩니다. 구체적인 하위 경로(예: rm -rf ./dist)를 지정하세요.",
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
      pattern: new RegExp(`${GIT}reset\\b${SEG}--hard\\b`, "i"),
      message:
        "git reset --hard 는 커밋되지 않은 변경 사항을 영구 삭제합니다. git status / git stash 로 확인 후 git restore <경로> 를 사용하세요.",
    },
    {
      id: "git-clean-force",
      pattern: new RegExp(
        `${GIT}clean\\b${SEG}\\s(?:--force\\b|-(?!-)[A-Za-z]*f[A-Za-z]*${BOUNDARY})`,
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
      pattern: { test: (text) => RUNS_FETCHED.test(text) || runsPipedText(text) },
      message:
        "원격 또는 동적 문자열을 셸이나 인터프리터로 바로 실행(curl | sh)하는 것은 차단됩니다. 파일로 저장해 내용을 검토한 뒤 실행하세요.",
    },
    {
      id: "chmod-777-root",
      pattern: new RegExp(
        `\\bchmod\\b(?=${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b)${SEG}\\s["']?\\/` +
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
        pattern: new RegExp(item.pattern, typeof item.flags === "string" ? item.flags.replace(/[gy]/g, "") : "i"),
        unless: typeof item.unless === "string" ? new RegExp(item.unless, "i") : undefined,
        message: String(item.message || `프로젝트 사용자 정의 규칙(${item.id})에 의해 차단되었습니다.`),
      });
    }
  }
  return [...builtins, ...extras];
}

// 이보다 긴 명령은 정규식 검사가 느려질 수 있어 통과시키지 않는다.
const MAX_LENGTH = 16 * 1024;
const TOO_LONG = {
  id: "uninspectable-command",
  message: "명령이 너무 길어 검사하지 못했습니다. write 도구로 파일을 만들거나 명령을 나눠서 실행하세요.",
};

/** 같은 명령의 다른 표기를 규칙이 아는 모양으로 바꾼 후보들이다. 원문도 항상 함께 검사한다. */
function spellings(text) {
  // 줄 끝 \ 로 이어 쓴 줄과, 파이프 뒤에서 줄을 바꾼 명령을 한 줄로 합친다.
  const joined = text.replace(/\\\r?\n/g, "").replace(/(\|&?)[ \t]*(?:#[^\n]*)?\n\s*/g, "$1 ");
  // 따옴표 안의 ; & | 가 명령 구분자로 보이지 않게 한다.
  const masked = joined.replace(PLAIN_QUOTED, (quoted) => quoted.replace(/[;&|\n]/g, "_"));
  return new Set([text, joined, masked]);
}

/** 명령 치환이 섞인 조각. 안쪽 명령의 옵션과 바깥 명령의 옵션을 구분할 수 없다. */
const SUBSTITUTION = /`|[$<>]\(|\)\s*[^\s)]/;

/** unless 예외는 규칙에 걸린 조각마다 따로 확인한다. 옆 명령이나 주석에 적힌 옵션은 인정하지 않는다. */
function violates(rule, text) {
  if (!rule.pattern.test(text)) return false;
  if (!rule.unless) return true;
  let blocked = false;
  const rest = text.split(/([;&|\n]+)/).map((piece) => {
    if (!rule.pattern.test(piece)) return piece;
    if (!SUBSTITUTION.test(piece) && rule.unless.test(piece.replace(/(^|\s)#[^]*$/, ""))) return "";
    blocked = true;
    return piece;
  });
  // 예외에 해당하는 명령을 지운 나머지도 본다. $(…; …)처럼 여러 조각에 걸친 명령에는 예외를 주지 않는다.
  return blocked || rule.pattern.test(rest.join(""));
}

/**
 * 셸 명령을 규칙 목록과 대조한다. 매칭된 첫 규칙을 반환하고, 안전하면 null 을 반환한다.
 * @param {string} command
 * @param {Array<{id: string, pattern: { test(text: string): boolean }, unless?: RegExp, message: string}>} rules
 */
export function evaluateCommand(command, rules) {
  if (typeof command !== "string" || !command.trim()) return null;
  const raw = command.trim();
  if (raw.length > MAX_LENGTH) return TOO_LONG;

  for (const text of spellings(raw)) {
    const rule = rules.find((candidate) => violates(candidate, text));
    if (rule) return rule;
  }
  return null;
}
