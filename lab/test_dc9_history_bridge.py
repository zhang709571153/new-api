#!/usr/bin/env python3
"""Focused replay/idempotency tests for the frozen DC9 history adapter."""

from __future__ import annotations

import pathlib
import json
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import migrate_sub2api_db as etl  # noqa: E402


def _target_schema(path: pathlib.Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE logs (
                id INTEGER PRIMARY KEY, user_id INTEGER, created_at INTEGER, type INTEGER,
                content TEXT, username TEXT, token_name TEXT, model_name TEXT, quota INTEGER,
                prompt_tokens INTEGER, completion_tokens INTEGER, use_time INTEGER,
                is_stream INTEGER, channel_id INTEGER, channel_name TEXT, token_id INTEGER,
                "group" TEXT, ip TEXT, request_id TEXT, upstream_request_id TEXT, other TEXT
            );
            CREATE TABLE quota_data (
                id INTEGER PRIMARY KEY, user_id INTEGER, username TEXT, model_name TEXT,
                created_at INTEGER, use_group TEXT, token_id INTEGER, channel_id INTEGER,
                node_name TEXT, token_used INTEGER, count INTEGER, quota INTEGER,
                cache_read_tokens INTEGER, cache_creation_tokens INTEGER
            );
            CREATE TABLE workspace_usage_attributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE, token_id INTEGER,
                actor_user_id INTEGER, funding_user_id INTEGER, funding_team_id INTEGER,
                funding_group TEXT, funding_source TEXT, quota INTEGER, created_at INTEGER
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


class DC9HistoryBridgeTests(unittest.TestCase):
    def _bundle(self) -> tuple[dict, dict, dict]:
        snapshot = {
            "users": [{"id": 1, "username": "alice", "pricing_site": "main"}],
            "api_keys": [{"id": 7, "name": "Personal key"}],
            "groups": [],
            "channels": [],
            "realyu_teams": [],
            "realyu_native_teams": [],
        }
        bundle = {
            "users": [{"id": 1, "username": "alice"}],
            "tokens": [{"id": 7, "name": "Personal key"}],
        }
        history = {
            "tables": {
                "usage_logs": [{
                    "id": 100,
                    "user_id": 1,
                    "api_key_id": 7,
                    "request_id": "dc9:req-100",
                    "model": "gpt-5.6-sol",
                    "input_tokens": 12,
                    "output_tokens": 3,
                    "cache_read_tokens": 4,
                    "cache_creation_tokens": 0,
                    "total_cost": "0.002",
                    "actual_cost": "0.001",
                    "stream": True,
                    "duration_ms": 2400,
                    "created_at": "2026-12-18T00:00:00Z",
                    "group_id": 0,
                    "channel_id": 0,
                    "billing_type": 0,
                    "billing_mode": "token",
                    "response_outcome": "success",
                }],
                "realyu_usage_attribution": [{
                    "request_id": "dc9:req-100",
                    "api_key_id": 7,
                    "actor_user_id": 1,
                    "funding_user_id": 1,
                    "funding_team_id": 0,
                    "funding_group_id": 0,
                    "funding_source": "personal_balance",
                    "created_at": "2026-12-18T00:00:00Z",
                }],
                "usage_billing_dedup": [{
                    "id": 100,
                    "request_id": "dc9:req-100",
                    "api_key_id": 7,
                    "request_fingerprint": "abc",
                    "created_at": "2026-12-18T00:00:00Z",
                }],
                "realyu_funding_requests": [],
                "audit_logs": [],
                "payment_audit_logs": [],
            },
            "receipt": {"manifest": {"snapshot_sha256": "freeze"}, "tables": {}},
        }
        return snapshot, bundle, history

    def test_transform_preserves_charge_and_attribution(self) -> None:
        snapshot, bundle, history = self._bundle()
        result = etl.transform_dc9_history(snapshot, bundle, history)
        self.assertEqual(len(result["logs"]), 1)
        self.assertEqual(result["logs"][0]["quota"], etl.usd_to_quota("0.002"))
        self.assertEqual(result["logs"][0]["prompt_tokens"], 12)
        self.assertEqual(result["workspace_usage_attributions"][0]["quota"], etl.usd_to_quota("0.002"))
        self.assertEqual(result["compat"]["realyu_usage_billing_dedup"][0]["request_id"], "dc9:req-100")
        self.assertEqual(result["receipt"]["usage_total_cost_usd"], "0.002")

    def test_apply_is_idempotent_and_records_extra_compatibility_rows(self) -> None:
        snapshot, bundle, history = self._bundle()
        history["tables"]["ops_job_heartbeats"] = [{"job_name": "usage-flush", "last_result": "ok"}]
        transformed = etl.transform_dc9_history(snapshot, bundle, history)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "target.db"
            _target_schema(db_path)
            target = etl.SQLiteTarget(db_path)
            first = etl.apply_dc9_history(target, transformed)
            second = etl.apply_dc9_history(target, transformed)
            self.assertEqual(first, second)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM logs")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM quota_data")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM workspace_usage_attributions")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM perf_metrics")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_usage_billing_dedup")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_history_rows")[0]["c"], 3)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_history_rows WHERE source_table = 'ops_job_heartbeats'")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_history_rows WHERE source_table = 'snapshot.users'")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_usage_history_imports")[0]["c"], 1)

    def test_apply_refuses_unmarked_log_id_collision(self) -> None:
        snapshot, bundle, history = self._bundle()
        transformed = etl.transform_dc9_history(snapshot, bundle, history)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "target.db"
            _target_schema(db_path)
            conn = sqlite3.connect(db_path)
            conn.execute("INSERT INTO logs (id, other) VALUES (100, '{}')")
            conn.commit()
            conn.close()
            with self.assertRaisesRegex(RuntimeError, "refusing DC9 history replay"):
                etl.apply_dc9_history(etl.SQLiteTarget(db_path), transformed)

    def test_history_only_replay_preserves_live_log_ids(self) -> None:
        snapshot, bundle, history = self._bundle()
        transformed = etl.transform_dc9_history(snapshot, bundle, history)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "target.db"
            _target_schema(db_path)
            conn = sqlite3.connect(db_path)
            conn.execute("INSERT INTO logs (id, user_id, type, other) VALUES (100, 1, 2, '{}')")
            conn.commit()
            conn.close()

            target = etl.SQLiteTarget(db_path)
            etl.apply_dc9_history(target, transformed, remap_log_ids=True)
            etl.apply_dc9_history(target, transformed, remap_log_ids=True)

            rows = target.query_json("SELECT id, other FROM logs ORDER BY id")
            self.assertEqual([row["id"] for row in rows], [100, etl.DC9_HISTORY_LOG_ID_OFFSET + 100])
            self.assertEqual(rows[0]["other"], "{}")
            self.assertIn('"history_source":"dc9"', rows[1]["other"])
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM perf_metrics")[0]["c"], 1)

    def test_load_rejects_core_manifest_count_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = pathlib.Path(tmp)
            for table in etl.HISTORY_TABLE_FILES:
                (directory / f"{table}.json").write_text("[]", encoding="utf-8")
            (directory / "manifest.json").write_text(
                json.dumps({"tables": {"usage_logs": {"count": 1}}}), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "count mismatch"):
                etl.load_dc9_history(directory)

    def test_surface_compat_preserves_missing_fields_without_secrets(self) -> None:
        snapshot, bundle, history = self._bundle()
        snapshot.update({
            "announcement_reads": [{"id": 1, "announcement_id": 2, "user_id": 1, "read_at": "2026-12-18T00:00:00Z", "created_at": "2026-12-18T00:00:00Z"}],
            "realyu_team_members": [{"team_id": 4, "user_id": 9, "status": "removed", "weekly_cap_quota": 42, "nickname": "old member", "weekly_cap_unlimited": False}],
            "realyu_team_invites": [{"team_id": 4, "code_hash": "a" * 64, "expires_at": 0, "updated_at": "2026-12-18T00:00:00Z", "code_encrypted": "ciphertext-secret"}],
            "payment_orders": [{"id": 2, "user_id": 1, "amount": "1.25", "pay_amount": "10.00", "fee_rate": "0.01", "payment_type": "wxpay", "payment_trade_no": "trade-2", "order_type": "balance", "plan_id": 0, "subscription_group_id": 0, "subscription_days": 0, "provider_instance_id": 3, "status": "COMPLETED", "refund_amount": 0, "refund_at": None, "expires_at": None, "paid_at": "2026-12-18T00:00:00Z", "completed_at": "2026-12-18T00:00:00Z", "failed_at": None, "out_trade_no": "out-2", "provider_key": "zpay", "provider_snapshot": {"merchant_id": "secret", "provider_key": "zpay"}, "bonus_amount": "0"}],
            "realyu_key_scopes": [{"api_key_id": 7, "actor_user_id": 1, "payer_user_id": 1, "team_id": None, "access_mode": "follow", "access_mode_managed": True}],
            "realyu_personal_access": [{"user_id": 1, "funding_group_id": 2, "default_key_id": 7, "gemini_key_id": None, "gemini_setup_ambiguous": False, "funding_managed": True, "default_managed": True, "gemini_managed": True}],
            "realyu_legacy_identities": [{"source_user_id": 10, "user_id": 1, "login_name": "legacy-alice", "email_verified_at": None, "created_at": "2026-12-18T00:00:00Z"}],
            "user_subscriptions": [{"id": 11, "user_id": 1, "group_id": 2, "starts_at": "2026-12-18T00:00:00Z", "expires_at": "2027-01-18T00:00:00Z", "status": "active", "daily_window_start": "2026-12-18T00:00:00Z", "weekly_window_start": "2026-12-15T00:00:00Z", "monthly_window_start": "2026-12-01T00:00:00Z", "daily_usage_usd": "0.1", "weekly_usage_usd": "0.2", "monthly_usage_usd": "0.3", "assigned_by": 2, "assigned_at": "2026-12-18T00:00:00Z", "notes": "legacy subscription", "created_at": "2026-12-18T00:00:00Z", "updated_at": "2026-12-18T00:00:00Z", "deleted_at": None, "realyu_archived_term": "term-1", "weekly_limit_override_usd": "4.5"}],
            "realyu_subscription_projection": [{"id": 11, "user_id": 1, "team_id": 4, "amount_total": 100, "amount_used": 20, "weekly_amount": 30, "weekly_used": 5, "weekly_reset_at": "2026-12-15T00:00:00Z", "start_time": "2026-12-18T00:00:00Z", "end_time": "2027-01-18T00:00:00Z", "purchase_price_cents": 19800, "status": "active", "source": "order", "allow_wallet_overflow": True, "purchase_title": "legacy plan", "group_id": 2, "billing_user_id": 1}],
            "realyu_teams": [{"id": 4, "owner_user_id": 1, "name": "Legacy team", "historical_quota": "12.5", "closed_at": None, "seat_limit": 10}],
            "redeem_codes": [{"id": 13, "code": "secret-code", "type": "quota", "value": "5", "status": "unused", "used_by": None, "used_at": None, "created_at": "2026-12-18T00:00:00Z", "notes": "legacy", "group_id": 2, "validity_days": 30, "expires_at": "2027-01-18T00:00:00Z"}],
            "user_affiliates": [{"user_id": 1, "aff_code": "AFF1", "inviter_id": 0, "aff_count": 3, "aff_quota": 100, "aff_history_quota": 200, "created_at": "2026-12-18T00:00:00Z", "updated_at": "2026-12-18T00:00:00Z", "aff_rebate_rate_percent": "10", "aff_code_custom": "custom-aff", "aff_frozen_quota": 5}],
        })
        history["tables"]["realyu_legacy_records"] = [{"source_table": "billing_orders", "source_key": "[2]", "row_sha256": "b" * 64, "snapshot_sha256": "freeze"}]
        transformed = etl.transform_dc9_history(snapshot, bundle, history)
        surface = transformed["surface_compat"]
        self.assertEqual(len(surface["realyu_dc9_announcement_reads"]), 1)
        self.assertEqual(surface["realyu_dc9_team_member_history"][0]["status"], "removed")
        self.assertEqual(len(surface["realyu_dc9_team_invite_history"]), 1)
        self.assertEqual(len(surface["realyu_dc9_order_states"]), 1)
        self.assertEqual(surface["realyu_dc9_order_states"][0]["normalized_status"], "success")
        self.assertEqual(len(surface["realyu_dc9_key_scopes"]), 1)
        self.assertEqual(len(surface["realyu_dc9_personal_access"]), 1)
        self.assertEqual(len(surface["realyu_dc9_legacy_record_index"]), 1)
        self.assertEqual(surface["realyu_dc9_subscription_state"][0]["monthly_usage_usd"], "0.3")
        self.assertEqual(surface["realyu_dc9_subscription_projection_state"][0]["purchase_price_cents"], 19800)
        self.assertEqual(surface["realyu_dc9_team_state"][0]["historical_quota"], "12.5")
        self.assertEqual(surface["realyu_dc9_redemption_history"][0]["code_present"], True)
        self.assertEqual(surface["realyu_dc9_affiliate_state"][0]["aff_code_custom"], "custom-aff")
        self.assertNotIn("ciphertext-secret", json.dumps(surface, ensure_ascii=False))
        self.assertNotIn("secret-code", json.dumps(surface, ensure_ascii=False))
        self.assertEqual(surface["realyu_dc9_order_states"][0]["provider_snapshot"], "")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "target.db"
            _target_schema(db_path)
            target = etl.SQLiteTarget(db_path)
            etl.apply_dc9_history(target, transformed)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_announcement_reads")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_team_member_history WHERE status = 'removed'")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_team_invite_history")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_order_states")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_key_scopes")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_personal_access")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_legacy_record_index")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_subscription_state")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_subscription_projection_state")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_team_state")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_redemption_history")[0]["c"], 1)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM realyu_dc9_affiliate_state")[0]["c"], 1)
            self.assertNotIn("ciphertext-secret", json.dumps(target.query_json("SELECT * FROM realyu_dc9_team_invite_history"), ensure_ascii=False))
            generic_order = target.query_json("SELECT source_row FROM realyu_dc9_history_rows WHERE source_table = 'snapshot.payment_orders'")[0]["source_row"]
            self.assertNotIn('"merchant_id"', generic_order)
            generic_redeem = target.query_json("SELECT source_row FROM realyu_dc9_history_rows WHERE source_table = 'snapshot.redeem_codes'")[0]["source_row"]
            self.assertNotIn("secret-code", generic_redeem)


if __name__ == "__main__":
    unittest.main()
