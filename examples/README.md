# 전체 예제 인덱스 (멀티 하네스)

각 하네스 폴더 안에 독립적으로 실행·검증할 수 있는 예제들과 상세 `README.md`가 정리되어 있습니다.

| 하네스 | 버전 | 예제 수 | 실행 명령 | 목록 문서 |
|---|---|---|---|---|
| **opencode v2** | `v2.6.7` | 14개 (`V2-01`–`V2-14`) | `python3 tools/run_checks.py opencode-v2` | [examples/opencode-v2/README.md](opencode-v2/README.md) |
| **pi** | `1.11.0` | 14개 (`PI-01`–`PI-14`) | `python3 tools/run_checks.py pi` | [examples/pi/README.md](pi/README.md) |
| **omp (Oh-My-Pi)** | `19.8.11` | 14개 (`OMP-01`–`OMP-14`) | `python3 tools/run_checks.py omp` | [examples/omp/README.md](omp/README.md) |
| **opencode v1** *(아카이브)* | `1.19.5` | 52개 (`C1`–`X2`) | `python3 tools/run_checks.py opencode-v1` | [examples/opencode-v1/README.md](opencode-v1/README.md) |

모든 `check.py`는 [tools/harness_test.py](../tools/harness_test.py)와 [tools/fake_llm.py](../tools/fake_llm.py)(v1은 [tools/octest.py](../tools/octest.py))를 이용해 임시 샌드박스에서 격리 실행되므로, 사용자의 실제 설정과 세션을 건드리지 않습니다.
