#!/usr/bin/env python3
"""Read-only field-level audit of the frozen DC9 snapshot against preview.db.

This tool deliberately opens the preview database with ``mode=ro`` and never
writes to either the snapshot or the target.  It is used before the historical
bridge is applied so missing native fields are explicit and safe compatibility
tables can be designed without silently dropping source rows.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
from collections import Counter
from typing import Any


SOURCE_TABLES = (
    "announcements",
    "announcement_reads",
    "realyu_team_members",
    "realyu_team_invites",
    "payment_orders",
    "realyu_key_scopes",
    "realyu_personal_access",
    "realyu_legacy_identities",
    "realyu_legacy_records",
)

TARGET_TABLES = (
    "options",
    "users",
    "tokens",
    "workspace_members",
    "workspace_invites",
    "subscription_orders",
    "top_ups",
    "workspace_personal_keys",
)

# Keep the audit useful while avoiding values which may contain credentials,
# merchant identifiers, callback URLs or provider payloads.
SAFE_ORDER_FIELDS = (
    "id", "user_id", "amount", "pay_amount", "fee_rate", "payment_type",
    "payment_trade_no", "order_type", "plan_id", "subscription_group_id",
    "subscription_days", "provider_instance_id", "status", "refund_amount",
    "refund_at", "expires_at", "paid_at", "completed_at", "failed_at",
    "out_trade_no", "provider_key", "bonus_amount", "created_at", "updated_at",
)


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")')]


def _count(conn: sqlite3.Connection, table: str) -> int | None:
    try:
        return int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
    except sqlite3.Error:
        return None


def audit(snapshot_path: pathlib.Path, preview_path: pathlib.Path) -> dict[str, Any]:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    conn = sqlite3.connect(f"file:{preview_path}?mode=ro", uri=True)
    try:
        target = {
            table: {"count": _count(conn, table), "columns": _columns(conn, table)}
            for table in TARGET_TABLES
        }
    finally:
        conn.close()

    source: dict[str, Any] = {}
    for table in SOURCE_TABLES:
        rows = snapshot.get(table, [])
        fields = sorted({str(k) for row in rows if isinstance(row, dict) for k in row})
        item: dict[str, Any] = {"count": len(rows), "fields": fields}
        if table == "realyu_team_members":
            item["status_counts"] = dict(Counter(str(row.get("status") or "") for row in rows))
        if table == "payment_orders":
            item["order_type_counts"] = dict(Counter(str(row.get("order_type") or "") for row in rows))
            item["status_counts"] = dict(Counter(str(row.get("status") or "") for row in rows))
            item["safe_fields"] = [field for field in SAFE_ORDER_FIELDS if field in fields]
        source[table] = item

    active_members = sum(
        1 for row in snapshot.get("realyu_team_members", [])
        if str(row.get("status") or "").lower() != "removed"
    )
    removed_members = source["realyu_team_members"]["status_counts"].get("removed", 0)
    native_orders = (target["subscription_orders"]["count"] or 0) + (target["top_ups"]["count"] or 0)
    gaps = [
        {
            "surface": "announcement_reads",
            "source_rows": source["announcement_reads"]["count"],
            "native_target": None,
            "reason": "NewAPI stores announcement content in options but has no per-user read table.",
            "action": "Create read-only realyu_dc9_announcement_reads compatibility table.",
        },
        {
            "surface": "removed_team_members",
            "source_rows": removed_members,
            "native_target": max(0, (source["realyu_team_members"]["count"] - removed_members)),
            "reason": "workspace_members intentionally serves active/disabled memberships and excludes removed rows.",
            "action": "Preserve all member rows in realyu_dc9_team_member_history, including removed status.",
        },
        {
            "surface": "team_invites",
            "source_rows": source["realyu_team_invites"]["count"],
            "native_target": target["workspace_invites"]["count"],
            "reason": "Closed-team/expired invite rows are filtered by the native transform. Encrypted code must not be copied.",
            "action": "Preserve safe hash/expiry/update metadata in realyu_dc9_team_invite_history and only record encrypted-code presence.",
        },
        {
            "surface": "payment_orders",
            "source_rows": source["payment_orders"]["count"],
            "native_target": native_orders,
            "reason": "All orders map to top_ups or subscription_orders, while provider status/refund/trade metadata is lost from native rows.",
            "action": "Preserve an allowlisted non-sensitive order/provider history table in realyu_dc9_order_states.",
        },
        {
            "surface": "key_scopes",
            "source_rows": source["realyu_key_scopes"]["count"],
            "native_target": target["tokens"]["count"],
            "reason": "Scopes influence token/workspace mapping, but access_mode and payer/actor provenance are not queryable after transform.",
            "action": "Preserve safe scope provenance in realyu_dc9_key_scopes.",
        },
        {
            "surface": "personal_access",
            "source_rows": source["realyu_personal_access"]["count"],
            "native_target": target["workspace_personal_keys"]["count"],
            "reason": "default_key binding is native, but funding group and managed/ambiguous flags are not exposed.",
            "action": "Preserve safe access policy provenance in realyu_dc9_personal_access.",
        },
        {
            "surface": "legacy_records",
            "source_rows": source["realyu_legacy_records"]["count"],
            "native_target": None,
            "reason": "The public snapshot carries no row payload. The frozen DC9 history bundle has redacted 25,050 source-key/hash rows.",
            "action": "Preserve only source table/key/hash/snapshot hash in realyu_dc9_legacy_record_index.",
        },
    ]
    return {
        "source": str(snapshot_path),
        "preview": str(preview_path),
        "read_only": True,
        "source_tables": source,
        "target_tables": target,
        "gaps": gaps,
        "native_transform_observations": {
            "active_team_members_expected": active_members,
            "removed_team_members_expected": removed_members,
            "orders_expected_in_native_tables": native_orders,
        },
    }


def render_report(result: dict[str, Any]) -> str:
    lines = [
        "# DC9 Final Preview Field Gap Audit",
        "",
        f"- Source snapshot: `{result['source']}`",
        f"- Preview database: `{result['preview']}`",
        "- Access mode: read-only SQLite URI (`mode=ro`). No target or source bytes were modified.",
        "",
        "## Source inventory",
        "",
        "| Source table | Rows | Fields |",
        "| --- | ---: | --- |",
    ]
    for table, item in result["source_tables"].items():
        lines.append(f"| `{table}` | {item['count']} | {', '.join(f'`{field}`' for field in item['fields'])} |")
    lines += ["", "## Preview native tables", "", "| Target table | Rows | Columns |", "| --- | ---: | --- |"]
    for table, item in result["target_tables"].items():
        lines.append(f"| `{table}` | {item['count']} | {', '.join(f'`{field}`' for field in item['columns'])} |")
    lines += ["", "## Field-level gaps and safe closure", "", "| Surface | Source rows | Native rows | Gap | Closure |", "| --- | ---: | ---: | --- | --- |"]
    for gap in result["gaps"]:
        native = "—" if gap["native_target"] is None else str(gap["native_target"])
        lines.append(f"| `{gap['surface']}` | {gap['source_rows']} | {native} | {gap['reason']} | {gap['action']} |")
    lines += [
        "",
        "## Safety boundary",
        "",
        "The compatibility adapter excludes passwords, API key values, invite ciphertext, payment URLs/QR payloads, client IPs, provider snapshots, credentials and arbitrary request bodies. Legacy records retain only immutable source identifiers and hashes. Native runtime tables remain the serving path. Compatibility rows are deterministic source evidence, re-applied by source-keyed upsert, and never used to authorize a request or charge a wallet.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=pathlib.Path, required=True)
    parser.add_argument("--preview", type=pathlib.Path, required=True)
    parser.add_argument("--json-out", type=pathlib.Path)
    parser.add_argument("--report-out", type=pathlib.Path)
    args = parser.parse_args()
    result = audit(args.snapshot, args.preview)
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.write_text(payload, encoding="utf-8")
    if args.report_out:
        args.report_out.write_text(render_report(result), encoding="utf-8")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
