#!/usr/bin/env python3
"""Export non-secret historical DC9 tables from a read-only PostgreSQL replay.

This helper is intentionally separate from the public snapshot exporter.  It
expects a local PostgreSQL replay of the immutable DC9 custom dump and exports
only fields required for New API history/ledger reconciliation.  It never
exports payment payloads, user agents, client IPs, request bodies, or provider
credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
from typing import Any


TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "usage_logs": (
        "id", "user_id", "api_key_id", "request_id", "model", "input_tokens",
        "output_tokens", "cache_creation_tokens", "cache_read_tokens",
        "cache_creation_5m_tokens", "cache_creation_1h_tokens", "input_cost",
        "output_cost", "cache_creation_cost", "cache_read_cost", "total_cost",
        "actual_cost", "stream", "duration_ms", "created_at", "group_id",
        "subscription_id", "rate_multiplier", "first_token_ms", "billing_type",
        "image_count", "image_size", "reasoning_effort", "openai_ws_mode",
        "request_type", "service_tier", "inbound_endpoint", "upstream_endpoint",
        "upstream_model", "requested_model", "channel_id", "model_mapping_chain",
        "billing_tier", "billing_mode", "image_output_tokens", "image_output_cost",
        "account_stats_cost", "image_input_size", "image_output_size",
        "image_size_source", "video_count", "video_resolution",
        "video_duration_seconds", "long_context_billing_applied", "image_input_tokens",
        "image_input_cost", "upstream_response_model", "upstream_model_mismatch",
        "native_compaction_v2", "requested_reasoning_effort", "upstream_request_id",
        "response_outcome", "cache_creation_30m_tokens", "cache_creation_12h_tokens",
        "request_body_bytes",
    ),
    "realyu_usage_attribution": (
        "request_id", "api_key_id", "actor_user_id", "funding_user_id",
        "funding_team_id", "funding_group_id", "funding_source", "created_at",
    ),
    "usage_billing_dedup": (
        "id", "request_id", "api_key_id", "request_fingerprint", "created_at",
    ),
    "usage_billing_dedup_archive": (
        "request_id", "api_key_id", "request_fingerprint", "created_at", "archived_at",
    ),
    "realyu_funding_requests": (
        "request_id", "api_key_id", "actor_user_id", "payer_user_id", "team_id",
        "subscription_id", "weekly_reset_at", "request_fingerprint", "status",
        "subscription_quota", "wallet_quota", "target_quota", "allow_wallet_overflow",
        "member_cap_exempt", "overage_quota", "created_at", "updated_at",
    ),
    "realyu_legacy_self_usage": (
        "source_log_id", "actor_user_id", "scope", "model", "input_tokens",
        "output_tokens", "cost_quota", "duration_ms", "created_at", "fact_sha256",
        "snapshot_sha256",
    ),
    "realyu_legacy_team_usage": (
        "source_log_id", "team_id", "actor_user_id", "model", "input_tokens",
        "output_tokens", "cost_quota", "duration_ms", "created_at", "snapshot_sha256",
    ),
    "realyu_legacy_team_usage_orphans": (
        "source_log_id", "source_team_id", "source_owner_id", "source_actor_id",
        "source_token_id", "model", "input_tokens", "output_tokens", "cost_quota",
        "duration_ms", "created_at", "snapshot_sha256", "reason_code",
    ),
    "realyu_legacy_usage_details": (
        "source_log_id", "cache_read_tokens", "cache_creation_tokens",
        "input_tokens_total", "usage_semantic", "fact_sha256", "snapshot_sha256",
    ),
    "realyu_legacy_deleted_actor_usage": (
        "source_log_id", "source_actor_id", "model", "input_tokens", "output_tokens",
        "cost_quota", "duration_ms", "created_at", "fact_sha256", "snapshot_sha256",
    ),
    "payment_audit_logs": ("id", "order_id", "action", "operator", "created_at"),
    "audit_logs": (
        "id", "created_at", "actor_user_id", "actor_email", "actor_role",
        "auth_method", "credential_masked", "action", "method", "path", "request_id",
        "status_code", "latency_ms", "extra",
    ),
}

# Additional non-empty business/operations tables from the same frozen DC9
# dump.  They are exported as safe compatibility rows by the migration adapter.
# Provider credentials, proxy credentials, request bodies, client IPs, user
# agents, and raw payment/provider payloads are deliberately excluded.
EXTRA_TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "composite_model_routes": (
        "id", "group_id", "public_model", "match_type", "target_platform",
        "upstream_model", "endpoint", "priority", "enabled", "notes",
        "created_at", "updated_at", "deleted_at",
    ),
    "idempotency_records": (
        "id", "scope", "idempotency_key_hash", "request_fingerprint", "status",
        "response_status", "error_reason", "locked_until", "expires_at",
        "created_at", "updated_at",
    ),
    "ops_alert_events": (
        "id", "rule_id", "severity", "status", "title", "description",
        "metric_value", "threshold_value", "fired_at", "resolved_at",
        "email_sent", "created_at",
    ),
    "ops_alert_rules": (
        "id", "name", "description", "enabled", "severity", "metric_type",
        "operator", "threshold", "window_minutes", "sustained_minutes",
        "cooldown_minutes", "last_triggered_at", "created_at", "updated_at",
        "notify_email",
    ),
    "ops_error_logs": (
        "id", "request_id", "client_request_id", "user_id", "api_key_id",
        "account_id", "group_id", "platform", "model", "request_path",
        "stream", "error_phase", "error_type", "severity", "status_code",
        "is_business_limited", "error_source", "error_owner", "account_status",
        "upstream_status_code", "provider_error_code", "provider_error_type",
        "network_error_type", "retry_after_seconds", "duration_ms",
        "time_to_first_token_ms", "auth_latency_ms", "routing_latency_ms",
        "upstream_latency_ms", "response_latency_ms", "created_at",
        "is_count_tokens", "resolved", "resolved_at", "resolved_by_user_id",
        "inbound_endpoint", "upstream_endpoint", "requested_model",
        "upstream_model", "request_type", "attempted_key_prefix",
        "deleted_key_owner_user_id", "deleted_key_name", "api_key_prefix",
    ),
    "ops_ingress_reject_aggregates": (
        "id", "bucket_start", "reject_reason", "route_family", "protocol",
        "user_id", "api_key_id", "request_count", "first_seen", "last_seen",
        "created_at", "updated_at",
    ),
    "ops_job_heartbeats": (
        "job_name", "last_run_at", "last_success_at", "last_error_at",
        "last_duration_ms", "updated_at", "last_result",
    ),
    "ops_metrics_daily": (
        "id", "bucket_date", "platform", "group_id", "success_count",
        "error_count_total", "business_limited_count", "error_count_sla",
        "upstream_error_count_excl_429_529", "upstream_429_count",
        "upstream_529_count", "token_consumed", "duration_p50_ms",
        "duration_p90_ms", "duration_p95_ms", "duration_p99_ms", "ttft_p50_ms",
        "ttft_p90_ms", "ttft_p95_ms", "ttft_p99_ms", "computed_at", "created_at",
        "duration_avg_ms", "duration_max_ms", "ttft_avg_ms", "ttft_max_ms",
        "ttft_sample_count",
    ),
    "ops_metrics_hourly": (
        "id", "bucket_start", "platform", "group_id", "success_count",
        "error_count_total", "business_limited_count", "error_count_sla",
        "upstream_error_count_excl_429_529", "upstream_429_count",
        "upstream_529_count", "token_consumed", "duration_p50_ms",
        "duration_p90_ms", "duration_p95_ms", "duration_p99_ms", "ttft_p50_ms",
        "ttft_p90_ms", "ttft_p95_ms", "ttft_p99_ms", "computed_at", "created_at",
        "duration_avg_ms", "duration_max_ms", "ttft_avg_ms", "ttft_max_ms",
        "ttft_sample_count",
    ),
    "ops_system_logs": (
        "id", "created_at", "level", "component", "request_id",
        "client_request_id", "user_id", "account_id", "platform", "model",
        "api_key_id", "host",
    ),
    "ops_system_metrics": (
        "id", "created_at", "window_minutes", "platform", "group_id",
        "success_count", "error_count_total", "business_limited_count",
        "error_count_sla", "upstream_error_count_excl_429_529",
        "upstream_429_count", "upstream_529_count", "token_consumed", "qps",
        "tps", "duration_p50_ms", "duration_p90_ms", "duration_p95_ms",
        "duration_p99_ms", "duration_avg_ms", "duration_max_ms", "ttft_p50_ms",
        "ttft_p90_ms", "ttft_p95_ms", "ttft_p99_ms", "ttft_avg_ms",
        "ttft_max_ms", "cpu_usage_percent", "memory_used_mb", "memory_total_mb",
        "memory_usage_percent", "db_ok", "redis_ok", "db_conn_active",
        "db_conn_idle", "db_conn_waiting", "goroutine_count",
        "concurrency_queue_depth", "redis_conn_total", "redis_conn_idle",
        "account_switch_count",
    ),
    "payment_provider_instances": (
        "id", "provider_key", "name", "supported_types", "enabled", "sort_order",
        "limits", "refund_enabled", "created_at", "updated_at", "payment_mode",
        "allow_user_refund",
    ),
    "proxies": (
        "id", "name", "protocol", "host", "port", "status", "created_at",
        "updated_at", "deleted_at", "expires_at", "fallback_mode",
        "backup_proxy_id", "expiry_warn_days",
    ),
    "realyu_admin_entitlement_ops": (
        "actor_user_id", "request_key", "request_sha256", "user_id", "team_id",
        "subscription_id", "action", "reason", "created_at",
    ),
    "realyu_group_policies": ("group_id", "kind", "target_group_id"),
    "realyu_legacy_records": ("source_table", "source_key", "row_sha256", "snapshot_sha256"),
    "realyu_legacy_user_metadata": ("user_id", "source_role"),
    "realyu_legacy_payment_inbox": (
        "id", "merchant_id", "provider_trade_no", "order_trade_no", "source_table",
        "payment_method", "paid_cents", "event_sha256", "payload_sha256",
        "source_key", "source_row_sha256", "snapshot_sha256", "status",
        "reason_code", "deliveries", "first_seen_at", "last_seen_at",
    ),
    "realyu_legacy_payment_conflicts": (
        "inbox_id", "event_sha256", "payload_sha256", "reason_code", "seen_at",
    ),
    "realyu_member_period_usage": (
        "team_id", "user_id", "subscription_id", "weekly_reset_at", "used_quota",
        "opening_used_quota",
    ),
    "realyu_funding_subscriptions": (
        "id", "user_id", "team_id", "amount_total", "amount_used", "weekly_amount",
        "weekly_used", "weekly_reset_at", "start_time", "end_time", "status", "source",
        "purchase_price_cents", "purchase_title", "allow_wallet_overflow",
    ),
    "realyu_native_subscriptions": (
        "subscription_id", "display_user_id", "team_id", "legacy_subscription_id", "title",
        "amount_total_quota", "imported_usage_quota", "source", "purchase_price_cents", "created_at",
    ),
    "realyu_native_order_groups": ("order_id", "group_id", "subscription_id"),
    "realyu_migration_runs": ("operation_id", "source_sha256", "mapping_sha256", "applied_at"),
    "realyu_migration_state": ("singleton", "installation_id", "phase", "source_sha256", "updated_at"),
    "realyu_native_admin_ops": (
        "actor_user_id", "request_key", "request_sha256", "subscription_id", "team_id",
        "action", "reason", "created_at",
    ),
    "realyu_native_migrations": ("name", "source_fingerprint", "completed_at"),
    "realyu_supply_import_runs": ("operation_id", "source_sha256", "target_sha256", "created_at"),
    "realyu_team_audit": (
        "id", "actor_user_id", "team_id", "target_user_id", "action", "old_value",
        "new_value", "created_at",
    ),
    "realyu_team_history_imports": (
        "source_sha256", "imported_rows", "imported_invites", "quarantined_rows", "created_at",
    ),
    "realyu_usage_history_imports": (
        "source_sha256", "installation_id", "manifest_sha256", "imported_self_rows", "imported_deleted_actor_rows", "imported_detail_rows",
        "existing_team_rows", "quarantined_rows", "source_consume_rows",
        "source_started_at", "source_ended_at", "created_at",
    ),
    "usage_dashboard_daily": (
        "bucket_date", "total_requests", "input_tokens", "output_tokens",
        "cache_creation_tokens", "cache_read_tokens", "total_cost", "actual_cost",
        "total_duration_ms", "active_users", "computed_at", "account_cost",
    ),
    "usage_dashboard_daily_users": ("bucket_date", "user_id"),
    "usage_dashboard_hourly": (
        "bucket_start", "total_requests", "input_tokens", "output_tokens",
        "cache_creation_tokens", "cache_read_tokens", "total_cost", "actual_cost",
        "total_duration_ms", "active_users", "computed_at", "account_cost",
    ),
    "usage_dashboard_hourly_users": ("bucket_start", "user_id"),
    "usage_group_daily_rollups": ("bucket_date", "group_id", "actual_cost", "computed_at"),
    "usage_cleanup_tasks": (
        "id", "status", "created_by", "deleted_rows", "error_message", "started_at",
        "finished_at", "created_at", "updated_at", "canceled_by", "canceled_at",
    ),
    "usage_dashboard_aggregation_watermark": ("id", "last_aggregated_at", "updated_at"),
    "usage_group_rollup_state": (
        "id", "closed_before", "retained_from", "updated_at", "timezone_name",
        "expired_before", "building_until", "build_dirty_from",
    ),
    "user_attribute_definitions": (
        "id", "key", "name", "description", "type", "required", "placeholder",
        "display_order", "enabled", "created_at", "updated_at", "deleted_at",
    ),
    "tickets": (
        "id", "user_id", "subject", "category", "status", "priority", "last_message_at",
        "closed_at", "created_at", "updated_at",
    ),
    "ticket_messages": ("id", "ticket_id", "author_id", "author_role", "created_at"),
}

TABLE_COLUMNS.update(EXTRA_TABLE_COLUMNS)


def export_table(psql: pathlib.Path, port: int, database: str, table: str, columns: tuple[str, ...]) -> list[dict[str, Any]]:
    projection = ", ".join(f'"{col}"' for col in columns)
    # Use a plain SELECT instead of COPY text format. COPY escapes backslashes
    # a second time, which corrupts JSON strings such as legacy invite keys.
    sql = f"SELECT row_to_json(t)::text FROM (SELECT {projection} FROM public.\"{table}\" ORDER BY 1) t"
    proc = subprocess.run(
        [str(psql), "-p", str(port), "-U", "postgres", "-d", database, "-X", "-q", "-At", "-c", sql],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    rows: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--psql", type=pathlib.Path, required=True)
    parser.add_argument("--port", type=int, default=55439)
    parser.add_argument("--database", default="realyu_dc9")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"source": "DC9 immutable PostgreSQL replay", "tables": {}}
    for table, columns in TABLE_COLUMNS.items():
        rows = export_table(args.psql, args.port, args.database, table, columns)
        path = args.out / f"{table}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        manifest["tables"][table] = {
            "count": len(rows),
            "path": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(f"{table}\t{len(rows)}")
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
