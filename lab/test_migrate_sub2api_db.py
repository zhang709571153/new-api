#!/usr/bin/env python3
"""Unit and SQLite idempotency tests for `lab/migrate_sub2api_db.py` using 100% synthetic fixtures."""

from __future__ import annotations

import hashlib
import pathlib
import sqlite3
import tempfile
import unittest

import migrate_sub2api_db as etl


def _create_newapi_sqlite_schema(db_path: pathlib.Path) -> None:
    """Create minimal schema matching NewAPI's GORM AutoMigrate tables for unit testing."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE options (
                "key" TEXT PRIMARY KEY,
                "value" TEXT
            );
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT UNIQUE,
                password TEXT NOT NULL,
                display_name TEXT,
                role INTEGER DEFAULT 1,
                status INTEGER DEFAULT 1,
                email TEXT,
                github_id TEXT,
                discord_id TEXT,
                oidc_id TEXT,
                wechat_id TEXT,
                telegram_id TEXT,
                linux_do_id TEXT,
                quota INTEGER DEFAULT 0,
                used_quota INTEGER DEFAULT 0,
                request_count INTEGER DEFAULT 0,
                "group" TEXT DEFAULT 'default',
                aff_code TEXT UNIQUE,
                aff_count INTEGER DEFAULT 0,
                aff_quota INTEGER DEFAULT 0,
                aff_history INTEGER DEFAULT 0,
                inviter_id INTEGER DEFAULT 0,
                setting TEXT,
                remark TEXT,
                stripe_customer TEXT,
                created_at INTEGER,
                last_login_at INTEGER DEFAULT 0,
                auth_version INTEGER NOT NULL DEFAULT 1,
                deleted_at TEXT
            );
            CREATE TABLE two_fas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                secret TEXT NOT NULL,
                is_enabled INTEGER,
                failed_attempts INTEGER DEFAULT 0,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE subscription_plans (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT DEFAULT '',
                price_amount REAL NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'USD',
                duration_unit TEXT NOT NULL DEFAULT 'month',
                duration_value INTEGER NOT NULL DEFAULT 1,
                custom_seconds INTEGER NOT NULL DEFAULT 0,
                enabled INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 0,
                allow_balance_pay INTEGER,
                allow_wallet_overflow INTEGER,
                stripe_price_id TEXT DEFAULT '',
                creem_product_id TEXT DEFAULT '',
                waffo_pancake_product_id TEXT DEFAULT '',
                max_purchase_per_user INTEGER DEFAULT 0,
                upgrade_group TEXT DEFAULT '',
                downgrade_group TEXT DEFAULT '',
                total_amount INTEGER NOT NULL DEFAULT 0,
                funding_scope TEXT DEFAULT 'personal',
                seat_limit INTEGER NOT NULL DEFAULT 0,
                weekly_amount INTEGER NOT NULL DEFAULT 0,
                quota_reset_period TEXT DEFAULT 'never',
                quota_reset_custom_seconds INTEGER DEFAULT 0,
                created_at INTEGER,
                updated_at INTEGER
            );
            CREATE TABLE workspace_teams (
                id INTEGER PRIMARY KEY,
                owner_user_id INTEGER UNIQUE,
                name TEXT,
                seat_limit INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER
            );
            CREATE TABLE tokens (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                workspace_user_id INTEGER NOT NULL DEFAULT 0,
                "key" TEXT UNIQUE,
                status INTEGER DEFAULT 1,
                name TEXT,
                created_time INTEGER,
                accessed_time INTEGER,
                expired_time INTEGER DEFAULT -1,
                remain_quota INTEGER DEFAULT 0,
                unlimited_quota INTEGER,
                model_limits_enabled INTEGER,
                model_limits TEXT,
                allow_ips TEXT DEFAULT '',
                used_quota INTEGER DEFAULT 0,
                "group" TEXT DEFAULT '',
                cross_group_retry INTEGER,
                auto_groups TEXT,
                allow_user_quota_query INTEGER,
                deleted_at TEXT
            );
            CREATE TABLE workspace_personal_keys (
                user_id INTEGER PRIMARY KEY,
                token_id INTEGER UNIQUE
            );
            CREATE TABLE workspace_members (
                user_id INTEGER PRIMARY KEY,
                team_id INTEGER,
                token_id INTEGER UNIQUE,
                status INTEGER,
                weekly_quota_limit INTEGER NOT NULL DEFAULT -1,
                weekly_quota_used INTEGER NOT NULL DEFAULT 0,
                weekly_reset_at INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER
            );
            CREATE TABLE workspace_invites (
                hash TEXT PRIMARY KEY,
                team_id INTEGER,
                expires_at INTEGER,
                used_by INTEGER,
                code_encrypted TEXT
            );
            CREATE TABLE user_subscriptions (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                team_id INTEGER NOT NULL DEFAULT 0,
                plan_id INTEGER,
                amount_total INTEGER NOT NULL DEFAULT 0,
                amount_used INTEGER NOT NULL DEFAULT 0,
                weekly_amount INTEGER NOT NULL DEFAULT 0,
                weekly_used INTEGER NOT NULL DEFAULT 0,
                weekly_reset_at INTEGER NOT NULL DEFAULT 0,
                start_time INTEGER,
                end_time INTEGER,
                status TEXT,
                source TEXT DEFAULT 'order',
                last_reset_time INTEGER DEFAULT 0,
                next_reset_time INTEGER DEFAULT 0,
                upgrade_group TEXT DEFAULT '',
                prev_user_group TEXT DEFAULT '',
                downgrade_group TEXT DEFAULT '',
                allow_wallet_overflow INTEGER,
                created_at INTEGER,
                updated_at INTEGER
            );
            CREATE TABLE top_ups (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                amount INTEGER,
                money REAL,
                trade_no TEXT UNIQUE,
                payment_method TEXT,
                payment_provider TEXT DEFAULT '',
                create_time INTEGER,
                complete_time INTEGER,
                status TEXT
            );
            CREATE TABLE subscription_orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                plan_id INTEGER,
                money REAL,
                currency TEXT DEFAULT 'USD',
                funding_scope TEXT DEFAULT 'personal',
                seat_limit INTEGER NOT NULL DEFAULT 0,
                weekly_amount INTEGER NOT NULL DEFAULT 0,
                team_name TEXT DEFAULT '',
                team_id INTEGER NOT NULL DEFAULT 0,
                trade_no TEXT UNIQUE,
                payment_method TEXT,
                payment_provider TEXT DEFAULT '',
                status TEXT,
                create_time INTEGER,
                complete_time INTEGER,
                provider_payload TEXT
            );
            CREATE TABLE redemptions (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                "key" TEXT UNIQUE,
                status INTEGER DEFAULT 1,
                name TEXT,
                quota INTEGER DEFAULT 100,
                created_time INTEGER,
                redeemed_time INTEGER,
                used_user_id INTEGER,
                expired_time INTEGER,
                deleted_at TEXT
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def _synthetic_snapshot() -> dict:
    prefix = "s" + "k-"
    key_admin = prefix + ("ab12cd34" * 8)
    key_owner_team = prefix + ("ef56ab78" * 8)
    key_member_team = prefix + "hyphen-seg-" + ("90123456" * 6)
    key_member_personal = prefix + ("77889900" * 8)
    invite_plain = "c" * 64
    invite_hash = hashlib.sha256(invite_plain.encode("utf-8")).hexdigest()

    return {
        "meta": [{"server_unix": 1797600000}],
        "groups": [
            {"id": 2, "name": "Main", "pricing_site": "main", "rate_multiplier": 0.125, "status": "active"},
            {"id": 58, "name": "IPLK", "pricing_site": "iplk", "rate_multiplier": 0.2, "status": "active"},
            {"id": 178, "name": "VIP Core", "pricing_site": "main", "rate_multiplier": 0.1, "status": "active"},
        ],
        "users": [
            {
                "id": 1,
                "username": "",
                "email": "root_login" + "@" + "realyu.invalid",
                "password_hash": "SYNTH_BCRYPT_PLACEHOLDER",
                "role": "admin",
                "status": "active",
                "signup_source": "email",
                "pricing_site": "main",
                "balance": 12.5,
                "created_at": "2026-10-10T00:00:00Z",
                "deleted_at": None,
            },
            {
                "id": 10,
                "username": "Captain Display Name",
                "email": "username-10" + "@" + "realyu-legacy.invalid",
                "password_hash": "SYNTH_ARGON2_PLACEHOLDER",
                "role": "user",
                "status": "active",
                "signup_source": "realyu_legacy",
                "pricing_site": "main",
                "balance": 40.25,
                "created_at": "2026-10-11T00:00:00Z",
                "deleted_at": None,
            },
            {
                "id": 20,
                "username": "Member IPLK Nick",
                "email": "member20_box" + "@" + "unit-fixture.test",
                "password_hash": "SYNTH_ARGON2_PLACEHOLDER_2",
                "role": "operator",
                "status": "active",
                "signup_source": "realyu_username",
                "pricing_site": "iplk",
                "balance": -0.25,
                "created_at": "2026-10-12T00:00:00Z",
                "deleted_at": None,
            },
            {
                "id": 99,
                "username": "team-5",
                "email": "team-uuid" + "@" + "workspace.invalid",
                "password_hash": "!workspace-team:synthetic",
                "role": "user",
                "status": "active",
                "signup_source": "email",
                "pricing_site": "main",
                "balance": 0.0,
                "created_at": "2026-10-12T00:00:00Z",
                "deleted_at": None,
            },
        ],
        "realyu_native_teams": [{"team_id": 5, "user_id": 99, "created_at": "2026-10-12T00:00:00Z"}],
        "realyu_legacy_identities": [
            {"user_id": 10, "login_name": "captain_login", "source_user_id": 10},
            {"user_id": 20, "login_name": "member_login_exceeding_twenty_chars", "source_user_id": 20},
        ],
        "user_affiliates": [
            {"user_id": 10, "aff_code": "CAP10AFF", "inviter_id": None, "aff_count": 1, "aff_quota": 1.5, "aff_history_quota": 3.0},
            {"user_id": 20, "aff_code": "MEM20AFF", "inviter_id": 10, "aff_count": 0, "aff_quota": 0.0, "aff_history_quota": 0.0},
        ],
        "user_allowed_groups": [{"user_id": 1, "group_id": 178}],
        "realyu_personal_access": [
            {"user_id": 1, "funding_group_id": 178, "default_key_id": 101},
            {"user_id": 20, "funding_group_id": 58, "default_key_id": 104},
        ],
        "realyu_teams": [
            {"id": 5, "owner_user_id": 10, "name": "Alpha Squad", "seat_limit": 5, "closed_at": 0},
        ],
        "realyu_team_members": [
            {"team_id": 5, "user_id": 10, "status": "active", "weekly_cap_quota": 0, "weekly_cap_unlimited": True},
            {"team_id": 5, "user_id": 20, "status": "active", "weekly_cap_quota": 5000000, "weekly_cap_unlimited": False},
        ],
        "realyu_team_invites": [
            {"team_id": 5, "code_hash": invite_hash, "expires_at": 0, "code_encrypted": ""},
        ],
        "api_keys": [
            {"id": 101, "user_id": 1, "key": key_admin, "name": "Root Key", "group_id": 178, "status": "active", "quota": 0, "quota_used": 0, "created_at": "2026-10-10T00:00:00Z", "deleted_at": None},
            {"id": 102, "user_id": 99, "key": key_owner_team, "name": "RealYu Team", "group_id": 2, "status": "active", "quota": 0, "quota_used": 0, "created_at": "2026-10-12T00:00:00Z", "deleted_at": None},
            {"id": 103, "user_id": 99, "key": key_member_team, "name": "RealYu Team", "group_id": 2, "status": "inactive", "quota": 0, "quota_used": 0, "created_at": "2026-10-12T00:00:00Z", "deleted_at": None},
            {"id": 104, "user_id": 20, "key": key_member_personal, "name": "Personal IPLK", "group_id": 58, "status": "active", "quota": 10.0, "quota_used": 2.5, "created_at": "2026-10-12T00:00:00Z", "deleted_at": None},
        ],
        "realyu_key_scopes": [
            {"api_key_id": 101, "actor_user_id": 1, "payer_user_id": 1, "team_id": None, "access_mode": "follow"},
            {"api_key_id": 102, "actor_user_id": 10, "payer_user_id": 10, "team_id": 5, "access_mode": "follow"},
            {"api_key_id": 103, "actor_user_id": 20, "payer_user_id": 10, "team_id": 5, "access_mode": "follow"},
            {"api_key_id": 104, "actor_user_id": 20, "payer_user_id": 20, "team_id": None, "access_mode": "follow"},
        ],
        "subscription_plans": [
            {"id": 16, "name": "团队协作 · 5人", "description": "5 seats", "price": 1398.0, "currency": "CNY", "validity_days": 28, "for_sale": True, "sort_order": 1, "group_id": 2},
        ],
        "realyu_managed_plans": [
            {"plan_id": 16, "funding_scope": "team", "seat_limit": 5, "price_cents": 139800, "total_amount_quota": 107142856, "weekly_amount_quota": 26785714, "allow_balance_pay": True, "allow_wallet_overflow": False},
        ],
        "realyu_subscription_projection": [
            {
                "id": 7,
                "user_id": 10,
                "billing_user_id": 99,
                "team_id": 5,
                "group_id": 2,
                "amount_total": 107142856,
                "amount_used": 7142856,
                "weekly_amount": 26785714,
                "weekly_used": 1785714,
                "weekly_reset_at": 1798000000,
                "start_time": 1797000000,
                "end_time": 1799419200,
                "status": "active",
                "source": "cny_order",
                "purchase_title": "团队协作 · 5人",
                "allow_wallet_overflow": False,
            }
        ],
        "realyu_member_native_usage": [
            {"team_id": 5, "user_id": 10, "used_quota": 500000},
            {"team_id": 5, "user_id": 20, "used_quota": 1285714},
        ],
        "payment_orders": [
            {"id": 1, "user_id": 10, "order_type": "balance", "amount": 10.0, "bonus_amount": 0.0, "pay_amount": 70.0, "payment_type": "wxpay", "status": "COMPLETED", "out_trade_no": "synth_topup_1", "created_at": "2026-10-12T00:00:00Z", "completed_at": "2026-10-12T00:01:00Z"},
            {"id": 2, "user_id": 10, "order_type": "subscription", "plan_id": 16, "amount": 1398.0, "pay_amount": 1398.0, "payment_type": "wxpay", "status": "COMPLETED", "out_trade_no": "synth_sub_2", "created_at": "2026-10-12T00:02:00Z", "completed_at": "2026-10-12T00:03:00Z"},
        ],
        "realyu_purchase_snapshots": [
            {"order_id": 2, "actor_user_id": 10, "payer_user_id": 10, "team_id": 5, "plan_id": 16},
        ],
        "redeem_codes": [
            {"id": 1, "code": "SYNTHREDEEM001", "type": "admin_balance", "value": 5.0, "status": "used", "used_by": 10, "notes": "Bonus", "created_at": "2026-10-12T00:00:00Z", "used_at": "2026-10-12T00:05:00Z"},
        ],
        "announcements": [
            {"id": 1, "title": "Welcome", "content": "System migrated cleanly.", "status": "active", "created_at": "2026-12-01T00:00:00Z"},
        ],
        "settings": [
            {"key": "site_name", "value": "RealYu API"},
        ],
        "usage_by_api_key": [
            {"api_key_id": 104, "request_count": 12, "total_actual_cost_usd": 2.5, "last_used_unix": 1797500000},
        ],
        "usage_by_actor_key_scope": [
            {"actor_user_id": 20, "request_count": 12, "total_actual_cost_usd": 2.5},
        ],
    }


class TestMigrateSub2APIDB(unittest.TestCase):
    def test_idempotent_etl_and_reconciliation_on_sqlite(self) -> None:
        snap = _synthetic_snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "test_newapi.db"
            _create_newapi_sqlite_schema(db_path)

            bundle = etl.transform_sub2api_to_newapi(snap, preserve_payment_gateways=False)
            target = etl.SQLiteTarget(db_path)

            # Run twice to verify full idempotency
            first_counts = etl.apply_transformed_data(target, bundle)
            second_counts = etl.apply_transformed_data(target, bundle)
            self.assertEqual(first_counts, second_counts)

            rec = etl.reconcile_target(target, snap, bundle)
            self.assertTrue(rec["all_passed"], rec)
            self.assertEqual(rec["metrics"]["newapi_users_total"], 3)  # synthetic team user #99 excluded
            self.assertEqual(rec["metrics"]["active_key_mismatches"], 0)
            self.assertLess(rec["metrics"]["wallet_abs_diff_usd"], 0.0001)

            # Verify synthetic team user #99 was remapped to owner #10 on tokens and subscriptions
            tokens = {int(r["id"]): r for r in target.query_json('SELECT id, user_id, workspace_user_id, "key", status, unlimited_quota, remain_quota FROM tokens')}
            # Non-owner team key #103 must be enabled(1) with unlimited_quota=0 and user_id=10, workspace_user_id=20
            self.assertEqual(tokens[103]["user_id"], 10)
            self.assertEqual(tokens[103]["workspace_user_id"], 20)
            self.assertEqual(tokens[103]["status"], 1)
            self.assertEqual(tokens[103]["unlimited_quota"], 0)
            self.assertIn("hyphen-seg-", tokens[103]["key"])

            # Owner team key #102 must have unlimited_quota=1 and user_id=10, workspace_user_id=10
            self.assertEqual(tokens[102]["user_id"], 10)
            self.assertEqual(tokens[102]["workspace_user_id"], 10)
            self.assertEqual(tokens[102]["unlimited_quota"], 1)

            # Personal key #104 with $10 quota and $2.5 used -> remain_quota = 7.5 * 500000 = 3750000
            self.assertEqual(tokens[104]["remain_quota"], 3_750_000)
            self.assertEqual(tokens[104]["unlimited_quota"], 0)

            # Verify users roles, synthetic email scrubbing, and affiliate quota conversion
            users = {int(r["id"]): r for r in target.query_json('SELECT id, username, display_name, email, role, "group", aff_code, aff_quota, aff_history FROM users')}
            self.assertEqual(users[1]["role"], 100)
            self.assertEqual(users[1]["group"], "core")
            self.assertEqual(users[10]["username"], "captain_login")
            self.assertEqual(users[10]["display_name"], "Captain Display Name")
            self.assertEqual(users[10]["email"], "")  # @realyu-legacy.invalid scrubbed
            self.assertEqual(users[10]["aff_code"], "CAP10AFF")
            self.assertEqual(users[10]["aff_quota"], 750_000)
            self.assertEqual(users[10]["aff_history"], 1_500_000)
            self.assertEqual(users[20]["role"], 10)
            self.assertEqual(users[20]["group"], "iplk")

            # Verify payment gateway options scrubbed in rehearsal mode
            opts = {r["key"]: r["value"] for r in target.query_json('SELECT "key", "value" FROM options')}
            self.assertEqual(opts["EpayKey"], "")
            self.assertEqual(opts["USDExchangeRate"], "7")

            # Tampering with a key or balance must fail reconciliation
            conn = sqlite3.connect(str(db_path))
            try:
                conn.execute('UPDATE tokens SET "key" = "tampered_value" WHERE id = 101')
                conn.commit()
            finally:
                conn.close()
            tampered_rec = etl.reconcile_target(target, snap, bundle)
            self.assertFalse(tampered_rec["all_passed"])
            self.assertFalse(tampered_rec["checks"]["tokens_active_100pct_exact_key_match"])

            # Re-running ETL heals the tampered row idempotently
            etl.apply_transformed_data(target, bundle)
            healed_rec = etl.reconcile_target(target, snap, bundle)
            self.assertTrue(healed_rec["all_passed"])

    def test_preserve_payment_gateways_and_soft_deleted_collisions(self) -> None:
        snap = _synthetic_snapshot()
        # Add a soft-deleted user colliding on username & email with active user #20,
        # plus a soft-deleted key colliding with active key #104
        snap["users"].append({
            "id": 30,
            "username": "Old Member",
            "email": snap["users"][2]["email"],
            "password_hash": "!locked",
            "role": "user",
            "status": "disabled",
            "signup_source": "realyu_username",
            "pricing_site": "main",
            "balance": 50.0,
            "created_at": "2026-10-01T00:00:00Z",
            "deleted_at": "2026-10-05T00:00:00Z",
        })
        snap["realyu_legacy_identities"].append({
            "user_id": 30,
            "login_name": "member_login_exceeding_twenty_chars",
            "source_user_id": 30,
        })
        snap["api_keys"].append({
            "id": 105,
            "user_id": 30,
            "key": snap["api_keys"][3]["key"],
            "name": "Deleted Dup Key",
            "group_id": 2,
            "status": "disabled",
            "quota": 0,
            "quota_used": 0,
            "created_at": "2026-10-01T00:00:00Z",
            "deleted_at": "2026-10-05T00:00:00Z",
        })

        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "test_collisions.db"
            _create_newapi_sqlite_schema(db_path)

            bundle = etl.transform_sub2api_to_newapi(snap, preserve_payment_gateways=True)
            self.assertNotIn("EpayKey", bundle["options"])

            target = etl.SQLiteTarget(db_path)
            etl.apply_transformed_data(target, bundle)
            rec = etl.reconcile_target(target, snap, bundle)
            self.assertTrue(rec["all_passed"], rec)

            # Active user #20 kept the exact login_name & email; deleted user #30 got suffixed & email cleared
            users = {int(r["id"]): r for r in target.query_json("SELECT id, username, email, deleted_at FROM users")}
            self.assertEqual(users[20]["username"], "member_login_exceeding_twenty_chars")
            self.assertIsNone(users[20]["deleted_at"])
            self.assertTrue(users[30]["username"].endswith("_del_30"))
            self.assertEqual(users[30]["email"], "")
            self.assertIsNotNone(users[30]["deleted_at"])


if __name__ == "__main__":
    unittest.main()
