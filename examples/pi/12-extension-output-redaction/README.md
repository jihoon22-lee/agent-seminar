# PI-12: `tool_result` 훅으로 도구 출력 시크릿 자동 마스킹

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

`pi.on("tool_result")`에서 `{ content }`를 반환하면 도구 실행 결과 텍스트가 모델에게 전달되기 전에 치환됩니다.
애플리케이션 로그(`sample.log`) 안에 섞여 들어온 API 키(`sk-live-...`)와 Bearer JWT를 자동으로 가려 유출을 차단합니다.

## 따라 하기

```bash
cd examples/pi/12-extension-output-redaction
python3 check.py
```
