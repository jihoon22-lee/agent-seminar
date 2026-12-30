# PI-08: 커스텀 도구(`registerTool` + TypeBox), 명령(`registerCommand`), 상태(`appendEntry`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

별도 MCP 프로세스를 띄우지 않고도 TypeScript Extension 안에서 모델이 호출할 커스텀 도구와 슬래시 명령을 바로 등록합니다.

- `typebox`는 Pi 런타임이 호스트로 제공하므로 별도 `npm install` 없이 바로 `import { Type } from "typebox"` 가능
- `pi.appendEntry("owner_lookup", ...)`로 세션 JSONL 트리에 커스텀 상태를 기록해 재개/포크 후에도 보존

## 따라 하기

```bash
cd examples/pi/08-extension-custom-tool
python3 check.py
```
