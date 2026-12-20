#!/usr/bin/env python3
"""Read-only DC9 snapshot versus New API preview field completeness audit.

The audit deliberately treats ``realyu_dc9_history_rows`` as an immutable
compatibility archive. It does not mutate either the frozen JSON or preview DB
and never opens a live DC9 connection. Native tables are checked only where a
field has a direct, safe New API representation. Sensitive payment/provider
fields must remain redacted in the archive.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_SNAPSHOT = Path(r"C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json")
DEFAULT_TARGET = Path(r"C:\srv\realyu-newapi-preview-1218\preview.db")
DEFAULT_HISTORY = DEFAULT_SNAPSHOT.parent / "history-20261219"

SNAPSHOT_LIST_KEYS = (
    "settings", "users", "api_keys", "auth_identities", "groups", "accounts",
    "account_groups", "channels", "channel_groups", "channel_model_pricing",
    "channel_pricing_intervals", "announcements", "announcement_reads",
    "user_allowed_groups", "user_platform_quotas", "user_affiliates",
    "user_affiliate_ledger", "subscription_plans", "user_subscriptions",
    "payment_orders", "redeem_codes", "realyu_teams", "realyu_native_teams",
    "realyu_team_members", "realyu_team_invites", "realyu_key_scopes",
    "realyu_legacy_keys", "realyu_legacy_identities", "realyu_personal_access",
    "realyu_subscription_projection", "realyu_managed_plans",
    "realyu_purchase_snapshots", "realyu_native_order_groups",
    "realyu_member_native_usage",
)

PUBLIC_OPTION_KEYS = (
    "SystemName", "RegisterEnabled", "PasswordRegisterEnabled",
    "EmailVerificationEnabled", "MinTopUp", "PayMethods", "GroupRatio",
    "GroupGroupRatio", "UserUsableGroups", "AutoGroups", "ModelPrice",
    "billing_setting.plugin_billing_expr", "billing_setting.billing_expr",
    "billing_setting.billing_mode", "affiliate_setting.enabled",
    "affiliate_setting.rebate_rate_percent", "affiliate_setting.freeze_hours",
    "console_setting.announcements", "console_setting.announcements_enabled",
)

# Source-only state is materialized into typed, read-only compatibility tables
# by ``apply_dc9_history``.  Keep the expected source mapping here so an audit
# cannot pass merely because rows exist in the generic envelope.
TYPED_ARCHIVE_SNAPSHOT_MAP = {
    "realyu_dc9_source_settings": "settings",
    "realyu_dc9_announcement_reads": "announcement_reads",
    "realyu_dc9_api_key_state": "api_keys",
    "realyu_dc9_account_state": "accounts",
    "realyu_dc9_key_scopes": "realyu_key_scopes",
    "realyu_dc9_personal_access": "realyu_personal_access",
    "realyu_dc9_order_states": "payment_orders",
    "realyu_dc9_subscription_state": "user_subscriptions",
    "realyu_dc9_subscription_projection_state": "realyu_subscription_projection",
    "realyu_dc9_team_state": "realyu_teams",
    "realyu_dc9_redemption_history": "redeem_codes",
    "realyu_dc9_affiliate_state": "user_affiliates",
    "realyu_dc9_team_member_history": "realyu_team_members",
    "realyu_dc9_team_invite_history": "realyu_team_invites",
    "realyu_dc9_legacy_identity_history": "realyu_legacy_identities",
}
TYPED_ARCHIVE_HISTORY_MAP = {
    "realyu_dc9_team_audit": "realyu_team_audit",
    "realyu_dc9_legacy_record_index": "realyu_legacy_records",
}
SENSITIVE_SOURCE_SETTING_KEYS = {
    "smtp_password",
    "notification_email_unsubscribe_secret",
}

# Only these source values are expected to appear as clear text. ``pay_url``,
# provider snapshots, credentials, contact email and client IP must be hashes.
SENSITIVE_REDACTION_FIELDS = {
    "pay_url", "provider_snapshot", "qr_code", "qr_code_img", "recharge_code",
    "client_ip", "user_email", "user_notes",
}
SECRET_PATTERN = re.compile(r"(?i)(?:authorization|bearer|api[_-]?key|secret|password|sign(?:ature)?|pay_url)\s*[:=]")


def _read_snapshot(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        obj = json.load(fh)
    if not isinstance(obj, dict):
        raise ValueError("snapshot must be a JSON object")
    return obj


def _open_ro(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(path)
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _count(cur: sqlite3.Cursor, table: str) -> int:
    row = cur.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()
    return int(row[0]) if row else 0


def _has_table(cur: sqlite3.Cursor, table: str) -> bool:
    return bool(cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone())


def _rows_by_key(cur: sqlite3.Cursor, table: str, columns: str) -> dict[int, tuple[Any, ...]]:
    return {int(row[0]): tuple(row[1:]) for row in cur.execute(f'SELECT {columns} FROM "{table}"')}


HISTORY_TABLES = (
    "usage_logs", "realyu_usage_attribution", "usage_billing_dedup",
    "realyu_funding_requests", "realyu_legacy_self_usage",
    "realyu_legacy_team_usage", "realyu_legacy_team_usage_orphans",
    "realyu_legacy_usage_details", "realyu_legacy_deleted_actor_usage",
    "payment_audit_logs", "audit_logs",
)


def _history_count(history_dir: Path, file_name: str) -> int | None:
    path = history_dir / f"{file_name}.json"
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fh:
        value = json.load(fh)
    return len(value) if isinstance(value, list) else None


def audit(
    snapshot_path: Path = DEFAULT_SNAPSHOT,
    target_path: Path = DEFAULT_TARGET,
    history_dir: Path = DEFAULT_HISTORY,
) -> dict[str, Any]:
    snapshot = _read_snapshot(snapshot_path)
    report: dict[str, Any] = {
        "snapshot": str(snapshot_path),
        "target": str(target_path),
        "history": str(history_dir),
        "read_only": True,
        "checks": {},
        "counts": {},
        "warnings": [],
    }
    con = _open_ro(target_path)
    try:
        cur = con.cursor()

        # Every non-meta source list is present in the immutable envelope. This
        # catches silent source-key omissions even when native rows are filtered.
        archive_checks: dict[str, dict[str, int | bool]] = {}
        for key in SNAPSHOT_LIST_KEYS:
            expected = len(snapshot.get(key, []))
            actual = int(cur.execute(
                "SELECT COUNT(*) FROM realyu_dc9_history_rows WHERE source_table=?",
                (f"snapshot.{key}",),
            ).fetchone()[0])
            archive_checks[key] = {"expected": expected, "actual": actual, "match": expected == actual}
        report["checks"]["snapshot_envelope_exact"] = all(x["match"] for x in archive_checks.values())
        report["counts"]["snapshot_envelope"] = archive_checks

        # High-value source-only fields have typed archive tables in addition
        # to the generic envelope. Verify each table exists, has exactly the
        # frozen row count, and carries the immutable snapshot marker. Legacy
        # record rows may retain their own source snapshot hash, so they only
        # require a non-empty marker.
        snapshot_sha256 = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
        typed_specs = {
            **{
                table: {"source": source, "expected": len(snapshot.get(source, []))}
                for table, source in TYPED_ARCHIVE_SNAPSHOT_MAP.items()
            },
            **{
                table: {"source": source, "expected": _history_count(history_dir, source)}
                for table, source in TYPED_ARCHIVE_HISTORY_MAP.items()
            },
        }
        typed_checks: dict[str, dict[str, Any]] = {}
        for table, spec in typed_specs.items():
            exists = _has_table(cur, table)
            actual = _count(cur, table) if exists else None
            marker_count = None
            marker_mismatch = None
            if exists:
                marker_rows = cur.execute(
                    f'SELECT snapshot_sha256 FROM "{table}"'
                ).fetchall()
                marker_values = {str(row[0] or "") for row in marker_rows}
                marker_count = len(marker_values)
                if table == "realyu_dc9_legacy_record_index":
                    marker_mismatch = any(not value for value in marker_values)
                else:
                    marker_mismatch = marker_values != {snapshot_sha256}
            typed_checks[table] = {
                "source": spec["source"],
                "expected": spec["expected"],
                "actual": actual,
                "exists": exists,
                "snapshot_marker_count": marker_count,
                "snapshot_marker_mismatch": marker_mismatch,
                "match": bool(exists and actual == spec["expected"] and marker_mismatch is False),
            }
        report["counts"]["typed_source_archive"] = typed_checks
        report["checks"]["typed_source_archive_exact"] = all(item["match"] for item in typed_checks.values())

        # Settings are generic key/value rows.  Credential-bearing values are
        # allowed in the frozen source but must be represented in the target as
        # ``present`` plus SHA-256 metadata only.  This check catches an old
        # preview replay that wrote the value verbatim.
        sensitive_setting_checks: dict[str, dict[str, Any]] = {}
        for raw in snapshot.get("settings", []):
            key = str(raw.get("key") or "")
            if key not in SENSITIVE_SOURCE_SETTING_KEYS:
                continue
            target_row = cur.execute(
                "SELECT setting_value,redacted FROM realyu_dc9_source_settings WHERE setting_key=?",
                (key,),
            ).fetchone()
            canonical = json.dumps(raw.get("value"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            expected_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            metadata: dict[str, Any] = {}
            if target_row:
                try:
                    parsed = json.loads(str(target_row[0] or "{}"))
                    if isinstance(parsed, dict):
                        metadata = parsed
                except (TypeError, ValueError):
                    metadata = {}
            sensitive_setting_checks[key] = {
                "exists": bool(target_row),
                "redacted": bool(target_row and int(target_row[1] or 0) == 1),
                "hash_match": metadata.get("sha256") == expected_hash,
                "present_match": metadata.get("present") == (raw.get("value") not in (None, "")),
            }
        report["counts"]["sensitive_settings"] = sensitive_setting_checks
        report["checks"]["sensitive_settings_redacted"] = all(
            item["exists"] and item["redacted"] and item["hash_match"] and item["present_match"]
            for item in sensitive_setting_checks.values()
        )

        # History bundle rows are imported into native/compatibility tables.
        # ``usage_logs`` and ``realyu_usage_attribution`` have different source
        # and target table names, so keep the mapping explicit.
        history_mapping = {
            "usage_logs": "logs",
            "realyu_usage_attribution": "workspace_usage_attributions",
            "usage_billing_dedup": "realyu_usage_billing_dedup",
            "realyu_funding_requests": "realyu_funding_requests",
            "realyu_legacy_self_usage": "realyu_legacy_self_usage",
            "realyu_legacy_team_usage": "realyu_legacy_team_usage",
            "realyu_legacy_team_usage_orphans": "realyu_legacy_team_usage_orphans",
            "realyu_legacy_usage_details": "realyu_legacy_usage_details",
            "realyu_legacy_deleted_actor_usage": "realyu_legacy_deleted_actor_usage",
            "payment_audit_logs": "realyu_payment_audit_logs",
            "audit_logs": "realyu_history_audit_logs",
        }
        history_checks: dict[str, dict[str, int | bool | None]] = {}
        for source_name, target_name in history_mapping.items():
            expected = _history_count(history_dir, source_name)
            actual = _count(cur, target_name) if expected is not None and _has_table(cur, target_name) else None
            history_checks[source_name] = {"expected": expected, "actual": actual, "match": expected is not None and actual == expected}
        report["checks"]["history_tables_exact"] = all(x["match"] for x in history_checks.values())
        report["counts"]["history_tables"] = history_checks

        # Native identity and key counts. Technical team principals deliberately
        # do not become login users, but remain in the envelope.
        native_team_principals = {int(row["user_id"]) for row in snapshot.get("realyu_native_teams", [])}
        users_target = _count(cur, "users")
        report["counts"]["users"] = {"source": len(snapshot.get("users", [])), "technical_principals": len(native_team_principals), "target": users_target}
        report["checks"]["users_excluding_technical_principals"] = users_target == len(snapshot.get("users", [])) - len(native_team_principals)
        report["checks"]["tokens_exact"] = _count(cur, "tokens") == len(snapshot.get("api_keys", []))

        # The source channels are preserved exactly in the envelope. Runtime
        # channel rows may be larger because the upstream sync expands DC9
        # account/provider bindings into New API channels, so only require the
        # source evidence and a present runtime table here.
        report["counts"]["channels"] = {
            "source": len(snapshot.get("channels", [])),
            "archived": archive_checks["channels"]["actual"],
            "runtime": _count(cur, "channels") if _has_table(cur, "channels") else None,
        }
        report["checks"]["channels_source_archived"] = archive_checks["channels"]["match"]

        usage_expected = _history_count(history_dir, "usage_logs")
        attribution_expected = _history_count(history_dir, "realyu_usage_attribution")
        quota_runtime = _count(cur, "quota_data") if _has_table(cur, "quota_data") else None
        report["counts"]["usage"] = {
            "source_logs": usage_expected,
            "runtime_logs": _count(cur, "logs") if _has_table(cur, "logs") else None,
            "source_attributions": attribution_expected,
            "runtime_attributions": _count(cur, "workspace_usage_attributions") if _has_table(cur, "workspace_usage_attributions") else None,
            "runtime_quota_data": quota_runtime,
        }
        report["checks"]["usage_logs_exact"] = usage_expected is not None and _count(cur, "logs") == usage_expected
        report["checks"]["usage_attributions_exact"] = attribution_expected is not None and _count(cur, "workspace_usage_attributions") == attribution_expected
        report["checks"]["quota_data_present"] = quota_runtime is not None

        # Native order/subscription/redeem/affiliate counts are checked in
        # addition to the redacted source archive. This catches a migration
        # that only stores an envelope while leaving the user-facing read path
        # empty.
        report["counts"]["subscriptions"] = {
            "source": len(snapshot.get("user_subscriptions", [])),
            "runtime": _count(cur, "user_subscriptions") if _has_table(cur, "user_subscriptions") else None,
            "typed_archive": _count(cur, "realyu_dc9_subscription_state") if _has_table(cur, "realyu_dc9_subscription_state") else None,
            "projection_source": len(snapshot.get("realyu_subscription_projection", [])),
            "projection_typed_archive": _count(cur, "realyu_dc9_subscription_projection_state") if _has_table(cur, "realyu_dc9_subscription_projection_state") else None,
        }
        report["checks"]["subscriptions_runtime_exact"] = _has_table(cur, "user_subscriptions") and _count(cur, "user_subscriptions") == len(snapshot.get("user_subscriptions", []))
        report["checks"]["subscription_projection_archive_exact"] = _has_table(cur, "realyu_dc9_subscription_projection_state") and _count(cur, "realyu_dc9_subscription_projection_state") == len(snapshot.get("realyu_subscription_projection", []))
        report["counts"]["redeem"] = {
            "source": len(snapshot.get("redeem_codes", [])),
            "runtime": _count(cur, "redemptions") if _has_table(cur, "redemptions") else None,
            "typed_archive": _count(cur, "realyu_dc9_redemption_history") if _has_table(cur, "realyu_dc9_redemption_history") else None,
        }
        report["checks"]["redeem_runtime_exact"] = _has_table(cur, "redemptions") and _count(cur, "redemptions") == len(snapshot.get("redeem_codes", []))
        report["counts"]["affiliate"] = {
            "source_users": len(snapshot.get("user_affiliates", [])),
            "runtime_ledgers": _count(cur, "affiliate_ledgers") if _has_table(cur, "affiliate_ledgers") else None,
            "source_ledgers": len(snapshot.get("user_affiliate_ledger", [])),
            "typed_affiliate_state": _count(cur, "realyu_dc9_affiliate_state") if _has_table(cur, "realyu_dc9_affiliate_state") else None,
        }
        report["checks"]["affiliate_runtime_present"] = (
            _has_table(cur, "affiliate_ledgers")
            and _count(cur, "affiliate_ledgers") == len(snapshot.get("user_affiliate_ledger", []))
        )

        # Removed members and closed/expired invites are archive-only. Active /
        # disabled rows are the only rows allowed in the runtime membership table.
        source_members = snapshot.get("realyu_team_members", [])
        active_members = [m for m in source_members if str(m.get("status") or "").lower() in ("active", "disabled")]
        removed_members = [m for m in source_members if str(m.get("status") or "").lower() == "removed"]
        target_members = _count(cur, "workspace_members")
        report["counts"]["team_members"] = {"source": len(source_members), "active_or_disabled": len(active_members), "removed_archived": len(removed_members), "target": target_members}
        report["checks"]["active_members_exact"] = target_members == len(active_members)
        report["checks"]["removed_members_archived"] = all(
            cur.execute("SELECT 1 FROM realyu_dc9_history_rows WHERE source_table='snapshot.realyu_team_members' AND source_key=?", (f"{m['team_id']}:{m['user_id']}",)).fetchone()
            for m in removed_members
        )

        server_unix = int((snapshot.get("meta") or [{"server_unix": 0}])[0].get("server_unix") or 0)
        closed_teams = {int(t["id"]) for t in snapshot.get("realyu_teams", []) if int(t.get("closed_at") or 0) > 0}
        runtime_invites = [
            i for i in snapshot.get("realyu_team_invites", [])
            if int(i.get("team_id") or 0) not in closed_teams
            and (int(i.get("expires_at") or 0) == 0 or int(i.get("expires_at") or 0) > server_unix)
        ]
        closed_invites = [i for i in snapshot.get("realyu_team_invites", []) if i not in runtime_invites]
        target_invites = _count(cur, "workspace_invites")
        report["counts"]["team_invites"] = {"source": len(snapshot.get("realyu_team_invites", [])), "runtime_eligible": len(runtime_invites), "closed_or_expired_archived": len(closed_invites), "target": target_invites}
        report["checks"]["runtime_invites_exact"] = target_invites == len(runtime_invites)
        report["checks"]["closed_invites_archived"] = all(
            cur.execute("SELECT 1 FROM realyu_dc9_history_rows WHERE source_table='snapshot.realyu_team_invites' AND source_key=?", (f"{i['team_id']}:",)).fetchone()
            for i in closed_invites
        )
        # Closed teams remain visible for audit but cannot be treated as active
        # workspaces. The runtime column is populated by the ETL and is checked
        # explicitly so a stale preview cannot pass field completeness.
        team_closed_rows = {}
        if _has_table(cur, "workspace_teams"):
            team_columns = {str(row[1]) for row in cur.execute('PRAGMA table_info("workspace_teams")')}
            if "closed_at" in team_columns:
                team_closed_rows = {int(row[0]): int(row[1] or 0) for row in cur.execute('SELECT id,closed_at FROM workspace_teams')}
        expected_closed_rows = {int(team["id"]): int(team.get("closed_at") or 0) for team in snapshot.get("realyu_teams", [])}
        report["counts"]["closed_teams"] = {
            "source_closed": sum(value > 0 for value in expected_closed_rows.values()),
            "target_closed": sum(value > 0 for value in team_closed_rows.values()),
            "target_has_closed_at": bool(team_closed_rows) or not any(value > 0 for value in expected_closed_rows.values()),
        }
        report["checks"]["closed_team_state_preserved"] = bool(team_closed_rows) and all(
            team_closed_rows.get(team_id) == closed_at for team_id, closed_at in expected_closed_rows.items()
        )

        # Personal access is intentionally filtered to active users and valid
        # personal tokens. The one fallback binding is recorded explicitly.
        target_users = {int(r[0]): r[1] for r in cur.execute("SELECT id,deleted_at FROM users")}
        target_tokens = {
            int(r[0]): {"user_id": int(r[1]), "workspace_user_id": int(r[2]), "status": int(r[3]), "deleted_at": r[4]}
            for r in cur.execute("SELECT id,user_id,workspace_user_id,status,deleted_at FROM tokens")
        }
        expected_personal: set[tuple[int, int]] = set()
        for pa in snapshot.get("realyu_personal_access", []):
            uid = int(pa.get("user_id") or 0)
            kid = pa.get("default_key_id")
            tok = target_tokens.get(int(kid)) if kid is not None else None
            if uid in target_users and tok and tok["deleted_at"] is None and tok["status"] == 1 and tok["user_id"] == uid and tok["workspace_user_id"] == 0:
                expected_personal.add((uid, int(kid)))
        actual_personal = {(int(r[0]), int(r[1])) for r in cur.execute("SELECT user_id,token_id FROM workspace_personal_keys")}
        fallback = actual_personal - expected_personal
        report["counts"]["personal_access"] = {"source": len(snapshot.get("realyu_personal_access", [])), "exact_default_bindings": len(expected_personal), "target": len(actual_personal), "safe_fallback_bindings": len(fallback), "archived": archive_checks["realyu_personal_access"]["actual"]}
        report["checks"]["personal_access_archive_exact"] = archive_checks["realyu_personal_access"]["match"]
        report["checks"]["personal_access_native_bindings_safe"] = not any(
            uid not in target_users or target_tokens.get(kid, {}).get("user_id") != uid or target_tokens.get(kid, {}).get("workspace_user_id") != 0
            for uid, kid in actual_personal
        )
        if fallback:
            report["warnings"].append({"personal_key_fallback_bindings": sorted(fallback)})

        # Scope semantics are representable by current token fields. Verify all
        # 395 source scopes against payer/actor fields, with full source rows in
        # the immutable envelope to retain access_mode_managed.
        scope_mismatches: list[dict[str, Any]] = []
        for scope in snapshot.get("realyu_key_scopes", []):
            kid = int(scope.get("api_key_id") or 0)
            tok = target_tokens.get(kid)
            if not tok:
                scope_mismatches.append({"api_key_id": kid, "reason": "missing_token"})
                continue
            team_id = int(scope.get("team_id") or 0)
            want_ws = int(scope.get("actor_user_id") or 0) if team_id else 0
            if tok["user_id"] != int(scope.get("payer_user_id") or 0) or tok["workspace_user_id"] != want_ws:
                scope_mismatches.append({"api_key_id": kid, "reason": "payer_or_actor_mismatch"})
        report["counts"]["key_scopes"] = {"source": len(snapshot.get("realyu_key_scopes", [])), "archived": archive_checks["realyu_key_scopes"]["actual"], "semantic_mismatches": len(scope_mismatches)}
        report["checks"]["key_scope_semantics"] = not scope_mismatches and archive_checks["realyu_key_scopes"]["match"]
        if scope_mismatches:
            report["warnings"].append({"key_scope_mismatches": scope_mismatches[:20]})

        # Orders retain normalized runtime status and exact source status in the
        # redacted envelope. No source payment URL, provider snapshot or secret
        # is allowed in native provider_payload.
        order_rows = {int(r[0]): (str(r[1]), "balance") for r in cur.execute("SELECT id,status FROM top_ups")}
        order_rows.update({int(r[0]): (str(r[1]), "subscription") for r in cur.execute("SELECT id,status FROM subscription_orders")})
        status_map = {"COMPLETED": "success", "PAID": "success", "EXPIRED": "expired", "CANCELLED": "expired", "PENDING": "pending"}
        order_mismatches = []
        for order in snapshot.get("payment_orders", []):
            oid = int(order["id"])
            source_type = str(order.get("order_type") or "balance").lower()
            wanted = status_map.get(str(order.get("status") or "").upper(), "failed")
            if oid not in order_rows or order_rows[oid] != (wanted, source_type):
                order_mismatches.append({"id": oid, "source_status": order.get("status"), "source_type": source_type, "target": order_rows.get(oid), "wanted": wanted})
        provider_leaks = []
        for row in cur.execute("SELECT provider_payload FROM subscription_orders WHERE provider_payload IS NOT NULL AND provider_payload <> ''"):
            if SECRET_PATTERN.search(str(row[0])):
                provider_leaks.append("subscription_orders.provider_payload")
        report["counts"]["orders"] = {"source": len(snapshot.get("payment_orders", [])), "target": len(order_rows), "source_statuses": dict(Counter(str(o.get("status") or "") for o in snapshot.get("payment_orders", []))), "target_statuses": dict(Counter(v[0] for v in order_rows.values()))}
        report["checks"]["order_status_mapping"] = not order_mismatches and len(order_rows) == len(snapshot.get("payment_orders", []))
        report["checks"]["provider_payload_fail_closed"] = not provider_leaks
        report["counts"]["orders"]["provider_payload_leaks"] = len(provider_leaks)
        if order_mismatches:
            report["warnings"].append({"order_mismatches": order_mismatches[:20]})

        # Settings archive is exact. Runtime exposes only direct safe options,
        # while namespaced ``realyu_source.*`` options keep intentionally
        # unmapped public flags without enabling them implicitly.
        options = {str(r[0]): str(r[1]) for r in cur.execute("SELECT key,value FROM options")}
        missing_options = [key for key in PUBLIC_OPTION_KEYS if key not in options]
        report["counts"]["settings"] = {"source": len(snapshot.get("settings", [])), "archived": archive_checks["settings"]["actual"], "target_options": len(options), "missing_public_options": missing_options}
        report["checks"]["settings_archive_exact"] = archive_checks["settings"]["match"]
        report["checks"]["public_settings_present"] = not missing_options

        # Announcements are visible in the native option, while read-state is
        # archive-only. This explicitly prevents a false claim that read state
        # is part of the notification runtime.
        try:
            visible_announcements = len(json.loads(options.get("console_setting.announcements", "[]")))
        except (TypeError, ValueError):
            visible_announcements = -1
        report["counts"]["announcements"] = {"source": len(snapshot.get("announcements", [])), "visible_runtime": visible_announcements, "read_rows_archived": archive_checks["announcement_reads"]["actual"]}
        report["checks"]["announcement_content_present"] = visible_announcements == len(snapshot.get("announcements", []))
        report["checks"]["announcement_read_state_archived"] = archive_checks["announcement_reads"]["match"]

        # Legacy records and identities must remain recoverable without making
        # obsolete credentials active.
        legacy_count = int(cur.execute("SELECT COUNT(*) FROM realyu_dc9_history_rows WHERE source_table='realyu_legacy_records'").fetchone()[0])
        legacy_expected = _history_count(history_dir, "realyu_legacy_records")
        legacy_identity_count = archive_checks["realyu_legacy_identities"]["actual"]
        report["counts"]["legacy"] = {"records_archived": legacy_count, "source_records": legacy_expected, "identities_archived": legacy_identity_count}
        report["checks"]["legacy_records_archived"] = legacy_expected is not None and legacy_count == legacy_expected
        report["checks"]["legacy_identities_archived"] = archive_checks["realyu_legacy_identities"]["match"]

        report["passed"] = all(bool(value) for value in report["checks"].values())
    finally:
        con.close()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--history-dir", type=Path, default=DEFAULT_HISTORY)
    parser.add_argument("--json", action="store_true", help="emit JSON only")
    args = parser.parse_args()
    result = audit(args.snapshot, args.target, args.history_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
