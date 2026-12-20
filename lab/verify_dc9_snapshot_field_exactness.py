"""Verify every non-meta DC9 snapshot row survives the compatibility envelope.

This is deliberately read-only.  The native New API tables are checked by the
existing field-completeness audit.  This pass closes the remaining question
whether a source row was silently shortened, omitted, or keyed differently in
``realyu_dc9_history_rows``.  Sensitive leaves are compared through the same
presence/hash redaction policy used by the migration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from migrate_sub2api_db import (
    SNAPSHOT_COMPAT_SKIP_KEYS,
    _sanitize_snapshot_compat_row,
)


DEFAULT_SNAPSHOT = Path(
    r"C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json"
)
DEFAULT_TARGET = Path(r"C:\srv\realyu-newapi-preview-1218\preview.db")


def _canonical_hash(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _compatibility_source_key(table_name: str, row: dict[str, Any], ordinal: int) -> str:
    """Mirror the migration key selection for the read-only audit."""
    for field in (
        "id", "operation_id", "request_key", "source_key", "job_name", "name",
        "singleton", "inbox_id", "bucket_start", "bucket_date",
    ):
        value = row.get(field)
        if value not in (None, ""):
            return str(value)[:255]
    for fields in (("team_id", "user_id"), ("ticket_id", "author_id"), ("group_id", "public_model")):
        if any(row.get(field) not in (None, "") for field in fields):
            return ":".join(str(row.get(field) or "") for field in fields)[:255]
    return f"row-{ordinal}"


def audit(snapshot_path: Path, target_path: Path) -> dict[str, Any]:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    snapshot_sha256 = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
    connection = sqlite3.connect(f"file:{target_path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        source_rows = connection.execute(
            "SELECT source_table,source_key,row_sha256,source_row,snapshot_sha256 "
            "FROM realyu_dc9_history_rows WHERE source_table LIKE 'snapshot.%'"
        ).fetchall()
        by_key = {
            (str(row["source_table"]), str(row["source_key"]), str(row["row_sha256"])): row
            for row in source_rows
        }
        section_report: dict[str, Any] = {}
        mismatches: list[dict[str, Any]] = []
        expected_total = 0
        for table_name, rows in snapshot.items():
            if table_name in SNAPSHOT_COMPAT_SKIP_KEYS or not isinstance(rows, list):
                continue
            expected_total += len(rows)
            expected_rows: dict[tuple[str, str, str], Any] = {}
            invalid_rows = 0
            for ordinal, raw_row in enumerate(rows, start=1):
                if not isinstance(raw_row, dict):
                    invalid_rows += 1
                    continue
                clean = _sanitize_snapshot_compat_row(table_name, raw_row)
                source_key = _compatibility_source_key(f"snapshot.{table_name}", clean, ordinal)
                row_hash = _canonical_hash(clean)
                expected_rows[(f"snapshot.{table_name}", source_key, row_hash)] = clean
            expected = set(expected_rows)
            actual = {
                key
                for key in by_key
                if key[0] == f"snapshot.{table_name}"
            }
            missing = sorted(expected - actual)
            unexpected = sorted(actual - expected)
            bad_marker = 0
            for key in expected & actual:
                stored = json.loads(str(by_key[key]["source_row"]))
                if (
                    str(by_key[key]["snapshot_sha256"]) != snapshot_sha256
                    or stored != expected_rows[key]
                ):
                    bad_marker += 1
            item = {
                "expected": len(expected),
                "actual": len(actual),
                "missing": len(missing),
                "unexpected": len(unexpected),
                "invalid_rows": invalid_rows,
                "snapshot_marker_mismatch": bad_marker,
                "match": not missing and not unexpected and invalid_rows == 0 and bad_marker == 0,
            }
            section_report[table_name] = item
            if missing or unexpected or invalid_rows or bad_marker:
                mismatches.append(
                    {
                        "table": table_name,
                        "missing": missing[:10],
                        "unexpected": unexpected[:10],
                        "invalid_rows": invalid_rows,
                        "snapshot_marker_mismatch": bad_marker,
                    }
                )
        return {
            "snapshot": str(snapshot_path),
            "target": str(target_path),
            "snapshot_sha256": snapshot_sha256,
            "expected_rows": expected_total,
            "actual_snapshot_envelope_rows": len(source_rows),
            "sections": section_report,
            "mismatches": mismatches,
            "passed": not mismatches and expected_total == len(source_rows),
        }
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args()
    report = audit(args.snapshot, args.target)
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report_json:
        args.report_json.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
