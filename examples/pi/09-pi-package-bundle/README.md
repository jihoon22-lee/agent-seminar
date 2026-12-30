# PI-09: Pi Package 번들링과 리소스 필터링(`!pattern`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

Extension + Skill + Prompt Template을 하나의 `package.json`(`"pi"` 매니페스트)으로 묶어 npm·git·로컬 경로로 배포하고, 소비하는 프로젝트에서 원하는 리소스만 골라 켤 수 있습니다.

- **호스트 패키지 규칙**: `@earendil-works/pi-coding-agent`, `typebox` 등은 `dependencies`가 아니라 `peerDependencies: "*"`로 선언합니다.
- **리소스 필터링**: `"extensions": ["extensions/*.ts", "!extensions/legacy.ts"]`처럼 `!` 제외 패턴으로 `legacy.ts`만 끄고 `active.ts`·`kit-runbook`·`/standup`만 로드합니다 (`pi config` TUI로도 토글 가능).

## 따라 하기

```bash
cd examples/pi/09-pi-package-bundle
python3 check.py
```
