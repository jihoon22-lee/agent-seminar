# PI-30: Pi Package 전체 CLI 수명주기(`install`/`list`/`remove`)와 `!pattern` 리소스 필터링

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

[PI-09](../09-pi-package-bundle/)가 정적 `.pi/settings.json`에 선언된 로컬 패키지의 기본 로드를 보여 주었다면, **PI-30**은 실전 팀 배포 시나리오에서 **멀티 리소스 Pi Package(`extensions` + `skills` + `prompts` + `themes`)의 전체 CLI 수명주기**를 끝까지 검증합니다.

1. **`pi install <path> -l --approve`**: 프로젝트 로컬 `.pi/settings.json` 생성 및 패키지 소스 등록
2. **`pi list --approve` vs `--no-approve`**: 설치 목록 조회 및 Project Trust 경계 확인
3. **객체 형태(`object form`) 리소스 필터링**: 활성 리소스는 유지하면서 `!pattern`으로 deprecated 확장·스킬·프롬프트를 정밀 제외
4. **`pi remove <source> -l --approve`**: `.pi/settings.json`에서 엔트리 제거 및 이후 세션에서 리소스 완전 해제 확인

## 패키지 구조 (`team-kit/`)

```text
30-package-install-lifecycle-and-filtering/
├── README.md
├── check.py                              # 격리 워크스페이스에서 install -> list -> filter -> remove 전체 검증 (12 checks)
└── team-kit/                             # @demo/team-ops-kit (v1.2.0)
    ├── package.json                      # "pi" 매니페스트 + peerDependencies + "pi-package" 키워드
    ├── CHANGELOG.md                      # 패키지 업데이트 체인지로그
    ├── extensions/
    │   ├── release-guard.ts              # [활성] kit_release_check 도구
    │   ├── deploy-info.ts                # [활성] kit_deploy_info 도구
    │   └── deprecated.ts                 # [제외 대상] kit_deprecated_ping 도구
    ├── skills/
    │   ├── kit-ops/SKILL.md              # [활성] 팀 운영 체크리스트 스킬
    │   └── legacy-ops/SKILL.md           # [제외 대상] 구버전 운영 스킬
    ├── prompts/
    │   ├── release-brief.md              # [활성] /release-brief 템플릿
    │   └── legacy-brief.md               # [제외 대상] /legacy-brief 템플릿
    └── themes/
        └── team-ocean.json               # [활성] 커스텀 OKHSL 테마
```

## 핵심 패턴

### 1) `package.json`의 `pi` 매니페스트와 `peerDependencies`

Pi 호스트가 제공하는 모듈(`@earendil-works/pi-coding-agent`, `typebox` 등)은 `dependencies`가 아니라 `peerDependencies`에 `"*"`로 선언합니다. `dependencies`에 넣으면 번들 중복으로 확장 경고가 발생할 수 있습니다.

```json
{
  "name": "@demo/team-ops-kit",
  "version": "1.2.0",
  "keywords": ["pi-package"],
  "peerDependencies": {
    "@earendil-works/pi-coding-agent": "*",
    "typebox": "*"
  },
  "pi": {
    "extensions": ["./extensions"],
    "skills": ["./skills"],
    "prompts": ["./prompts"],
    "themes": ["./themes"]
  }
}
```

### 2) `.pi/settings.json` 객체 형태 필터링

`pi install <path> -l --approve` 직후에는 `.pi/settings.json`에 문자열 경로가 기록되어 패키지의 모든 리소스(`deprecated.ts`, `legacy-ops`, `legacy-brief.md` 포함)가 로드됩니다. 특정 리소스만 선별하려면 `packages` 항목을 객체 형태로 바꿔 glob 및 `!pattern` 제외 규칙을 지정합니다.

```json
{
  "theme": "team-ocean",
  "packages": [
    {
      "source": "../path/to/team-kit",
      "extensions": ["extensions/*.ts", "!extensions/deprecated.ts"],
      "skills": ["skills/**", "!skills/legacy-ops/**"],
      "prompts": ["prompts/*.md", "!prompts/legacy-brief.md"],
      "themes": ["themes/*.json"]
    }
  ]
}
```

## 실행 방법

```bash
cd examples/pi/30-package-install-lifecycle-and-filtering
python3 check.py
```

`check.py`는 `PiSandbox` 내부의 임시 워크스페이스(`sb.root/project-workspace`)에서만 `install`·`remove`를 수행하므로 저장소 내에는 어떤 임시 파일도 남기지 않습니다.

## 실전 함정 및 주의사항 (`pi 1.11.0`)

1. **매니페스트 디렉터리 표기와 설정 필터 글롭 표기의 차이**:
   `package.json`의 `"pi"` 매니페스트에서는 `"./extensions"`처럼 디렉터리 루트를 적을 수 있지만, `.pi/settings.json`의 객체 필터에서는 발견된 파일 경로에 대해 glob 매칭을 수행하므로 `"extensions"`만 적으면 파일이 매칭되지 않습니다. 반드시 `"extensions/*.ts"` 또는 `"extensions/**"`(또는 제외 전용 `["!extensions/deprecated.ts"]`) 형태로 지정해야 합니다.
2. **로컬 패키지 경로 정규화와 동일성 판별**:
   `pi install <abs-path> -l`은 `.pi/settings.json`에 `.pi/` 기준 상대 경로(`../../../../...`)로 저장하지만, `pi remove <abs-path> -l`은 해석된 절대 경로로 패키지 동일성을 판별하므로 절대 경로를 넘겨도 정확히 제거됩니다.
3. **Project Trust 경계**:
   `-l`로 설치된 패키지는 `.pi/settings.json`에 기록되므로 `pi list --no-approve`나 미신뢰 세션에서는 아예 로드·표시되지 않습니다.
4. **테마 JSON 스키마 엄격성**:
   커스텀 테마 JSON은 문서화된 필수 컬러 토큰이 모두 채워져 있어야 하며 미지원 키가 있으면 로드 시 오류가 보고됩니다.
