#!/usr/bin/env python3
"""Unit and SQLite idempotency tests for `lab/migrate_sub2api_db.py` using 100% synthetic fixtures."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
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
                pricing_site TEXT DEFAULT 'main',
                registration_site TEXT,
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
                frozen_balance INTEGER DEFAULT 0,
                used_quota INTEGER DEFAULT 0,
                request_count INTEGER DEFAULT 0,
                "group" TEXT DEFAULT 'default',
                signup_source TEXT DEFAULT 'email',
                concurrency INTEGER NOT NULL DEFAULT 5,
                last_active_at INTEGER DEFAULT 0,
                restrict_public_groups INTEGER DEFAULT 0,
                allowed_groups TEXT,
                balance_notify_enabled INTEGER DEFAULT 1,
                balance_notify_threshold_type TEXT DEFAULT 'fixed',
                balance_notify_threshold INTEGER DEFAULT 0,
                balance_notify_extra_emails TEXT DEFAULT '[]',
                total_recharged INTEGER DEFAULT 0,
                rpm_limit INTEGER DEFAULT 0,
                aff_code TEXT UNIQUE,
                aff_count INTEGER DEFAULT 0,
                aff_quota INTEGER DEFAULT 0,
                aff_frozen_quota INTEGER DEFAULT 0,
                aff_history INTEGER DEFAULT 0,
                aff_rebate_rate_percent REAL,
                inviter_id INTEGER DEFAULT 0,
                setting TEXT,
                remark TEXT,
                stripe_customer TEXT,
                created_at INTEGER,
                last_login_at INTEGER DEFAULT 0,
                auth_version INTEGER NOT NULL DEFAULT 1,
                deleted_at TEXT
            );
            CREATE TABLE legacy_login_aliases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alias TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                source TEXT NOT NULL DEFAULT 'sub2api',
                created_at TEXT,
                UNIQUE(alias, user_id)
            );
            CREATE TABLE user_allowed_groups (
                user_id INTEGER NOT NULL,
                group_id INTEGER NOT NULL,
                group_name TEXT,
                PRIMARY KEY (user_id, group_id)
            );
            CREATE TABLE user_platform_quotas (
                user_id INTEGER NOT NULL,
                platform TEXT NOT NULL,
                daily_limit INTEGER,
                weekly_limit INTEGER,
                monthly_limit INTEGER,
                daily_usage INTEGER NOT NULL DEFAULT 0,
                weekly_usage INTEGER NOT NULL DEFAULT 0,
                monthly_usage INTEGER NOT NULL DEFAULT 0,
                daily_window_start INTEGER NOT NULL DEFAULT 0,
                weekly_window_start INTEGER NOT NULL DEFAULT 0,
                monthly_window_start INTEGER NOT NULL DEFAULT 0,
                deleted_at TEXT,
                PRIMARY KEY (user_id, platform)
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
            CREATE TABLE affiliate_ledgers (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                source_user_id INTEGER,
                source_order_id INTEGER,
                source_order_type TEXT,
                trade_no TEXT,
                action TEXT,
                amount INTEGER,
                payment_amount REAL,
                payment_currency TEXT,
                rebate_rate_percent REAL,
                frozen_until INTEGER,
                operation_id TEXT UNIQUE,
                balance_after INTEGER,
                aff_quota_after INTEGER,
                aff_frozen_quota_after INTEGER,
                aff_history_quota_after INTEGER,
                created_at INTEGER,
                updated_at INTEGER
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
                closed_at INTEGER NOT NULL DEFAULT 0,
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
                "registration_site": "main.example",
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
                "registration_site": "mirror.example",
                "balance": 40.25,
                "frozen_balance": 1.25,
                "concurrency": 3,
                "last_active_at": "2026-12-10T00:00:00Z",
                "restrict_public_groups": True,
                "balance_notify_enabled": False,
                "balance_notify_threshold_type": "percent",
                "balance_notify_threshold": 2.5,
                "balance_notify_extra_emails": ["ops@example.invalid"],
                "total_recharged": 42.5,
                "rpm_limit": 17,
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
                "registration_site": "iplk.example",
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
            {"user_id": 10, "aff_code": "CAP10AFF", "inviter_id": None, "aff_count": 1, "aff_quota": 1.5, "aff_frozen_quota": 0.5, "aff_history_quota": 3.0, "aff_rebate_rate_percent": 12.5},
            {"user_id": 20, "aff_code": "MEM20AFF", "inviter_id": 10, "aff_count": 0, "aff_quota": 0.0, "aff_history_quota": 0.0},
        ],
        "user_affiliate_ledger": [
            {"id": 901, "user_id": 10, "action": "accrue", "amount": 0.5, "source_user_id": 20, "source_order_id": 1, "source_order_type": "topup", "trade_no": "synth_topup_1", "frozen_until": "2027-01-01T00:00:00Z", "payment_amount": 17.5, "payment_currency": "CNY", "rebate_rate_percent": 20},
        ],
        "user_allowed_groups": [{"user_id": 1, "group_id": 178}],
        "user_platform_quotas": [{
            "user_id": 10,
            "platform": "claude",
            "daily_limit_usd": 10,
            "weekly_limit_usd": None,
            "monthly_limit_usd": 50,
            "daily_usage_usd": 1.5,
            "weekly_usage_usd": 2.5,
            "monthly_usage_usd": 7.5,
            "daily_window_start": "2026-12-18T00:00:00Z",
            "weekly_window_start": "2026-12-15T00:00:00Z",
            "monthly_window_start": "2026-12-01T00:00:00Z",
        }],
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
            {"key": "affiliate_enabled", "value": "true"},
            {"key": "affiliate_rebate_rate", "value": "20"},
            {"key": "affiliate_rebate_freeze_hours", "value": "72"},
        ],
        "usage_by_api_key": [
            {"api_key_id": 104, "request_count": 12, "total_actual_cost_usd": 2.5, "last_used_unix": 1797500000},
        ],
        "usage_by_actor_key_scope": [
            {"actor_user_id": 20, "request_count": 12, "total_actual_cost_usd": 2.5},
        ],
    }


class TestMigrateSub2APIDB(unittest.TestCase):
    def test_affiliate_policy_preflight_requires_source_settings(self) -> None:
        snap = _synthetic_snapshot()
        policy = etl.reconcile_affiliate_policy(snap)
        self.assertTrue(policy["passed"], policy)
        self.assertEqual(policy["observed"]["affiliate_enabled"], True)
        self.assertEqual(policy["observed"]["affiliate_rebate_rate"], "20")
        self.assertEqual(policy["observed"]["affiliate_rebate_freeze_hours"], 72)

        snap["settings"] = [{"key": "site_name", "value": "RealYu API"}]
        missing = etl.reconcile_affiliate_policy(snap)
        self.assertFalse(missing["passed"])
        self.assertEqual(missing["missing_keys"], list(etl.AFFILIATE_POLICY_KEYS))

    def test_subscription_price_catalog_preflight_is_strict_and_read_only(self) -> None:
        snap = _synthetic_snapshot()

        # The fixture has only the 1398 CNY plan, so the six-point public card
        # must fail closed with an explicit missing-price list.
        initial = etl.reconcile_subscription_price_catalog(snap)
        self.assertFalse(initial["passed"])
        self.assertIn("98.00", initial["missing_prices_cny"])
        self.assertNotIn("1398.00", initial["observed_saleable_prices_cny"])
        self.assertIn("1398.00", initial["team_prices_cny"])

        # Add the remaining confirmed prices and verify the helper does not
        # mutate source rows or reject unrelated IPLK/seat plans.
        next_id = 100
        for price in etl.CANONICAL_PACKAGE_PRICES_CNY:
            if format(price, ".2f") in initial["observed_saleable_prices_cny"]:
                continue
            snap["subscription_plans"].append({
                "id": next_id,
                "name": f"Public {price} CNY",
                "price": float(price),
                "currency": "CNY",
                "for_sale": True,
            })
            next_id += 1
        snap["subscription_plans"].append({
            "id": next_id,
            "name": "IPLK seat plan",
            "price": 58,
            "currency": "CNY",
            "for_sale": True,
        })
        passed = etl.reconcile_subscription_price_catalog(snap)
        self.assertTrue(passed["passed"], passed)
        self.assertEqual(passed["superseded_prices_cny"], [])

        # A stale legacy card is a blocking signal even when all six current
        # points are present.
        snap["subscription_plans"].append({
            "id": next_id + 1,
            "name": "Legacy card",
            "price": 99,
            "currency": "CNY",
            "for_sale": "true",
        })
        stale = etl.reconcile_subscription_price_catalog(snap)
        self.assertFalse(stale["passed"])
        self.assertEqual(stale["superseded_prices_cny"], ["99.00"])

    def test_announcements_keep_titles_long_content_and_source_metadata(self) -> None:
        snap = _synthetic_snapshot()
        original_content = "历史公告正文 " * 120
        snap["announcements"][0].update({
            "title": "历史公告标题",
            "content": original_content,
            "type": "unsupported-source-type",
            "starts_at": "2026-12-01T00:00:00Z",
            "ends_at": "2027-01-01T00:00:00Z",
            "notify_mode": "silent",
        })

        bundle = etl.transform_sub2api_to_newapi(snap)
        announcements = json.loads(bundle["options"]["console_setting.announcements"])
        self.assertEqual(len(announcements), 1)
        migrated = announcements[0]
        self.assertEqual(migrated["id"], 1)
        self.assertEqual(migrated["title"], "历史公告标题")
        self.assertEqual(migrated["extra"], "历史公告标题")
        self.assertEqual(migrated["type"], "default")
        self.assertLessEqual(len(migrated["content"]), 495)
        self.assertLessEqual(len(migrated["extra"]), 100)
        self.assertEqual(migrated["legacyContent"], original_content.strip())
        self.assertEqual(migrated["endsAt"], "2027-01-01T00:00:00Z")
        self.assertEqual(migrated["legacyNotifyMode"], "silent")

    def test_public_settings_map_to_newapi_options_without_gateway_secrets(self) -> None:
        snap = _synthetic_snapshot()
        snap["settings"].extend([
            {"key": "registration_enabled", "value": "true"},
            {"key": "realyu_username_registration_enabled", "value": "true"},
            {"key": "email_verify_enabled", "value": "true"},
            {"key": "frontend_url", "value": "https://api.example.invalid"},
            {"key": "MIN_RECHARGE_AMOUNT", "value": "5"},
            {"key": "payment_enabled", "value": "true"},
            {"key": "ENABLED_PAYMENT_TYPES", "value": "wxpay"},
            {"key": "payment_visible_method_wxpay_enabled", "value": "true"},
            {"key": "payment_visible_method_alipay_enabled", "value": "false"},
            {"key": "subscription_enabled", "value": "true"},
            {"key": "purchase_subscription_enabled", "value": "false"},
        ])

        bundle = etl.transform_sub2api_to_newapi(snap)
        self.assertEqual(bundle["options"]["RegisterEnabled"], "true")
        self.assertEqual(bundle["options"]["PasswordRegisterEnabled"], "true")
        self.assertEqual(bundle["options"]["EmailVerificationEnabled"], "false")
        self.assertEqual(bundle["options"]["ServerAddress"], "https://api.example.invalid")
        self.assertEqual(bundle["options"]["MinTopUp"], "5")
        self.assertEqual(
            json.loads(bundle["options"]["PayMethods"]),
            [{"name": "微信", "icon": "SiWechat", "type": "wxpay", "min_topup": "5"}],
        )
        self.assertEqual(bundle["options"]["realyu_source.purchase_subscription_enabled"], "false")

    def test_settings_credential_values_are_redacted_by_setting_key(self) -> None:
        # Settings use a generic ``value`` column, so field-name-only
        # sanitization would leak credentials such as smtp_password.
        smtp = {"key": "smtp_password", "value": "smtp-secret-value-123"}
        unsubscribe = {"key": "notification_email_unsubscribe_secret", "value": "unsubscribe-secret-456"}
        public = {"key": "payment_enabled", "value": "true"}

        smtp_clean = etl._sanitize_snapshot_compat_row("settings", smtp)
        unsubscribe_clean = etl._sanitize_snapshot_compat_row("settings", unsubscribe)
        public_clean = etl._sanitize_snapshot_compat_row("settings", public)

        for clean, source in ((smtp_clean, smtp), (unsubscribe_clean, unsubscribe)):
            self.assertNotIn("value", clean)
            metadata = clean["_redacted_fields"]["settings.value"]
            self.assertTrue(metadata["present"])
            self.assertEqual(
                metadata["sha256"],
                hashlib.sha256(
                    json.dumps(source["value"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest(),
            )
            self.assertNotIn(source["value"], json.dumps(clean, ensure_ascii=False))

        self.assertEqual(public_clean["value"], "true")
        self.assertNotIn("settings.value", public_clean.get("_redacted_fields", {}))

    def test_synthetic_inviter_remap_is_preserved_in_migration_audit(self) -> None:
        snap = _synthetic_snapshot()
        # User 99 is a synthetic technical principal and is intentionally
        # excluded from the target users table. The invitee must be detached
        # from that principal while the original attribution remains auditable.
        for affiliate in snap["user_affiliates"]:
            if affiliate["user_id"] == 20:
                affiliate["inviter_id"] = 99

        bundle = etl.transform_sub2api_to_newapi(snap)
        migrated = {int(user["id"]): user for user in bundle["users"]}
        self.assertEqual(migrated[20]["inviter_id"], 0)
        self.assertEqual(
            bundle["migration_audit"]["synthetic_inviter_remaps"],
            [{
                "invitee_user_id": 20,
                "legacy_inviter_id": 99,
                "replacement_inviter_id": 0,
                "reason": "synthetic_team_principal",
            }],
        )

    def test_legacy_login_aliases_preserve_source_usernames(self) -> None:
        snap = _synthetic_snapshot()
        # Two source rows intentionally share one username. The target user
        # transform may suffix one row, but both source spellings remain
        # available to the compatibility login table.
        snap["users"][1]["username"] = "duplicate-source-login"
        snap["users"][2]["username"] = "duplicate-source-login"
        snap["realyu_legacy_identities"][0]["login_name"] = "legacy-captain-login"

        bundle = etl.transform_sub2api_to_newapi(snap)
        aliases = {(row["alias"], int(row["user_id"]), row["source"]) for row in bundle["legacy_login_aliases"]}
        self.assertIn(("duplicate-source-login", 10, "sub2api_username"), aliases)
        self.assertIn(("duplicate-source-login", 20, "sub2api_username"), aliases)
        self.assertIn(("legacy-captain-login", 10, "sub2api_legacy_login"), aliases)

    def test_skipped_affiliate_ledger_rows_are_audited(self) -> None:
        snap = _synthetic_snapshot()
        snap["user_affiliate_ledger"].extend([
            {"id": 902, "user_id": 10, "action": "accrue", "amount": 0},
            {"id": 903, "user_id": 99, "action": "accrue", "amount": 1.0},
        ])

        bundle = etl.transform_sub2api_to_newapi(snap)
        self.assertEqual([int(row["id"]) for row in bundle["affiliate_ledgers"]], [901])
        self.assertEqual(
            bundle["migration_audit"]["affiliate_ledger_skips"],
            [
                {"ledger_id": 902, "source_user_id": 10, "reason": "zero_amount"},
                {"ledger_id": 903, "source_user_id": 99, "reason": "excluded_user"},
            ],
        )

    def test_duplicate_affiliate_operation_id_is_audited(self) -> None:
        snap = _synthetic_snapshot()
        snap["user_affiliate_ledger"].append({
            "id": 902,
            "user_id": 10,
            "action": "accrue",
            "amount": 0.25,
            "operation_id": "duplicate-op",
        })
        snap["user_affiliate_ledger"][0]["operation_id"] = "duplicate-op"

        bundle = etl.transform_sub2api_to_newapi(snap)
        remaps = bundle["migration_audit"]["affiliate_operation_id_remaps"]
        self.assertEqual(len(remaps), 1)
        self.assertEqual(remaps[0]["ledger_id"], 902)
        self.assertEqual(remaps[0]["original_operation_id"], "duplicate-op")
        self.assertTrue(remaps[0]["replacement_operation_id"].endswith("-902"))

    def test_compatibility_row_skips_are_audited(self) -> None:
        snap = _synthetic_snapshot()
        snap["user_allowed_groups"].extend([
            {"user_id": 99, "group_id": 2},
            {"user_id": 10, "group_id": 0},
        ])
        snap["user_platform_quotas"] = [
            {"user_id": 99, "platform": "video", "daily_limit": 1},
            {"user_id": 10, "platform": "", "daily_limit": 1},
        ]

        bundle = etl.transform_sub2api_to_newapi(snap)
        self.assertEqual(
            bundle["migration_audit"]["user_allowed_group_skips"],
            [
                {"user_id": 10, "group_id": 0, "reason": "invalid_group_id"},
                {"user_id": 99, "group_id": 2, "reason": "excluded_user"},
            ],
        )
        self.assertEqual(
            bundle["migration_audit"]["user_platform_quota_skips"],
            [
                {"user_id": 10, "platform": "", "reason": "invalid_platform"},
                {"user_id": 99, "platform": "video", "reason": "excluded_user"},
            ],
        )

    def test_main_blocks_compatibility_skips_before_target_write(self) -> None:
        snap = _synthetic_snapshot()
        managed = {int(plan["plan_id"]): plan for plan in snap.get("realyu_managed_plans", [])}
        existing = {
            round(float(plan.get("price") or 0), 2)
            for plan in snap["subscription_plans"]
            if str(managed.get(int(plan.get("id") or 0), {}).get("funding_scope") or "personal").lower() != "team"
        }
        next_id = 100
        for price in etl.CANONICAL_PACKAGE_PRICES_CNY:
            price_float = float(price)
            if round(price_float, 2) in existing:
                continue
            snap["subscription_plans"].append({
                "id": next_id,
                "name": f"Public {price_float:g} CNY",
                "price": price_float,
                "currency": "CNY",
                "for_sale": True,
            })
            next_id += 1
        snap["user_platform_quotas"] = [
            {"user_id": 99, "platform": "video", "daily_limit": 1},
            {"user_id": 10, "platform": "", "daily_limit": 1},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            snapshot_path = tmp_path / "snapshot.json"
            db_path = tmp_path / "target.db"
            snapshot_path.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
            _create_newapi_sqlite_schema(db_path)
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc = etl.main([
                    "--snapshot-json", str(snapshot_path),
                    "--sqlite-path", str(db_path),
                ])
            self.assertEqual(rc, 2)
            blocked = json.loads(stdout.getvalue())
            self.assertEqual(blocked["migration_blocked"], "migration_preflight_failed")
            self.assertIn("compatibility_field_reconciliation", blocked)
            target = etl.SQLiteTarget(db_path)
            self.assertEqual(target.query_json("SELECT COUNT(*) AS c FROM users")[0]["c"], 0)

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
            users = {int(r["id"]): r for r in target.query_json('SELECT id, username, display_name, pricing_site, registration_site, email, role, "group", aff_code, aff_quota, aff_frozen_quota, aff_history, aff_rebate_rate_percent FROM users')}
            self.assertEqual(users[1]["role"], 100)
            self.assertEqual(users[1]["group"], "core")
            self.assertEqual(users[10]["username"], "captain_login")
            self.assertEqual(users[10]["display_name"], "Captain Display Name")
            self.assertEqual(users[10]["pricing_site"], "main")
            self.assertEqual(users[10]["registration_site"], "mirror.example")
            self.assertEqual(users[10]["email"], "")  # @realyu-legacy.invalid scrubbed
            self.assertEqual(users[10]["aff_code"], "CAP10AFF")
            self.assertEqual(users[10]["aff_quota"], 750_000)
            self.assertEqual(users[10]["aff_frozen_quota"], 250_000)
            self.assertEqual(users[10]["aff_history"], 1_500_000)
            self.assertEqual(users[10]["aff_rebate_rate_percent"], 12.5)
            ledgers = target.query_json('SELECT id, user_id, source_order_id, action, amount, frozen_until FROM affiliate_ledgers')
            self.assertEqual(len(ledgers), 1)
            self.assertEqual(ledgers[0]["id"], 901)
            self.assertEqual(ledgers[0]["amount"], 250_000)
            self.assertEqual(users[20]["role"], 10)
            self.assertEqual(users[20]["group"], "iplk")
            self.assertEqual(users[20]["registration_site"], "iplk.example")

            self.assertEqual(users[20]["pricing_site"], "iplk")
            self.assertEqual(users[1]["registration_site"], "main.example")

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

            # Affiliate ledger parity is field-exact, not limited to the
            # identifying amount tuple. A changed trade number must fail the
            # reconcile gate and be healed by the same idempotent apply.
            conn = sqlite3.connect(str(db_path))
            try:
                conn.execute("UPDATE affiliate_ledgers SET trade_no = 'tampered_trade' WHERE id = 901")
                conn.commit()
            finally:
                conn.close()
            tampered_ledger_rec = etl.reconcile_target(target, snap, bundle)
            self.assertFalse(tampered_ledger_rec["all_passed"])
            self.assertFalse(tampered_ledger_rec["checks"]["affiliate_ledger_exact_match"])
            etl.apply_transformed_data(target, bundle)
            healed_ledger_rec = etl.reconcile_target(target, snap, bundle)
            self.assertTrue(healed_ledger_rec["all_passed"])

            # The rebate policy is part of the migration contract. Changing a
            # target option must fail the same reconcile gate as a ledger edit.
            conn = sqlite3.connect(str(db_path))
            try:
                conn.execute(
                    "UPDATE options SET value = '99' WHERE key = 'affiliate_setting.rebate_rate_percent'"
                )
                conn.commit()
            finally:
                conn.close()
            tampered_policy_rec = etl.reconcile_target(target, snap, bundle)
            self.assertFalse(tampered_policy_rec["all_passed"])
            self.assertFalse(tampered_policy_rec["checks"]["affiliate_policy_exact_match"])
            etl.apply_transformed_data(target, bundle)
            healed_policy_rec = etl.reconcile_target(target, snap, bundle)
            self.assertTrue(healed_policy_rec["all_passed"])

    def test_closed_team_state_is_preserved_for_runtime_gating(self) -> None:
        snap = _synthetic_snapshot()
        snap["realyu_teams"][0]["closed_at"] = 1_797_000_000
        bundle = etl.transform_sub2api_to_newapi(snap, preserve_payment_gateways=False)
        teams = {int(team["id"]): team for team in bundle["workspace_teams"]}
        self.assertEqual(teams[5]["closed_at"], 1_797_000_000)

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

    def test_authoritative_replace_preserves_native_pricing_options(self) -> None:
        snap = _synthetic_snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = pathlib.Path(tmp) / "test_authoritative_options.db"
            _create_newapi_sqlite_schema(db_path)
            conn = sqlite3.connect(str(db_path))
            try:
                conn.executemany(
                    'INSERT INTO options ("key", "value") VALUES (?, ?)',
                    [
                        ("ModelRatio", '{"gpt-test": 0.125}'),
                        ("CompletionRatio", '{"gpt-test": 1}'),
                        ("CacheRatio", '{"gpt-test": 0.05}'),
                        ("ImageRatio", '{"gpt-image": 1}'),
                        ("AudioRatio", '{"gpt-audio": 1}'),
                        ("stale-local-option", "must-be-removed-by-cutover"),
                    ],
                )
                conn.commit()
            finally:
                conn.close()

            bundle = etl.transform_sub2api_to_newapi(snap, preserve_payment_gateways=False)
            target = etl.SQLiteTarget(db_path)
            etl.apply_transformed_data(target, bundle, authoritative_replace=True)
            options = {
                row["key"]: row["value"]
                for row in target.query_json('SELECT "key", "value" FROM options')
            }
            self.assertEqual(options["ModelRatio"], '{"gpt-test": 0.125}')
            self.assertEqual(options["CompletionRatio"], '{"gpt-test": 1}')
            self.assertEqual(options["CacheRatio"], '{"gpt-test": 0.05}')
            self.assertEqual(options["ImageRatio"], '{"gpt-image": 1}')
            self.assertEqual(options["AudioRatio"], '{"gpt-audio": 1}')
            self.assertNotIn("stale-local-option", options)


if __name__ == "__main__":
    unittest.main()
