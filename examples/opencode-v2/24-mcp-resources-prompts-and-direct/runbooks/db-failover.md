# DB 페일오버 런북 ([RUNBOOK:DB-FAILOVER-PROMOTE])

1. Primary DB 쓰기 트래픽을 읽기 전용 모드로 전환하고 복제 지연(replication lag < 100ms)을 확인한다.
2. Standby 노드를 새 Primary로 승격(`promote`)하고 커넥션 풀 엔드포인트를 갱신한다.
3. 이전 Primary 노드를 격리해 split-brain을 방지한다.
