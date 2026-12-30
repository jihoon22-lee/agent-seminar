# Release Cost & Token Audit Sample

OMP supports multi-model routing (`default`, `smol`, `slow`, `plan`, `commit`) and offline token counting.

한국어와 영문, 코드가 섞인 프롬프트는 토크나이저(OpenAI O200kBase, Claude V3/V5, Qwen3)마다 토큰 수가 다르게 계산됩니다.

```python
def estimate_usd(input_tokens: int, output_tokens: int, rate_per_m: float = 3.0) -> float:
    return (input_tokens + output_tokens) * rate_per_m / 1_000_000
```
