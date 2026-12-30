// OMP-28: 순수 ESM 9대 위험 명령 규칙 엔진 (단순한 명령에만 오탐 예외를 주는 방식)
// OMP 확장(.omp/extensions/danger-guard/index.ts)과 단위 테스트(tests/rules.test.mjs)가 동일 모듈을 import합니다.

const SEG = "[^;&|\\n]*";
// 재귀 삭제를 막을 대상. 폴더 자체와 그 안 전체(/*)만 막고, 구체적인 하위 폴더는 허용합니다.
const PROTECTED_PATHS = [
  "\\/[\"']?\\.{0,2}|\\*|\\.\\.?", // 루트·현재·상위 폴더
  "\\$(?:HOME|PWD)|\\$\\{(?:HOME|PWD)(?::[^}\\s]*)?\\}|(?:\\$\\(|`)\\s*pwd(?:\\s+-[LP])?\\s*(?:\\)|`)",
  "~[\\w.+-]*|(?:\\/mnt\\/[a-z])?\\/(?:home|Users)(?:[\"']?\\/(?:\\$\\([\\w -]*\\)|\\$\\{[^}\\s]*\\}|[^\\s;&|(){}<>`\\\\/])+)?", // /home/이름, WSL의 /mnt/c/Users/이름
  "\\/{1,4}(?:Applications|dev|Library|media|mnt(?:\\/[a-z])?|opt|private|root|run|srv|Volumes)",
  "\\/{1,4}(?:usr(?:\\/(?:include|libexec|local|share))?|var(?:\\/lib)?)",
].join("|");
// 운영체제가 쓰는 폴더는 그 아래까지 막습니다.
const SYSTEM_PATHS = "\\/{1,4}(?:bin|boot|etc|lib(?:32|64|x32)?|proc|sbin|sys|System|usr\\/(?:s?bin|lib(?:32|64|x32)?))";
const QUOTES = "[\\\\\"']*(?![\\\\\"'])";
// 끝에 붙은 /, /*, /.. 까지 같은 대상으로 봅니다. "$HOME"/work 처럼 경로가 더 이어지면 하위 폴더입니다.
const PROTECTED_TARGET =
  `${QUOTES}(?:${SYSTEM_PATHS}(?=[\\s;&|)}<>\`"'\\\\/*]|$)` +
  `|(?:${PROTECTED_PATHS})(?:${QUOTES}\\/(?:\\.{1,2}|\\*)?)*${QUOTES}(?:\\*${QUOTES})?` +
  "(?:(?<=[\"'])(?![\\w./~-])|(?=\\s|$|[;&|)}<>`])))";
// 명령 조각마다 첫 번째 rm에서만 검사합니다. rm이 수천 번 반복된 입력에서도 느려지지 않습니다. docker run --rm은 제외합니다.
const RM = `(?:^|[;&|\\n])(?=(${SEG}?(?<!-)\\brm\\b))\\1`;
// git과 하위 명령 사이에 전역 옵션(-C <경로>, -c <설정> 등)이 있으면 옵션을 해석하지 않고 뒤에서 하위 명령을 찾습니다.
// (?=(…))\1 은 첫 번째 위치에 고정해 같은 구간을 여러 번 훑지 않게 합니다.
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
// 실행할 코드가 명령에 그대로 보이는 호출. 이 모양과 정확히 같을 때만 안전하다고 봅니다.
const SCRIPT = "[\\w./][\\w./-]*";
// node -e '…' 뒤에 -i가 오면 입력까지 실행하므로, 옵션이 아닌 인자와 출력 리다이렉션만 이어질 때 인정합니다.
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
// 코드가 보여도 그 안에서 받은 글자를 다시 실행할 수 있으면 안전하다고 보지 않습니다.
const RUNS_INPUT = /exec|eval|system|spawn|popen|subprocess|compile|Function|\bvm\b|run_|import\s*\(|\/dev\/|\/proc\/|`/;
// 받은 글자를 자료로만 다루는 명령. 인자에 sh 같은 이름이 있어도 통과시킵니다.
const FILTER = /^(?:jq|grep|egrep|fgrep|cat|tee)(?=\s|$)/;
const BLOCK = /\b(?:while|until|for|if|case|select)\b|[({]/;
const SIMPLE_WORDS = "[\\w \\t./:=,@%+-]*";
const SIMPLE_LIST = new RegExp(`^(?:${SIMPLE_WORDS}(?:;|&&|\\n))*${SIMPLE_WORDS}$`);
// 리다이렉션 앞에 이런 명령이 있으면 뒤에 오는 글자는 그 명령의 인자입니다.
const READER =
  /^\s*(?:(?:while|until|if|!|IFS=\S*)\s+)*(?:read|mapfile|readarray|done|cat|tee|jq|grep|sed|awk|sort|uniq|head|tail|wc|cut|tr|diff|column|tar|gzip|gunzip|base64|md5sum|shasum|sha\d+sum|psql|mysql|sqlite3|python[\d.]*|node|perl|ruby|php)(?=\s|$)/;

/** 한 단계가 받은 글자를 실행할 수 있는지 봅니다. 안전하다고 확인된 호출을 지우고 남은 이름을 찾습니다. */
function runsInput(stage) {
  const body = stage.trim();
  if (FILTER.test(body) && !/["'`$\\(){};&|\n]/.test(body.replace(PLAIN_QUOTED, ""))) return false;
  return RUNNER.test(body.replace(OWN_CODE, (call) => (RUNS_INPUT.test(call) ? call : "")));
}

/** curl·echo 등의 출력이 파이프, >( … ), < <( … ), <<< 를 거쳐 실행되는지 단계별로 확인합니다. */
function runsPipedText(text) {
  const source = /\b(?:curl|wget|echo|printf|base64)\b/.exec(text);
  if (!source) return false;
  // 블록도 따옴표도 없이 단순하면 ; 나 && 너머의 명령은 이 입력과 관계가 없습니다. 확실하지 않으면 전부 봅니다.
  const hasBlock = BLOCK.test(text);
  const simpleHead = new RegExp(`^${SIMPLE_WORDS}(?=;|&&|\\n)`);
  const after = (stage) => (!hasBlock && simpleHead.exec(stage.trimStart())?.[0]) || stage;
  const before = (part) => (!BLOCK.test(part) && SIMPLE_LIST.test(part) ? part.split(/;|&&|\n/).pop() : part);
  // 마지막 리다이렉션의 앞부분에는 그 전의 리다이렉션과 명령이 모두 들어 있으므로 한 번만 검사하면 됩니다.
  // <<< "$(curl …)" bash 처럼 명령이 뒤에 올 수 있으면 전체를 봅니다.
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
// jq 명령의 인자로 쓰인 점(jq -r . <(curl …))은 source가 아니라 필터이므로 제외합니다.
// > jq . <(curl …) 처럼 jq가 명령 자리가 아니면 점은 source입니다.
const JQ_DOT =
  "(?:^|(?<!\\\\)\\(|(?<![\\\\<>])[;&|\\n])[ \\t]*(?:(?:if|while|until|then|do|else|time|!|\\w{1,32}=[\\w./:-]{0,64})[ \\t]+){0,4}" +
  "(?:[\\w./-]{0,64}\\/)?jq(?:[ \\t]+[\\w=:,/@%+-]{1,64}){0,8}[ \\t]+\\.";
const RUNS_FETCHED = new RegExp(
  `(?:^|[\\s(/])(?:${RUNNER_NAMES}|source|\\.(?<!${JQ_DOT}))(?:\\s+-\\S+)*\\s+(?:<\\s+|<<<\\s*)?["']?(?:<\\(|\\$\\(|\`)\\s*(?:curl|wget)\\b`,
);

/**
 * 9개 기본 위험 명령 규칙을 생성합니다.
 * @param {{ allowForceWithLease?: boolean }} [opts]
 */
export function buildBuiltinRules(opts = {}) {
  const allowLease = opts.allowForceWithLease !== false;

  const gitPushForcePattern = allowLease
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
      id: "pipe-to-shell",
      category: "remote-code-exec",
      pattern: { test: (text) => RUNS_FETCHED.test(text) || runsPipedText(text) },
      message:
        "원격 또는 동적 문자열을 파이프로 셸에 바로 실행(| sh / | bash)하는 것은 차단됩니다. 스크립트를 파일로 검토한 뒤 실행하세요.",
    },
    {
      id: "rm-recursive-root",
      category: "filesystem-destruction",
      pattern: new RegExp(
        `${RM}(?=${SEG}\\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive)\\b)${SEG}\\s${PROTECTED_TARGET}`,
        "i",
      ),
      message:
        "루트(/)·시스템 폴더(/etc 등)·홈(~, /home/이름)·상위 폴더(..)·현재 폴더 전체(*, ., $PWD) 재귀 삭제는 차단됩니다. rm -rf ./dist 처럼 구체적인 하위 경로를 지정하세요.",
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
      pattern: new RegExp(`${GIT}reset\\b${SEG}--hard\\b`, "i"),
      message:
        "git reset --hard 는 커밋되지 않은 변경 사항을 영구 삭제합니다. 먼저 커밋해 두거나 git reset --soft 를 사용하세요.",
    },
    {
      id: "chmod-recursive-777",
      category: "insecure-permissions",
      pattern: new RegExp(
        `\\bchmod\\b(?=${SEG}\\s(?:-[A-Za-z]*R[A-Za-z]*|--recursive)\\b)${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b` +
          `|\\bchmod\\b(?=${SEG}\\s(?:0?777|a\\+rwx|ugo\\+rwx)\\b)${SEG}\\s["']?\\/`,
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
        `\\bdocker\\s+system\\s+prune\\b${SEG}\\s(?:--all\\b|-(?!-)[A-Za-z]*a[A-Za-z]*${BOUNDARY})`,
        "i",
      ),
      message:
        "docker system prune -a / --all 은 미사용 이미지 전체를 삭제합니다. --filter 로 범위를 제한하세요.",
    },
    {
      id: "fork-bomb-or-env-exfil",
      category: "dos-or-exfiltration",
      pattern: new RegExp(
        `:\\(\\)\\s*\\{[^}]{0,40}:\\s*\\|\\s*:[^}]{0,40}&\\s*\\}` +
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
        pattern: new RegExp(item.pattern, typeof item.flags === "string" ? item.flags.replace(/[gy]/g, "") : "i"),
        unless: typeof item.unless === "string" ? new RegExp(item.unless, "i") : undefined,
        message: String(item.message || `사용자 정의 규칙(${item.id})에 의해 차단되었습니다.`),
      });
    }
  }
  return [...builtins, ...extras];
}

// 셸 문법을 정규식으로 끝까지 해석하기는 어렵고, 잘못 해석한 만큼 우회로가 생깁니다.
// 그래서 원문 전체를 규칙으로 검사하는 것을 기본으로 하고, 아래의 "단순한 명령"에만 오탐 예외를 줍니다.

// 이보다 긴 명령은 정규식 검사가 느려질 수 있어 통과시키지 않습니다.
const MAX_LENGTH = 16 * 1024;
const HOLE = "\uE000";
// 화면이나 /dev/null로 보내는 리다이렉션은 명령을 실행하지 않으므로 무시합니다.
const HARMLESS_REDIRECT = /[ \t][12]?>>?[ \t]*(?:&[12]|\/dev\/null)(?=[ \t;&]|$)/g;
// 글자, 숫자, 경로에 쓰는 기호와 명령 구분자만 남으면 단순한 명령입니다. $ ` \ ( ) { } < > | # 등은 없어야 합니다.
const SIMPLE = new RegExp(`^(?:[\\p{L}\\p{N} \\t./:=,@%+_~*?${HOLE}-]|;|&&|\\n)*$`, "u");

// 인자를 글자로만 다루는 명령. 앞에 환경 변수 할당이나 sudo가 붙으면 예외를 주지 않습니다.
const DATA_ONLY = /^(?:echo|printf|grep|egrep|fgrep|rg(?![^]*\s--(?:pre|hostname-bin)\b)|git[ \t]+commit)(?=[ \t]|$)/;

/**
 * 단순한 명령이면 ; && 줄바꿈으로 나눈 뒤 echo·grep처럼 글자만 다루는 부분을 뺀 나머지를 반환합니다.
 * 조금이라도 복잡하면 원문을 그대로 반환해 전체를 검사하게 합니다.
 */
function partsToInspect(command) {
  const quoted = [];
  const skeleton = command
    .replace(PLAIN_QUOTED, (text) => {
      quoted.push(text);
      return HOLE;
    })
    .replace(HARMLESS_REDIRECT, "");
  if (command.includes(HOLE) || !SIMPLE.test(skeleton)) return [command];

  return skeleton
    .split(/;|&&|\n/)
    .map((part) => part.trim().replaceAll(HOLE, () => quoted.shift()))
    .filter((part) => part && !DATA_ONLY.test(part));
}

/** 같은 명령의 다른 표기를 규칙이 아는 모양으로 바꾼 후보들입니다. 원문도 항상 함께 검사합니다. */
function spellings(text) {
  // 줄 끝 \ 로 이어 쓴 줄과, 파이프 뒤에서 줄을 바꾼 명령을 한 줄로 합칩니다.
  const joined = text.replace(/\\\r?\n/g, "").replace(/(\|&?)[ \t]*(?:#[^\n]*)?\n\s*/g, "$1 ");
  // 따옴표 안의 ; & | 가 명령 구분자로 보이지 않게 합니다.
  const masked = joined.replace(PLAIN_QUOTED, (quoted) => quoted.replace(/[;&|\n]/g, "_"));
  return new Set([text, joined, masked]);
}

/** 명령 치환이 섞인 조각. 안쪽 명령의 옵션과 바깥 명령의 옵션을 구분할 수 없습니다. */
const SUBSTITUTION = /`|[$<>]\(|\)\s*[^\s)]/;

/** unless 예외는 규칙에 걸린 조각마다 따로 확인합니다. 옆 명령이나 주석에 적힌 옵션은 인정하지 않습니다. */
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
  // 예외에 해당하는 명령을 지운 나머지도 봅니다. $(…; …)처럼 여러 조각에 걸친 명령에는 예외를 주지 않습니다.
  return blocked || rule.pattern.test(rest.join(""));
}

/**
 * 셸 명령이 위험 규칙에 해당하는지 판정합니다.
 * @param {string} command
 * @param {{ allowForceWithLease?: boolean, disabledRules?: string[], extraRules?: Array<any> }} [options]
 */
export function evaluateCommand(command, options = {}) {
  const raw = String(command || "").trim();
  if (raw.length > MAX_LENGTH) {
    return {
      blocked: true,
      ruleId: "uninspectable-command",
      category: "too-long",
      message: "명령이 너무 길어 검사하지 못했습니다. write 도구로 파일을 만들거나 명령을 나눠서 실행하세요.",
      segment: raw.slice(0, 200),
    };
  }

  const rules = compileRules(options);
  for (const part of partsToInspect(raw)) {
    for (const text of spellings(part)) {
      const rule = rules.find((candidate) => violates(candidate, text));
      if (rule) {
        return { blocked: true, ruleId: rule.id, category: rule.category, message: rule.message, segment: part };
      }
    }
  }
  return { blocked: false, ruleId: null, category: null, message: null, segment: null };
}
