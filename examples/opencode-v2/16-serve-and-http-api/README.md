# V2-16: `opencode serve` 백엔드 서버와 HTTP API 인증(`--server`, `/api/info`, `/openapi.json`)

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: opencode `v2.6.7`

## 무엇을 보여 주나

OpenCode v2는 클라이언트-서버 분리 아키텍처로 동작합니다. `opencode serve`를 띄우면 하나의 서버가 여러 CLI·웹 UI·외부 자동화 스크립트의 요청을 처리하며, 모든 `/api/*` 및 `/openapi.json` 엔드포인트는 **HTTP Basic 인증**으로 보호됩니다.

이 예제는 다음 4가지를 실제 `opencode v2.6.7` 바이너리로 확인합니다.

1. `opencode serve --hostname 127.0.0.1 --port 0` 기동 시 임시 포트 URL과 자동 생성 비밀번호를 캡처하는 방법
2. 비인증·잘못된 비밀번호 요청에 대한 `401 UnauthorizedError` 차단과 `Basic opencode:<password>` 인증 성공(`/api/info`, `/openapi.json`, `/api/session`)
3. `opencode api --server <url>` 및 `opencode run --server <url>`이 `OPENCODE_PASSWORD`(또는 `OPENCODE_SERVER_PASSWORD`)를 통해 실행 중인 서버에 안전하게 붙는 과정
4. CLI에서 `--server`로 실행한 세션이 서버의 `/api/session` 상태에 즉시 공유되는 구조와 `finally` 기반의 안전한 프로세스 정리

## v1 대비 변화와 핵심 개념

| 구분 | v1 | v2 (`v2.6.7`) |
| --- | --- | --- |
| 기본 실행 구조 | 실행마다 로컬 런타임 기동 중심 | 백그라운드 서비스(`opencode service`) 또는 명시적 `opencode serve` 공유 서버 |
| 원격 연결 플래그 | 제한적 서버 연동 | 전역 플래그 `--server <url>` (`--standalone`과 상호 배타적) |
| 인증 기본값 | 설정에 따라 개방 가능 | 비밀번호 미지정 시 시작할 때마다 랜덤 토큰 생성 후 `server password <token>` 출력 |
| API 문서 및 CLI 래퍼 | 별도 호출 필요 | `/openapi.json`(OpenAPI 3.1.0) 내장 + `opencode api --server <url> GET /api/info` 지원 |

### 비밀번호 전달 규칙

- **서버 측(`opencode serve`)**:
  - `OPENCODE_SERVER_PASSWORD`를 환경 변수로 주지 않으면 랜덤 비밀번호를 생성해 stdout 두 번째 줄에 `server password <토큰>` 형식으로 출력합니다.
  - `OPENCODE_SERVER_PASSWORD`를 미리 지정하면 그 값을 사용하고 비밀번호 출력 줄을 생략합니다(로그 노출 방지).
- **클라이언트 측(`curl` / Python `urllib`)**:
  - HTTP Basic Auth 사용자 이름은 `opencode`, 비밀번호는 위 토큰입니다(`Authorization: Basic base64("opencode:<password>")`).
- **클라이언트 측(`opencode run --server`, `opencode api --server`)**:
  - 환경 변수 `OPENCODE_PASSWORD` 또는 `OPENCODE_SERVER_PASSWORD`로 비밀번호를 전달합니다. 미설정 시 `Server at ... requires a password; set OPENCODE_PASSWORD` 오류로 즉시 실패합니다.

## 파일 구성

```text
16-serve-and-http-api/
├── README.md        이 문서
├── opencode.jsonc   serve 기동 대상 프로젝트 설정
└── check.py         serve 기동 → 401/200 HTTP API 검증 → api/run --server → 세션 동기화 → 종료 자동 검증
```

## 실행 방법

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
cd examples/opencode-v2/16-serve-and-http-api
python3 check.py
```

격리된 `OpenCodeV2Sandbox` 안에 임시 포트로 `opencode serve`를 띄우고 10개 항목을 검증한 뒤 `finally` 블록에서 서버를 확실히 종료합니다.

### 2. 수동으로 서버 띄우고 API 탐색하기

터미널 1에서 고정 비밀번호와 함께 서버를 띄웁니다.

```bash
cd examples/opencode-v2/16-serve-and-http-api
OPENCODE_SERVER_PASSWORD=demo-pass opencode serve --hostname 127.0.0.1 --port 4096
```

터미널 2에서 비인증 차단과 인증 성공을 비교합니다.

```bash
# 1) 인증 없이 호출 → HTTP 401 UnauthorizedError
curl -i http://127.0.0.1:4096/api/info

# 2) Basic 인증으로 서버 정보 및 OpenAPI 스펙 확인 → HTTP 200
curl -s -u opencode:demo-pass http://127.0.0.1:4096/api/info | python3 -m json.tool
curl -s -u opencode:demo-pass http://127.0.0.1:4096/openapi.json | head -c 300

# 3) opencode CLI로 같은 서버에 API/프롬프트 요청
OPENCODE_PASSWORD=demo-pass opencode api --server http://127.0.0.1:4096 GET /api/info
OPENCODE_PASSWORD=demo-pass opencode run --server http://127.0.0.1:4096 "서버 연결 테스트"
```

## 기대 결과

`python3 check.py` 실행 시 10개 검증이 모두 통과합니다.

```text
[PASS] opencode serve 기동 시 listening URL과 자동 생성 password 2줄 출력
[PASS] 비인증 GET /api/info 및 /openapi.json 요청은 HTTP 401로 거부됨
[PASS] 잘못된 비밀번호의 Basic 인증 요청도 HTTP 401로 거부됨
[PASS] Basic 인증 GET /api/info가 200 OK와 version/pid/urls JSON 반환
[PASS] Basic 인증 GET /openapi.json이 OpenAPI 3.1 스펙과 핵심 API 경로를 노출
[PASS] 비밀번호 없이 opencode api --server 호출 시 인증 오류로 실패(rc!=0)
[PASS] OPENCODE_PASSWORD와 함께 opencode api --server GET /api/info 성공
[PASS] opencode run --server 실행 성공 및 FakeLLM 응답 수신
[PASS] GET /api/session에 opencode run --server로 생성한 세션이 기록됨
[PASS] finally 블록에서 opencode serve 프로세스가 정상 종료됨
== 10 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

1. **`--server`와 `--standalone`을 동시에 쓰지 마세요**: `harness_test.py`의 `sb.opencode()`는 기본적으로 `--standalone`을 붙이므로, 외부 `serve` 인스턴스에 붙을 때는 반드시 `standalone=False`를 넘겨야 합니다.
2. **SPA 폴백 경로와 `/api/*` 경로를 혼동하지 마세요**: `/session`이나 `/config`처럼 `/api/` 접두사가 없는 경로는 웹 UI(SPA)의 `<!doctype html>`을 `200 OK`로 돌려줍니다. 실제 JSON REST API는 반드시 `/api/info`, `/api/session` 등 `/api/*` 경로(또는 `/openapi.json`)를 사용하세요.
3. **자동 생성 비밀번호 stdout 파싱 순서**: 비밀번호 환경 변수 없이 `opencode serve`를 띄우면 stdout 첫 줄이 `server listening on http://...`, 둘째 줄이 `server password <token>`입니다. CI/테스트 스크립트에서는 두 줄을 순서대로 읽고, 예외가 발생해도 프로세스가 남지 않도록 반드시 `try ... finally`로 종료해야 합니다.
4. **원격 바인딩 주의**: 로컬 개발·테스트에는 `--hostname 127.0.0.1`을 유지하고, 외부 네트워크에 노출해야 한다면 리버스 프록시(TLS)와 강력한 `OPENCODE_SERVER_PASSWORD`를 함께 설정하세요.
