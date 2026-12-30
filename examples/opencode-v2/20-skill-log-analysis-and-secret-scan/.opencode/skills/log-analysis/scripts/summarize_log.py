#!/usr/bin/env python3
"""스트리밍 로그 요약기 (Python 표준 라이브러리만 사용).

수천~수십만 줄의 애플리케이션 로그를 한 줄씩 읽어 레벨·컴포넌트별 집계,
메시지 정규화(숫자·주문ID 마스킹), 시간 창별 ERROR 급증 탐지 결과를 JSON으로 출력한다.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|FATAL)\s+"
    r"(?P<component>[a-zA-Z0-9_.-]+)\s+"
    r"(?P<message>.*)$"
)

MASKS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bORD-\d+\b"), "ORD-<N>"),
    (re.compile(r"\breq-[0-9a-fA-F]{4,}\b"), "req-<HEX>"),
    (re.compile(r"\b\d+(?:\.\d+)?ms\b"), "<N>ms"),
    (re.compile(r"\b\d+%\b"), "<N>%"),
    (re.compile(r"\b\d+/\d+\b"), "<N>/<N>"),
    (re.compile(r"\b\d+\b"), "<N>"),
]


def parse_window(spec: str) -> int:
    m = re.fullmatch(r"(\d+)([smh])", spec.strip().lower())
    if not m:
        raise ValueError(f"invalid window format: {spec!r} (expected e.g. 1m, 5m, 30s, 1h)")
    val, unit = int(m.group(1)), m.group(2)
    mult = {"s": 1, "m": 60, "h": 3600}[unit]
    if val <= 0:
        raise ValueError("window must be positive")
    return val * mult


def parse_iso(ts_str: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts_str.replace(" ", "T"))


def normalize_message(msg: str) -> str:
    out = msg.strip()
    for pat, repl in MASKS:
        out = pat.sub(repl, out)
    return out


def bucket_start(ts: dt.datetime, window_sec: int) -> dt.datetime:
    epoch = int(ts.timestamp())
    floored = (epoch // window_sec) * window_sec
    return dt.datetime.fromtimestamp(floored)


def summarize(
    log_path: Path,
    *,
    window_sec: int,
    top_n: int,
    from_ts: dt.datetime | None,
    to_ts: dt.datetime | None,
    component_filter: str | None,
    sample_limit: int,
) -> dict:
    total_lines = 0
    parsed_lines = 0
    unparsed_lines = 0
    levels: collections.Counter[str] = collections.Counter()
    components: collections.Counter[str] = collections.Counter()
    error_messages: collections.Counter[str] = collections.Counter()
    warn_messages: collections.Counter[str] = collections.Counter()
    bucket_errors: collections.Counter[str] = collections.Counter()
    bucket_warns: collections.Counter[str] = collections.Counter()
    bucket_err_comp: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    bucket_err_msg: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    all_buckets: set[str] = set()
    samples: list[dict[str, str]] = []

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            total_lines += 1
            line = raw.rstrip("\r\n")
            if not line:
                continue
            m = LINE_RE.match(line)
            if not m:
                unparsed_lines += 1
                continue
            ts = parse_iso(m.group("ts"))
            if from_ts and ts < from_ts:
                continue
            if to_ts and ts > to_ts:
                continue
            comp = m.group("component")
            if component_filter and comp != component_filter:
                continue

            parsed_lines += 1
            lvl = "WARN" if m.group("level") == "WARNING" else m.group("level")
            msg = m.group("message").strip()
            norm = normalize_message(msg)

            levels[lvl] += 1
            components[comp] += 1
            bkey = bucket_start(ts, window_sec).isoformat(timespec="seconds")
            all_buckets.add(bkey)

            if lvl in ("ERROR", "FATAL"):
                error_messages[f"{comp}: {norm}"] += 1
                bucket_errors[bkey] += 1
                bucket_err_comp[bkey][comp] += 1
                bucket_err_msg[bkey][norm] += 1
                if len(samples) < sample_limit:
                    samples.append({"ts": ts.isoformat(timespec="seconds"), "level": lvl, "component": comp, "message": msg})
            elif lvl == "WARN":
                warn_messages[f"{comp}: {norm}"] += 1
                bucket_warns[bkey] += 1
                if len(samples) < sample_limit:
                    samples.append({"ts": ts.isoformat(timespec="seconds"), "level": lvl, "component": comp, "message": msg})

    sorted_buckets = sorted(all_buckets)
    counts = [bucket_errors[b] for b in sorted_buckets]
    mean = (sum(counts) / len(counts)) if counts else 0.0
    var = (sum((c - mean) ** 2 for c in counts) / len(counts)) if counts else 0.0
    std = math.sqrt(var)
    threshold = max(3.0, mean + 2.0 * std)

    # Merge contiguous anomalous buckets into incidents
    incidents = []
    cur: dict | None = None
    for b in sorted_buckets:
        err_cnt = bucket_errors[b]
        if err_cnt >= threshold:
            b_end = (parse_iso(b) + dt.timedelta(seconds=window_sec)).isoformat(timespec="seconds")
            if cur is None:
                cur = {
                    "start": b,
                    "end": b_end,
                    "errors": err_cnt,
                    "comp_counts": collections.Counter(bucket_err_comp[b]),
                    "msg_counts": collections.Counter(bucket_err_msg[b]),
                }
            else:
                cur["end"] = b_end
                cur["errors"] += err_cnt
                cur["comp_counts"].update(bucket_err_comp[b])
                cur["msg_counts"].update(bucket_err_msg[b])
        else:
            if cur is not None:
                incidents.append(cur)
                cur = None
    if cur is not None:
        incidents.append(cur)

    formatted_incidents = [
        {
            "start": inc["start"],
            "end": inc["end"],
            "errors": inc["errors"],
            "top_components": [{"name": k, "count": v} for k, v in inc["comp_counts"].most_common(5)],
            "top_messages": [{"name": k, "count": v} for k, v in inc["msg_counts"].most_common(5)],
        }
        for inc in incidents
    ]

    return {
        "file": str(log_path),
        "total_lines": total_lines,
        "parsed_lines": parsed_lines,
        "unparsed_lines": unparsed_lines,
        "window_seconds": window_sec,
        "error_spike_threshold": round(threshold, 2),
        "levels": dict(levels),
        "components": dict(components.most_common()),
        "top_errors": [{"pattern": k, "count": v} for k, v in error_messages.most_common(top_n)],
        "top_warns": [{"pattern": k, "count": v} for k, v in warn_messages.most_common(top_n)],
        "incidents": formatted_incidents,
        "samples": samples,
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Deterministic streaming log summarizer")
    parser.add_argument("logfile", help="Path to log file")
    parser.add_argument("--window", default="5m", help="Aggregation window (e.g. 1m, 5m)")
    parser.add_argument("--top", type=int, default=10, help="Top error/warn patterns")
    parser.add_argument("--from", dest="from_ts", default=None, help="ISO start timestamp")
    parser.add_argument("--to", dest="to_ts", default=None, help="ISO end timestamp")
    parser.add_argument("--component", default=None, help="Filter by component name")
    parser.add_argument("--sample", type=int, default=5, help="Max WARN/ERROR sample lines")
    args = parser.parse_args()

    path = Path(args.logfile)
    if not path.is_file():
        print(json.dumps({"error": f"log file not found: {path}"}), file=sys.stderr)
        return 2

    try:
        window_sec = parse_window(args.window)
        from_dt = parse_iso(args.from_ts) if args.from_ts else None
        to_dt = parse_iso(args.to_ts) if args.to_ts else None
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    result = summarize(
        path,
        window_sec=window_sec,
        top_n=max(1, args.top),
        from_ts=from_dt,
        to_ts=to_dt,
        component_filter=args.component,
        sample_limit=max(0, args.sample),
    )
    if result["parsed_lines"] == 0 and result["total_lines"] > 0 and not (from_dt or to_dt or args.component):
        print(json.dumps({"error": "no lines matched expected log format"}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
