# V2-12: `execute.after` 도구 출력 시크릿 마스킹 (v1 P11의 v2 포팅)

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

`.env` 파일을 차단해도 애플리케이션 로그 파일(`sample-app.log`) 안에 API 키나 Bearer 토큰이 찍혀 있을 수 있습니다.
`ctx.tool.hook("execute.after")`에서 모델에게 돌아가는 **`ev.result.content[].text`**를 가공하면, 에이전트가 로그를 읽더라도 비밀값은 `[REDACTED-API-KEY]` / `Bearer [REDACTED-TOKEN]`으로 치환되어 모델 컨텍스트로 유출되지 않습니다.

## 따라 하기

```bash
cd examples/opencode-v2/12-plugin-output-redaction
python3 check.py
```
