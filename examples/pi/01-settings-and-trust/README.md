# PI-01: `settings.json` 도구 조합과 Project Trust 경계

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. Pi의 기본 도구는 **4개(`read`, `bash`, `edit`, `write`)**뿐이며, `grep`·`find`·`ls`조차 기본 비활성입니다.
2. `.pi/settings.json`의 `"defaultTools": ["-bash", "+grep", "+find"]`처럼 `+`/`-` 접두어로 상속된 도구 집합을 부분 조정할 수 있습니다.
3. 프로젝트 설정(`.pi/`)은 **Project Trust**를 승인(`--approve`)했을 때만 적용되며, `--no-approve`로 실행하면 프로젝트 설정이 무시되고 기본 4개 도구로 떨어집니다.

## 따라 하기

```bash
cd examples/pi/01-settings-and-trust
python3 check.py
```
