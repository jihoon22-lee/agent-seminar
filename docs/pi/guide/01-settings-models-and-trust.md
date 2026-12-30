# 1. 설정(`settings.json`), 모델(`models.json`), Project Trust 보안 모델

기준 버전: **pi 1.11.0** · 관련 예제: [PI-01](../../../examples/pi/01-settings-and-trust/), [PI-02](../../../examples/pi/02-models-and-provider/)

## 설정 파일 위치와 도구 제어

- 전역: `~/.pi/agent/settings.json`, `~/.pi/agent/models.json` (`--agent-dir` 또는 `PI_CODING_AGENT_DIR`로 변경 가능)
- 프로젝트: `.pi/settings.json`

`defaultTools`는 `+이름`/`-이름`만 나열하면 상위 도구 집합을 **증분 수정**하고, 일반 이름을 넣으면 **통째로 교체**합니다.

```json
{
  "$schema": "https://pi.dev/schemas/settings.schema.json",
  "defaultTools": ["-bash", "+grep", "+find"]
}
```

## `models.json`과 3종 모델 타입

Pi의 `models.json`은 일반 대화 모델(`type: "chat"`)뿐 아니라 이미지 생성 모델(`"image"`), Codemode에서 호출할 수 있는 경량 판별기 모델(`"classifier"`)까지 선언할 수 있습니다. `apiKey`와 `headers`는 `$ENV_NAME` 치환과 `!command` 명령 출력 주입을 모두 지원합니다.

## Project Trust 모델 — 그리고 보안 경계

남의 저장소를 `git clone`해서 `pi`를 열었을 때 `.pi/extensions/`의 임의 코드가 몰래 실행되는 것을 막기 위해, Pi는 다음 프로젝트 리소스를 읽기 전에 **Project Trust** 승인을 요구합니다:

- `.pi/settings.json`, `.pi/mcp.json`, `.pi/extensions`, `.pi/skills`, `.pi/prompts`, `.pi/themes`, `.pi/SYSTEM.md`, `.agents/skills`
- 저장 위치: `~/.pi/agent/trust.json` (대화형 `/trust`로 저장)
- **비대화형 모드(`-p`, `--mode json`, `--mode rpc`)**: 프롬프트를 띄울 수 없으므로 명시적으로 **`--approve`** 또는 **`--no-approve`**를 넘겨야 합니다.
- **중요한 한계 ("Trust ≠ Sandbox")**: Trust는 "프로젝트 리소스를 로드할지"만 결정합니다. 일단 실행된 도구와 확장은 Pi 프로세스의 OS 권한 그대로 동작하므로, 강한 격리가 필요하면 컨테이너/VM 안에서 실행해야 합니다.
