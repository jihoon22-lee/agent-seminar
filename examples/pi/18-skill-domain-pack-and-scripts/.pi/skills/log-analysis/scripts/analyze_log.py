#!/usr/bin/env python3
"""결정적 스트리밍 로그 분석기 (표준 라이브러리 전용) — 시간 창 집계 및 ERROR 급증 구간 탐지."""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})Z?\s+"
    r"(?P<level>DEBUG|INFO|WARN|ERROR)\s+"
    r"(?P<component>[a-zA-Z0-9_.-]+)\s+"
    r"(?P<msg>.*)$"
)
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
NUM_RE = re.compile(r"\b\d{3,}\b")


def parse_window_seconds(spec: str) -> int:
    spec = spec.strip().lower()
    if spec.endswith("m"):
        return int(spec[:-1]) * 60
    if spec.endswith("s"):
        return int(spec[:-1])
    if spec.endswith("h"):
        return int(spec[:-1]) * 3600
    raise ValueError(f"Unsupported window format: {spec}")


def floor_bucket(ts: dt.datetime, window_sec: int) -> dt.datetime:
    epoch = int(ts.replace(tzinfo=dt.timezone.utc).timestamp())
    floored = epoch - (epoch % window_sec)
    return dt.datetime.fromtimestamp(floored, tz=dt.timezone.utc).replace(tzinfo=None)


def normalize_msg(msg: str) -> str:
    msg = UUID_RE.sub("<uuid>", msg)
    msg = NUM_RE.sub("<n>", msg)
    return msg


def analyze(
    log_path: Path,
    *,
    window_sec: int,
    t_from: dt.datetime | None,
    t_to: dt.datetime | None,
    component: str | None,
    top_n: int,
    error_threshold: int,
) -> dict:
    levels: collections.Counter[str] = collections.Counter()
    components: collections.Counter[str] = collections.Counter()
    err_patterns: collections.Counter[str] = collections.Counter()
    warn_patterns: collections.Counter[str] = collections.Counter()
    buckets: dict[dt.datetime, dict[str, int]] = collections.defaultdict(lambda: collections.Counter())
    total_lines = 0
    matched_lines = 0

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            total_lines += 1
            m = LINE_RE.match(raw.strip())
            if not m:
                continue
            ts = dt.datetime.fromisoformat(m.group("ts"))
            if t_from and ts < t_from:
                continue
            if t_to and ts >= t_to:
                continue
            comp = m.group("component")
            if component and comp != component:
                continue

            matched_lines += 1
            lvl = m.group("level")
            msg = m.group("msg")
            levels[lvl] += 1
            components[comp] += 1
            b = floor_bucket(ts, window_sec)
            buckets[b][lvl] += 1
            if lvl == "ERROR":
                err_patterns[f"[{comp}] {normalize_msg(msg)}"] += 1
            elif lvl == "WARN":
                warn_patterns[f"[{comp}] {normalize_msg(msg)}"] += 1

    timeline = []
    incidents = []
    active: dict | None = None

    for b in sorted(buckets):
        counts = dict(buckets[b])
        err_cnt = counts.get("ERROR", 0)
        end_b = b + dt.timedelta(seconds=window_sec)
        timeline.append({"bucket": b.isoformat(), "counts": counts})
        if err_cnt >= error_threshold:
            if active is None:
                active = {"start": b.isoformat(), "end": end_b.isoformat(), "errors": err_cnt, "buckets": 1}
            else:
                active["end"] = end_b.isoformat()
                active["errors"] += err_cnt
                active["buckets"] += 1
        elif active is not None:
            incidents.append(active)
            active = None
    if active is not None:
        incidents.append(active)

    return {
        "file": str(log_path),
        "total_lines": total_lines,
        "matched_lines": matched_lines,
        "window_seconds": window_sec,
        "levels": dict(levels),
        "components": dict(components),
        "incidents": incidents,
        "top_errors": [{"pattern": p, "count": c} for p, c in err_patterns.most_common(top_n)],
        "top_warns": [{"pattern": p, "count": c} for p, c in warn_patterns.most_common(top_n)],
        "timeline": timeline,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic streaming log analyzer")
    ap.add_argument("logfile", type=Path)
    ap.add_argument("--window", default="5m")
    ap.add_argument("--from", dest="t_from", default=None)
    ap.add_argument("--to", dest="t_to", default=None)
    ap.add_argument("--component", default=None)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--threshold", type=int, default=5)
    args = ap.parse_args()

    if not args.logfile.exists():
        print(json.dumps({"error": f"file not found: {args.logfile}"}), file=sys.stderr)
        return 2

    t_from = dt.datetime.fromisoformat(args.t_from) if args.t_from else None
    t_to = dt.datetime.fromisoformat(args.t_to) if args.t_to else None
    result = analyze(
        args.logfile,
        window_sec=parse_window_seconds(args.window),
        t_from=t_from,
        t_to=t_to,
        component=args.component,
        top_n=args.top,
        error_threshold=args.threshold,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
