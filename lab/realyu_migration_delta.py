#!/usr/bin/env python3
"""Freeze/cutover high-water helpers for the Sub2API to NewAPI migration.

The migration is intentionally snapshot based. This module records a stable
high-water marker and computes a post-freeze delta without serialising secrets
or whole row values into the cutover report. Applying a delta still belongs to
the cutover runner, but its base hash and monotonic timestamp are validated
here so a stale or mismatched delta fails closed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

SCHEMA_VERSION = 1

# Arrays exported by the Sub2API snapshot and their stable key. Tables with a
# composite key remain safe even when their source rows do not have an id.
TABLE_PRIMARY_KEYS: dict[str, str | tuple[str, ...]] = {
    "users": "id",
    "api_keys": "id",
    "groups": "id",
    "user_allowed_groups": ("user_id", "group_id"),
    "user_platform_quotas": ("user_id", "platform"),
    "user_affiliates": "user_id",
    "user_affiliate_ledger": "id",
    "affiliate_ledger": "id",
    "payment_orders": "id",
    "subscription_orders": "id",
    "subscription_plans": "id",
    "announcements": "id",
    "realyu_teams": "id",
    "realyu_team_members": ("team_id", "user_id"),
    "realyu_team_invites": ("team_id", "code_hash"),
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(value[k]) for k in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, float):
        # JSON's binary float spelling is unstable across runtimes. Decimal
        # text keeps the snapshot hash deterministic without changing values.
        return format(value, ".17g")
    return value


def _canonical_json(value: Any) -> bytes:
    return json.dumps(_jsonable(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _row_key(table: str, row: dict[str, Any]) -> str:
    key = TABLE_PRIMARY_KEYS.get(table, "id")
    fields = (key,) if isinstance(key, str) else key
    values = [row.get(field) for field in fields]
    # A missing key is still represented, but never silently collides with a
    # real zero/empty key from another row.
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def _table_rows(snapshot: dict[str, Any], table: str) -> list[dict[str, Any]]:
    rows = snapshot.get(table, [])
    return [row for row in rows if isinstance(row, dict)]


def _capture_time(snapshot: dict[str, Any], captured_at: int | None) -> int:
    if captured_at is not None:
        return int(captured_at)
    meta = snapshot.get("meta") or []
    if meta and isinstance(meta[0], dict) and meta[0].get("server_unix"):
        return int(meta[0]["server_unix"])
    return int(dt.datetime.now(dt.timezone.utc).timestamp())


def build_high_water(snapshot: dict[str, Any], captured_at: int | None = None) -> dict[str, Any]:
    """Build a non-secret high-water marker for a frozen source snapshot."""
    tables: dict[str, Any] = {}
    for table in sorted(TABLE_PRIMARY_KEYS):
        rows = _table_rows(snapshot, table)
        if not rows:
            continue
        keys = sorted(_row_key(table, row) for row in rows)
        primary = TABLE_PRIMARY_KEYS[table]
        max_id: int | None = None
        if isinstance(primary, str):
            numeric_ids = [int(row[primary]) for row in rows if str(row.get(primary, "")).lstrip("-").isdigit()]
            if numeric_ids:
                max_id = max(numeric_ids)
        tables[table] = {
            "row_count": len(rows),
            "max_id": max_id,
            "key_set_hash": _hash(keys),
            "row_set_hash": _hash({key: _hash(row) for key, row in sorted((_row_key(table, row), row) for row in rows)}),
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "captured_at": _capture_time(snapshot, captured_at),
        "snapshot_hash": _hash(snapshot),
        "tables": tables,
    }


def diff_snapshots(base: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Return keyed inserts, updates and deletes between two source snapshots."""
    base_hw = build_high_water(base)
    after_hw = build_high_water(after)
    if after_hw["captured_at"] <= base_hw["captured_at"]:
        raise ValueError("post-freeze snapshot must have a later captured_at high-water")
    table_deltas: dict[str, Any] = {}
    for table in sorted(set(TABLE_PRIMARY_KEYS) | set(base_hw["tables"]) | set(after_hw["tables"])):
        old_rows = {_row_key(table, row): _hash(row) for row in _table_rows(base, table)}
        new_rows = {_row_key(table, row): _hash(row) for row in _table_rows(after, table)}
        inserted = sorted(set(new_rows) - set(old_rows))
        deleted = sorted(set(old_rows) - set(new_rows))
        updated = sorted(key for key in set(old_rows) & set(new_rows) if old_rows[key] != new_rows[key])
        if inserted or deleted or updated:
            table_deltas[table] = {
                "inserted_keys": inserted,
                "updated_keys": updated,
                "deleted_keys": deleted,
                "counts": {"inserted": len(inserted), "updated": len(updated), "deleted": len(deleted)},
            }
    return {
        "schema_version": SCHEMA_VERSION,
        "base_snapshot_hash": base_hw["snapshot_hash"],
        "after_snapshot_hash": after_hw["snapshot_hash"],
        "base_captured_at": base_hw["captured_at"],
        "after_captured_at": after_hw["captured_at"],
        "tables": table_deltas,
    }


def validate_delta_manifest(manifest: dict[str, Any], base_snapshot: dict[str, Any]) -> None:
    """Fail closed when a delta was generated from another frozen snapshot."""
    expected = build_high_water(base_snapshot)
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported migration delta schema version")
    if manifest.get("base_snapshot_hash") != expected["snapshot_hash"]:
        raise ValueError("migration delta base snapshot hash does not match frozen snapshot")
    if int(manifest.get("after_captured_at") or 0) <= int(expected["captured_at"]):
        raise ValueError("migration delta after high-water is not newer than frozen snapshot")
