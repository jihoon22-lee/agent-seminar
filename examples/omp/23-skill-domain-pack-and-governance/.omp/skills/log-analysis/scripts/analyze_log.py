"""결정적 스트리밍 로그 분석기 (Python 표준 라이브러리 전용) — 시간 창별 ERROR 급증 및 전조 WARN 탐지."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>DEBUG|INFO|WARN|ERROR)\s+"
    r"(?P<component>[a-zA-Z0-9_.-]+)\s+"
    r"(?P<msg>.+)$"
)
NUM_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)


def parse_window(spec: str) -> int:
    m = re.fullmatch(r"(\d+)([smh])", spec.strip().lower())
    if not m:
        raise ValueError(f"Unsupported window format: {spec!r} (expected e.g. 1m, 5m, 30s)")
    n, unit = int(m.group(1)), m.group(2)
    return n * {"s": 1, "m": 60, "h": 3600}[unit]


def normalize_pattern(msg: str) -> str:
    s = UUID_RE.sub("<UUID>", msg)
    s = NUM_RE.sub("<N>", s)
    return s.strip()


def floor_bucket(dt: datetime, window_sec: int) -> datetime:
    epoch = int(dt.timestamp())
    floored = epoch - (epoch % window_sec)
    return datetime.fromtimestamp(floored)


def analyze(
    log_path: Path,
    window_sec: int,
    top_n: int,
    from_dt: datetime | None,
    to_dt: datetime | None,
    component_filter: str | None,
    spike_threshold: int,
) -> dict:
    levels: Counter[str] = Counter()
    components: Counter[str] = Counter()
    err_patterns: Counter[str] = Counter()
    warn_patterns: Counter[str] = Counter()
    buckets: dict[datetime, Counter[str]] = defaultdict(Counter)
    parsed_lines = 0

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            m = LINE_RE.match(raw.strip())
            if not m:
                continue
            dt = datetime.fromisoformat(m.group("ts"))
            if from_dt and dt < from_dt:
                continue
            if to_dt and dt >= to_dt:
                continue
            comp = m.group("component")
            if component_filter and comp != component_filter:
                continue
            lvl = m.group("level")
            msg = m.group("msg")
            parsed_lines += 1
            levels[lvl] += 1
            components[comp] += 1
            b = floor_bucket(dt, window_sec)
            buckets[b][lvl] += 1
            if lvl == "ERROR":
                err_patterns[normalize_pattern(msg)] += 1
            elif lvl == "WARN":
                warn_patterns[normalize_pattern(msg)] += 1

    sorted_buckets = sorted(buckets.keys())
    incidents: list[dict] = []
    cur: dict | None = None
    step = timedelta(seconds=window_sec)
    for b in sorted_buckets:
        errs = buckets[b].get("ERROR", 0)
        if errs >= spike_threshold:
            if cur is not None and b == cur["_last"] + step:
                cur["end"] = (b + step).isoformat(timespec="seconds")
                cur["errors"] += errs
                cur["_last"] = b
            else:
                if cur is not None:
                    cur.pop("_last", None)
                    incidents.append(cur)
                cur = {
                    "start": b.isoformat(timespec="seconds"),
                    "end": (b + step).isoformat(timespec="seconds"),
                    "errors": errs,
                    "_last": b,
                }
        else:
            if cur is not None:
                cur.pop("_last", None)
                incidents.append(cur)
                cur = None
    if cur is not None:
        cur.pop("_last", None)
        incidents.append(cur)

    return {
        "file": str(log_path),
        "parsed_lines": parsed_lines,
        "levels": dict(levels),
        "components": dict(components),
        "incidents": incidents,
        "top_errors": [{"pattern": p, "count": c} for p, c in err_patterns.most_common(top_n)],
        "top_warns": [{"pattern": p, "count": c} for p, c in warn_patterns.most_common(top_n)],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic log spike & precursor analyzer")
    ap.add_argument("logfile", type=Path)
    ap.add_argument("--window", default="5m")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--from", dest="from_ts", default=None)
    ap.add_argument("--to", dest="to_ts", default=None)
    ap.add_argument("--component", default=None)
    ap.add_argument("--spike-threshold", type=int, default=5)
    args = ap.parse_args(argv)

    if not args.logfile.is_file():
        print(json.dumps({"error": f"Log file not found: {args.logfile}"}), file=sys.stderr)
        return 2
    try:
        win_sec = parse_window(args.window)
        from_dt = datetime.fromisoformat(args.from_ts) if args.from_ts else None
        to_dt = datetime.fromisoformat(args.to_ts) if args.to_ts else None
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    report = analyze(args.logfile, win_sec, args.top, from_dt, to_dt, args.component, args.spike_threshold)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
