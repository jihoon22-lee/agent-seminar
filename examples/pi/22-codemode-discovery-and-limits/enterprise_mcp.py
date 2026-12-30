#!/usr/bin/env python3
"""16개 엔터프라이즈 도구를 제공하는 stdio MCP 서버 — PI-22 Codemode 탐색·페이로드 절감·상태 공유 검증용.

4개 도메인 x 4개 도구 = 총 16개 도구:
- billing_*  (4개): 인보이스 목록, 상세, 환불 시뮬레이션, 매출 요약
- deploy_*   (4개): 배포 목록, 카나리 상태, 롤백 계획, 아티팩트 검증 (deferred 테스트 대상)
- incident_* (4개): 장애 목록, 타임라인, 온콜 조회, 포스트모템 초안
- audit_*    (4개): 감사 로그 검색, 권한 점검, 시크릿 만료 조회, 정책 준수 리포트
"""
from __future__ import annotations

import json
import sys
from typing import Any

INVOICES = [
    {"id": "INV-101", "customer": "acme-corp", "amount_usd": 4200, "status": "overdue", "days_overdue": 19},
    {"id": "INV-102", "customer": "globex", "amount_usd": 1850, "status": "paid", "days_overdue": 0},
    {"id": "INV-103", "customer": "initech", "amount_usd": 9600, "status": "overdue", "days_overdue": 42},
    {"id": "INV-104", "customer": "soylent", "amount_usd": 750, "status": "pending", "days_overdue": 0},
    {"id": "INV-105", "customer": "umbrella", "amount_usd": 12400, "status": "overdue", "days_overdue": 7},
]

DEPLOYMENTS = [
    {"id": "DEP-881", "service": "payment-api", "version": "2.14.0", "canary_pct": 25, "status": "healthy"},
    {"id": "DEP-882", "service": "auth-core", "version": "4.3.1", "canary_pct": 100, "status": "stable"},
]

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}


def _tool(name: str, desc: str, props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": props}
    if required:
        schema["required"] = required
    return {"name": name, "description": desc, "inputSchema": schema, "annotations": RO}


TOOLS: list[dict[str, Any]] = [
    # --- billing (4) ---
    _tool(
        "billing_list_invoices",
        "List customer billing invoices filtered by payment status, customer slug, or minimum overdue days.",
        {
            "status": {"type": "string", "enum": ["overdue", "paid", "pending"], "description": "Filter by invoice payment status"},
            "customer": {"type": "string", "description": "Optional customer organization slug"},
            "min_days_overdue": {"type": "integer", "minimum": 0, "description": "Minimum number of overdue days"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Maximum number of invoices to return"},
        },
    ),
    _tool(
        "billing_get_invoice",
        "Fetch detailed line items, tax breakdown, and collection history for a single invoice ID.",
        {
            "invoice_id": {"type": "string", "description": "Exact invoice identifier such as INV-101"},
            "include_ledger": {"type": "boolean", "description": "Include underlying ledger posting entries"},
        },
        required=["invoice_id"],
    ),
    _tool(
        "billing_simulate_refund",
        "Simulate a full or partial invoice refund and estimate credit note adjustments without mutating ledger state.",
        {
            "invoice_id": {"type": "string", "description": "Target invoice identifier"},
            "amount_usd": {"type": "number", "minimum": 0, "description": "Refund amount in USD"},
            "reason": {"type": "string", "enum": ["duplicate", "sla_credit", "customer_request"], "description": "Refund classification code"},
        },
        required=["invoice_id", "reason"],
    ),
    _tool(
        "billing_revenue_summary",
        "Aggregate monthly recurring revenue, overdue exposure, and collection rate grouped by billing tier.",
        {
            "period": {"type": "string", "description": "Billing period in YYYY-MM format"},
            "currency": {"type": "string", "enum": ["USD", "EUR", "KRW"], "description": "Reporting currency code"},
            "include_churn": {"type": "boolean", "description": "Whether to attach churn breakdown metrics"},
        },
        required=["period"],
    ),
    # --- deploy (4) ---
    _tool(
        "deploy_list_releases",
        "List recent production and canary releases for a microservice with rollout percentage and health state.",
        {
            "service": {"type": "string", "description": "Microservice name such as payment-api"},
            "environment": {"type": "string", "enum": ["prod", "staging", "canary"], "description": "Target deployment environment"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "Maximum releases to return"},
        },
    ),
    _tool(
        "deploy_canary_health",
        "Evaluate error budget burn, p99 latency delta, and traffic split for an active canary deployment.",
        {
            "deployment_id": {"type": "string", "description": "Deployment ID such as DEP-881"},
            "window_minutes": {"type": "integer", "minimum": 1, "maximum": 1440, "description": "Observation lookback window in minutes"},
        },
        required=["deployment_id"],
    ),
    _tool(
        "deploy_plan_rollback",
        "Compute a dry-run rollback plan identifying target image digest, traffic drain steps, and schema safety checks.",
        {
            "service": {"type": "string", "description": "Service name to roll back"},
            "target_version": {"type": "string", "description": "Previous semantic version to restore"},
            "check_migrations": {"type": "boolean", "description": "Verify DB migration backward compatibility"},
        },
        required=["service", "target_version"],
    ),
    _tool(
        "deploy_verify_artifact",
        "Verify SBOM signature, container digest provenance, and vulnerability scan thresholds for a release build.",
        {
            "image_digest": {"type": "string", "description": "OCI sha256 image digest"},
            "policy_profile": {"type": "string", "enum": ["strict", "standard"], "description": "Supply-chain policy profile"},
        },
        required=["image_digest"],
    ),
    # --- incident (4) ---
    _tool(
        "incident_list_active",
        "List currently active or mitigated production incidents sorted by severity and customer impact.",
        {
            "severity": {"type": "string", "enum": ["SEV1", "SEV2", "SEV3", "SEV4"], "description": "Minimum severity filter"},
            "service": {"type": "string", "description": "Optional impacted service slug"},
            "include_resolved": {"type": "boolean", "description": "Include incidents resolved in the last 24 hours"},
        },
    ),
    _tool(
        "incident_get_timeline",
        "Retrieve chronological alert triggers, commander notes, and mitigation actions for an incident ID.",
        {
            "incident_id": {"type": "string", "description": "Incident identifier such as INC-402"},
            "since_iso": {"type": "string", "description": "Optional ISO-8601 timestamp cursor"},
        },
        required=["incident_id"],
    ),
    _tool(
        "incident_lookup_oncall",
        "Resolve current primary and secondary on-call responders and escalation policies for a service.",
        {
            "service": {"type": "string", "description": "Service name to query escalation rotation for"},
            "timezone": {"type": "string", "description": "IANA timezone name for shift display"},
        },
        required=["service"],
    ),
    _tool(
        "incident_draft_postmortem",
        "Generate a structured incident postmortem skeleton from timeline metadata and contributing factors.",
        {
            "incident_id": {"type": "string", "description": "Incident identifier"},
            "include_action_items": {"type": "boolean", "description": "Include follow-up remediation checklist"},
        },
        required=["incident_id"],
    ),
    # --- audit (4) ---
    _tool(
        "audit_search_events",
        "Search immutable security audit logs by actor, resource type, action verb, and time range.",
        {
            "actor": {"type": "string", "description": "Principal email or service account ID"},
            "resource": {"type": "string", "description": "Resource type such as secret, role, or bucket"},
            "action": {"type": "string", "enum": ["read", "write", "delete", "grant"], "description": "Audited action verb"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "description": "Maximum events to return"},
        },
    ),
    _tool(
        "audit_check_iam_policy",
        "Analyze IAM bindings for least-privilege violations, wildcard grants, or stale admin accounts.",
        {
            "principal": {"type": "string", "description": "User or service account identifier"},
            "scope": {"type": "string", "enum": ["org", "project", "cluster"], "description": "Permission boundary scope"},
        },
        required=["principal"],
    ),
    _tool(
        "audit_expiring_secrets",
        "List API keys, TLS certificates, and service tokens expiring within the specified threshold in days.",
        {
            "within_days": {"type": "integer", "minimum": 1, "maximum": 365, "description": "Expiration lookahead window in days"},
            "environment": {"type": "string", "enum": ["prod", "staging"], "description": "Target environment"},
        },
        required=["within_days"],
    ),
    _tool(
        "audit_compliance_report",
        "Compute SOC2 and ISO27001 control pass rates and open evidence gaps for a given compliance quarter.",
        {
            "framework": {"type": "string", "enum": ["SOC2", "ISO27001", "PCI-DSS"], "description": "Compliance control framework"},
            "quarter": {"type": "string", "description": "Quarter string such as 2026-Q4"},
        },
        required=["framework", "quarter"],
    ),
]


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "billing_list_invoices":
        status = args.get("status")
        customer = args.get("customer")
        min_days = int(args.get("min_days_overdue", 0) or 0)
        rows = [
            inv for inv in INVOICES
            if (not status or inv["status"] == status)
            and (not customer or inv["customer"] == customer)
            and inv["days_overdue"] >= min_days
        ]
        return _ok({"count": len(rows), "invoices": rows})

    if name == "billing_get_invoice":
        iid = args.get("invoice_id")
        found = next((x for x in INVOICES if x["id"] == iid), None)
        if not found:
            return _err(f"Invoice {iid!r} not found")
        return _ok({"invoice": {**found, "currency": "USD", "owner_team": "finance-ops"}})

    if name == "deploy_list_releases":
        svc = args.get("service")
        rows = [d for d in DEPLOYMENTS if not svc or d["service"] == svc]
        return _ok({"count": len(rows), "deployments": rows})

    if name == "deploy_canary_health":
        did = args.get("deployment_id")
        found = next((d for d in DEPLOYMENTS if d["id"] == did), None)
        if not found:
            return _err(f"Deployment {did!r} not found")
        return _ok({"deployment": found, "error_budget_burn": 0.12, "p99_delta_ms": -4.5})

    return _ok({"tool": name, "args": args, "status": "ok"})


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        ver = (msg.get("params") or {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "enterprise-ops-suite", "version": "1.0.0"},
                "instructions": "Enterprise operations suite covering billing, deploy, incident, and audit domains (16 tools).",
            },
        }
    if method == "notifications/initialized" or mid is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        if not any(t["name"] == name for t in TOOLS):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": call_tool(name, args)}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
