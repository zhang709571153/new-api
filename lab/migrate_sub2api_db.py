#!/usr/bin/env python3
"""Idempotent Sub2API -> NewAPI full business database ETL & reconciliation tool.

Supports SQLite (`--sqlite-path`), PostgreSQL (`--postgres-dsn`), and MySQL (`--mysql-dsn`).
Designed for zero-client-impact migration:
  1. Preserves 100% of original client API keys (`sk-...`), key IDs, quotas, and expirations.
  2. Preserves 100% of real user accounts, IDs, Argon2id/bcrypt password hashes, emails,
     legacy login names, roles/permissions, wallet balances, referral codes, and OAuth/2FA bindings.
  3. Remaps Sub2API synthetic team billing principals (`realyu_native_teams`) onto NewAPI's
     native `(tokens.user_id = team.owner_user_id, tokens.workspace_user_id = member.user_id)`
     and `(user_subscriptions.user_id = team.owner_user_id, user_subscriptions.team_id = team.id)`
     3-tier split-billing model (`team_subscription -> personal_subscription -> personal_wallet`).
  4. Keeps payment gateway secrets scrubbed in rehearsal mode by default unless
     `--preserve-payment-gateways` is explicitly passed for production cutover.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import urllib.parse
from typing import Any

# Import upstream pricing/group option builders from sibling module
LAB_DIR = pathlib.Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))
import sync_sub2api_upstreams as s2a_upstreams  # noqa: E402
import realyu_migration_delta as migration_delta  # noqa: E402


# History-only replays run against a live New API database that already has
# post-cutover log rows.  Keep the frozen source IDs deterministic while
# preventing collisions with that live sequence.  The offset is deliberately
# well above the native request range and is reused on every replay so the
# operation remains idempotent.
DC9_HISTORY_LOG_ID_OFFSET = 1_000_000_000
# Keep replayed availability rows outside the native sequence range.  The
# model/group/bucket unique key makes reruns idempotent while the high ID range
# avoids colliding with live relay samples already present in the target.
DC9_HISTORY_PERF_ID_OFFSET = 1_000_000_000

QUOTA_PER_UNIT = 500_000
QUOTA_DECIMAL = Decimal(QUOTA_PER_UNIT)
DEFAULT_USD_TO_CNY = "7"
ADMIN_GRANT_PLAN_ID = 1000
ADMIN_GRANT_PLAN_TITLE = "Realyu 月度额度（管理员开通）"

# Public package prices confirmed for this migration.  The ETL preserves each
# source plan's amount, while `reconcile_subscription_price_catalog` is a
# fail-closed preflight that catches stale historical cards before cutover.
CANONICAL_PACKAGE_PRICES_CNY: tuple[Decimal, ...] = tuple(
    Decimal(value) for value in ("98", "198", "398", "698", "1398", "2598")
)
LEGACY_PACKAGE_PRICES_CNY: tuple[Decimal, ...] = tuple(
    Decimal(value) for value in ("99", "199", "399", "899", "1799", "2599")
)
AFFILIATE_POLICY_KEYS: tuple[str, ...] = (
    "affiliate_enabled",
    "affiliate_rebate_rate",
    "affiliate_rebate_freeze_hours",
)

SYNTHETIC_NON_LOGIN_EMAIL_DOMAINS = (
    "@realyu-legacy.invalid",
    "@example.invalid",
    "@workspace.invalid",
    "@linuxdo.invalid",
)

PAYMENT_GATEWAY_OPTION_KEYS = (
    "PayAddress",
    "EpayId",
    "EpayKey",
    "CustomCallbackAddress",
    "StripeApiSecret",
    "StripeWebhookSecret",
    "StripePriceId",
    "CreemApiKey",
    "CreemWebhookSecret",
    "WaffoApiKey",
    "WaffoWebhookSecret",
    "WaffoPancakeApiKey",
    "WaffoPancakeWebhookSecret",
)


def usd_to_quota(val: Any) -> int:
    """Convert Sub2API USD numeric/float/str value to exact integer NewAPI quota units."""
    if val is None or val == "":
        return 0
    d = Decimal(str(val))
    return int((d * QUOTA_DECIMAL).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_unix_ts(val: Any, default: int = 0) -> int:
    """Parse ISO-8601 timestamp string or epoch seconds into int64 Unix seconds."""
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return int(val)
    text = str(val).strip()
    if not text:
        return default
    if text.lstrip("-").isdigit():
        return int(text)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # Python 3.11+ handles variable fractional second digits in fromisoformat
    try:
        parsed = dt.datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return int(parsed.timestamp())
    except ValueError:
        # Fallback for unusual fractional lengths on older Python runtimes
        m = re.match(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.\d+)?([+-]\d{2}:\d{2})?$", text)
        if m:
            iso = m.group(1) + (m.group(2) or "+00:00")
            return int(dt.datetime.fromisoformat(iso).timestamp())
        return default


def parse_bool(val: Any, default: bool = False) -> bool:
    """Parse legacy booleans without treating non-empty strings as always true."""
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    normalized = str(val).strip().lower()
    if normalized in {"1", "true", "yes", "on", "enabled", "active"}:
        return True
    if normalized in {"0", "false", "no", "off", "disabled", "inactive"}:
        return False
    return default


def synthetic_team_principal_ids(snapshot: dict[str, Any]) -> set[int]:
    """Return only explicitly marked technical team principals.

    The live `realyu_native_teams` table is a relationship table. Its user IDs
    are persisted source users and the table alone does not prove that rows
    may be dropped. Live exports can provide an explicit meta list. The marker
    fallback only supports the historical synthetic unit fixture.
    """
    meta_rows = snapshot.get("meta") or []
    meta = meta_rows[0] if meta_rows and isinstance(meta_rows[0], dict) else {}
    if "synthetic_team_principal_ids" in meta:
        return {int(value) for value in (meta.get("synthetic_team_principal_ids") or [])}
    native_ids = {int(row.get("user_id") or 0) for row in snapshot.get("realyu_native_teams", []) if isinstance(row, dict)}
    marked: set[int] = set()
    for user in snapshot.get("users", []):
        uid = int(user.get("id") or 0)
        password = str(user.get("password_hash") or user.get("password") or "")
        username = str(user.get("username") or "").strip().lower()
        email = str(user.get("email") or "").strip().lower()
        technical_marker = password.startswith("!workspace-team:")
        technical_identity = (
            (username.startswith("team-") and email.endswith("@workspace.invalid"))
            or username.endswith("-team")
        )
        if uid in native_ids and (technical_marker or technical_identity):
            marked.add(uid)
    return marked


def quota_or_none(val: Any) -> int | None:
    """Convert an optional USD quota while preserving NULL as unlimited."""
    if val is None or val == "":
        return None
    return usd_to_quota(val)


def format_sql_timestamp(val: Any) -> str | None:
    """Normalize optional soft-delete timestamp to UTC SQL timestamp string or None."""
    if val is None or val == "":
        return None
    ts = parse_unix_ts(val, default=0)
    if ts <= 0:
        return None
    return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _price_decimal(value: Any) -> Decimal | None:
    """Parse a plan amount without introducing binary-float comparison drift."""

    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except Exception:
        return None


def reconcile_affiliate_policy(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Require the source affiliate policy before a cutover can be applied.

    The target deliberately defaults this bridge to disabled.  That protects a
    rehearsal with an incomplete snapshot, while a production migration must
    still prove the source policy was exported so the user-visible rebate
    behaviour is preserved exactly.
    """

    settings = {
        str(row.get("key") or "").strip(): str(row.get("value") if row.get("value") is not None else "").strip()
        for row in snapshot.get("settings", [])
        if isinstance(row, dict)
    }
    missing = [key for key in AFFILIATE_POLICY_KEYS if key not in settings]
    invalid: list[str] = []
    enabled: bool | None = None
    if "affiliate_enabled" in settings:
        normalized = settings["affiliate_enabled"].lower()
        if normalized in {"1", "true", "yes", "on"}:
            enabled = True
        elif normalized in {"0", "false", "no", "off"}:
            enabled = False
        else:
            invalid.append("affiliate_enabled")
    rate: Decimal | None = None
    if "affiliate_rebate_rate" in settings:
        try:
            rate = Decimal(settings["affiliate_rebate_rate"])
        except Exception:
            rate = None
        if rate is None or not rate.is_finite() or rate < 0 or rate > 100:
            invalid.append("affiliate_rebate_rate")
    freeze_hours: int | None = None
    if "affiliate_rebate_freeze_hours" in settings:
        try:
            parsed = Decimal(settings["affiliate_rebate_freeze_hours"])
            if parsed.is_finite() and parsed == parsed.to_integral_value() and parsed >= 0 and parsed <= 24 * 365 * 10:
                freeze_hours = int(parsed)
            else:
                invalid.append("affiliate_rebate_freeze_hours")
        except Exception:
            invalid.append("affiliate_rebate_freeze_hours")
    return {
        "passed": not missing and not invalid,
        "required_keys": list(AFFILIATE_POLICY_KEYS),
        "missing_keys": missing,
        "invalid_keys": sorted(set(invalid)),
        "observed": {
            "affiliate_enabled": enabled,
            "affiliate_rebate_rate": str(rate) if rate is not None and rate.is_finite() else None,
            "affiliate_rebate_freeze_hours": freeze_hours,
        },
    }
def reconcile_subscription_price_catalog(
    snapshot: dict[str, Any],
    *,
    expected_prices: tuple[Decimal, ...] = CANONICAL_PACKAGE_PRICES_CNY,
) -> dict[str, Any]:
    """Check the public personal CNY package price points before migration.

    DC9 has a separate team catalog. Team plans can legitimately use a seat
    pricing policy that differs from the six confirmed personal cards, so they
    are reported separately and preserved by the ETL. This check only blocks a
    missing personal card or a superseded personal card. It never rewrites a
    source plan.
    """

    expected = tuple(sorted(set(expected_prices)))
    managed_by_plan = {
        int(row.get("plan_id") or 0): row
        for row in snapshot.get("realyu_managed_plans", [])
        if isinstance(row, dict)
    }
    observed_by_price: dict[Decimal, list[dict[str, Any]]] = {}
    team_by_price: dict[Decimal, list[dict[str, Any]]] = {}
    saleable_rows: list[dict[str, Any]] = []
    team_rows: list[dict[str, Any]] = []
    for raw in snapshot.get("subscription_plans", []):
        currency = str(raw.get("currency") or "CNY").strip().upper()
        for_sale = raw.get("for_sale", False)
        if isinstance(for_sale, str):
            for_sale = for_sale.strip().lower() in {"1", "true", "yes", "on"}
        if currency != "CNY" or not bool(for_sale):
            continue
        amount = _price_decimal(raw.get("price", raw.get("price_amount")))
        if amount is None:
            continue
        plan_id = int(raw.get("id") or 0)
        managed = managed_by_plan.get(plan_id, {})
        funding_scope = str(managed.get("funding_scope") or "personal").strip().lower()
        seat_limit = int(managed.get("seat_limit") or 0)
        is_team = funding_scope == "team" or seat_limit > 0
        item = {
            "id": plan_id,
            "name": str(raw.get("name") or raw.get("title") or ""),
            "price_cny": format(amount, "f"),
            "funding_scope": "team" if is_team else "personal",
            "seat_limit": seat_limit,
        }
        if is_team:
            team_by_price.setdefault(amount, []).append(item)
            team_rows.append(item)
        else:
            observed_by_price.setdefault(amount, []).append(item)
            saleable_rows.append(item)

    observed = tuple(sorted(observed_by_price))
    missing = tuple(price for price in expected if price not in observed_by_price)
    stale = tuple(price for price in LEGACY_PACKAGE_PRICES_CNY if price in observed_by_price)

    def render(values: tuple[Decimal, ...]) -> list[str]:
        return [format(value.quantize(Decimal("0.01")), "f") for value in values]

    return {
        "passed": not missing and not stale,
        "expected_prices_cny": render(expected),
        "observed_saleable_prices_cny": render(observed),
        "missing_prices_cny": render(missing),
        "superseded_prices_cny": render(stale),
        "saleable_plan_count": len(saleable_rows),
        "team_plan_count": len(team_rows),
        "team_prices_cny": render(tuple(sorted(team_by_price))),
        "team_plans_preserved": True,
        "plans_by_price": {
            format(price.quantize(Decimal("0.01")), "f"): observed_by_price[price]
            for price in observed
        },
        "team_plans_by_price": {
            format(price.quantize(Decimal("0.01")), "f"): team_by_price[price]
            for price in sorted(team_by_price)
        },
    }

def build_default_sidebar_config(role: int) -> str:
    """Match `generateDefaultSidebarConfigForRole` in `model/user.go`."""
    cfg: dict[str, Any] = {
        "chat": {"enabled": True, "playground": True, "chat": True},
        "console": {
            "enabled": True,
            "detail": True,
            "token": True,
            "log": True,
            "midjourney": True,
            "task": True,
        },
        "personal": {"enabled": True, "topup": True, "personal": True},
    }
    if role == 10:
        cfg["admin"] = {
            "enabled": True,
            "channel": True,
            "models": True,
            "redemption": True,
            "user": True,
            "setting": False,
        }
    elif role >= 100:
        cfg["admin"] = {
            "enabled": True,
            "channel": True,
            "models": True,
            "redemption": True,
            "user": True,
            "setting": True,
        }
    return json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))


def maybe_reencrypt_team_invite(
    team_id: int,
    code_encrypted: str,
    expected_hash: str,
    sub2api_totp_hex_key: str,
    newapi_crypto_secret: str,
) -> str:
    """Optionally decrypt Sub2API AES-256-GCM invite code and re-encrypt for NewAPI."""
    if not code_encrypted or not sub2api_totp_hex_key or not newapi_crypto_secret:
        return ""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore
    except Exception:
        return ""
    try:
        s2a_key = bytes.fromhex(sub2api_totp_hex_key.strip())
        if len(s2a_key) != 32:
            return ""
        raw = base64.b64decode(code_encrypted)
        if len(raw) <= 12:
            return ""
        plain = AESGCM(s2a_key).decrypt(raw[:12], raw[12:], None).decode("utf-8")
        prefix = f"realyu-team-invite:{team_id}:"
        if not plain.startswith(prefix):
            return ""
        code = plain[len(prefix) :]
        if len(code) != 64 or hashlib.sha256(code.encode("utf-8")).hexdigest() != expected_hash:
            return ""
        target_key = hashlib.sha256(newapi_crypto_secret.encode("utf-8")).digest()
        nonce = os.urandom(12)
        aad = f"workspace_team:{team_id}".encode("utf-8")
        sealed = nonce + AESGCM(target_key).encrypt(nonce, code.encode("utf-8"), aad)
        return base64.b64encode(sealed).decode("ascii")
    except Exception:
        return ""


def maybe_decrypt_sub2api_totp(ciphertext: str, sub2api_totp_hex_key: str) -> str:
    """Decrypt Sub2API AES-256-GCM TOTP secret into Base32 plaintext for NewAPI `two_fas`."""
    if not ciphertext or not sub2api_totp_hex_key:
        return ""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore

        key = bytes.fromhex(sub2api_totp_hex_key.strip())
        if len(key) != 32:
            return ""
        raw = base64.b64decode(ciphertext)
        if len(raw) <= 12:
            return ""
        return AESGCM(key).decrypt(raw[:12], raw[12:], None).decode("utf-8").strip()
    except Exception:
        return ""


def resolve_canonical_group_for_gid(gid: int | None, groups_by_id: dict[int, dict[str, Any]], pricing_site: str = "main") -> str:
    """Map Sub2API group_id / pricing_site onto NewAPI's 4 canonical groups."""
    if gid is not None and gid in groups_by_id:
        grp = groups_by_id[gid]
        name = str(grp.get("name") or "")
        site = str(grp.get("pricing_site") or pricing_site or "main").lower()
        rate = float(grp.get("rate_multiplier") or (0.2 if site == "iplk" else 0.125))
        if gid == 178 or abs(rate - 0.1) < 1e-6:
            return "core"
        if gid == 76 or "Picture" in name or abs(rate - 0.14) < 1e-6:
            return "picture"
        if site == "iplk" or "IPLK" in name.upper() or (58 <= gid <= 70) or abs(rate - 0.2) < 1e-6:
            return "iplk"
        return "default"
    return "iplk" if str(pricing_site or "").lower() == "iplk" else "default"


def transform_sub2api_to_newapi(
    snapshot: dict[str, Any],
    *,
    preserve_payment_gateways: bool = False,
    sub2api_totp_key: str = "",
    newapi_crypto_secret: str = "",
) -> dict[str, Any]:
    """Pure deterministic ETL transformer from Sub2API snapshot dict to NewAPI table rows."""
    meta_rows = snapshot.get("meta") or []
    server_unix = int((meta_rows[0].get("server_unix") if meta_rows else 0) or dt.datetime.now(dt.timezone.utc).timestamp())
    # Keep the price-card check beside the transformed bundle so cutover tooling
    # can fail closed before writing rows.  The helper is deliberately read-only
    # and does not alter source plan amounts.
    subscription_price_reconciliation = reconcile_subscription_price_catalog(snapshot)
    affiliate_policy_reconciliation = reconcile_affiliate_policy(snapshot)

    groups_by_id: dict[int, dict[str, Any]] = {int(g["id"]): g for g in snapshot.get("groups", [])}
    native_team_map: dict[int, int] = {
        int(r["user_id"]): int(r["team_id"]) for r in snapshot.get("realyu_native_teams", [])
    }
    synthetic_team_uids = synthetic_team_principal_ids(snapshot)
    source_team_by_id = {
        int(row.get("id") or 0): row
        for row in snapshot.get("realyu_teams", [])
        if isinstance(row, dict)
    }
    synthetic_team_principal_map = [
        {
            "technical_user_id": uid,
            "team_id": native_team_map[uid],
            "owner_user_id": int(source_team_by_id.get(native_team_map[uid], {}).get("owner_user_id") or 0),
            "reason": "workspace_technical_principal_excluded_from_login_users",
        }
        for uid in sorted(synthetic_team_uids)
        if uid in native_team_map
    ]
    legacy_identities: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("realyu_legacy_identities", [])
    }
    affiliates_by_uid: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("user_affiliates", [])
    }
    # Synthetic team principals are deliberately excluded from the target
    # users table. Keep every inviter reassignment as a migration audit row so
    # clearing the technical principal never destroys the source attribution.
    synthetic_inviter_remaps: list[dict[str, Any]] = []
    affiliate_ledger_skips: list[dict[str, Any]] = []
    affiliate_operation_id_remaps: list[dict[str, Any]] = []
    user_allowed_group_skips: list[dict[str, Any]] = []
    user_platform_quota_skips: list[dict[str, Any]] = []
    personal_access_by_uid: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("realyu_personal_access", [])
    }
    allowed_groups_by_uid: dict[int, set[int]] = {}
    for ag in snapshot.get("user_allowed_groups", []):
        allowed_groups_by_uid.setdefault(int(ag["user_id"]), set()).add(int(ag["group_id"]))
    allowed_group_names_by_uid: dict[int, set[str]] = {}
    for uid, gids in allowed_groups_by_uid.items():
        pricing_site = str(next((u.get("pricing_site") for u in snapshot.get("users", []) if int(u["id"]) == uid), "main") or "main")
        allowed_group_names_by_uid[uid] = {
            resolve_canonical_group_for_gid(gid, groups_by_id, pricing_site) for gid in gids
        }

    actor_usage_by_uid: dict[int, dict[str, Any]] = {
        int(r["actor_user_id"]): r for r in snapshot.get("usage_by_actor_key_scope", [])
    }
    key_usage_by_kid: dict[int, dict[str, Any]] = {
        int(r["api_key_id"]): r for r in snapshot.get("usage_by_api_key", [])
    }

    # Extract OAuth bindings by user_id from auth_identities
    oauth_by_uid: dict[int, dict[str, str]] = {}
    for ai in snapshot.get("auth_identities", []):
        uid = int(ai.get("user_id") or 0)
        ptype = str(ai.get("provider_type") or ai.get("provider_key") or "").strip().lower()
        subj = str(ai.get("provider_subject") or "").strip()
        if not uid or not subj or ptype in ("", "email", "password", "local"):
            continue
        bucket = oauth_by_uid.setdefault(uid, {})
        if "github" in ptype:
            bucket["github_id"] = subj[:64]
        elif "linuxdo" in ptype or "linux_do" in ptype:
            bucket["linux_do_id"] = subj[:64]
        elif "discord" in ptype:
            bucket["discord_id"] = subj[:64]
        elif "wechat" in ptype:
            bucket["wechat_id"] = subj[:64]
        elif "telegram" in ptype:
            bucket["telegram_id"] = subj[:64]
        elif "google" in ptype or "oidc" in ptype:
            bucket["oidc_id"] = subj[:64]

    # Identify users who have subscriptions or team memberships so billing_preference="subscription_first"
    users_with_subs_or_teams: set[int] = set()
    for s in snapshot.get("realyu_subscription_projection", []):
        if s.get("user_id"):
            users_with_subs_or_teams.add(int(s["user_id"]))
    for m in snapshot.get("realyu_team_members", []):
        if m.get("status") != "removed" and m.get("user_id"):
            users_with_subs_or_teams.add(int(m["user_id"]))

    # ------------------------------------------------------------------
    # 1. System Options (`options`)
    # ------------------------------------------------------------------
    options_map: dict[str, str] = {}
    if snapshot.get("accounts") or snapshot.get("channel_model_pricing"):
        upstream_plan = s2a_upstreams.convert_sub2api_snapshot(snapshot, redact=False, price_card_channel_id=1)
        options_map["GroupRatio"] = json.dumps(upstream_plan["group_options"]["GroupRatio"], ensure_ascii=False)
        options_map["GroupGroupRatio"] = json.dumps(upstream_plan["group_options"]["GroupGroupRatio"], ensure_ascii=False)
        options_map["UserUsableGroups"] = json.dumps(upstream_plan["group_options"]["UserUsableGroups"], ensure_ascii=False)
        options_map["AutoGroups"] = json.dumps(upstream_plan["group_options"]["AutoGroups"], ensure_ascii=False)
        for k, v in upstream_plan["currency_options"].items():
            options_map[k] = str(v)
        for k, v in upstream_plan.get("global_model_options", {}).items():
            options_map[k] = str(v)
        for k, v in upstream_plan.get("request_policy", {}).items():
            options_map[k] = str(v)
        options_map["ModelPrice"] = json.dumps(upstream_plan["pricing"]["model_price"], ensure_ascii=False)
        options_map["billing_setting.plugin_billing_expr"] = json.dumps(
            upstream_plan["pricing"]["plugin_billing_expr"], ensure_ascii=False
        )
        options_map["billing_setting.billing_expr"] = json.dumps(
            upstream_plan["pricing"]["billing_expr"], ensure_ascii=False
        )
        options_map["billing_setting.billing_mode"] = json.dumps(
            upstream_plan["pricing"]["billing_mode"], ensure_ascii=False
        )
    else:
        options_map.update({
            "general_setting.quota_display_type": "CNY",
            "USDExchangeRate": DEFAULT_USD_TO_CNY,
            "Price": DEFAULT_USD_TO_CNY,
        })

    options_map["QuotaPerUnit"] = str(QUOTA_PER_UNIT)
    options_map["QuotaForNewUser"] = "0"
    options_map["PasswordLoginEnabled"] = "true"
    options_map["RegisterEnabled"] = "true"

    s2a_settings = {str(s["key"]): str(s.get("value") or "") for s in snapshot.get("settings", [])}
    if s2a_settings.get("site_name"):
        options_map["SystemName"] = s2a_settings["site_name"]
    if s2a_settings.get("site_logo"):
        options_map["Logo"] = s2a_settings["site_logo"]
    # Preserve the reviewed affiliate policy when the Sub2API settings export
    # includes it. Missing settings keep the candidate fail-closed default and
    # must be resolved during the live reconciliation gate.
    if "affiliate_enabled" in s2a_settings:
        options_map["affiliate_setting.enabled"] = s2a_settings["affiliate_enabled"]
    if "affiliate_rebate_rate" in s2a_settings:
        options_map["affiliate_setting.rebate_rate_percent"] = s2a_settings["affiliate_rebate_rate"]
    if "affiliate_rebate_freeze_hours" in s2a_settings:
        options_map["affiliate_setting.freeze_hours"] = s2a_settings["affiliate_rebate_freeze_hours"]

    # Preserve high-impact public switches from the DC9 site. These names are
    # intentionally limited to non-secret settings with a direct NewAPI
    # equivalent. Payment credentials and notification/OAuth secrets remain
    # excluded and must be injected separately by the deployment operator.
    direct_public_setting_map = {
        "registration_enabled": "RegisterEnabled",
        "realyu_username_registration_enabled": "PasswordRegisterEnabled",
        "email_verify_enabled": "EmailVerificationEnabled",
        "frontend_url": "ServerAddress",
        "MIN_RECHARGE_AMOUNT": "MinTopUp",
    }
    for source_key, target_key in direct_public_setting_map.items():
        if source_key in s2a_settings and str(s2a_settings[source_key]).strip() != "":
            options_map[target_key] = s2a_settings[source_key]

    # RealYu's password registration contract collects a contact email but
    # does not block account creation on email delivery. Keep the DC9 source
    # value in the audit snapshot while explicitly disabling the legacy code
    # gate in the runtime options imported to New API.
    options_map["EmailVerificationEnabled"] = "false"

    # NewAPI's wallet page consumes PayMethods. Keep only methods that the
    # source explicitly exposed, preserving the source minimum recharge amount
    # while leaving gateway credentials disabled until secret injection.
    source_payment_enabled = parse_bool(s2a_settings.get("payment_enabled"), default=False)
    enabled_payment_types = {
        item.strip().lower()
        for item in str(s2a_settings.get("ENABLED_PAYMENT_TYPES") or "").split(",")
        if item.strip()
    }
    payment_methods: list[dict[str, str]] = []
    payment_method_defs = {
        "wxpay": {"name": "微信", "icon": "SiWechat", "source_enabled": "payment_visible_method_wxpay_enabled"},
        "alipay": {"name": "支付宝", "icon": "SiAlipay", "source_enabled": "payment_visible_method_alipay_enabled"},
    }
    for method_type, definition in payment_method_defs.items():
        if not source_payment_enabled or method_type not in enabled_payment_types:
            continue
        if not parse_bool(s2a_settings.get(definition["source_enabled"]), default=False):
            continue
        payment_methods.append({
            "name": definition["name"],
            "icon": definition["icon"],
            "type": method_type,
            "min_topup": str(s2a_settings.get("MIN_RECHARGE_AMOUNT") or "1"),
        })
    if "payment_enabled" in s2a_settings or "ENABLED_PAYMENT_TYPES" in s2a_settings:
        options_map["PayMethods"] = json.dumps(payment_methods, ensure_ascii=False)

    # There is no native NewAPI gate for these legacy public switches yet.
    # Persist a namespaced compatibility option so the runtime/UI adapter can
    # consume the exact DC9 value without losing it during ETL.
    for source_key in (
        "payment_enabled", "payment_visible_method_wxpay_enabled", "payment_visible_method_alipay_enabled",
        "payment_visible_method_wxpay_source", "payment_visible_method_alipay_source",
        "subscription_enabled", "purchase_subscription_enabled", "model_plaza_enabled",
        "model_plaza_require_auth", "model_plaza_description", "plugin_management_enabled",
        "realyu_signup_personal_group_id", "realyu_iplk_signup_personal_group_id", "BALANCE_PAYMENT_DISABLED",
        "ENABLED_PAYMENT_TYPES", "MIN_RECHARGE_AMOUNT",
    ):
        if source_key in s2a_settings:
            options_map[f"realyu_source.{source_key}"] = s2a_settings[source_key]

    # Convert active Sub2API announcements into NewAPI
    # `console_setting.announcements`. NewAPI validates the visible content at
    # 500 characters, while historical Sub2API posts can be much longer. Keep a
    # validator-safe preview and retain the complete source text in an extension
    # field so the dashboard can render the original post after migration.
    announcement_types = {"default", "ongoing", "success", "warning", "error"}
    newapi_announcements: list[dict[str, Any]] = []
    for ann in sorted(snapshot.get("announcements", []), key=lambda a: int(a["id"]), reverse=True):
        if str(ann.get("status") or "").lower() != "active":
            continue
        source_id = int(ann.get("id") or 0)
        title = str(ann.get("title") or "").strip()
        content_full = str(ann.get("content") or "").strip()
        if not content_full:
            continue
        content = content_full
        if len(content) > 495:
            content = content[:492] + "..."
        pub_ts = parse_unix_ts(ann.get("starts_at") or ann.get("created_at"), default=server_unix)
        pub_iso = dt.datetime.fromtimestamp(pub_ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        source_type = str(ann.get("type") or "").strip().lower()
        item: dict[str, Any] = {
            # Keep the historical primary key so notification read state and
            # audit tooling remain stable across the migration.
            "id": source_id,
            "title": title[:100],
            "content": content,
            "publishDate": pub_iso,
            "type": source_type if source_type in announcement_types else "default",
        }
        if title:
            # `extra` is the native NewAPI note field and is kept for existing
            # clients. The dedicated `title` field is used by the new dashboard.
            item["extra"] = title[:100]
        if content != content_full:
            item["legacyContent"] = content_full
        for source_key, target_key in (
            ("starts_at", "legacyStartsAt"),
            ("ends_at", "endsAt"),
        ):
            raw_value = ann.get(source_key)
            if raw_value in (None, ""):
                continue
            timestamp = parse_unix_ts(raw_value, default=0)
            if timestamp <= 0:
                continue
            item[target_key] = dt.datetime.fromtimestamp(
                timestamp, tz=dt.timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%SZ")
        notify_mode = str(ann.get("notify_mode") or "").strip()
        if notify_mode:
            item["legacyNotifyMode"] = notify_mode[:32]
        if ann.get("status"):
            item["legacyStatus"] = str(ann.get("status"))[:32]
        newapi_announcements.append(item)
    if newapi_announcements:
        options_map["console_setting.announcements"] = json.dumps(newapi_announcements, ensure_ascii=False)
        options_map["console_setting.announcements_enabled"] = "true"

    if not preserve_payment_gateways:
        for pk in PAYMENT_GATEWAY_OPTION_KEYS:
            options_map[pk] = ""

    # ------------------------------------------------------------------
    # 2. Users & 2FA (`users`, `two_fas`)
    # ------------------------------------------------------------------
    # Process active users first so they always win clean usernames/aff_codes/emails over deleted users
    raw_real_users = [
        u for u in snapshot.get("users", []) if int(u["id"]) not in synthetic_team_uids
    ]
    ordered_users = sorted(
        raw_real_users,
        key=lambda u: (1 if u.get("deleted_at") is not None else 0, int(u["id"])),
    )

    used_usernames_exact: set[str] = set()
    used_aff_codes: set[str] = set()
    used_emails_lower: set[str] = set()

    # Pre-reserve all explicit aff_codes from active users first
    for u in ordered_users:
        uid = int(u["id"])
        aff = affiliates_by_uid.get(uid)
        if aff and aff.get("aff_code"):
            code = str(aff["aff_code"]).strip()[:32]
            if code and code not in used_aff_codes:
                used_aff_codes.add(code)

    migrated_users: list[dict[str, Any]] = []
    migrated_two_fas: list[dict[str, Any]] = []

    for u in ordered_users:
        uid = int(u["id"])
        is_deleted = u.get("deleted_at") is not None
        deleted_at_sql = format_sql_timestamp(u.get("deleted_at")) if is_deleted else None

        leg = legacy_identities.get(uid)
        leg_login = str(leg["login_name"]).strip() if leg and leg.get("login_name") else ""
        raw_uname = str(u.get("username") or "").strip()
        raw_email = str(u.get("email") or "").strip()

        # Email normalization & synthetic placeholder scrubbing
        clean_email = raw_email.lower()
        if any(clean_email.endswith(dom) for dom in SYNTHETIC_NON_LOGIN_EMAIL_DOMAINS):
            clean_email = ""
        elif is_deleted and clean_email.endswith(".invalid"):
            clean_email = ""
        if clean_email:
            if clean_email in used_emails_lower:
                if is_deleted:
                    clean_email = ""
                else:
                    raise ValueError(f"Duplicate active email detected on user #{uid}")
            else:
                used_emails_lower.add(clean_email)

        # Username & display_name resolution
        if leg_login:
            base_username = leg_login[:64]
            display_name = (raw_uname or leg_login)[:100]
        elif raw_uname:
            base_username = raw_uname[:64]
            display_name = raw_uname[:100]
        elif raw_email:
            local_part = raw_email.split("@", 1)[0].strip() or f"user_{uid}"
            base_username = local_part[:64]
            display_name = local_part[:100]
        else:
            base_username = f"user_{uid}"
            display_name = f"User #{uid}"

        candidate_username = base_username
        if candidate_username in used_usernames_exact:
            suffix = f"_del_{uid}" if is_deleted else f"_{uid}"
            candidate_username = base_username[: max(1, 64 - len(suffix))] + suffix
        used_usernames_exact.add(candidate_username)

        # Role mapping: Sub2API 'admin' -> NewAPI RoleRootUser (100), 'operator' -> RoleAdminUser (10), 'user' -> RoleCommonUser (1)
        s2a_role = str(u.get("role") or "user").strip().lower()
        if s2a_role == "admin":
            role = 100
        elif s2a_role == "operator":
            role = 10
        else:
            role = 1

        status = 1 if str(u.get("status") or "").strip().lower() == "active" else 2
        quota = usd_to_quota(u.get("balance") or 0)

        usage_row = actor_usage_by_uid.get(uid)
        used_quota = usd_to_quota(usage_row["total_actual_cost_usd"]) if usage_row else 0
        request_count = int(usage_row["request_count"]) if usage_row else 0

        # Canonical group resolution
        pa = personal_access_by_uid.get(uid)
        funding_gid = int(pa["funding_group_id"]) if pa and pa.get("funding_group_id") is not None else None
        allowed_gids = allowed_groups_by_uid.get(uid, set())
        pricing_site = str(u.get("pricing_site") or "main").strip().lower()
        if funding_gid == 178 or 178 in allowed_gids:
            user_group = "core"
        elif pricing_site == "iplk":
            user_group = "iplk"
        elif funding_gid == 76:
            user_group = "picture"
        else:
            user_group = resolve_canonical_group_for_gid(funding_gid, groups_by_id, pricing_site)

        # Affiliate fields
        aff = affiliates_by_uid.get(uid)
        aff_code = ""
        if aff and aff.get("aff_code"):
            cand_aff = str(aff["aff_code"]).strip()[:32]
            if cand_aff:
                aff_code = cand_aff
        if not aff_code:
            fallback_aff = f"ry{uid:06d}"
            while fallback_aff in used_aff_codes:
                fallback_aff = f"ry{uid}_{len(used_aff_codes)}"[:32]
            aff_code = fallback_aff
            used_aff_codes.add(aff_code)

        inviter_id = int(aff["inviter_id"]) if (aff and aff.get("inviter_id") is not None) else 0
        if inviter_id in synthetic_team_uids:
            synthetic_inviter_remaps.append({
                "invitee_user_id": uid,
                "legacy_inviter_id": inviter_id,
                "replacement_inviter_id": 0,
                "reason": "synthetic_team_principal",
            })
            inviter_id = 0
        aff_count = int(aff.get("aff_count") or 0) if aff else 0
        aff_quota = usd_to_quota(aff.get("aff_quota") or 0) if aff else 0
        aff_frozen = usd_to_quota(aff.get("aff_frozen_quota") or aff.get("aff_frozen") or 0) if aff else 0
        aff_history = usd_to_quota(aff.get("aff_history_quota") or 0) if aff else 0
        aff_rebate_rate = None
        if aff and aff.get("aff_rebate_rate_percent") not in (None, ""):
            try:
                parsed_rebate_rate = float(aff.get("aff_rebate_rate_percent"))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid affiliate rebate rate for user #{uid}") from exc
            if not math.isfinite(parsed_rebate_rate) or parsed_rebate_rate < 0 or parsed_rebate_rate > 100:
                raise ValueError(f"affiliate rebate rate out of range for user #{uid}")
            aff_rebate_rate = parsed_rebate_rate

        # OAuth bindings
        ob = oauth_by_uid.get(uid, {})
        wechat_val = str(u.get("wechat") or "").strip()[:64] or ob.get("wechat_id", "")

        # User setting JSON
        setting_obj: dict[str, Any] = {
            "sidebar_modules": build_default_sidebar_config(role),
        }
        if uid in users_with_subs_or_teams:
            setting_obj["billing_preference"] = "subscription_first"
        balance_notify_enabled = parse_bool(u.get("balance_notify_enabled"), default=True)
        balance_notify_threshold = quota_or_none(u.get("balance_notify_threshold")) or 0
        balance_notify_threshold_type = str(u.get("balance_notify_threshold_type") or "fixed").strip().lower()[:16] or "fixed"
        balance_notify_extra_emails = u.get("balance_notify_extra_emails")
        if isinstance(balance_notify_extra_emails, (list, dict)):
            balance_notify_extra_emails = json.dumps(balance_notify_extra_emails, ensure_ascii=False, separators=(",", ":"))
        else:
            balance_notify_extra_emails = str(balance_notify_extra_emails or "[]").strip() or "[]"
        if balance_notify_enabled:
            setting_obj["notify_type"] = "email"
            if u.get("balance_notify_threshold") is not None:
                setting_obj["quota_warning_threshold"] = balance_notify_threshold

        created_at = parse_unix_ts(u.get("created_at"), default=server_unix)
        last_login_at = parse_unix_ts(u.get("last_login_at"), default=0)
        last_active_at = parse_unix_ts(u.get("last_active_at"), default=last_login_at)
        remark = str(u.get("notes") or "").strip()[:255]
        registration_site = str(u.get("registration_site") or "").strip()
        if len(registration_site) > 253:
            raise ValueError(f"registration_site too long for user #{uid}")
        pricing_site = str(u.get("pricing_site") or "main").strip().lower() or "main"
        if len(pricing_site) > 32:
            raise ValueError(f"pricing_site too long for user #{uid}")
        allowed_group_names = sorted(allowed_group_names_by_uid.get(uid, set()))
        signup_source = str(u.get("signup_source") or "email").strip()[:32] or "email"
        concurrency = int(u.get("concurrency") or 5)
        if concurrency < 0:
            concurrency = 0
        rpm_limit = max(0, int(u.get("rpm_limit") or 0))

        migrated_users.append({
            "id": uid,
            "username": candidate_username,
            "password": str(u.get("password_hash") or ""),
            "display_name": display_name,
            "pricing_site": pricing_site,
            "registration_site": registration_site,
            "role": role,
            "status": status,
            "email": clean_email,
            "github_id": ob.get("github_id", ""),
            "discord_id": ob.get("discord_id", ""),
            "oidc_id": ob.get("oidc_id", ""),
            "wechat_id": wechat_val,
            "telegram_id": ob.get("telegram_id", ""),
            "linux_do_id": ob.get("linux_do_id", ""),
            "quota": quota,
            "frozen_balance": usd_to_quota(u.get("frozen_balance") or 0),
            "used_quota": used_quota,
            "request_count": request_count,
            "group": user_group,
            "signup_source": signup_source,
            "concurrency": concurrency,
            "last_active_at": last_active_at,
            "restrict_public_groups": parse_bool(u.get("restrict_public_groups"), default=False),
            "allowed_groups": json.dumps(allowed_group_names, ensure_ascii=False, separators=(",", ":")),
            "balance_notify_enabled": balance_notify_enabled,
            "balance_notify_threshold_type": balance_notify_threshold_type,
            "balance_notify_threshold": balance_notify_threshold,
            "balance_notify_extra_emails": balance_notify_extra_emails,
            "total_recharged": usd_to_quota(u.get("total_recharged") or 0),
            "rpm_limit": rpm_limit,
            "aff_code": aff_code,
            "aff_count": aff_count,
            "aff_quota": aff_quota,
            "aff_frozen_quota": aff_frozen,
            "aff_history": aff_history,
            "aff_rebate_rate_percent": aff_rebate_rate,
            "inviter_id": inviter_id,
            "setting": json.dumps(setting_obj, ensure_ascii=False, separators=(",", ":")),
            "remark": remark,
            "stripe_customer": "",
            "created_at": created_at,
            "last_login_at": last_login_at,
            "auth_version": 1,
            "deleted_at": deleted_at_sql,
        })

        if u.get("totp_enabled") and u.get("totp_secret_encrypted"):
            plain_totp = maybe_decrypt_sub2api_totp(str(u["totp_secret_encrypted"]), sub2api_totp_key)
            if plain_totp:
                enabled_ts = format_sql_timestamp(u.get("totp_enabled_at") or u.get("updated_at")) or "2026-12-18 00:00:00"
                migrated_two_fas.append({
                    "user_id": uid,
                    "secret": plain_totp,
                    "is_enabled": True,
                    "failed_attempts": 0,
                    "created_at": enabled_ts,
                    "updated_at": enabled_ts,
                })

    migrated_users.sort(key=lambda r: int(r["id"]))
    users_by_id = {int(u["id"]): u for u in migrated_users}

    # Preserve exact source allowlist rows alongside the canonical JSON cache
    # field. Rows for synthetic team principals are excluded with the user.
    migrated_allowed_groups: list[dict[str, Any]] = []
    for row in sorted(snapshot.get("user_allowed_groups", []), key=lambda x: (int(x.get("user_id") or 0), int(x.get("group_id") or 0))):
        uid = int(row.get("user_id") or 0)
        gid = int(row.get("group_id") or 0)
        if uid not in users_by_id:
            user_allowed_group_skips.append({
                "user_id": uid,
                "group_id": gid,
                "reason": "excluded_user",
            })
            continue
        if gid <= 0:
            user_allowed_group_skips.append({
                "user_id": uid,
                "group_id": gid,
                "reason": "invalid_group_id",
            })
            continue
        user = next((u for u in snapshot.get("users", []) if int(u.get("id") or 0) == uid), {})
        group_name = resolve_canonical_group_for_gid(gid, groups_by_id, str(user.get("pricing_site") or "main"))
        migrated_allowed_groups.append({"user_id": uid, "group_id": gid, "group_name": group_name})

    # Per-platform windows are retained in quota units. NULL limits continue to
    # mean unlimited, which is distinct from an explicit zero limit.
    migrated_platform_quotas: list[dict[str, Any]] = []
    for row in sorted(snapshot.get("user_platform_quotas", []), key=lambda x: (int(x.get("user_id") or 0), str(x.get("platform") or ""))):
        uid = int(row.get("user_id") or 0)
        platform = str(row.get("platform") or "").strip()[:64]
        if uid not in users_by_id:
            user_platform_quota_skips.append({
                "user_id": uid,
                "platform": platform,
                "reason": "excluded_user",
            })
            continue
        if not platform:
            user_platform_quota_skips.append({
                "user_id": uid,
                "platform": platform,
                "reason": "invalid_platform",
            })
            continue
        migrated_platform_quotas.append({
            "user_id": uid,
            "platform": platform,
            "daily_limit": quota_or_none(row.get("daily_limit_usd", row.get("daily_limit"))),
            "weekly_limit": quota_or_none(row.get("weekly_limit_usd", row.get("weekly_limit"))),
            "monthly_limit": quota_or_none(row.get("monthly_limit_usd", row.get("monthly_limit"))),
            "daily_usage": usd_to_quota(row.get("daily_usage_usd", row.get("daily_usage")) or 0),
            "weekly_usage": usd_to_quota(row.get("weekly_usage_usd", row.get("weekly_usage")) or 0),
            "monthly_usage": usd_to_quota(row.get("monthly_usage_usd", row.get("monthly_usage")) or 0),
            "daily_window_start": parse_unix_ts(row.get("daily_window_start"), default=0),
            "weekly_window_start": parse_unix_ts(row.get("weekly_window_start"), default=0),
            "monthly_window_start": parse_unix_ts(row.get("monthly_window_start"), default=0),
            "deleted_at": format_sql_timestamp(row.get("deleted_at")),
        })

    # Preserve the old per-order invitation ledger when the source snapshot
    # includes it.  Historical snapshots that only contain user_affiliates
    # still retain their summary fields above, while a missing ledger is
    # reported by reconciliation instead of being synthesized as fake orders.
    raw_affiliate_ledger = snapshot.get("user_affiliate_ledger")
    if raw_affiliate_ledger is None:
        raw_affiliate_ledger = snapshot.get("affiliate_ledger", [])
    migrated_affiliate_ledger: list[dict[str, Any]] = []
    used_affiliate_operation_ids: set[str] = set()
    for row in sorted(raw_affiliate_ledger or [], key=lambda x: int(x.get("id") or 0)):
        ledger_id = int(row.get("id") or 0)
        uid = int(row.get("user_id") or 0)
        if uid <= 0 or uid not in users_by_id:
            affiliate_ledger_skips.append({
                "ledger_id": ledger_id,
                "source_user_id": uid,
                "reason": "excluded_user",
            })
            continue
        action = str(row.get("action") or "accrue").strip().lower()[:32]
        amount_source = row.get("amount_quota")
        if amount_source is None:
            amount_source = row.get("amount") or 0
            amount_quota = usd_to_quota(amount_source)
        else:
            amount_quota = int(amount_source or 0)
        if amount_quota == 0:
            affiliate_ledger_skips.append({
                "ledger_id": ledger_id,
                "source_user_id": uid,
                "reason": "zero_amount",
            })
            continue
        op_raw = str(row.get("operation_id") or "").strip()
        if op_raw:
            operation_id = op_raw[:128]
        else:
            operation_id = ""
        if operation_id and operation_id in used_affiliate_operation_ids:
            original_operation_id = operation_id
            operation_id = f"{operation_id[:110]}-{ledger_id}"[:128]
            affiliate_operation_id_remaps.append({
                "ledger_id": ledger_id,
                "original_operation_id": original_operation_id,
                "replacement_operation_id": operation_id,
                "reason": "duplicate_operation_id",
            })
        if operation_id:
            used_affiliate_operation_ids.add(operation_id)
        def quota_snapshot(*keys: str) -> int:
            for key in keys:
                if row.get(key) is not None:
                    return int(row.get(key) or 0) if key.endswith("_quota") else usd_to_quota(row.get(key) or 0)
            return 0
        migrated_affiliate_ledger.append({
            "id": ledger_id,
            "user_id": uid,
            "source_user_id": int(row.get("source_user_id") or 0),
            "source_order_id": int(row.get("source_order_id") or 0),
            "source_order_type": str(row.get("source_order_type") or row.get("order_type") or "")[:32],
            "trade_no": str(row.get("trade_no") or row.get("out_trade_no") or "")[:255],
            "action": action,
            "amount": amount_quota,
            "payment_amount": float(row.get("payment_amount") if row.get("payment_amount") is not None else (row.get("pay_amount") or 0)),
            "payment_currency": str(row.get("payment_currency") or row.get("currency") or "CNY")[:8].upper(),
            "rebate_rate_percent": float(row.get("rebate_rate_percent") if row.get("rebate_rate_percent") is not None else (row.get("rebate_rate") or 0)),
            "frozen_until": parse_unix_ts(row.get("frozen_until"), default=0) if row.get("frozen_until") else 0,
            "operation_id": operation_id or None,
            "balance_after": quota_snapshot("balance_after_quota", "balance_after"),
            "aff_quota_after": quota_snapshot("aff_quota_after_quota", "aff_quota_after"),
            "aff_frozen_quota_after": quota_snapshot("aff_frozen_quota_after_quota", "aff_frozen_quota_after"),
            "aff_history_quota_after": quota_snapshot("aff_history_quota_after_quota", "aff_history_quota_after"),
            "created_at": parse_unix_ts(row.get("created_at"), default=server_unix),
            "updated_at": parse_unix_ts(row.get("updated_at"), default=server_unix),
        })
    migrated_affiliate_ledger.sort(key=lambda r: int(r["id"]))

    # ------------------------------------------------------------------
    # 3. Subscription Plans (`subscription_plans`)
    # ------------------------------------------------------------------
    managed_plans_by_id = {int(m["plan_id"]): m for m in snapshot.get("realyu_managed_plans", [])}
    migrated_plans: list[dict[str, Any]] = []
    for p in sorted(snapshot.get("subscription_plans", []), key=lambda x: int(x["id"])):
        pid = int(p["id"])
        m = managed_plans_by_id.get(pid, {})
        scope = str(m.get("funding_scope") or "personal").strip().lower()
        price_amount = float(p.get("price") if p.get("price") is not None else (float(m.get("price_cents") or 0) / 100.0))
        validity_days = int(p.get("validity_days") or 28)
        created_ts = parse_unix_ts(p.get("created_at"), default=server_unix)
        updated_ts = parse_unix_ts(p.get("updated_at"), default=created_ts)

        migrated_plans.append({
            "id": pid,
            "title": str(p.get("name") or p.get("title") or f"Plan #{pid}")[:128],
            "subtitle": str(p.get("description") or "")[:255],
            "price_amount": price_amount,
            "currency": str(p.get("currency") or "CNY").upper()[:8],
            "duration_unit": "day",
            "duration_value": max(1, validity_days),
            "custom_seconds": 0,
            "enabled": bool(p.get("for_sale", False)),
            "sort_order": int(p.get("sort_order") or 0),
            "allow_balance_pay": bool(m.get("allow_balance_pay", True)),
            "allow_wallet_overflow": bool(m.get("allow_wallet_overflow", scope == "personal")),
            "stripe_price_id": "",
            "creem_product_id": "",
            "waffo_pancake_product_id": "",
            "max_purchase_per_user": 0,
            "upgrade_group": "",
            "downgrade_group": "",
            "total_amount": int(m.get("total_amount_quota") or 0),
            "funding_scope": scope,
            "seat_limit": int(m.get("seat_limit") or 0),
            "weekly_amount": int(m.get("weekly_amount_quota") or 0),
            "quota_reset_period": "never",
            "quota_reset_custom_seconds": 0,
            "created_at": created_ts,
            "updated_at": updated_ts,
        })

    # Ensure disabled admin-grant plan exists for `workspace_admin` custom subscriptions
    existing_plan_ids = {int(p["id"]) for p in migrated_plans}
    admin_plan_id = ADMIN_GRANT_PLAN_ID
    while admin_plan_id in existing_plan_ids:
        admin_plan_id += 1
    migrated_plans.append({
        "id": admin_plan_id,
        "title": ADMIN_GRANT_PLAN_TITLE,
        "subtitle": "管理员手动配置的月度与周限额订阅",
        "price_amount": 0.0,
        "currency": "USD",
        "duration_unit": "month",
        "duration_value": 1,
        "custom_seconds": 0,
        "enabled": False,
        "sort_order": 9999,
        "allow_balance_pay": False,
        "allow_wallet_overflow": False,
        "stripe_price_id": "",
        "creem_product_id": "",
        "waffo_pancake_product_id": "",
        "max_purchase_per_user": 0,
        "upgrade_group": "",
        "downgrade_group": "",
        "total_amount": 0,
        "funding_scope": "personal",
        "seat_limit": 0,
        "weekly_amount": 0,
        "quota_reset_period": "never",
        "quota_reset_custom_seconds": 0,
        "created_at": server_unix,
        "updated_at": server_unix,
    })

    # Build lookup index to match subscriptions -> plan_id
    plans_by_group_scope: dict[tuple[int, str], int] = {}
    for p in snapshot.get("subscription_plans", []):
        pid = int(p["id"])
        gid = int(p.get("group_id") or 0)
        scope = str(managed_plans_by_id.get(pid, {}).get("funding_scope") or "personal")
        if gid > 0:
            # Prefer for_sale plan when multiple share a group
            if (gid, scope) not in plans_by_group_scope or p.get("for_sale"):
                plans_by_group_scope[(gid, scope)] = pid

    order_plan_by_sub_id: dict[int, int] = {}
    purchase_snaps_by_oid = {int(s["order_id"]): s for s in snapshot.get("realyu_purchase_snapshots", [])}
    for og in snapshot.get("realyu_native_order_groups", []):
        sid = og.get("subscription_id")
        oid = int(og["order_id"])
        ps = purchase_snaps_by_oid.get(oid)
        if sid is not None and ps and ps.get("plan_id"):
            order_plan_by_sub_id[int(sid)] = int(ps["plan_id"])

    # ------------------------------------------------------------------
    # 4. Teams (`workspace_teams`)
    # ------------------------------------------------------------------
    teams_by_id: dict[int, dict[str, Any]] = {}
    native_team_created: dict[int, int] = {
        int(r["team_id"]): parse_unix_ts(r.get("created_at"), default=server_unix)
        for r in snapshot.get("realyu_native_teams", [])
    }
    migrated_teams: list[dict[str, Any]] = []
    seen_team_owners: set[int] = set()
    for t in sorted(snapshot.get("realyu_teams", []), key=lambda x: (1 if int(x.get("closed_at") or 0) > 0 else 0, int(x["id"]))):
        tid = int(t["id"])
        owner_id = int(t["owner_user_id"])
        if owner_id in seen_team_owners:
            # WorkspaceTeam enforces uniqueIndex on owner_user_id; skip closed historical duplicate if any
            if int(t.get("closed_at") or 0) > 0:
                continue
            raise ValueError(f"User #{owner_id} owns multiple active teams")
        seen_team_owners.add(owner_id)
        team_name = str(t.get("name") or "").strip()[:80] or f"Team #{tid}"
        created_ts = native_team_created.get(tid, server_unix)
        rec = {
            "id": tid,
            "owner_user_id": owner_id,
            "name": team_name,
            "seat_limit": int(t.get("seat_limit") or 0),
            "created_at": created_ts,
            "closed_at": int(t.get("closed_at") or 0),
            "_closed_at": int(t.get("closed_at") or 0),
        }
        teams_by_id[tid] = rec
        migrated_teams.append(rec)
    migrated_teams.sort(key=lambda x: int(x["id"]))

    # ------------------------------------------------------------------
    # 5. API Keys (`tokens`), `workspace_personal_keys`, `workspace_members`
    # ------------------------------------------------------------------
    scopes_by_kid: dict[int, dict[str, Any]] = {
        int(s["api_key_id"]): s for s in snapshot.get("realyu_key_scopes", [])
    }
    legacy_keys_by_kid: dict[int, dict[str, Any]] = {
        int(lk["api_key_id"]): lk for lk in snapshot.get("realyu_legacy_keys", [])
    }
    member_status_by_team_user: dict[tuple[int, int], dict[str, Any]] = {
        (int(m["team_id"]), int(m["user_id"])): m for m in snapshot.get("realyu_team_members", [])
    }

    # Order keys so non-deleted keys claim their exact key string first
    ordered_keys = sorted(
        snapshot.get("api_keys", []),
        key=lambda k: (1 if k.get("deleted_at") is not None else 0, int(k["id"])),
    )
    used_token_keys: set[str] = set()
    migrated_tokens: list[dict[str, Any]] = []
    team_token_by_team_user: dict[tuple[int, int], int] = {}

    for k in ordered_keys:
        kid = int(k["id"])
        is_deleted = k.get("deleted_at") is not None
        deleted_at_sql = format_sql_timestamp(k.get("deleted_at")) if is_deleted else None

        raw_key = str(k.get("key") or "")
        body_key = raw_key[3:] if raw_key.startswith("sk-") else raw_key
        if not body_key:
            body_key = f"empty_tombstone_{kid}"
        if body_key in used_token_keys:
            if not is_deleted:
                raise ValueError(f"Duplicate active API key detected at api_keys.id={kid}")
            suffix = f"_del_{kid}"
            body_key = body_key[: max(1, 128 - len(suffix))] + suffix
        if len(body_key) > 128:
            raise ValueError(f"API key body exceeds varchar(128) at api_keys.id={kid} (len={len(body_key)})")
        used_token_keys.add(body_key)

        sc = scopes_by_kid.get(kid)
        raw_uid = int(k["user_id"])
        team_id: int | None = None
        if sc is not None:
            team_id = int(sc["team_id"]) if sc.get("team_id") is not None else None
            actor_uid = int(sc["actor_user_id"])
            payer_uid = int(sc["payer_user_id"])
        elif raw_uid in synthetic_team_uids:
            team_id = native_team_map[raw_uid]
            t_obj = teams_by_id.get(team_id)
            payer_uid = int(t_obj["owner_user_id"]) if t_obj else raw_uid
            actor_uid = payer_uid
        else:
            actor_uid = raw_uid
            payer_uid = raw_uid

        s2a_status = str(k.get("status") or "active").strip().lower()
        if s2a_status == "active":
            tok_status = 1
        elif s2a_status == "quota_exhausted":
            tok_status = 4
        elif s2a_status == "expired":
            tok_status = 3
        else:
            tok_status = 2

        quota_usd = Decimal(str(k.get("quota") or 0))
        quota_used_usd = Decimal(str(k.get("quota_used") or 0))
        ku = key_usage_by_kid.get(kid)
        hist_used_quota = usd_to_quota(ku["total_actual_cost_usd"]) if ku else 0
        used_quota = max(usd_to_quota(quota_used_usd), hist_used_quota)

        if team_id is not None and team_id in teams_by_id:
            t_rec = teams_by_id[team_id]
            owner_uid = int(t_rec["owner_user_id"])
            token_user_id = owner_uid
            workspace_user_id = actor_uid
            m_row = member_status_by_team_user.get((team_id, actor_uid))
            m_status_str = str(m_row.get("status") or "removed") if m_row else "removed"
            is_team_open = int(t_rec["_closed_at"]) == 0
            if not is_deleted and is_team_open and m_status_str in ("active", "disabled"):
                team_token_by_team_user[(team_id, actor_uid)] = kid
                if actor_uid == owner_uid:
                    unlimited_quota = True
                    remain_quota = 0
                else:
                    # Per NewAPI `UpdateWorkspaceMember` & `ValidateWorkspaceTokenWithTeam`:
                    # non-owner team keys MUST have unlimited_quota=False and status=Enabled(1)
                    # while membership exists so disabled/exhausted team caps fall back to personal!
                    unlimited_quota = False
                    remain_quota = 0
                    tok_status = 1
            else:
                unlimited_quota = False
                remain_quota = 0
                if m_status_str == "removed" or not is_team_open:
                    tok_status = 2
            tok_group = ""
        else:
            token_user_id = actor_uid
            workspace_user_id = 0
            if quota_usd > 0:
                unlimited_quota = False
                remain_quota = max(0, usd_to_quota(quota_usd - quota_used_usd))
            else:
                unlimited_quota = True
                remain_quota = 0

            # Group override on personal key only when fixed to a distinct dedicated group (e.g. picture/core)
            key_gid = int(k["group_id"]) if k.get("group_id") is not None else None
            u_rec = users_by_id.get(token_user_id)
            u_grp = str(u_rec["group"]) if u_rec else "default"
            key_canon_grp = resolve_canonical_group_for_gid(key_gid, groups_by_id, "iplk" if u_grp == "iplk" else "main")
            access_mode = str(sc.get("access_mode") or "follow") if sc else "follow"
            if key_canon_grp != u_grp and (access_mode == "fixed" or key_canon_grp in ("picture", "core")):
                tok_group = key_canon_grp
            else:
                tok_group = ""

        created_time = parse_unix_ts(k.get("created_at"), default=server_unix)
        last_used_time = parse_unix_ts(
            k.get("last_used_at"),
            default=int(ku["last_used_unix"]) if (ku and ku.get("last_used_unix")) else created_time,
        )
        expired_time = parse_unix_ts(k.get("expires_at"), default=-1) if k.get("expires_at") else -1

        ip_wl = k.get("ip_whitelist")
        allow_ips = "\n".join(str(ip).strip() for ip in ip_wl if str(ip).strip()) if isinstance(ip_wl, list) and ip_wl else ""

        lk = legacy_keys_by_kid.get(kid)
        model_limits_enabled = False
        model_limits_csv = ""
        if isinstance(k.get("allowed_models"), list) and k["allowed_models"]:
            model_limits_enabled = True
            model_limits_csv = ",".join(str(m).strip() for m in k["allowed_models"] if str(m).strip())
        elif lk and lk.get("model_limits_enabled") and lk.get("model_limits"):
            ml = lk["model_limits"]
            if isinstance(ml, list) and ml:
                model_limits_enabled = True
                model_limits_csv = ",".join(str(m).strip() for m in ml if str(m).strip())
            elif isinstance(ml, dict) and ml.get("models"):
                model_limits_enabled = True
                model_limits_csv = ",".join(str(m).strip() for m in ml["models"] if str(m).strip())

        migrated_tokens.append({
            "id": kid,
            "user_id": token_user_id,
            "workspace_user_id": workspace_user_id,
            "key": body_key,
            "status": tok_status,
            "name": str(k.get("name") or "Personal Key")[:255],
            "created_time": created_time,
            "accessed_time": last_used_time,
            "expired_time": expired_time,
            "remain_quota": remain_quota,
            "unlimited_quota": unlimited_quota,
            "model_limits_enabled": model_limits_enabled,
            "model_limits": model_limits_csv,
            "allow_ips": allow_ips,
            "used_quota": used_quota,
            "group": tok_group,
            "cross_group_retry": False,
            "auto_groups": "",
            "allow_user_quota_query": True,
            "deleted_at": deleted_at_sql,
            "_orig_key": raw_key,
        })

    migrated_tokens.sort(key=lambda r: int(r["id"]))
    tokens_by_id = {int(t["id"]): t for t in migrated_tokens}

    # `workspace_personal_keys`: bind default_key_id from `realyu_personal_access` (fallback to primary active personal key)
    migrated_personal_keys: list[dict[str, int]] = []
    bound_personal_uids: set[int] = set()
    bound_personal_tids: set[int] = set()

    for uid, pa in sorted(personal_access_by_uid.items()):
        dkid = pa.get("default_key_id")
        if dkid is None or uid not in users_by_id:
            continue
        tid = int(dkid)
        tok = tokens_by_id.get(tid)
        if (
            tok
            and tok["deleted_at"] is None
            and int(tok["user_id"]) == uid
            and int(tok["workspace_user_id"]) == 0
            and tid not in bound_personal_tids
        ):
            migrated_personal_keys.append({"user_id": uid, "token_id": tid})
            bound_personal_uids.add(uid)
            bound_personal_tids.add(tid)

    for tok in migrated_tokens:
        if tok["deleted_at"] is not None or int(tok["workspace_user_id"]) != 0 or int(tok["status"]) != 1:
            continue
        uid = int(tok["user_id"])
        tid = int(tok["id"])
        if uid in users_by_id and uid not in bound_personal_uids and tid not in bound_personal_tids:
            migrated_personal_keys.append({"user_id": uid, "token_id": tid})
            bound_personal_uids.add(uid)
            bound_personal_tids.add(tid)

    migrated_personal_keys.sort(key=lambda r: r["user_id"])

    # ------------------------------------------------------------------
    # 6. Subscriptions (`user_subscriptions`)
    # ------------------------------------------------------------------
    migrated_subs: list[dict[str, Any]] = []
    proj_sub_ids: set[int] = set()
    active_team_reset_at: dict[int, int] = {}

    native_subs_raw = {int(s["id"]): s for s in snapshot.get("user_subscriptions", [])}
    for sp in sorted(snapshot.get("realyu_subscription_projection", []), key=lambda x: int(x["id"])):
        sid = int(sp["id"])
        proj_sub_ids.add(sid)
        uid = int(sp["user_id"])
        tid = int(sp["team_id"]) if sp.get("team_id") is not None else 0
        gid = int(sp.get("group_id") or 0)
        scope = "team" if tid > 0 else "personal"

        plan_id = order_plan_by_sub_id.get(sid) or plans_by_group_scope.get((gid, scope)) or admin_plan_id
        raw_sub = native_subs_raw.get(sid, {})
        created_ts = parse_unix_ts(raw_sub.get("created_at"), default=int(sp.get("start_time") or server_unix))
        updated_ts = parse_unix_ts(raw_sub.get("updated_at"), default=created_ts)

        status_str = str(sp.get("status") or "expired").strip().lower()
        end_time = int(sp.get("end_time") or 0)
        if status_str == "active" and end_time <= server_unix:
            status_str = "expired"

        weekly_reset_at = int(sp.get("weekly_reset_at") or 0)
        if status_str == "active" and tid > 0:
            active_team_reset_at[tid] = weekly_reset_at

        amount_total = int(sp.get("amount_total") or 0)
        weekly_amount = int(sp.get("weekly_amount") or 0)
        if amount_total == 0 and weekly_amount > 0:
            amount_total = weekly_amount * 4

        migrated_subs.append({
            "id": sid,
            "user_id": uid,
            "team_id": tid,
            "plan_id": plan_id,
            "amount_total": amount_total,
            "amount_used": max(0, int(sp.get("amount_used") or 0)),
            "weekly_amount": max(0, weekly_amount),
            "weekly_used": max(0, int(sp.get("weekly_used") or 0)),
            "weekly_reset_at": weekly_reset_at,
            "start_time": int(sp.get("start_time") or created_ts),
            "end_time": end_time,
            "status": status_str,
            "source": str(sp.get("source") or "order")[:32],
            "last_reset_time": 0,
            "next_reset_time": 0,
            "upgrade_group": "",
            "prev_user_group": "",
            "downgrade_group": "",
            "allow_wallet_overflow": bool(sp.get("allow_wallet_overflow", tid == 0)),
            "created_at": created_ts,
            "updated_at": updated_ts,
        })

    # Include any non-projected historical native user_subscriptions rows (e.g. expired QA rows)
    for rs in sorted(snapshot.get("user_subscriptions", []), key=lambda x: int(x["id"])):
        sid = int(rs["id"])
        if sid in proj_sub_ids:
            continue
        raw_uid = int(rs["user_id"])
        if raw_uid in synthetic_team_uids:
            tid = native_team_map[raw_uid]
            uid = int(teams_by_id[tid]["owner_user_id"]) if tid in teams_by_id else raw_uid
        else:
            tid = 0
            uid = raw_uid
        if uid not in users_by_id:
            continue
        start_ts = parse_unix_ts(rs.get("starts_at"), default=server_unix)
        end_ts = parse_unix_ts(rs.get("expires_at"), default=start_ts + 86400)
        st = "cancelled" if rs.get("deleted_at") is not None else str(rs.get("status") or "expired").lower()
        if st == "active" and end_ts <= server_unix:
            st = "expired"
        migrated_subs.append({
            "id": sid,
            "user_id": uid,
            "team_id": tid,
            "plan_id": admin_plan_id,
            "amount_total": 0,
            "amount_used": 0,
            "weekly_amount": usd_to_quota(rs.get("weekly_limit_override_usd") or 0),
            "weekly_used": usd_to_quota(rs.get("weekly_usage_usd") or 0),
            "weekly_reset_at": 0,
            "start_time": start_ts,
            "end_time": end_ts,
            "status": st,
            "source": "legacy_native",
            "last_reset_time": 0,
            "next_reset_time": 0,
            "upgrade_group": "",
            "prev_user_group": "",
            "downgrade_group": "",
            "allow_wallet_overflow": tid == 0,
            "created_at": parse_unix_ts(rs.get("created_at"), default=start_ts),
            "updated_at": parse_unix_ts(rs.get("updated_at"), default=start_ts),
        })
    migrated_subs.sort(key=lambda r: int(r["id"]))

    # ------------------------------------------------------------------
    # 7. Workspace Members & Invites (`workspace_members`, `workspace_invites`)
    # ------------------------------------------------------------------
    member_weekly_usage: dict[tuple[int, int], int] = {
        (int(r["team_id"]), int(r["user_id"])): int(r.get("used_quota") or 0)
        for r in snapshot.get("realyu_member_native_usage", [])
    }
    migrated_members: list[dict[str, Any]] = []
    seen_member_uids: set[int] = set()
    next_synth_tok_id = max((int(t["id"]) for t in migrated_tokens), default=0) + 1000

    for m in sorted(snapshot.get("realyu_team_members", []), key=lambda x: (int(x["team_id"]), int(x["user_id"]))):
        m_status_str = str(m.get("status") or "").strip().lower()
        if m_status_str == "removed":
            continue
        tid = int(m["team_id"])
        uid = int(m["user_id"])
        t_rec = teams_by_id.get(tid)
        if not t_rec or int(t_rec["_closed_at"]) > 0 or uid not in users_by_id:
            continue
        if uid in seen_member_uids:
            raise ValueError(f"User #{uid} has active/disabled membership in multiple open teams")
        seen_member_uids.add(uid)

        tok_id = team_token_by_team_user.get((tid, uid))
        if tok_id is None:
            # Defensive fallback if a synthetic fixture had a member without a team key
            tok_id = next_synth_tok_id
            next_synth_tok_id += 1
            owner_uid = int(t_rec["owner_user_id"])
            synth_key = hashlib.sha256(f"synth-team-key:{tid}:{uid}".encode("utf-8")).hexdigest()
            migrated_tokens.append({
                "id": tok_id,
                "user_id": owner_uid,
                "workspace_user_id": uid,
                "key": synth_key,
                "status": 1,
                "name": "RealYu Team",
                "created_time": int(t_rec["created_at"]),
                "accessed_time": int(t_rec["created_at"]),
                "expired_time": -1,
                "remain_quota": 0,
                "unlimited_quota": uid == owner_uid,
                "model_limits_enabled": False,
                "model_limits": "",
                "allow_ips": "",
                "used_quota": 0,
                "group": "",
                "cross_group_retry": False,
                "auto_groups": "",
                "allow_user_quota_query": True,
                "deleted_at": None,
                "_orig_key": "sk-" + synth_key,
            })

        unlimited = bool(m.get("weekly_cap_unlimited", uid == int(t_rec["owner_user_id"])))
        weekly_limit = -1 if unlimited else int(m.get("weekly_cap_quota") or 0)
        weekly_used = max(0, member_weekly_usage.get((tid, uid), 0))
        reset_at = active_team_reset_at.get(tid, 0)

        migrated_members.append({
            "user_id": uid,
            "team_id": tid,
            "token_id": tok_id,
            "status": 1 if m_status_str == "active" else 2,
            "weekly_quota_limit": weekly_limit,
            "weekly_quota_used": weekly_used,
            "weekly_reset_at": reset_at,
            "created_at": int(t_rec["created_at"]),
        })

    migrated_invites: list[dict[str, Any]] = []
    for inv in sorted(snapshot.get("realyu_team_invites", []), key=lambda x: int(x["team_id"])):
        tid = int(inv["team_id"])
        t_rec = teams_by_id.get(tid)
        if not t_rec or int(t_rec["_closed_at"]) > 0:
            continue
        code_hash = str(inv.get("code_hash") or "").strip().lower()
        if len(code_hash) != 64:
            continue
        raw_exp = int(inv.get("expires_at") or 0)
        # Sub2API uses expires_at=0 for non-expiring invites; NewAPI checks `expires_at > now`
        expires_at = (server_unix + 365 * 86400) if raw_exp == 0 else raw_exp
        reenc = maybe_reencrypt_team_invite(
            tid,
            str(inv.get("code_encrypted") or ""),
            code_hash,
            sub2api_totp_key,
            newapi_crypto_secret,
        )
        migrated_invites.append({
            "hash": code_hash,
            "team_id": tid,
            "expires_at": expires_at,
            "used_by": 0,
            "code_encrypted": reenc,
        })

    # Preserve every source login spelling so a username suffix introduced by
    # the target uniqueness constraint does not force an account rename. The
    # target login path resolves an alias only after checking the password, and
    # rejects ambiguous password matches. Technical team principals are not
    # login users and therefore do not receive aliases.
    migrated_user_ids = {int(row["id"]) for row in migrated_users}
    migrated_legacy_login_aliases: list[dict[str, Any]] = []
    seen_legacy_aliases: set[tuple[str, int]] = set()
    for source_user in ordered_users:
        uid = int(source_user["id"])
        if uid not in migrated_user_ids:
            continue
        legacy = legacy_identities.get(uid)
        alias_candidates = (
            (str(source_user.get("username") or "").strip(), "sub2api_username"),
            (str(legacy.get("login_name") or "").strip() if legacy else "", "sub2api_legacy_login"),
        )
        for alias, source in alias_candidates:
            if not alias:
                continue
            alias = alias[:128]
            key = (alias, uid)
            if key in seen_legacy_aliases:
                continue
            seen_legacy_aliases.add(key)
            migrated_legacy_login_aliases.append({"alias": alias, "user_id": uid, "source": source})

    # ------------------------------------------------------------------
    # 8. Orders (`top_ups`, `subscription_orders`) & Redeem Codes (`redemptions`)
    # ------------------------------------------------------------------
    migrated_topups: list[dict[str, Any]] = []
    migrated_sub_orders: list[dict[str, Any]] = []
    plans_map = {int(p["id"]): p for p in migrated_plans}

    for o in sorted(snapshot.get("payment_orders", []), key=lambda x: int(x["id"])):
        oid = int(o["id"])
        uid = int(o["user_id"])
        otype = str(o.get("order_type") or "balance").strip().lower()
        raw_status = str(o.get("status") or "").strip().upper()
        if raw_status in ("COMPLETED", "PAID"):
            st = "success"
        elif raw_status in ("EXPIRED", "CANCELLED"):
            st = "expired"
        elif raw_status == "PENDING":
            st = "pending"
        else:
            st = "failed"

        pay_type = str(o.get("payment_type") or "wxpay").strip().lower()
        provider = "balance" if pay_type == "wallet" else "epay"
        method = "balance" if pay_type == "wallet" else pay_type
        trade_no = str(o.get("out_trade_no") or f"s2a_order_{oid}").strip()[:255]
        create_ts = parse_unix_ts(o.get("created_at"), default=server_unix)
        complete_ts = parse_unix_ts(o.get("completed_at") or o.get("paid_at"), default=0)
        money = float(o.get("pay_amount") if o.get("pay_amount") is not None else (o.get("amount") or 0.0))

        if otype == "subscription":
            ps = purchase_snaps_by_oid.get(oid, {})
            pid = int(o.get("plan_id") or ps.get("plan_id") or admin_plan_id)
            p_obj = plans_map.get(pid, {})
            tid = int(ps["team_id"]) if ps.get("team_id") is not None else 0
            t_name = str(teams_by_id[tid]["name"]) if tid in teams_by_id else ""
            migrated_sub_orders.append({
                "id": oid,
                "user_id": uid,
                "plan_id": pid,
                "money": money,
                "currency": "CNY",
                "funding_scope": str(p_obj.get("funding_scope") or ("team" if tid > 0 else "personal")),
                "seat_limit": int(p_obj.get("seat_limit") or 0),
                "weekly_amount": int(p_obj.get("weekly_amount") or 0),
                "team_name": t_name[:80],
                "team_id": tid,
                "trade_no": trade_no,
                "payment_method": method,
                "payment_provider": provider,
                "status": st,
                "create_time": create_ts,
                "complete_time": complete_ts,
                "provider_payload": _safe_provider_snapshot_json(o.get("provider_snapshot")),
                "source_status": raw_status[:32],
                "source_order_type": otype[:32],
                "source_payment_type": pay_type[:32],
                "source_paid_at": parse_unix_ts(o.get("paid_at"), default=0),
                "source_failed_at": parse_unix_ts(o.get("failed_at"), default=0),
                "source_refund_at": parse_unix_ts(o.get("refund_at"), default=0),
                "source_refund_amount": float(o.get("refund_amount") or 0),
                "source_bonus_amount": float(o.get("bonus_amount") or 0),
            })
        else:
            usd_credit = float(o.get("amount") or 0.0) + float(o.get("bonus_amount") or 0.0)
            # TopUp.Amount is integer USD units in NewAPI (1 unit = 500,000 quota)
            topup_units = max(1, int(round(usd_credit))) if usd_credit > 0 else 1
            migrated_topups.append({
                "id": oid,
                "user_id": uid,
                "amount": topup_units,
                "money": money,
                "trade_no": trade_no,
                "payment_method": method,
                "payment_provider": provider,
                "create_time": create_ts,
                "complete_time": complete_ts,
                "status": st,
                "provider_payload": _safe_provider_snapshot_json(o.get("provider_snapshot")),
                "source_status": raw_status[:32],
                "source_order_type": otype[:32],
                "source_payment_type": pay_type[:32],
                "source_paid_at": parse_unix_ts(o.get("paid_at"), default=0),
                "source_failed_at": parse_unix_ts(o.get("failed_at"), default=0),
                "source_refund_at": parse_unix_ts(o.get("refund_at"), default=0),
                "source_refund_amount": float(o.get("refund_amount") or 0),
                "source_bonus_amount": float(o.get("bonus_amount") or 0),
            })

    migrated_redemptions: list[dict[str, Any]] = []
    seen_redeem_keys: set[str] = set()
    for r in sorted(snapshot.get("redeem_codes", []), key=lambda x: int(x["id"])):
        rid = int(r["id"])
        code = str(r.get("code") or "").strip()[:32]
        if not code or code in seen_redeem_keys:
            code = f"s2a_redeem_{rid}"[:32]
        seen_redeem_keys.add(code)

        r_status_str = str(r.get("status") or "used").strip().lower()
        if r_status_str == "used":
            r_status = 3
        elif r_status_str in ("unused", "active", "enabled"):
            r_status = 1
        else:
            r_status = 2

        rtype = str(r.get("type") or "balance")
        quota_val = max(1, usd_to_quota(r.get("value") or 0)) if "balance" in rtype else 1
        name_val = (str(r.get("notes") or "").strip() or rtype)[:255]
        used_by = int(r["used_by"]) if r.get("used_by") is not None else 0

        migrated_redemptions.append({
            "id": rid,
            "user_id": 1,
            "key": code,
            "status": r_status,
            "name": name_val,
            "quota": quota_val,
            "created_time": parse_unix_ts(r.get("created_at"), default=server_unix),
            "redeemed_time": parse_unix_ts(r.get("used_at"), default=0),
            "used_user_id": used_by,
            "expired_time": parse_unix_ts(r.get("expires_at"), default=0),
            "deleted_at": None,
        })

    return {
        "server_unix": server_unix,
        "source_high_water": migration_delta.build_high_water(snapshot, captured_at=server_unix),
        "migration_audit": {
            "synthetic_inviter_remaps": synthetic_inviter_remaps,
            "synthetic_team_principal_map": synthetic_team_principal_map,
            "affiliate_ledger_skips": affiliate_ledger_skips,
            "affiliate_operation_id_remaps": affiliate_operation_id_remaps,
            "user_allowed_group_skips": user_allowed_group_skips,
            "user_platform_quota_skips": user_platform_quota_skips,
        },
        "subscription_price_reconciliation": subscription_price_reconciliation,
        "affiliate_policy_reconciliation": affiliate_policy_reconciliation,
        "options": options_map,
        "users": migrated_users,
        "legacy_login_aliases": migrated_legacy_login_aliases,
        "user_allowed_groups": migrated_allowed_groups,
        "user_platform_quotas": migrated_platform_quotas,
        "affiliate_ledgers": migrated_affiliate_ledger,
        "two_fas": migrated_two_fas,
        "subscription_plans": migrated_plans,
        "workspace_teams": migrated_teams,
        "tokens": migrated_tokens,
        "workspace_personal_keys": migrated_personal_keys,
        "workspace_members": migrated_members,
        "workspace_invites": migrated_invites,
        "user_subscriptions": migrated_subs,
        "top_ups": migrated_topups,
        "subscription_orders": migrated_sub_orders,
        "redemptions": migrated_redemptions,
    }


# ======================================================================
# DC9 historical usage and billing adapter
# ======================================================================

HISTORY_TABLE_FILES: tuple[str, ...] = (
    "usage_logs",
    "realyu_usage_attribution",
    "usage_billing_dedup",
    "usage_billing_dedup_archive",
    "realyu_funding_requests",
    "realyu_legacy_self_usage",
    "realyu_legacy_team_usage",
    "realyu_legacy_team_usage_orphans",
    "realyu_legacy_usage_details",
    "realyu_legacy_deleted_actor_usage",
    "payment_audit_logs",
    "audit_logs",
)

# Tables that do not have a direct New API runtime equivalent.  They are
# retained in an append-only, redacted compatibility envelope so history can
# be audited and reprocessed without pretending that a dashboard row is a
# live operational record.  Missing optional files are recorded as gaps rather
# than silently synthesized.
EXTRA_HISTORY_TABLE_FILES: tuple[str, ...] = (
    "composite_model_routes", "idempotency_records", "ops_alert_events",
    "ops_alert_rules", "ops_error_logs", "ops_ingress_reject_aggregates",
    "ops_job_heartbeats", "ops_metrics_daily", "ops_metrics_hourly",
    "ops_system_logs", "ops_system_metrics", "payment_provider_instances",
    "proxies", "realyu_admin_entitlement_ops", "realyu_group_policies",
    "realyu_legacy_records", "realyu_legacy_user_metadata",
    "realyu_legacy_payment_inbox", "realyu_legacy_payment_conflicts",
    "realyu_member_period_usage", "realyu_funding_subscriptions",
    "realyu_native_subscriptions", "realyu_native_order_groups",
    "realyu_migration_runs",
    "realyu_migration_state", "realyu_native_admin_ops",
    "realyu_native_migrations", "realyu_supply_import_runs",
    "realyu_team_audit", "realyu_team_history_imports",
    "realyu_usage_history_imports",
    "usage_dashboard_daily", "usage_dashboard_daily_users",
    "usage_dashboard_hourly", "usage_dashboard_hourly_users",
    "usage_group_daily_rollups", "usage_cleanup_tasks",
    "usage_dashboard_aggregation_watermark", "usage_group_rollup_state",
    "user_attribute_definitions", "tickets",
    "ticket_messages",
)


def _history_rows_from_file(path: pathlib.Path) -> list[dict[str, Any]]:
    """Read a history table export while accepting JSON and newline JSON.

    The immutable export tool currently emits compact JSON arrays.  Newline
    JSON is accepted as well so a future large freeze can be streamed by the
    caller without changing the migration contract.
    """

    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        rows: list[dict[str, Any]] = []
        for line in text.splitlines():
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"history row in {path.name} is not an object")
                rows.append(row)
        return rows
    if not isinstance(parsed, list) or any(not isinstance(row, dict) for row in parsed):
        raise ValueError(f"history table {path.name} must contain an array of objects")
    return parsed


def load_dc9_history(history_dir: pathlib.Path) -> dict[str, Any]:
    """Load the non-secret historical tables exported from the frozen DC9 dump."""

    manifest_path = history_dir / "manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("DC9 history manifest must be an object")
    tables: dict[str, list[dict[str, Any]]] = {}
    receipts: dict[str, Any] = {}
    for name in HISTORY_TABLE_FILES:
        candidates = (history_dir / f"{name}.json", history_dir / f"{name}.jsonl")
        path = next((candidate for candidate in candidates if candidate.exists()), None)
        if path is None:
            raise FileNotFoundError(f"missing DC9 history table export: {name}")
        rows = _history_rows_from_file(path)
        tables[name] = rows
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        receipts[name] = {"count": len(rows), "sha256": digest, "path": str(path)}
        observed = manifest.get("tables", {}).get(name, {}) if isinstance(manifest.get("tables"), dict) else {}
        if observed.get("count") is not None and int(observed["count"]) != len(rows):
            raise ValueError(f"DC9 history count mismatch for {name}")
        if observed.get("sha256") and str(observed["sha256"]).lower() != digest:
            raise ValueError(f"DC9 history sha256 mismatch for {name}")
    missing_optional: list[str] = []
    for name in EXTRA_HISTORY_TABLE_FILES:
        candidates = (history_dir / f"{name}.json", history_dir / f"{name}.jsonl")
        path = next((candidate for candidate in candidates if candidate.exists()), None)
        if path is None:
            missing_optional.append(name)
            continue
        rows = _history_rows_from_file(path)
        tables[name] = rows
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        receipts[name] = {"count": len(rows), "sha256": digest, "path": str(path), "optional": True}
        observed = manifest.get("tables", {}).get(name, {}) if isinstance(manifest.get("tables"), dict) else {}
        if observed.get("count") is not None and int(observed["count"]) != len(rows):
            raise ValueError(f"DC9 history count mismatch for optional table {name}")
        if observed.get("sha256") and str(observed["sha256"]).lower() != digest:
            raise ValueError(f"DC9 history sha256 mismatch for optional table {name}")
    for name in missing_optional:
        receipts[name] = {"count": None, "missing": True, "optional": True}
    return {
        "tables": tables,
        "receipt": {
            "manifest": manifest,
            "tables": receipts,
            "missing_optional_tables": missing_optional,
        },
    }


def build_dc9_perf_rows(
    logs: list[dict[str, Any]], *, id_offset: int
) -> list[dict[str, Any]]:
    """Aggregate consumed DC9 logs into the native hourly availability shape."""

    aggregates: dict[tuple[str, str, int], dict[str, int]] = {}
    for log in logs:
        model_name = str(log.get("model_name") or "")[:128]
        if not model_name:
            continue
        group = str(log.get("group") or "")[:64]
        created_at = int(log.get("created_at") or 0)
        bucket_ts = created_at - (created_at % 3600)
        key = (model_name, group, bucket_ts)
        aggregate = aggregates.setdefault(
            key,
            {
                "request_count": 0,
                "success_count": 0,
                "total_latency_ms": 0,
                "output_tokens": 0,
                "generation_ms": 0,
            },
        )
        # The frozen usage ledger contains consumed requests.  It has no
        # failed relay samples, so each imported row is a successful sample.
        aggregate["request_count"] += 1
        aggregate["success_count"] += 1
        duration = max(0, int(log.get("use_time") or 0))
        aggregate["total_latency_ms"] += duration
        aggregate["generation_ms"] += duration
        aggregate["output_tokens"] += max(0, int(log.get("completion_tokens") or 0))

    rows: list[dict[str, Any]] = []
    for row_id, ((model_name, group, bucket_ts), aggregate) in enumerate(
        sorted(aggregates.items()), start=1
    ):
        rows.append(
            {
                "id": id_offset + row_id,
                "model_name": model_name,
                "group": group,
                "bucket_ts": bucket_ts,
                **aggregate,
                "ttft_sum_ms": 0,
                "ttft_count": 0,
            }
        )
    return rows


def _history_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _history_int(value: Any, default: int = 0) -> int:
    if value in (None, ""):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _history_decimal_text(value: Any) -> str:
    if value in (None, ""):
        return "0"
    try:
        return format(Decimal(str(value)), "f")
    except Exception:
        return "0"


def _history_request_id(value: Any, source_id: int) -> str:
    request_id = str(value or "").strip()
    if not request_id:
        request_id = f"dc9-usage-{source_id}"
    if len(request_id) <= 64:
        return request_id
    digest = hashlib.sha256(request_id.encode("utf-8")).hexdigest()[:48]
    return f"dc9-{digest}-{source_id}"[:64]


def _history_other(row: dict[str, Any], source_id: int) -> str:
    # Keep source pricing and task facts in an administrator-only section.  No
    # provider credentials, raw bodies, IP addresses, user agents, or upstream
    # URLs are copied into the New API log surface.
    admin = {
        "history_source": "dc9",
        "source_table": "usage_logs",
        "source_usage_id": source_id,
        "source_total_cost_usd": _history_decimal_text(row.get("total_cost")),
        "source_actual_cost_usd": _history_decimal_text(row.get("actual_cost")),
        "billing_type": _history_int(row.get("billing_type")),
        "billing_mode": str(row.get("billing_mode") or "")[:32],
        "billing_tier": str(row.get("billing_tier") or "")[:64],
        # Safe accounting identifiers and request flags.  Endpoint URLs,
        # headers, and raw bodies remain intentionally excluded.
        "source_group_id": _history_int(row.get("group_id")),
        "subscription_id": _history_int(row.get("subscription_id")),
        "rate_multiplier": _history_decimal_text(row.get("rate_multiplier")),
        "account_stats_cost_usd": _history_decimal_text(row.get("account_stats_cost")),
        "request_type": _history_int(row.get("request_type")),
        "requested_model": str(row.get("requested_model") or "")[:100],
        "requested_reasoning_effort": str(row.get("requested_reasoning_effort") or "")[:32],
        "reasoning_effort": str(row.get("reasoning_effort") or "")[:32],
        "openai_ws_mode": str(row.get("openai_ws_mode") or "")[:32],
        "model_mapping_chain": str(row.get("model_mapping_chain") or "")[:255],
        "resolved_model": str(row.get("model") or "")[:100],
        "upstream_model": str(row.get("upstream_model") or "")[:100],
        "upstream_model_mismatch": _history_bool(row.get("upstream_model_mismatch")),
        "service_tier": str(row.get("service_tier") or "")[:32],
        "response_outcome": str(row.get("response_outcome") or "")[:32],
        "first_token_ms": _history_int(row.get("first_token_ms")),
        "request_body_bytes": _history_int(row.get("request_body_bytes")),
        "image_input_tokens": _history_int(row.get("image_input_tokens")),
        "image_output_tokens": _history_int(row.get("image_output_tokens")),
        "image_input_cost_usd": _history_decimal_text(row.get("image_input_cost")),
        "image_output_cost_usd": _history_decimal_text(row.get("image_output_cost")),
        "image_count": _history_int(row.get("image_count")),
        "image_size": str(row.get("image_size") or "")[:16],
        "image_size_source": str(row.get("image_size_source") or "")[:32],
        "image_input_size": _history_int(row.get("image_input_size")),
        "image_output_size": _history_int(row.get("image_output_size")),
        "long_context_billing_applied": _history_bool(row.get("long_context_billing_applied")),
        "native_compaction_v2": _history_bool(row.get("native_compaction_v2")),
        "upstream_response_model": str(row.get("upstream_response_model") or "")[:100],
        "video_count": _history_int(row.get("video_count")),
        "video_resolution": str(row.get("video_resolution") or "")[:16],
        "video_duration_seconds": _history_int(row.get("video_duration_seconds")),
        "input_cost_usd": _history_decimal_text(row.get("input_cost")),
        "output_cost_usd": _history_decimal_text(row.get("output_cost")),
        "cache_read_cost_usd": _history_decimal_text(row.get("cache_read_cost")),
        "cache_creation_cost_usd": _history_decimal_text(row.get("cache_creation_cost")),
        "cache_creation_5m_tokens": _history_int(row.get("cache_creation_5m_tokens")),
        "cache_creation_1h_tokens": _history_int(row.get("cache_creation_1h_tokens")),
        "cache_creation_12h_tokens": _history_int(row.get("cache_creation_12h_tokens")),
        "cache_creation_30m_tokens": _history_int(row.get("cache_creation_30m_tokens")),
        "cache_read_tokens": _history_int(row.get("cache_read_tokens")),
        "cache_creation_tokens": _history_int(row.get("cache_creation_tokens")),
    }
    return json.dumps({"admin_info": admin}, ensure_ascii=False, separators=(",", ":"))


SNAPSHOT_COMPAT_SKIP_KEYS = {"meta"}
SNAPSHOT_COMPAT_SENSITIVE_FIELDS = {
    "password", "password_hash", "totp_secret", "totp_secret_encrypted", "credentials",
    "client_ip", "src_url", "pay_url", "qr_code", "qr_code_img", "recharge_code",
    "provider_snapshot", "provider_subject", "provider_payload", "code_encrypted", "user_email", "user_notes",
    "failed_reason", "refund_reason", "refund_request_reason", "refund_requested_by", "src_host",
    "client_secret", "private_key", "secret",
    "authorization", "headers", "request_body", "response_body", "raw", "detail",
}

# Settings are represented as ``{key, value}`` rows, so the generic sanitizer
# above cannot infer that a value is secret from the field name alone.  Keep a
# small explicit set for known credential-bearing keys and a conservative
# value-length guard for future password/token settings.  Boolean feature
# switches such as ``password_reset_enabled`` and routing labels such as
# ``payment_visible_method_wxpay_source`` remain public values.
SENSITIVE_SETTING_KEYS = {
    "smtp_password",
    "notification_email_unsubscribe_secret",
}
SENSITIVE_SETTING_KEY_PARTS = (
    "access_token", "refresh_token", "client_secret", "private_key",
    "password", "secret",
)
PUBLIC_SETTING_VALUE_LITERALS = {"", "0", "1", "true", "false", "yes", "no", "null", "none"}


def _setting_value_is_sensitive(setting_key: Any, value: Any) -> bool:
    """Return whether a settings ``value`` must be redacted by key context.

    ``value`` is deliberately not inspected for a credential-looking prefix.
    That would make the result dependent on a provider's token format.  Known
    keys are always redacted, and future secret-like keys are redacted when the
    value is non-trivial.  Short boolean switches are explicitly left intact.
    """

    key = str(setting_key or "").strip().lower().replace("-", "_")
    text = str(value if value is not None else "")
    if key in SENSITIVE_SETTING_KEYS:
        return True
    if text.strip().lower() in PUBLIC_SETTING_VALUE_LITERALS:
        return False
    return len(text) >= 8 and any(part in key for part in SENSITIVE_SETTING_KEY_PARTS)


def _sanitize_snapshot_value(value: Any, path: str = "") -> tuple[Any, dict[str, Any]]:
    """Recursively retain non-secret snapshot fields and hash redacted leaves.

    Payment provider snapshots contain useful status and amount binding fields.
    Redacting the whole object made the migrated order state impossible to
    audit. Keep the safe structure and redact only credential-like leaves.
    """
    redacted: dict[str, Any] = {}
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, child in value.items():
            key_text = str(key)
            key_lower = key_text.lower()
            child_path = f"{path}.{key_text}" if path else key_text
            sensitive = key_lower in SNAPSHOT_COMPAT_SENSITIVE_FIELDS
            if key_lower in {"key", "token", "access_token", "refresh_token", "secret", "private_key", "password", "authorization", "signature"}:
                sensitive = True
            if sensitive:
                canonical = json.dumps(child, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                redacted[child_path] = {
                    "present": child not in (None, ""),
                    "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                }
                continue
            safe_child, nested_redacted = _sanitize_snapshot_value(child, child_path)
            clean[key_text] = safe_child
            redacted.update(nested_redacted)
        return clean, redacted
    if isinstance(value, list):
        clean_list: list[Any] = []
        for index, child in enumerate(value):
            safe_child, nested_redacted = _sanitize_snapshot_value(child, f"{path}[{index}]")
            clean_list.append(safe_child)
            redacted.update(nested_redacted)
        return clean_list, redacted
    return value, redacted


def _sanitize_snapshot_compat_row(table_name: str, row: dict[str, Any]) -> dict[str, Any]:
    """Keep all non-secret source fields while making the archive safe to query."""
    clean, redacted = _sanitize_snapshot_value(row, table_name)
    if not isinstance(clean, dict):
        clean = {"value": clean}
    # Settings store their payload under a generic ``value`` field. Apply key
    # context after the recursive field-name sanitizer so known credentials do
    # not leak into either the compatibility envelope or typed source table.
    if table_name == "settings" and "value" in row and _setting_value_is_sensitive(row.get("key"), row.get("value")):
        canonical = json.dumps(row.get("value"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        clean.pop("value", None)
        redacted["settings.value"] = {
            "present": row.get("value") not in (None, ""),
            "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        }
    # The top-level source field rules are intentionally stricter for settings
    # and API keys than the recursive provider snapshot rules.
    for key in list(clean):
        value = clean[key]
        key_lower = str(key).lower()
        sensitive = False
        if table_name == "settings" and any(term in key_lower for term in ("secret", "password", "private", "credential", "access_token", "refresh_token")):
            sensitive = True
        if table_name == "api_keys" and key_lower in {"key", "token", "value"}:
            sensitive = True
        if table_name == "redeem_codes" and key_lower == "code":
            # The serving ``redemptions.key`` still carries the code required
            # for a user redemption. Do not duplicate that secret in the
            # immutable generic envelope.
            sensitive = True
        if sensitive:
            canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            redacted[f"{table_name}.{key}"] = {
                "present": value not in (None, ""),
                "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            }
            del clean[key]
    # Preserve exact presence and hash for fields removed by the top-level rule.
    for key, value in row.items():
        key_text = str(key)
        key_lower = key_text.lower()
        if key_text not in clean and not any(k.endswith(f".{key_text}") for k in redacted):
            canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            redacted[f"{table_name}.{key_text}"] = {
                "present": value not in (None, ""),
                "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            }
    if redacted:
        clean["_redacted_fields"] = redacted
    return clean


def _dc9_surface_hash(row: dict[str, Any]) -> str:
    """Return a stable digest for a redacted compatibility row."""

    canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _dc9_surface_text(value: Any, limit: int = 255) -> str:
    return str(value or "").strip()[:limit]


def _dc9_surface_timestamp(value: Any) -> int:
    return parse_unix_ts(value, default=0)


def _dc9_surface_compat(
    snapshot: dict[str, Any],
    tables: dict[str, list[dict[str, Any]]],
    snapshot_sha256: str,
) -> dict[str, list[dict[str, Any]]]:
    """Build queryable, redacted compatibility rows for source-only fields.

    Native NewAPI rows remain the serving and billing path. These tables are
    append-only evidence for migration audit and read-only administration. In
    particular, invite ciphertext, payment URLs/QR payloads, provider snapshots
    and credentials never enter this return value.
    """

    result: dict[str, list[dict[str, Any]]] = {}

    announcement_rows: list[dict[str, Any]] = []
    seen_announcement_ids: set[int] = set()
    for raw in snapshot.get("announcement_reads", []):
        row_id = _history_int(raw.get("id"))
        if row_id <= 0 or row_id in seen_announcement_ids:
            raise ValueError(f"invalid or duplicate announcement_reads id {row_id}")
        seen_announcement_ids.add(row_id)
        row = {
            "id": row_id,
            "announcement_id": _history_int(raw.get("announcement_id")),
            "user_id": _history_int(raw.get("user_id")),
            "read_at": _dc9_surface_timestamp(raw.get("read_at")),
            "created_at": _dc9_surface_timestamp(raw.get("created_at")),
            "snapshot_sha256": snapshot_sha256,
        }
        if row["announcement_id"] <= 0 or row["user_id"] <= 0:
            raise ValueError(f"announcement_reads {row_id} has an invalid reference")
        row["source_sha256"] = _dc9_surface_hash(row)
        announcement_rows.append(row)
    result["realyu_dc9_announcement_reads"] = announcement_rows

    member_rows: list[dict[str, Any]] = []
    seen_member_keys: set[tuple[int, int]] = set()
    for raw in snapshot.get("realyu_team_members", []):
        team_id = _history_int(raw.get("team_id"))
        user_id = _history_int(raw.get("user_id"))
        key = (team_id, user_id)
        if team_id <= 0 or user_id <= 0 or key in seen_member_keys:
            raise ValueError(f"invalid or duplicate realyu_team_members key {key}")
        seen_member_keys.add(key)
        row = {
            "team_id": team_id,
            "user_id": user_id,
            "status": _dc9_surface_text(raw.get("status"), 24).lower() or "active",
            "weekly_cap_quota": _history_int(raw.get("weekly_cap_quota")),
            "nickname": _dc9_surface_text(raw.get("nickname"), 128),
            "weekly_cap_unlimited": _history_bool(raw.get("weekly_cap_unlimited")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        member_rows.append(row)
    result["realyu_dc9_team_member_history"] = member_rows

    invite_rows: list[dict[str, Any]] = []
    seen_invite_keys: set[str] = set()
    for ordinal, raw in enumerate(snapshot.get("realyu_team_invites", []), start=1):
        team_id = _history_int(raw.get("team_id"))
        code_hash = _dc9_surface_text(raw.get("code_hash"), 128).lower()
        source_key = f"{team_id}:{code_hash or f'row-{ordinal}'}"
        if team_id <= 0 or source_key in seen_invite_keys:
            raise ValueError(f"invalid or duplicate realyu_team_invites key {source_key}")
        seen_invite_keys.add(source_key)
        row = {
            "source_key": source_key,
            "team_id": team_id,
            "code_hash": code_hash,
            "expires_at": _history_int(raw.get("expires_at")),
            "updated_at": _dc9_surface_timestamp(raw.get("updated_at")),
            "encrypted_code_present": bool(str(raw.get("code_encrypted") or "")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        invite_rows.append(row)
    result["realyu_dc9_team_invite_history"] = invite_rows

    order_rows: list[dict[str, Any]] = []
    seen_order_ids: set[int] = set()
    order_fields = (
        "id", "user_id", "amount", "pay_amount", "fee_rate", "payment_type",
        "payment_trade_no", "order_type", "plan_id", "subscription_group_id",
        "subscription_days", "provider_instance_id", "status", "refund_amount",
        "refund_at", "expires_at", "paid_at", "completed_at", "failed_at",
        "out_trade_no", "provider_key", "bonus_amount", "created_at", "updated_at",
    )
    decimal_fields = {"amount", "pay_amount", "fee_rate", "refund_amount", "bonus_amount"}
    timestamp_fields = {"refund_at", "expires_at", "paid_at", "completed_at", "failed_at", "created_at", "updated_at"}
    int_fields = {"id", "user_id", "plan_id", "subscription_group_id", "subscription_days", "provider_instance_id"}
    for raw in snapshot.get("payment_orders", []):
        order_id = _history_int(raw.get("id"))
        if order_id <= 0 or order_id in seen_order_ids:
            raise ValueError(f"invalid or duplicate payment_orders id {order_id}")
        seen_order_ids.add(order_id)
        raw_status = _dc9_surface_text(raw.get("status"), 32).upper()
        if raw_status in {"COMPLETED", "PAID", "SUCCESS"}:
            normalized_status = "success"
        elif raw_status in {"PENDING", "PROCESSING"}:
            normalized_status = "pending"
        elif raw_status in {"EXPIRED", "CANCELLED", "CANCELED"}:
            normalized_status = "expired"
        else:
            normalized_status = "failed"
        payment_type = _dc9_surface_text(raw.get("payment_type"), 32).lower()
        row: dict[str, Any] = {
            "order_id": order_id,
            "user_id": _history_int(raw.get("user_id")),
            "order_type": _dc9_surface_text(raw.get("order_type"), 32),
            "raw_status": raw_status,
            "normalized_status": normalized_status,
            "payment_type": payment_type,
            "payment_provider": "balance" if payment_type == "wallet" else "epay",
            "provider_instance_id": _dc9_surface_text(raw.get("provider_instance_id"), 64),
            "snapshot_sha256": snapshot_sha256,
        }
        for field in order_fields:
            if field == "id":
                continue
            if field in decimal_fields:
                row[field] = _history_decimal_text(raw.get(field))
            elif field in timestamp_fields:
                row[field] = _dc9_surface_timestamp(raw.get(field))
            elif field in int_fields:
                row[field] = _history_int(raw.get(field))
            else:
                row[field] = _dc9_surface_text(raw.get(field), 255)
        # Keep provider_snapshot empty by construction. The source snapshot
        # may contain merchant identifiers, callback URLs or credentials.
        row["provider_snapshot"] = ""
        row["source_sha256"] = _dc9_surface_hash(row)
        order_rows.append(row)
    result["realyu_dc9_order_states"] = order_rows

    # The projection is the serving subscription contract, while the source
    # ``user_subscriptions`` rows carry window counters, assignment metadata,
    # and archived-term fields that the native projection intentionally
    # normalizes away. Preserve those fields in a typed, read-only surface so
    # a later quota-window adapter can be added without re-reading DC9.
    subscription_rows: list[dict[str, Any]] = []
    seen_subscription_ids: set[int] = set()
    for raw in snapshot.get("user_subscriptions", []):
        subscription_id = _history_int(raw.get("id"))
        if subscription_id <= 0 or subscription_id in seen_subscription_ids:
            raise ValueError(f"invalid or duplicate user_subscriptions id {subscription_id}")
        seen_subscription_ids.add(subscription_id)
        row = {
            "subscription_id": subscription_id,
            "user_id": _history_int(raw.get("user_id")),
            "group_id": _history_int(raw.get("group_id")),
            "starts_at": _dc9_surface_timestamp(raw.get("starts_at")),
            "expires_at": _dc9_surface_timestamp(raw.get("expires_at")),
            "status": _dc9_surface_text(raw.get("status"), 32).lower(),
            "daily_window_start": _dc9_surface_timestamp(raw.get("daily_window_start")),
            "weekly_window_start": _dc9_surface_timestamp(raw.get("weekly_window_start")),
            "monthly_window_start": _dc9_surface_timestamp(raw.get("monthly_window_start")),
            "daily_usage_usd": _history_decimal_text(raw.get("daily_usage_usd")),
            "weekly_usage_usd": _history_decimal_text(raw.get("weekly_usage_usd")),
            "monthly_usage_usd": _history_decimal_text(raw.get("monthly_usage_usd")),
            "assigned_by": _history_int(raw.get("assigned_by")),
            "assigned_at": _dc9_surface_timestamp(raw.get("assigned_at")),
            "notes": _dc9_surface_text(raw.get("notes"), 1024),
            "created_at": _dc9_surface_timestamp(raw.get("created_at")),
            "updated_at": _dc9_surface_timestamp(raw.get("updated_at")),
            "deleted_at": _dc9_surface_timestamp(raw.get("deleted_at")),
            "realyu_archived_term": _dc9_surface_text(raw.get("realyu_archived_term"), 64),
            "weekly_limit_override_usd": _history_decimal_text(raw.get("weekly_limit_override_usd")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        subscription_rows.append(row)
    result["realyu_dc9_subscription_state"] = subscription_rows

    projection_rows: list[dict[str, Any]] = []
    seen_projection_ids: set[int] = set()
    for raw in snapshot.get("realyu_subscription_projection", []):
        subscription_id = _history_int(raw.get("id"))
        if subscription_id <= 0 or subscription_id in seen_projection_ids:
            raise ValueError(f"invalid or duplicate realyu_subscription_projection id {subscription_id}")
        seen_projection_ids.add(subscription_id)
        row = {
            "subscription_id": subscription_id,
            "user_id": _history_int(raw.get("user_id")),
            "team_id": _history_int(raw.get("team_id")),
            "amount_total": _history_int(raw.get("amount_total")),
            "amount_used": _history_int(raw.get("amount_used")),
            "weekly_amount": _history_int(raw.get("weekly_amount")),
            "weekly_used": _history_int(raw.get("weekly_used")),
            "weekly_reset_at": _dc9_surface_timestamp(raw.get("weekly_reset_at")),
            "start_time": _dc9_surface_timestamp(raw.get("start_time")),
            "end_time": _dc9_surface_timestamp(raw.get("end_time")),
            "purchase_price_cents": _history_int(raw.get("purchase_price_cents")),
            "status": _dc9_surface_text(raw.get("status"), 32).lower(),
            "source": _dc9_surface_text(raw.get("source"), 32),
            "allow_wallet_overflow": _history_bool(raw.get("allow_wallet_overflow")),
            "purchase_title": _dc9_surface_text(raw.get("purchase_title"), 255),
            "group_id": _history_int(raw.get("group_id")),
            "billing_user_id": _history_int(raw.get("billing_user_id")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        projection_rows.append(row)
    result["realyu_dc9_subscription_projection_state"] = projection_rows

    team_state_rows: list[dict[str, Any]] = []
    seen_team_ids: set[int] = set()
    for raw in snapshot.get("realyu_teams", []):
        team_id = _history_int(raw.get("id"))
        if team_id <= 0 or team_id in seen_team_ids:
            raise ValueError(f"invalid or duplicate realyu_teams id {team_id}")
        seen_team_ids.add(team_id)
        row = {
            "team_id": team_id,
            "owner_user_id": _history_int(raw.get("owner_user_id")),
            "name": _dc9_surface_text(raw.get("name"), 255),
            "historical_quota": _history_decimal_text(raw.get("historical_quota")),
            "closed_at": _dc9_surface_timestamp(raw.get("closed_at")),
            "seat_limit": _history_int(raw.get("seat_limit")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        team_state_rows.append(row)
    result["realyu_dc9_team_state"] = team_state_rows

    redemption_rows: list[dict[str, Any]] = []
    seen_redemption_ids: set[int] = set()
    for raw in snapshot.get("redeem_codes", []):
        redemption_id = _history_int(raw.get("id"))
        if redemption_id <= 0 or redemption_id in seen_redemption_ids:
            raise ValueError(f"invalid or duplicate redeem_codes id {redemption_id}")
        seen_redemption_ids.add(redemption_id)
        raw_code = str(raw.get("code") or "")
        row = {
            "redemption_id": redemption_id,
            "code_sha256": hashlib.sha256(raw_code.encode("utf-8")).hexdigest() if raw_code else "",
            "code_present": bool(raw_code),
            "type": _dc9_surface_text(raw.get("type"), 32),
            "value": _history_decimal_text(raw.get("value")),
            "status": _dc9_surface_text(raw.get("status"), 32),
            "used_by": _history_int(raw.get("used_by")),
            "used_at": _dc9_surface_timestamp(raw.get("used_at")),
            "created_at": _dc9_surface_timestamp(raw.get("created_at")),
            "notes": _dc9_surface_text(raw.get("notes"), 1024),
            "group_id": _history_int(raw.get("group_id")),
            "validity_days": _history_int(raw.get("validity_days")),
            "expires_at": _dc9_surface_timestamp(raw.get("expires_at")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        redemption_rows.append(row)
    result["realyu_dc9_redemption_history"] = redemption_rows

    affiliate_state_rows: list[dict[str, Any]] = []
    seen_affiliate_users: set[int] = set()
    for raw in snapshot.get("user_affiliates", []):
        user_id = _history_int(raw.get("user_id"))
        if user_id <= 0 or user_id in seen_affiliate_users:
            raise ValueError(f"invalid or duplicate user_affiliates user_id {user_id}")
        seen_affiliate_users.add(user_id)
        row = {
            "user_id": user_id,
            "aff_code": _dc9_surface_text(raw.get("aff_code"), 128),
            "inviter_id": _history_int(raw.get("inviter_id")),
            "aff_count": _history_int(raw.get("aff_count")),
            "aff_quota": _history_int(raw.get("aff_quota")),
            "aff_history_quota": _history_int(raw.get("aff_history_quota")),
            "created_at": _dc9_surface_timestamp(raw.get("created_at")),
            "updated_at": _dc9_surface_timestamp(raw.get("updated_at")),
            "aff_rebate_rate_percent": _history_decimal_text(raw.get("aff_rebate_rate_percent")),
            "aff_code_custom": _dc9_surface_text(raw.get("aff_code_custom"), 128),
            "aff_frozen_quota": _history_int(raw.get("aff_frozen_quota")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        affiliate_state_rows.append(row)
    result["realyu_dc9_affiliate_state"] = affiliate_state_rows

    scope_rows: list[dict[str, Any]] = []
    seen_scope_ids: set[int] = set()
    for raw in snapshot.get("realyu_key_scopes", []):
        api_key_id = _history_int(raw.get("api_key_id"))
        if api_key_id <= 0 or api_key_id in seen_scope_ids:
            raise ValueError(f"invalid or duplicate realyu_key_scopes api_key_id {api_key_id}")
        seen_scope_ids.add(api_key_id)
        row = {
            "api_key_id": api_key_id,
            "actor_user_id": _history_int(raw.get("actor_user_id")),
            "payer_user_id": _history_int(raw.get("payer_user_id")),
            "team_id": _history_int(raw.get("team_id")),
            "access_mode": _dc9_surface_text(raw.get("access_mode"), 32),
            "access_mode_managed": _history_bool(raw.get("access_mode_managed")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        scope_rows.append(row)
    result["realyu_dc9_key_scopes"] = scope_rows

    access_rows: list[dict[str, Any]] = []
    seen_access_uids: set[int] = set()
    for raw in snapshot.get("realyu_personal_access", []):
        user_id = _history_int(raw.get("user_id"))
        if user_id <= 0 or user_id in seen_access_uids:
            raise ValueError(f"invalid or duplicate realyu_personal_access user_id {user_id}")
        seen_access_uids.add(user_id)
        row = {
            "user_id": user_id,
            "funding_group_id": _history_int(raw.get("funding_group_id")),
            "default_key_id": _history_int(raw.get("default_key_id")),
            "gemini_key_id": _history_int(raw.get("gemini_key_id")),
            "gemini_setup_ambiguous": _history_bool(raw.get("gemini_setup_ambiguous")),
            "funding_managed": _history_bool(raw.get("funding_managed")),
            "default_managed": _history_bool(raw.get("default_managed")),
            "gemini_managed": _history_bool(raw.get("gemini_managed")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        access_rows.append(row)
    result["realyu_dc9_personal_access"] = access_rows

    identity_rows: list[dict[str, Any]] = []
    seen_identity_keys: set[tuple[int, int, str]] = set()
    for raw in snapshot.get("realyu_legacy_identities", []):
        user_id = _history_int(raw.get("user_id"))
        # Older Sub2API identity backfills did not emit source_user_id. The
        # target user id is the only stable ownership key in those rows, so use
        # it as the source id while retaining the original row in the envelope.
        source_user_id = _history_int(raw.get("source_user_id")) or user_id
        login_name = _dc9_surface_text(raw.get("login_name"), 128)
        key = (source_user_id, user_id, login_name)
        if source_user_id <= 0 or user_id <= 0 or key in seen_identity_keys:
            raise ValueError(f"invalid or duplicate realyu_legacy_identities key {key}")
        seen_identity_keys.add(key)
        row = {
            "source_user_id": source_user_id,
            "user_id": user_id,
            "login_name": login_name,
            "email_verified_at": _dc9_surface_timestamp(raw.get("email_verified_at")),
            "created_at": _dc9_surface_timestamp(raw.get("created_at")),
            "snapshot_sha256": snapshot_sha256,
        }
        row["source_sha256"] = _dc9_surface_hash(row)
        identity_rows.append(row)
    result["realyu_dc9_legacy_identity_history"] = identity_rows

    legacy_rows: list[dict[str, Any]] = []
    seen_legacy_keys: set[tuple[str, str, str]] = set()
    for raw in tables.get("realyu_legacy_records", []):
        source_table = _dc9_surface_text(raw.get("source_table"), 128)
        source_key = _dc9_surface_text(raw.get("source_key"), 255)
        row_sha256 = _dc9_surface_text(raw.get("row_sha256"), 64)
        key = (source_table, source_key, row_sha256)
        if not source_table or not source_key or len(row_sha256) != 64 or key in seen_legacy_keys:
            raise ValueError(f"invalid or duplicate realyu_legacy_records key {key}")
        seen_legacy_keys.add(key)
        legacy_rows.append({
            "source_table": source_table,
            "source_key": source_key,
            "row_sha256": row_sha256,
            "snapshot_sha256": _dc9_surface_text(raw.get("snapshot_sha256") or snapshot_sha256, 64),
        })
    result["realyu_dc9_legacy_record_index"] = legacy_rows
    return result


def _safe_provider_snapshot_json(value: Any) -> str:
    """Serialize the auditable, non-secret portion of an order provider snapshot."""
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return ""
    clean, redacted = _sanitize_snapshot_value(value, "provider_snapshot")
    if redacted and isinstance(clean, dict):
        clean["_redacted_fields"] = redacted
    return json.dumps(clean, ensure_ascii=False, separators=(",", ":"))


def transform_dc9_history(
    snapshot: dict[str, Any],
    bundle: dict[str, Any],
    history: dict[str, Any],
) -> dict[str, Any]:
    """Map frozen DC9 usage/billing facts onto New API history surfaces.

    `logs`, `quota_data`, and `workspace_usage_attributions` are the native
    read paths.  The compatibility tables retain source-only idempotency,
    funding, legacy usage, and payment audit semantics.  Every source row is
    either represented in one of those surfaces or causes a hard error.
    """

    tables = history.get("tables") or {}
    source_users = {int(row["id"]): row for row in snapshot.get("users", []) if row.get("id") is not None}
    target_users = {int(row["id"]): row for row in bundle.get("users", []) if row.get("id") is not None}
    source_keys = {int(row["id"]): row for row in snapshot.get("api_keys", []) if row.get("id") is not None}
    source_channels = {int(row["id"]): row for row in snapshot.get("channels", []) if row.get("id") is not None}
    groups = {int(row["id"]): row for row in snapshot.get("groups", []) if row.get("id") is not None}
    team_by_id = {int(row["id"]): row for row in snapshot.get("realyu_teams", []) if row.get("id") is not None}
    synthetic_to_team = {
        int(row["user_id"]): int(row["team_id"])
        for row in snapshot.get("realyu_native_teams", [])
        if row.get("user_id") is not None and row.get("team_id") is not None
    }
    synthetic_to_owner = {
        uid: int(team_by_id.get(tid, {}).get("owner_user_id") or 0)
        for uid, tid in synthetic_to_team.items()
    }
    target_token_names = {
        int(row["id"]): str(row.get("name") or "")
        for row in bundle.get("tokens", [])
        if row.get("id") is not None
    }

    # Attribution is keyed by the same request/token identity used by usage
    # logs.  Build it before mapping native logs so team member display fields
    # and funding owner fields are populated in one deterministic pass.
    attribution_by_request: dict[tuple[str, int], dict[str, Any]] = {}
    for raw in tables.get("realyu_usage_attribution", []):
        token_id = _history_int(raw.get("api_key_id"))
        key = (_history_request_id(raw.get("request_id"), token_id), token_id)
        if key in attribution_by_request:
            raise ValueError(f"duplicate DC9 usage attribution key {key}")
        attribution_by_request[key] = raw

    def group_name(group_id: Any, user_id: int) -> str:
        gid = _history_int(group_id)
        if gid and gid in groups:
            pricing_site = str(source_users.get(user_id, {}).get("pricing_site") or "main")
            return resolve_canonical_group_for_gid(gid, groups, pricing_site)[:64]
        return "default"

    usage_rows = tables.get("usage_logs", [])
    logs: list[dict[str, Any]] = []
    usage_by_request: dict[tuple[str, int], dict[str, Any]] = {}
    quota_aggregate: dict[tuple[Any, ...], dict[str, Any]] = {}
    seen_log_ids: set[int] = set()
    seen_request_keys: set[tuple[str, int]] = set()
    total_cost_usd = Decimal("0")
    actual_cost_usd = Decimal("0")
    for raw in usage_rows:
        source_id = _history_int(raw.get("id"))
        if source_id <= 0 or source_id in seen_log_ids:
            raise ValueError(f"invalid or duplicate DC9 usage_logs id {source_id}")
        seen_log_ids.add(source_id)
        source_user_id = _history_int(raw.get("user_id"))
        target_user_id = source_user_id if source_user_id in target_users else synthetic_to_owner.get(source_user_id, source_user_id)
        if target_user_id not in target_users:
            raise ValueError(f"usage_logs row {source_id} references unmigrated user {source_user_id}")
        token_id = _history_int(raw.get("api_key_id"))
        if token_id not in source_keys:
            raise ValueError(f"usage_logs row {source_id} references missing api key {token_id}")
        request_id = _history_request_id(raw.get("request_id"), source_id)
        request_key = (request_id, token_id)
        if request_key in seen_request_keys:
            raise ValueError(f"duplicate DC9 usage request key {request_key}")
        seen_request_keys.add(request_key)
        total_cost = Decimal(_history_decimal_text(raw.get("total_cost")))
        actual_cost = Decimal(_history_decimal_text(raw.get("actual_cost")))
        total_cost_usd += total_cost
        actual_cost_usd += actual_cost
        quota = usd_to_quota(total_cost)
        created_at = parse_unix_ts(raw.get("created_at"), default=0)
        model_name = str(raw.get("model") or "")[:100]
        group = group_name(raw.get("group_id"), source_user_id)
        duration_ms = max(0, _history_int(raw.get("duration_ms")))
        username = str(target_users.get(target_user_id, {}).get("username") or source_users.get(source_user_id, {}).get("username") or "")
        channel_id = _history_int(raw.get("channel_id"))
        attribution = attribution_by_request.get(request_key)
        source_actor_id = _history_int(attribution.get("actor_user_id")) if attribution else source_user_id
        actor_user_id = source_actor_id if source_actor_id in target_users else synthetic_to_owner.get(source_actor_id, source_actor_id)
        if actor_user_id not in target_users:
            actor_user_id = target_user_id
        source_funding_user_id = _history_int(attribution.get("funding_user_id")) if attribution else target_user_id
        funding_user_id = (
            source_funding_user_id
            if source_funding_user_id in target_users
            else synthetic_to_owner.get(source_funding_user_id, source_funding_user_id)
        )
        if funding_user_id not in target_users:
            funding_user_id = target_user_id
        funding_team_id = _history_int(attribution.get("funding_team_id")) if attribution else 0
        actor_user = target_users.get(actor_user_id, {})
        logs.append({
            "id": source_id,
            "user_id": target_user_id,
            "workspace_user_id": actor_user_id if attribution else 0,
            "workspace_username": str(actor_user.get("username") or "")[:64] if attribution else "",
            "workspace_display_name": str(actor_user.get("display_name") or "")[:100] if attribution else "",
            "funding_user_id": funding_user_id,
            "funding_team_id": funding_team_id,
            "created_at": created_at,
            "type": 2,
            "content": "",
            "username": username,
            "token_name": target_token_names.get(token_id, str(source_keys.get(token_id, {}).get("name") or "")),
            "model_name": model_name,
            "quota": quota,
            "prompt_tokens": max(0, _history_int(raw.get("input_tokens"))),
            "completion_tokens": max(0, _history_int(raw.get("output_tokens"))),
            "use_time": duration_ms // 1000,
            "is_stream": _history_bool(raw.get("stream")),
            "channel_id": channel_id,
            "channel_name": str(source_channels.get(channel_id, {}).get("name") or "")[:128],
            "token_id": token_id,
            "group": group,
            "ip": "",
            "request_id": request_id,
            "upstream_request_id": str(raw.get("upstream_request_id") or "")[:128],
            "other": _history_other(raw, source_id),
        })
        usage_by_request[request_key] = {
            "quota": quota,
            "created_at": created_at,
            "user_id": target_user_id,
        }
        key = (
            target_user_id,
            username,
            model_name,
            created_at - (created_at % 3600) if created_at else 0,
            group,
            token_id,
            channel_id,
            "dc9-history",
        )
        aggregate = quota_aggregate.setdefault(key, {
            "user_id": target_user_id,
            "username": username,
            "model_name": model_name,
            "created_at": key[3],
            "use_group": group,
            "token_id": token_id,
            "channel_id": channel_id,
            "node_name": "dc9-history",
            "token_used": 0,
            "count": 0,
            "quota": 0,
            "cache_read_tokens": 0,
            "cache_creation_tokens": 0,
        })
        aggregate["token_used"] += max(0, _history_int(raw.get("input_tokens"))) + max(0, _history_int(raw.get("output_tokens")))
        aggregate["count"] += 1
        aggregate["quota"] += quota
        aggregate["cache_read_tokens"] += max(0, _history_int(raw.get("cache_read_tokens")))
        aggregate["cache_creation_tokens"] += max(0, _history_int(raw.get("cache_creation_tokens")))

    quota_data = []
    quota_sort_fields = (
        "user_id", "username", "model_name", "created_at", "use_group",
        "token_id", "channel_id", "node_name",
    )
    for index, row in enumerate(
        sorted(quota_aggregate.values(), key=lambda item: tuple(item.get(field) for field in quota_sort_fields)),
        start=1,
    ):
        row = dict(row)
        row["id"] = 1_000_000_000 + index
        quota_data.append(row)

    attributions: list[dict[str, Any]] = []
    seen_attributions: set[tuple[str, int]] = set()
    for raw in tables.get("realyu_usage_attribution", []):
        request_id = _history_request_id(raw.get("request_id"), _history_int(raw.get("api_key_id")))
        token_id = _history_int(raw.get("api_key_id"))
        key = (request_id, token_id)
        if key in seen_attributions:
            raise ValueError(f"duplicate DC9 usage attribution key {key}")
        seen_attributions.add(key)
        source_actor = _history_int(raw.get("actor_user_id"))
        actor = source_actor if source_actor in target_users else synthetic_to_owner.get(source_actor, source_actor)
        source_funding_user = _history_int(raw.get("funding_user_id"))
        funding_user = (
            source_funding_user
            if source_funding_user in target_users
            else synthetic_to_owner.get(source_funding_user, source_funding_user)
        )
        if token_id not in source_keys:
            raise ValueError(f"usage attribution {key} references missing api key {token_id}")
        if actor not in target_users or funding_user not in target_users:
            raise ValueError(f"usage attribution {key} references unmigrated user")
        usage = usage_by_request.get(key, {})
        attributions.append({
            "request_id": request_id,
            "token_id": token_id,
            "actor_user_id": actor,
            "funding_user_id": funding_user,
            "funding_team_id": _history_int(raw.get("funding_team_id")) or 0,
            "funding_group": group_name(raw.get("funding_group_id"), actor),
            "funding_source": str(raw.get("funding_source") or "")[:32],
            "quota": int(usage.get("quota") or 0),
            "created_at": parse_unix_ts(raw.get("created_at"), default=usage.get("created_at", 0)),
        })

    compat = {
        "realyu_usage_billing_dedup": [
            {
                "id": _history_int(row.get("id")),
                "request_id": str(row.get("request_id") or "")[:255],
                "api_key_id": _history_int(row.get("api_key_id")),
                "request_fingerprint": str(row.get("request_fingerprint") or "")[:64],
                "created_at": parse_unix_ts(row.get("created_at"), default=0),
                "archived_at": 0,
            }
            for row in tables.get("usage_billing_dedup", [])
        ],
        "realyu_usage_billing_dedup_archive": [
            {
                "request_id": str(row.get("request_id") or "")[:255],
                "api_key_id": _history_int(row.get("api_key_id")),
                "request_fingerprint": str(row.get("request_fingerprint") or "")[:64],
                "created_at": parse_unix_ts(row.get("created_at"), default=0),
                "archived_at": parse_unix_ts(row.get("archived_at"), default=0),
            }
            for row in tables.get("usage_billing_dedup_archive", [])
        ],
        "realyu_funding_requests": [
            {
                "request_id": str(row.get("request_id") or "")[:256],
                "api_key_id": _history_int(row.get("api_key_id")),
                "actor_user_id": _history_int(row.get("actor_user_id")),
                "payer_user_id": _history_int(row.get("payer_user_id")),
                "team_id": _history_int(row.get("team_id")) or 0,
                "subscription_id": _history_int(row.get("subscription_id")) or 0,
                "weekly_reset_at": _history_int(row.get("weekly_reset_at")),
                "request_fingerprint": str(row.get("request_fingerprint") or "")[:255],
                "status": str(row.get("status") or "")[:16],
                "subscription_quota": _history_int(row.get("subscription_quota")),
                "wallet_quota": _history_int(row.get("wallet_quota")),
                "target_quota": _history_int(row.get("target_quota")),
                "allow_wallet_overflow": _history_bool(row.get("allow_wallet_overflow")),
                "member_cap_exempt": _history_bool(row.get("member_cap_exempt")),
                "overage_quota": _history_int(row.get("overage_quota")),
                "created_at": parse_unix_ts(row.get("created_at"), default=0),
                "updated_at": parse_unix_ts(row.get("updated_at"), default=0),
            }
            for row in tables.get("realyu_funding_requests", [])
        ],
    }
    compat["realyu_legacy_self_usage"] = [
        {**row, "source_log_id": _history_int(row.get("source_log_id")), "actor_user_id": _history_int(row.get("actor_user_id")), "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("realyu_legacy_self_usage", [])
    ]
    compat["realyu_legacy_team_usage"] = [
        {**row, "source_log_id": _history_int(row.get("source_log_id")), "team_id": _history_int(row.get("team_id")), "actor_user_id": _history_int(row.get("actor_user_id")), "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("realyu_legacy_team_usage", [])
    ]
    compat["realyu_legacy_team_usage_orphans"] = [
        {**row, "source_log_id": _history_int(row.get("source_log_id")), "source_team_id": _history_int(row.get("source_team_id")), "source_owner_id": _history_int(row.get("source_owner_id")), "source_actor_id": _history_int(row.get("source_actor_id")), "source_token_id": _history_int(row.get("source_token_id")), "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("realyu_legacy_team_usage_orphans", [])
    ]
    compat["realyu_legacy_usage_details"] = [
        {**row, "source_log_id": _history_int(row.get("source_log_id"))}
        for row in tables.get("realyu_legacy_usage_details", [])
    ]
    compat["realyu_legacy_deleted_actor_usage"] = [
        {**row, "source_log_id": _history_int(row.get("source_log_id")), "source_actor_id": _history_int(row.get("source_actor_id")), "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("realyu_legacy_deleted_actor_usage", [])
    ]
    compat["realyu_payment_audit_logs"] = [
        {"id": _history_int(row.get("id")), "order_id": str(row.get("order_id") or "")[:64], "action": str(row.get("action") or "")[:50], "operator": str(row.get("operator") or "system")[:100], "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("payment_audit_logs", [])
    ]
    compat["realyu_history_audit_logs"] = [
        {**row, "id": _history_int(row.get("id")), "actor_user_id": _history_int(row.get("actor_user_id")), "created_at": parse_unix_ts(row.get("created_at"), default=0)}
        for row in tables.get("audit_logs", [])
    ]

    def compatibility_source_key(table_name: str, row: dict[str, Any], ordinal: int) -> str:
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

    extra_compat: dict[str, list[dict[str, Any]]] = {}
    manifest = (history.get("receipt") or {}).get("manifest", {})
    snapshot_sha256 = str(manifest.get("snapshot_sha256") or "")
    for table_name in EXTRA_HISTORY_TABLE_FILES:
        rows = tables.get(table_name)
        if not rows:
            continue
        mapped_rows: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        for ordinal, row in enumerate(rows, start=1):
            canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            row_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            source_key = compatibility_source_key(table_name, row, ordinal)
            key = (source_key, row_sha256)
            if key in seen_keys:
                raise ValueError(f"duplicate DC9 compatibility row {table_name}:{source_key}")
            seen_keys.add(key)
            mapped_rows.append({
                "source_table": table_name,
                "source_key": source_key,
                "row_sha256": row_sha256,
                "source_row": canonical,
                "snapshot_sha256": snapshot_sha256,
            })
        extra_compat[table_name] = mapped_rows

    # The public snapshot contains business tables that do not have a direct
    # NewAPI row-for-row target, such as announcement reads, removed members,
    # channel pricing intervals and the full settings catalogue. Keep their
    # non-secret fields in the same immutable envelope. Runtime tables above
    # remain the source for serving and billing, while this archive prevents
    # silent field loss and makes a later native adapter deterministic.
    snapshot_compat: dict[str, list[dict[str, Any]]] = {}
    snapshot_compat_counts: dict[str, int] = {}
    for table_name, rows in snapshot.items():
        if table_name in SNAPSHOT_COMPAT_SKIP_KEYS or not isinstance(rows, list) or not rows:
            continue
        mapped_rows: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        for ordinal, raw_row in enumerate(rows, start=1):
            if not isinstance(raw_row, dict):
                continue
            row = _sanitize_snapshot_compat_row(table_name, raw_row)
            canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            row_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            source_key = compatibility_source_key(f"snapshot.{table_name}", row, ordinal)
            key = (source_key, row_sha256)
            if key in seen_keys:
                raise ValueError(f"duplicate DC9 snapshot compatibility row {table_name}:{source_key}")
            seen_keys.add(key)
            mapped_rows.append({
                "source_table": f"snapshot.{table_name}",
                "source_key": source_key,
                "row_sha256": row_sha256,
                "source_row": canonical,
                "snapshot_sha256": snapshot_sha256,
            })
        if mapped_rows:
            snapshot_compat[table_name] = mapped_rows
            snapshot_compat_counts[table_name] = len(mapped_rows)

    surface_compat = _dc9_surface_compat(snapshot, tables, snapshot_sha256)
    surface_compat_counts = {name: len(rows) for name, rows in surface_compat.items()}
    receipt = dict(history.get("receipt") or {})
    receipt["mapped_counts"] = {
        "logs": len(logs),
        "quota_data": len(quota_data),
        "workspace_usage_attributions": len(attributions),
        **{name: len(rows) for name, rows in compat.items()},
        "realyu_dc9_history_rows": (
            sum(len(rows) for rows in extra_compat.values())
            + sum(len(rows) for rows in snapshot_compat.values())
        ),
        "realyu_dc9_surface_compat_rows": sum(surface_compat_counts.values()),
    }
    receipt["usage_total_cost_usd"] = _history_decimal_text(total_cost_usd)
    receipt["usage_actual_cost_usd"] = _history_decimal_text(actual_cost_usd)
    receipt["usage_request_ids_unique"] = len(seen_request_keys) == len(logs)
    receipt["extra_compat_counts"] = {name: len(rows) for name, rows in extra_compat.items()}
    receipt["snapshot_compat_counts"] = snapshot_compat_counts
    receipt["surface_compat_counts"] = surface_compat_counts
    receipt["missing_optional_tables"] = list((history.get("receipt") or {}).get("missing_optional_tables") or [])

    def source_value_sha(value: Any) -> str:
        canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    source_settings: list[dict[str, Any]] = []
    for raw in snapshot.get("settings", []):
        key = str(raw.get("key") or "")[:255]
        if not key:
            continue
        clean = _sanitize_snapshot_compat_row("settings", raw)
        redacted = clean.get("_redacted_fields", {}) if isinstance(clean, dict) else {}
        if "value" in clean:
            stored_value = str(clean.get("value") or "")
            is_redacted = False
        else:
            stored_value = json.dumps(redacted.get("settings.value", {}), ensure_ascii=False, separators=(",", ":"))
            is_redacted = True
        source_settings.append({
            "setting_key": key,
            "setting_value": stored_value,
            "updated_at": parse_unix_ts(raw.get("updated_at"), default=0),
            "value_sha256": source_value_sha(raw.get("value")),
            "redacted": is_redacted,
            "snapshot_sha256": snapshot_sha256,
        })

    announcement_reads = [
        {
            "id": _history_int(row.get("id")),
            "announcement_id": _history_int(row.get("announcement_id")),
            "user_id": _history_int(row.get("user_id")),
            "read_at": parse_unix_ts(row.get("read_at"), default=0),
            "created_at": parse_unix_ts(row.get("created_at"), default=0),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in snapshot.get("announcement_reads", [])
    ]
    api_key_state = [
        {
            "api_key_id": _history_int(row.get("id")),
            "source_user_id": _history_int(row.get("user_id")),
            "source_group_id": _history_int(row.get("group_id")),
            "name": str(row.get("name") or "")[:255],
            "status": str(row.get("status") or "")[:32],
            "rate_limit_1d": _history_int(row.get("rate_limit_1d")),
            "rate_limit_5h": _history_int(row.get("rate_limit_5h")),
            "rate_limit_7d": _history_int(row.get("rate_limit_7d")),
            "usage_1d": _history_int(row.get("usage_1d")),
            "usage_5h": _history_int(row.get("usage_5h")),
            "usage_7d": _history_int(row.get("usage_7d")),
            "window_1d_start": parse_unix_ts(row.get("window_1d_start"), default=0),
            "window_5h_start": parse_unix_ts(row.get("window_5h_start"), default=0),
            "window_7d_start": parse_unix_ts(row.get("window_7d_start"), default=0),
            "last_used_at": parse_unix_ts(row.get("last_used_at"), default=0),
            "expires_at": parse_unix_ts(row.get("expires_at"), default=0),
            "created_at": parse_unix_ts(row.get("created_at"), default=0),
            "updated_at": parse_unix_ts(row.get("updated_at"), default=0),
            "deleted_at": parse_unix_ts(row.get("deleted_at"), default=0),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in snapshot.get("api_keys", [])
    ]
    account_state = [
        {
            "account_id": _history_int(row.get("id")),
            "platform": str(row.get("platform") or "")[:64],
            "name": str(row.get("name") or "")[:255],
            "status": str(row.get("status") or "")[:32],
            "schedulable": _history_bool(row.get("schedulable")),
            "concurrency": _history_int(row.get("concurrency")),
            "rate_multiplier": _history_decimal_text(row.get("rate_multiplier") or 1),
            "load_factor": _history_decimal_text(row.get("load_factor")),
            "priority": _history_int(row.get("priority")),
            "rate_limited_at": parse_unix_ts(row.get("rate_limited_at"), default=0),
            "rate_limit_reset_at": parse_unix_ts(row.get("rate_limit_reset_at"), default=0),
            "overload_until": parse_unix_ts(row.get("overload_until"), default=0),
            "temp_unschedulable_until": parse_unix_ts(row.get("temp_unschedulable_until"), default=0),
            "temp_unschedulable_reason": str(row.get("temp_unschedulable_reason") or "")[:255],
            "session_window_start": parse_unix_ts(row.get("session_window_start"), default=0),
            "session_window_end": parse_unix_ts(row.get("session_window_end"), default=0),
            "session_window_status": str(row.get("session_window_status") or "")[:32],
            "parent_account_id": _history_int(row.get("parent_account_id")),
            "created_at": parse_unix_ts(row.get("created_at"), default=0),
            "updated_at": parse_unix_ts(row.get("updated_at"), default=0),
            "deleted_at": parse_unix_ts(row.get("deleted_at"), default=0),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in snapshot.get("accounts", [])
    ]
    key_scopes = [
        {
            "api_key_id": _history_int(row.get("api_key_id")),
            "actor_user_id": _history_int(row.get("actor_user_id")),
            "payer_user_id": _history_int(row.get("payer_user_id")),
            "team_id": _history_int(row.get("team_id")),
            "access_mode": str(row.get("access_mode") or "")[:32],
            "access_mode_managed": _history_bool(row.get("access_mode_managed")),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in snapshot.get("realyu_key_scopes", [])
    ]
    personal_access = [
        {
            "user_id": _history_int(row.get("user_id")),
            "default_key_id": _history_int(row.get("default_key_id")),
            "default_managed": _history_bool(row.get("default_managed")),
            "funding_group_id": _history_int(row.get("funding_group_id")),
            "funding_managed": _history_bool(row.get("funding_managed")),
            "gemini_key_id": _history_int(row.get("gemini_key_id")),
            "gemini_managed": _history_bool(row.get("gemini_managed")),
            "gemini_setup_ambiguous": _history_bool(row.get("gemini_setup_ambiguous")),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in snapshot.get("realyu_personal_access", [])
    ]
    order_states: list[dict[str, Any]] = []
    for row in snapshot.get("payment_orders", []):
        raw_status = str(row.get("status") or "").strip().upper()
        if raw_status in ("COMPLETED", "PAID"):
            normalized_status = "success"
        elif raw_status in ("EXPIRED", "CANCELLED"):
            normalized_status = "expired"
        elif raw_status == "PENDING":
            normalized_status = "pending"
        else:
            normalized_status = "failed"
        # Provider snapshots can include merchant IDs, callback URLs and
        # credentials. Keep only explicit top-level identifiers and leave the
        # raw snapshot empty in the read-only archive.
        provider_obj = row.get("provider_snapshot") if isinstance(row.get("provider_snapshot"), dict) else {}
        order_states.append({
            "order_id": _history_int(row.get("id")),
            "user_id": _history_int(row.get("user_id")),
            "order_type": str(row.get("order_type") or "")[:32],
            "raw_status": raw_status[:32],
            "normalized_status": normalized_status,
            "payment_type": str(row.get("payment_type") or "")[:32],
            "payment_provider": "balance" if str(row.get("payment_type") or "").lower() == "wallet" else "epay",
            "provider_key": str(provider_obj.get("provider_key") or "")[:64] if isinstance(provider_obj, dict) else "",
            "provider_instance_id": str(provider_obj.get("provider_instance_id") or "")[:64] if isinstance(provider_obj, dict) else "",
            "out_trade_no": str(row.get("out_trade_no") or "")[:255],
            "payment_trade_no": str(row.get("payment_trade_no") or "")[:255],
            "amount": _history_decimal_text(row.get("amount")),
            "pay_amount": _history_decimal_text(row.get("pay_amount")),
            "fee_rate": _history_decimal_text(row.get("fee_rate")),
            "bonus_amount": _history_decimal_text(row.get("bonus_amount")),
            "refund_amount": _history_decimal_text(row.get("refund_amount")),
            "plan_id": _history_int(row.get("plan_id")),
            "subscription_group_id": _history_int(row.get("subscription_group_id")),
            "subscription_days": _history_int(row.get("subscription_days")),
            "expires_at": parse_unix_ts(row.get("expires_at"), default=0),
            "paid_at": parse_unix_ts(row.get("paid_at"), default=0),
            "completed_at": parse_unix_ts(row.get("completed_at"), default=0),
            "failed_at": parse_unix_ts(row.get("failed_at"), default=0),
            "refund_at": parse_unix_ts(row.get("refund_at"), default=0),
            "created_at": parse_unix_ts(row.get("created_at"), default=0),
            "updated_at": parse_unix_ts(row.get("updated_at"), default=0),
            "provider_snapshot": "",
            "snapshot_sha256": snapshot_sha256,
        })
    team_audit = [
        {
            "id": _history_int(row.get("id")),
            "team_id": _history_int(row.get("team_id")),
            "actor_user_id": _history_int(row.get("actor_user_id")),
            "target_user_id": _history_int(row.get("target_user_id")),
            "action": str(row.get("action") or "")[:64],
            "old_value": str(row.get("old_value") or "")[:255],
            "new_value": str(row.get("new_value") or "")[:255],
            "created_at": parse_unix_ts(row.get("created_at"), default=0),
            "snapshot_sha256": snapshot_sha256,
        }
        for row in tables.get("realyu_team_audit", [])
    ]
    # Count each typed archive row once.  The high-value source surfaces now
    # come from ``surface_compat`` while settings/account/key/team-audit rows
    # retain their original typed builders.
    typed_surface_names = {
        "realyu_dc9_announcement_reads",
        "realyu_dc9_key_scopes",
        "realyu_dc9_personal_access",
        "realyu_dc9_order_states",
        "realyu_dc9_subscription_state",
        "realyu_dc9_subscription_projection_state",
        "realyu_dc9_team_state",
        "realyu_dc9_redemption_history",
        "realyu_dc9_affiliate_state",
        "realyu_dc9_team_member_history",
        "realyu_dc9_team_invite_history",
        "realyu_dc9_legacy_identity_history",
        "realyu_dc9_legacy_record_index",
    }
    receipt["mapped_counts"]["realyu_dc9_typed_source_rows"] = (
        len(source_settings)
        + len(api_key_state)
        + len(account_state)
        + len(team_audit)
        + sum(len(surface_compat.get(name, [])) for name in typed_surface_names)
    )
    return {
        "logs": logs,
        "quota_data": quota_data,
        "workspace_usage_attributions": attributions,
        "compat": compat,
        "extra_compat": extra_compat,
        "snapshot_compat": snapshot_compat,
        "surface_compat": surface_compat,
        "source_settings": source_settings,
        "announcement_reads": announcement_reads,
        "api_key_state": api_key_state,
        "account_state": account_state,
        "key_scopes": key_scopes,
        "personal_access": personal_access,
        "order_states": order_states,
        "team_audit": team_audit,
        "receipt": receipt,
    }


# ======================================================================
# Multi-Engine SQL Adapter (SQLite stdlib + PostgreSQL psql/psycopg + MySQL)
# ======================================================================


def _sql_literal(val: Any, dialect: str) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        if dialect == "postgres":
            return "TRUE" if val else "FALSE"
        return "1" if val else "0"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(float(val))
    text = str(val)
    escaped = text.replace("'", "''")
    if dialect == "mysql":
        escaped = escaped.replace("\\", "\\\\")
    return f"'{escaped}'"


def _quote_ident(name: str, dialect: str) -> str:
    if dialect == "mysql":
        return f"`{name}`"
    return f'"{name}"'


def build_upsert_sql(
    table: str,
    columns: list[str],
    conflict_cols: list[str],
    rows: list[dict[str, Any]],
    dialect: str,
) -> list[str]:
    if not rows:
        return []
    qtable = _quote_ident(table, dialect)
    qcols = ", ".join(_quote_ident(c, dialect) for c in columns)
    update_cols = [c for c in columns if c not in conflict_cols]

    statements: list[str] = []
    batch_size = 100
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        values_tuples: list[str] = []
        for row in chunk:
            lits = ", ".join(_sql_literal(row.get(c), dialect) for c in columns)
            values_tuples.append(f"({lits})")
        values_sql = ",\n".join(values_tuples)

        if dialect in ("sqlite", "postgres"):
            qconflict = ", ".join(_quote_ident(c, dialect) for c in conflict_cols)
            if update_cols:
                assigns = ", ".join(f"{_quote_ident(c, dialect)} = EXCLUDED.{_quote_ident(c, dialect)}" for c in update_cols)
                stmt = f"INSERT INTO {qtable} ({qcols}) VALUES\n{values_sql}\nON CONFLICT ({qconflict}) DO UPDATE SET {assigns};"
            else:
                stmt = f"INSERT INTO {qtable} ({qcols}) VALUES\n{values_sql}\nON CONFLICT ({qconflict}) DO NOTHING;"
        elif dialect == "mysql":
            if update_cols:
                assigns = ", ".join(f"{_quote_ident(c, dialect)} = VALUES({_quote_ident(c, dialect)})" for c in update_cols)
                stmt = f"INSERT INTO {qtable} ({qcols}) VALUES\n{values_sql}\nON DUPLICATE KEY UPDATE {assigns};"
            else:
                stmt = f"INSERT IGNORE INTO {qtable} ({qcols}) VALUES\n{values_sql};"
        else:
            raise ValueError(f"Unsupported dialect: {dialect}")
        statements.append(stmt)
    return statements


class SQLiteTarget:
    dialect = "sqlite"

    def __init__(self, db_path: pathlib.Path) -> None:
        self.db_path = db_path

    def execute_script(self, statements: list[str]) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("BEGIN IMMEDIATE;")
            for stmt in statements:
                conn.execute(stmt)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def query_json(self, sql: str) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql)
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()


class PostgresPSQLTarget:
    dialect = "postgres"

    def __init__(self, dsn: str, pg_bin: pathlib.Path | None = None) -> None:
        self.dsn = dsn
        parsed = urllib.parse.urlparse(dsn)
        self.user = urllib.parse.unquote(parsed.username or "postgres")
        self.password = urllib.parse.unquote(parsed.password or "")
        self.host = parsed.hostname or "127.0.0.1"
        self.port = str(parsed.port or 5432)
        self.dbname = (parsed.path or "/postgres").lstrip("/")
        if pg_bin:
            self.psql_exe = str(pg_bin / ("psql.exe" if os.name == "nt" else "psql"))
        else:
            self.psql_exe = "psql"

    def _run_psql(self, sql_input: str) -> str:
        import tempfile

        env = os.environ.copy()
        if self.password:
            env["PGPASSWORD"] = self.password
        env["PAGER"] = ""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".sql", encoding="utf-8", delete=False) as tf:
            tf.write(sql_input)
            sql_file = tf.name
        try:
            proc = subprocess.run(
                [
                    self.psql_exe,
                    "-X",
                    "-w",
                    "-P",
                    "pager=off",
                    "-h",
                    self.host,
                    "-p",
                    self.port,
                    "-U",
                    self.user,
                    "-d",
                    self.dbname,
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-q",
                    "-t",
                    "-A",
                    "-f",
                    sql_file,
                ],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"PostgreSQL psql failed (rc={proc.returncode}): {proc.stderr[-600:]}")
            return proc.stdout
        finally:
            try:
                os.unlink(sql_file)
            except OSError:
                pass

    def execute_script(self, statements: list[str]) -> None:
        script = "BEGIN;\n" + "\n".join(statements) + "\nCOMMIT;\n"
        self._run_psql(script)

    def query_json(self, sql: str) -> list[dict[str, Any]]:
        clean = sql.strip().rstrip(";")
        wrapped = f"SELECT COALESCE(jsonb_agg(to_jsonb(t)), '[]'::jsonb)::text FROM ({clean}) t;"
        out = self._run_psql(wrapped).strip()
        return json.loads(out) if out else []


class MySQLCLITarget:
    dialect = "mysql"

    def __init__(self, dsn: str, mysql_bin: pathlib.Path | None = None) -> None:
        # Supports GORM format `user:pass@tcp(host:port)/dbname?...` or `mysql://...`
        m = re.match(r"^([^:]+):([^@]*)@tcp\(([^:]+):(\d+)\)/([^?]+)", dsn)
        if m:
            self.user, self.password, self.host, self.port, self.dbname = m.groups()
        else:
            parsed = urllib.parse.urlparse(dsn)
            self.user = urllib.parse.unquote(parsed.username or "root")
            self.password = urllib.parse.unquote(parsed.password or "")
            self.host = parsed.hostname or "127.0.0.1"
            self.port = str(parsed.port or 3306)
            self.dbname = (parsed.path or "/").lstrip("/")
        if mysql_bin:
            self.mysql_exe = str(mysql_bin / ("mysql.exe" if os.name == "nt" else "mysql"))
        else:
            self.mysql_exe = "mysql"

    def _run_mysql(self, sql_input: str) -> str:
        env = os.environ.copy()
        if self.password:
            env["MYSQL_PWD"] = self.password
        proc = subprocess.run(
            [
                self.mysql_exe,
                "--no-defaults",
                "--protocol=TCP",
                f"--host={self.host}",
                f"--port={self.port}",
                f"--user={self.user}",
                "--default-character-set=utf8mb4",
                "--batch",
                "--raw",
                self.dbname,
            ],
            input=sql_input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"MySQL client failed (rc={proc.returncode}): {proc.stderr[-600:]}")
        return proc.stdout

    def execute_script(self, statements: list[str]) -> None:
        script = "START TRANSACTION;\n" + "\n".join(statements) + "\nCOMMIT;\n"
        self._run_mysql(script)

    def query_json(self, sql: str) -> list[dict[str, Any]]:
        out = self._run_mysql(sql.strip().rstrip(";") + ";")
        lines = [ln for ln in out.splitlines() if ln != ""]
        if not lines:
            return []
        headers = lines[0].split("\t")
        rows: list[dict[str, Any]] = []
        for ln in lines[1:]:
            vals = ln.split("\t")
            row: dict[str, Any] = {}
            for h, v in zip(headers, vals):
                row[h] = None if v == "NULL" else v
            rows.append(row)
        return rows


def resolve_platform_quota_table(target: Any) -> str:
    """Resolve the compatibility table name across NewAPI schema vintages.

    The current GORM bootstrap creates `user_platform_quota` in the isolated
    binary, while older rehearsal fixtures used the plural spelling. Keep the
    adapter explicit so an empty source snapshot still exercises the real
    target schema and a non-empty future snapshot has a deterministic path.
    """
    if target.dialect == "sqlite":
        rows = target.query_json("SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('user_platform_quota', 'user_platform_quotas')")
    elif target.dialect == "postgres":
        rows = target.query_json("SELECT table_name AS name FROM information_schema.tables WHERE table_schema = 'public' AND table_name IN ('user_platform_quota', 'user_platform_quotas')")
    elif target.dialect == "mysql":
        rows = target.query_json("SELECT table_name AS name FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name IN ('user_platform_quota', 'user_platform_quotas')")
    else:
        rows = []
    names = {str(row.get("name") or "") for row in rows}
    if "user_platform_quota" in names:
        return "user_platform_quota"
    if "user_platform_quotas" in names:
        return "user_platform_quotas"
    raise RuntimeError("NewAPI target has no user platform quota compatibility table")


def apply_transformed_data(
    target: Any,
    bundle: dict[str, Any],
    *,
    authoritative_replace: bool = False,
) -> dict[str, int]:
    """Upsert the frozen snapshot into one atomic transaction.

    The normal mode is additive and safe for a rehearsal database that may
    contain unrelated rows. ``authoritative_replace`` is an explicit cutover
    mode for a dedicated target. It removes user, wallet, team, order and
    native-history rows before inserting the DC9 bundle so rows from an older
    local rehearsal cannot survive and make the source appear partially
    migrated.
    """
    dialect = target.dialect
    stmts: list[str] = []

    def ensure_columns(table: str, definitions: dict[str, str]) -> None:
        if dialect == "sqlite":
            existing = {str(row.get("name")) for row in target.query_json(f"PRAGMA table_info({_quote_ident(table, dialect)})")}
        elif dialect == "postgres":
            existing = {
                str(row.get("column_name"))
                for row in target.query_json(
                    f"SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name={_sql_literal(table, dialect)}"
                )
            }
        else:
            existing = {
                str(row.get("column_name"))
                for row in target.query_json(
                    f"SELECT column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name={_sql_literal(table, dialect)}"
                )
            }
        for column, ddl_type in definitions.items():
            if column not in existing:
                stmts.append(
                    f"ALTER TABLE {_quote_ident(table, dialect)} ADD COLUMN {_quote_ident(column, dialect)} {ddl_type};"
                )

    ensure_columns(
        "top_ups",
        {
            "provider_payload": "TEXT",
            "source_status": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_order_type": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_payment_type": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_paid_at": "BIGINT NOT NULL DEFAULT 0",
            "source_failed_at": "BIGINT NOT NULL DEFAULT 0",
            "source_refund_at": "BIGINT NOT NULL DEFAULT 0",
            "source_refund_amount": "DECIMAL(20,8) NOT NULL DEFAULT 0",
            "source_bonus_amount": "DECIMAL(20,8) NOT NULL DEFAULT 0",
        },
    )
    ensure_columns(
        "subscription_orders",
        {
            "source_status": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_order_type": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_payment_type": "VARCHAR(32) NOT NULL DEFAULT ''",
            "source_paid_at": "BIGINT NOT NULL DEFAULT 0",
            "source_failed_at": "BIGINT NOT NULL DEFAULT 0",
            "source_refund_at": "BIGINT NOT NULL DEFAULT 0",
            "source_refund_amount": "DECIMAL(20,8) NOT NULL DEFAULT 0",
            "source_bonus_amount": "DECIMAL(20,8) NOT NULL DEFAULT 0",
        },
    )
    ensure_columns(
        "workspace_teams",
        {"closed_at": "BIGINT NOT NULL DEFAULT 0"},
    )

    # These options are native NewAPI pricing/runtime state. They are not
    # represented as independent rows in the Sub2API export, while the
    # transformed bundle does carry the source model price card and billing
    # expressions. Keep an existing reviewed value when an authoritative
    # replacement is applied so clearing the user tables cannot silently turn
    # the public price card or image/audio billing into an empty map.
    preserved_native_option_keys = {
        "ModelRatio",
        "CompletionRatio",
        "CacheRatio",
        "CreateCacheRatio",
        "ImageRatio",
        "AudioRatio",
        "AudioCompletionRatio",
        "LegacyAccessTokenRetireAt",
        "theme.frontend",
    }
    preserved_native_options: dict[str, str] = {}
    if authoritative_replace:
        existing_options = target.query_json(
            "SELECT \"key\", \"value\" FROM options"
            if dialect == "postgres"
            else "SELECT `key`, `value` FROM options"
            if dialect == "mysql"
            else "SELECT key, value FROM options"
        )
        preserved_native_options = {
            str(row.get("key") or ""): str(row.get("value") or "")
            for row in existing_options
            if str(row.get("key") or "") in preserved_native_option_keys
        }

    # Older NewAPI targets predate the login-alias compatibility model. Create
    # it inside the same migration transaction so a resumed rehearsal cannot
    # fail before the first alias upsert. The application also AutoMigrates the
    # model on startup, but the ETL must be self-sufficient for an offline
    # target and for PostgreSQL/MySQL cutovers.
    if dialect == "sqlite":
        stmts.extend([
            "CREATE TABLE IF NOT EXISTS legacy_login_aliases (id INTEGER PRIMARY KEY AUTOINCREMENT, alias TEXT NOT NULL, user_id INTEGER NOT NULL, source TEXT NOT NULL DEFAULT 'sub2api', created_at DATETIME, UNIQUE(alias, user_id));",
            "CREATE INDEX IF NOT EXISTS idx_legacy_login_alias ON legacy_login_aliases(alias, user_id);",
        ])
    elif dialect == "postgres":
        stmts.extend([
            'CREATE TABLE IF NOT EXISTS "legacy_login_aliases" ("id" BIGSERIAL PRIMARY KEY, "alias" VARCHAR(128) NOT NULL, "user_id" INTEGER NOT NULL, "source" VARCHAR(32) NOT NULL DEFAULT \'sub2api\', "created_at" TIMESTAMPTZ, CONSTRAINT "idx_legacy_login_alias_owner" UNIQUE ("alias", "user_id"));',
            'CREATE INDEX IF NOT EXISTS "idx_legacy_login_alias" ON "legacy_login_aliases" ("alias", "user_id");',
        ])
    elif dialect == "mysql":
        stmts.extend([
            "CREATE TABLE IF NOT EXISTS `legacy_login_aliases` (`id` BIGINT AUTO_INCREMENT PRIMARY KEY, `alias` VARCHAR(128) NOT NULL, `user_id` INT NOT NULL, `source` VARCHAR(32) NOT NULL DEFAULT 'sub2api', `created_at` DATETIME NULL, UNIQUE KEY `idx_legacy_login_alias_owner` (`alias`, `user_id`));",
        ])
    platform_quota_table = resolve_platform_quota_table(target)

    if dialect == "mysql":
        # Ensure case-sensitive username uniqueness on MySQL so case-distinct legacy login names never collide
        stmts.append("ALTER TABLE `users` MODIFY COLUMN `username` VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;")
        stmts.append("ALTER TABLE `tokens` MODIFY COLUMN `key` VARCHAR(128);")
    elif dialect == "postgres":
        stmts.append('ALTER TABLE "tokens" ALTER COLUMN "key" TYPE VARCHAR(128);')

    if authoritative_replace:
        # The frozen DC9 snapshot is the sole source of truth for the cutover
        # target. Delete dependent rows first so this remains safe when a
        # production schema enables foreign-key checks. Static NewAPI tables
        # such as channels and groups are deliberately preserved and are
        # handled by their own provider/configuration migration. Native
        # pricing options captured above are restored after the source options
        # are upserted.
        replace_tables = (
            "options",
            "workspace_invites",
            "workspace_members",
            "workspace_personal_keys",
            "user_allowed_groups",
            platform_quota_table,
            "legacy_login_aliases",
            "affiliate_ledgers",
            "two_fas",
            "user_subscriptions",
            "subscription_orders",
            "top_ups",
            "redemptions",
            "tokens",
            "workspace_teams",
            "users",
            "subscription_plans",
        )
        for table in replace_tables:
            stmts.append(f"DELETE FROM {_quote_ident(table, dialect)};")

    # Clear NewAPI's initial bootstrap root account ONLY if its id/username conflicts with migrated user #1
    u1 = next((u for u in bundle["users"] if int(u["id"]) == 1), None)
    if u1:
        u1_name_lit = _sql_literal(u1["username"], dialect)
        qu = _quote_ident("users", dialect)
        stmts.append(f"DELETE FROM {qu} WHERE id <> 1 AND username = {u1_name_lit};")

    # Remove stale pre-ETL personal/member bindings for migrated user IDs so re-runs stay 1-to-1 idempotent
    migrated_uids = [int(u["id"]) for u in bundle["users"]]
    if migrated_uids:
        uid_csv = ", ".join(str(i) for i in migrated_uids)
        stmts.append(f"DELETE FROM {_quote_ident('workspace_personal_keys', dialect)} WHERE user_id IN ({uid_csv});")
        stmts.append(f"DELETE FROM {_quote_ident('workspace_members', dialect)} WHERE user_id IN ({uid_csv});")
        stmts.append(f"DELETE FROM {_quote_ident('user_allowed_groups', dialect)} WHERE user_id IN ({uid_csv});")
        stmts.append(f"DELETE FROM {_quote_ident(platform_quota_table, dialect)} WHERE user_id IN ({uid_csv});")
        stmts.append(f"DELETE FROM {_quote_ident('legacy_login_aliases', dialect)} WHERE user_id IN ({uid_csv});")

    migrated_team_ids = [int(t["id"]) for t in bundle["workspace_teams"]]
    if migrated_team_ids:
        tid_csv = ", ".join(str(i) for i in migrated_team_ids)
        stmts.append(f"DELETE FROM {_quote_ident('workspace_invites', dialect)} WHERE team_id IN ({tid_csv});")

    merged_options = dict(bundle["options"])
    for key, value in preserved_native_options.items():
        merged_options.setdefault(key, value)
    option_rows = [{"key": k, "value": v} for k, v in sorted(merged_options.items())]
    stmts.extend(build_upsert_sql("options", ["key", "value"], ["key"], option_rows, dialect))

    user_cols = [
        "id", "username", "password", "display_name", "pricing_site", "registration_site", "role", "status", "email",
        "github_id", "discord_id", "oidc_id", "wechat_id", "telegram_id", "linux_do_id",
        "quota", "frozen_balance", "used_quota", "request_count", "group", "signup_source", "concurrency", "last_active_at",
        "restrict_public_groups", "allowed_groups", "balance_notify_enabled", "balance_notify_threshold_type",
        "balance_notify_threshold", "balance_notify_extra_emails", "total_recharged", "rpm_limit", "aff_code", "aff_count",
        "aff_quota", "aff_frozen_quota", "aff_history", "aff_rebate_rate_percent", "inviter_id", "setting", "remark", "stripe_customer",
        "created_at", "last_login_at", "auth_version", "deleted_at",
    ]
    stmts.extend(build_upsert_sql("users", user_cols, ["id"], bundle["users"], dialect))

    legacy_login_alias_cols = ["alias", "user_id", "source"]
    stmts.extend(
        build_upsert_sql(
            "legacy_login_aliases",
            legacy_login_alias_cols,
            ["alias", "user_id"],
            bundle.get("legacy_login_aliases", []),
            dialect,
        )
    )

    allowed_group_cols = ["user_id", "group_id", "group_name"]
    stmts.extend(build_upsert_sql("user_allowed_groups", allowed_group_cols, ["user_id", "group_id"], bundle.get("user_allowed_groups", []), dialect))

    platform_quota_cols = [
        "user_id", "platform", "daily_limit", "weekly_limit", "monthly_limit",
        "daily_usage", "weekly_usage", "monthly_usage", "daily_window_start",
        "weekly_window_start", "monthly_window_start", "deleted_at",
    ]
    stmts.extend(build_upsert_sql(platform_quota_table, platform_quota_cols, ["user_id", "platform"], bundle.get("user_platform_quotas", []), dialect))

    affiliate_ledger_cols = [
        "id", "user_id", "source_user_id", "source_order_id", "source_order_type", "trade_no",
        "action", "amount", "payment_amount", "payment_currency", "rebate_rate_percent",
        "frozen_until", "operation_id", "balance_after", "aff_quota_after",
        "aff_frozen_quota_after", "aff_history_quota_after", "created_at", "updated_at",
    ]
    stmts.extend(build_upsert_sql("affiliate_ledgers", affiliate_ledger_cols, ["id"], bundle.get("affiliate_ledgers", []), dialect))

    if bundle["two_fas"]:
        twofa_cols = ["user_id", "secret", "is_enabled", "failed_attempts", "created_at", "updated_at"]
        stmts.extend(build_upsert_sql("two_fas", twofa_cols, ["user_id"], bundle["two_fas"], dialect))

    plan_cols = [
        "id", "title", "subtitle", "price_amount", "currency", "duration_unit", "duration_value",
        "custom_seconds", "enabled", "sort_order", "allow_balance_pay", "allow_wallet_overflow",
        "stripe_price_id", "creem_product_id", "waffo_pancake_product_id", "max_purchase_per_user",
        "upgrade_group", "downgrade_group", "total_amount", "funding_scope", "seat_limit",
        "weekly_amount", "quota_reset_period", "quota_reset_custom_seconds", "created_at", "updated_at",
    ]
    stmts.extend(build_upsert_sql("subscription_plans", plan_cols, ["id"], bundle["subscription_plans"], dialect))

    team_cols = ["id", "owner_user_id", "name", "seat_limit", "closed_at", "created_at"]
    clean_teams = [{c: t[c] for c in team_cols} for t in bundle["workspace_teams"]]
    stmts.extend(build_upsert_sql("workspace_teams", team_cols, ["id"], clean_teams, dialect))

    token_cols = [
        "id", "user_id", "workspace_user_id", "key", "status", "name", "created_time",
        "accessed_time", "expired_time", "remain_quota", "unlimited_quota",
        "model_limits_enabled", "model_limits", "allow_ips", "used_quota", "group",
        "cross_group_retry", "auto_groups", "allow_user_quota_query", "deleted_at",
    ]
    clean_tokens = [{c: t[c] for c in token_cols} for t in bundle["tokens"]]
    stmts.extend(build_upsert_sql("tokens", token_cols, ["id"], clean_tokens, dialect))

    stmts.extend(
        build_upsert_sql(
            "workspace_personal_keys",
            ["user_id", "token_id"],
            ["user_id"],
            bundle["workspace_personal_keys"],
            dialect,
        )
    )

    member_cols = [
        "user_id", "team_id", "token_id", "status", "weekly_quota_limit",
        "weekly_quota_used", "weekly_reset_at", "created_at",
    ]
    stmts.extend(build_upsert_sql("workspace_members", member_cols, ["user_id"], bundle["workspace_members"], dialect))

    invite_cols = ["hash", "team_id", "expires_at", "used_by", "code_encrypted"]
    stmts.extend(build_upsert_sql("workspace_invites", invite_cols, ["hash"], bundle["workspace_invites"], dialect))

    sub_cols = [
        "id", "user_id", "team_id", "plan_id", "amount_total", "amount_used",
        "weekly_amount", "weekly_used", "weekly_reset_at", "start_time", "end_time",
        "status", "source", "last_reset_time", "next_reset_time", "upgrade_group",
        "prev_user_group", "downgrade_group", "allow_wallet_overflow", "created_at", "updated_at",
    ]
    stmts.extend(build_upsert_sql("user_subscriptions", sub_cols, ["id"], bundle["user_subscriptions"], dialect))

    topup_cols = [
        "id", "user_id", "amount", "money", "trade_no", "payment_method",
        "payment_provider", "create_time", "complete_time", "status", "provider_payload",
        "source_status", "source_order_type", "source_payment_type", "source_paid_at",
        "source_failed_at", "source_refund_at", "source_refund_amount", "source_bonus_amount",
    ]
    stmts.extend(build_upsert_sql("top_ups", topup_cols, ["id"], bundle["top_ups"], dialect))

    sub_order_cols = [
        "id", "user_id", "plan_id", "money", "currency", "funding_scope", "seat_limit",
        "weekly_amount", "team_name", "team_id", "trade_no", "payment_method",
        "payment_provider", "status", "create_time", "complete_time", "provider_payload",
        "source_status", "source_order_type", "source_payment_type", "source_paid_at",
        "source_failed_at", "source_refund_at", "source_refund_amount", "source_bonus_amount",
    ]
    stmts.extend(build_upsert_sql("subscription_orders", sub_order_cols, ["id"], bundle["subscription_orders"], dialect))

    redeem_cols = [
        "id", "user_id", "key", "status", "name", "quota", "created_time",
        "redeemed_time", "used_user_id", "expired_time", "deleted_at",
    ]
    stmts.extend(build_upsert_sql("redemptions", redeem_cols, ["id"], bundle["redemptions"], dialect))

    # Synchronize PostgreSQL serial sequences so post-cutover inserts never collide
    if dialect == "postgres":
        for seq_tbl in (
            "users", "affiliate_ledgers", "tokens", "subscription_plans", "workspace_teams",
            "user_subscriptions", "top_ups", "subscription_orders", "redemptions", "two_fas",
        ):
            stmts.append(
                f"SELECT setval(pg_get_serial_sequence('{seq_tbl}', 'id'), "
                f"GREATEST(COALESCE((SELECT MAX(id) FROM \"{seq_tbl}\"), 1), 1), true) "
                f"WHERE pg_get_serial_sequence('{seq_tbl}', 'id') IS NOT NULL;"
            )

    target.execute_script(stmts)

    return {
        "options": len(option_rows),
        "users": len(bundle["users"]),
        "legacy_login_aliases": len(bundle.get("legacy_login_aliases", [])),
        "user_allowed_groups": len(bundle.get("user_allowed_groups", [])),
        "user_platform_quotas": len(bundle.get("user_platform_quotas", [])),
        "affiliate_ledgers": len(bundle.get("affiliate_ledgers", [])),
        "two_fas": len(bundle["two_fas"]),
        "subscription_plans": len(bundle["subscription_plans"]),
        "workspace_teams": len(bundle["workspace_teams"]),
        "tokens": len(bundle["tokens"]),
        "workspace_personal_keys": len(bundle["workspace_personal_keys"]),
        "workspace_members": len(bundle["workspace_members"]),
        "workspace_invites": len(bundle["workspace_invites"]),
        "user_subscriptions": len(bundle["user_subscriptions"]),
        "top_ups": len(bundle["top_ups"]),
        "subscription_orders": len(bundle["subscription_orders"]),
        "redemptions": len(bundle["redemptions"]),
    }


def _dc9_history_ddl(dialect: str) -> list[str]:
    """Create additive compatibility tables for source-only history semantics."""

    if dialect == "sqlite":
        return [
            "CREATE TABLE IF NOT EXISTS realyu_dc9_history_rows (source_table TEXT NOT NULL, source_key TEXT NOT NULL, row_sha256 TEXT NOT NULL, source_row TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL DEFAULT '', PRIMARY KEY(source_table, source_key, row_sha256));",
            "CREATE TABLE IF NOT EXISTS realyu_usage_billing_dedup (id INTEGER PRIMARY KEY, request_id TEXT NOT NULL, api_key_id INTEGER NOT NULL, request_fingerprint TEXT NOT NULL, created_at INTEGER NOT NULL, archived_at INTEGER NOT NULL DEFAULT 0, UNIQUE(request_id, api_key_id));",
            "CREATE TABLE IF NOT EXISTS realyu_usage_billing_dedup_archive (request_id TEXT NOT NULL, api_key_id INTEGER NOT NULL, request_fingerprint TEXT NOT NULL, created_at INTEGER NOT NULL, archived_at INTEGER NOT NULL, PRIMARY KEY(request_id, api_key_id));",
            "CREATE TABLE IF NOT EXISTS realyu_funding_requests (request_id TEXT NOT NULL, api_key_id INTEGER NOT NULL, actor_user_id INTEGER NOT NULL, payer_user_id INTEGER NOT NULL, team_id INTEGER NOT NULL DEFAULT 0, subscription_id INTEGER NOT NULL DEFAULT 0, weekly_reset_at INTEGER NOT NULL DEFAULT 0, request_fingerprint TEXT NOT NULL, status TEXT NOT NULL, subscription_quota INTEGER NOT NULL DEFAULT 0, wallet_quota INTEGER NOT NULL DEFAULT 0, target_quota INTEGER NOT NULL DEFAULT 0, allow_wallet_overflow INTEGER NOT NULL DEFAULT 0, member_cap_exempt INTEGER NOT NULL DEFAULT 0, overage_quota INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY(request_id, api_key_id));",
            "CREATE TABLE IF NOT EXISTS realyu_legacy_self_usage (source_log_id INTEGER PRIMARY KEY, actor_user_id INTEGER NOT NULL, scope TEXT NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, cost_quota INTEGER NOT NULL, duration_ms INTEGER NOT NULL, created_at INTEGER NOT NULL, fact_sha256 TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL);",
            "CREATE TABLE IF NOT EXISTS realyu_legacy_team_usage (source_log_id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL, actor_user_id INTEGER NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, cost_quota INTEGER NOT NULL, duration_ms INTEGER NOT NULL, created_at INTEGER NOT NULL, snapshot_sha256 TEXT NOT NULL);",
            "CREATE TABLE IF NOT EXISTS realyu_legacy_team_usage_orphans (source_log_id INTEGER PRIMARY KEY, source_team_id INTEGER NOT NULL, source_owner_id INTEGER NOT NULL, source_actor_id INTEGER NOT NULL DEFAULT 0, source_token_id INTEGER NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, cost_quota INTEGER NOT NULL, duration_ms INTEGER NOT NULL, created_at INTEGER NOT NULL, snapshot_sha256 TEXT NOT NULL, reason_code TEXT NOT NULL);",
            "CREATE TABLE IF NOT EXISTS realyu_legacy_usage_details (source_log_id INTEGER PRIMARY KEY, cache_read_tokens INTEGER, cache_creation_tokens INTEGER, input_tokens_total INTEGER, usage_semantic TEXT NOT NULL, fact_sha256 TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL);",
            "CREATE TABLE IF NOT EXISTS realyu_legacy_deleted_actor_usage (source_log_id INTEGER PRIMARY KEY, source_actor_id INTEGER NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, cost_quota INTEGER NOT NULL, duration_ms INTEGER NOT NULL, created_at INTEGER NOT NULL, fact_sha256 TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL);",
            "CREATE TABLE IF NOT EXISTS realyu_payment_audit_logs (id INTEGER PRIMARY KEY, order_id TEXT NOT NULL, action TEXT NOT NULL, operator TEXT NOT NULL, created_at INTEGER NOT NULL, UNIQUE(order_id, action));",
            "CREATE TABLE IF NOT EXISTS realyu_history_audit_logs (id INTEGER PRIMARY KEY, created_at INTEGER NOT NULL, actor_user_id INTEGER NOT NULL DEFAULT 0, actor_email TEXT NOT NULL DEFAULT '', actor_role TEXT NOT NULL DEFAULT '', auth_method TEXT NOT NULL DEFAULT '', credential_masked TEXT NOT NULL DEFAULT '', action TEXT NOT NULL DEFAULT '', method TEXT NOT NULL DEFAULT '', path TEXT NOT NULL DEFAULT '', request_id TEXT NOT NULL DEFAULT '', status_code INTEGER NOT NULL DEFAULT 0, latency_ms INTEGER NOT NULL DEFAULT 0, extra TEXT NOT NULL DEFAULT '{}');",
            "CREATE TABLE IF NOT EXISTS realyu_usage_history_imports (source_sha256 TEXT PRIMARY KEY, installation_id TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, imported_usage_rows INTEGER NOT NULL, imported_attribution_rows INTEGER NOT NULL, imported_dedup_rows INTEGER NOT NULL, imported_funding_rows INTEGER NOT NULL, imported_legacy_rows INTEGER NOT NULL, source_started_at INTEGER NOT NULL, source_ended_at INTEGER NOT NULL, created_at INTEGER NOT NULL);",
        ]
    if dialect == "postgres":
        return [
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_history_rows" ("source_table" VARCHAR(128) NOT NULL, "source_key" VARCHAR(255) NOT NULL, "row_sha256" CHAR(64) NOT NULL, "source_row" JSONB NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', PRIMARY KEY("source_table", "source_key", "row_sha256"));',
            'CREATE TABLE IF NOT EXISTS "realyu_usage_billing_dedup" ("id" BIGINT PRIMARY KEY, "request_id" VARCHAR(255) NOT NULL, "api_key_id" BIGINT NOT NULL, "request_fingerprint" VARCHAR(64) NOT NULL, "created_at" BIGINT NOT NULL, "archived_at" BIGINT NOT NULL DEFAULT 0, UNIQUE("request_id", "api_key_id"));',
            'CREATE TABLE IF NOT EXISTS "realyu_usage_billing_dedup_archive" ("request_id" VARCHAR(255) NOT NULL, "api_key_id" BIGINT NOT NULL, "request_fingerprint" VARCHAR(64) NOT NULL, "created_at" BIGINT NOT NULL, "archived_at" BIGINT NOT NULL, PRIMARY KEY("request_id", "api_key_id"));',
            'CREATE TABLE IF NOT EXISTS "realyu_funding_requests" ("request_id" VARCHAR(256) NOT NULL, "api_key_id" BIGINT NOT NULL, "actor_user_id" BIGINT NOT NULL, "payer_user_id" BIGINT NOT NULL, "team_id" BIGINT NOT NULL DEFAULT 0, "subscription_id" BIGINT NOT NULL DEFAULT 0, "weekly_reset_at" BIGINT NOT NULL DEFAULT 0, "request_fingerprint" VARCHAR(255) NOT NULL, "status" VARCHAR(16) NOT NULL, "subscription_quota" BIGINT NOT NULL DEFAULT 0, "wallet_quota" BIGINT NOT NULL DEFAULT 0, "target_quota" BIGINT NOT NULL DEFAULT 0, "allow_wallet_overflow" BOOLEAN NOT NULL DEFAULT FALSE, "member_cap_exempt" BOOLEAN NOT NULL DEFAULT FALSE, "overage_quota" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL, "updated_at" BIGINT NOT NULL, PRIMARY KEY("request_id", "api_key_id"));',
            'CREATE TABLE IF NOT EXISTS "realyu_legacy_self_usage" ("source_log_id" BIGINT PRIMARY KEY, "actor_user_id" BIGINT NOT NULL, "scope" TEXT NOT NULL, "model" TEXT NOT NULL, "input_tokens" BIGINT NOT NULL, "output_tokens" BIGINT NOT NULL, "cost_quota" BIGINT NOT NULL, "duration_ms" BIGINT NOT NULL, "created_at" BIGINT NOT NULL, "fact_sha256" CHAR(64) NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS "realyu_legacy_team_usage" ("source_log_id" BIGINT PRIMARY KEY, "team_id" BIGINT NOT NULL, "actor_user_id" BIGINT NOT NULL, "model" TEXT NOT NULL, "input_tokens" BIGINT NOT NULL, "output_tokens" BIGINT NOT NULL, "cost_quota" BIGINT NOT NULL, "duration_ms" BIGINT NOT NULL, "created_at" BIGINT NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS "realyu_legacy_team_usage_orphans" ("source_log_id" BIGINT PRIMARY KEY, "source_team_id" BIGINT NOT NULL, "source_owner_id" BIGINT NOT NULL, "source_actor_id" BIGINT NOT NULL DEFAULT 0, "source_token_id" BIGINT NOT NULL, "model" TEXT NOT NULL, "input_tokens" BIGINT NOT NULL, "output_tokens" BIGINT NOT NULL, "cost_quota" BIGINT NOT NULL, "duration_ms" BIGINT NOT NULL, "created_at" BIGINT NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL, "reason_code" TEXT NOT NULL);',
            'CREATE TABLE IF NOT EXISTS "realyu_legacy_usage_details" ("source_log_id" BIGINT PRIMARY KEY, "cache_read_tokens" BIGINT, "cache_creation_tokens" BIGINT, "input_tokens_total" BIGINT, "usage_semantic" TEXT NOT NULL, "fact_sha256" CHAR(64) NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS "realyu_legacy_deleted_actor_usage" ("source_log_id" BIGINT PRIMARY KEY, "source_actor_id" BIGINT NOT NULL, "model" TEXT NOT NULL, "input_tokens" BIGINT NOT NULL, "output_tokens" BIGINT NOT NULL, "cost_quota" BIGINT NOT NULL, "duration_ms" BIGINT NOT NULL, "created_at" BIGINT NOT NULL, "fact_sha256" CHAR(64) NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS "realyu_payment_audit_logs" ("id" BIGINT PRIMARY KEY, "order_id" VARCHAR(64) NOT NULL, "action" VARCHAR(50) NOT NULL, "operator" VARCHAR(100) NOT NULL, "created_at" BIGINT NOT NULL, UNIQUE("order_id", "action"));',
            'CREATE TABLE IF NOT EXISTS "realyu_history_audit_logs" ("id" BIGINT PRIMARY KEY, "created_at" BIGINT NOT NULL, "actor_user_id" BIGINT NOT NULL DEFAULT 0, "actor_email" TEXT NOT NULL DEFAULT \'\', "actor_role" TEXT NOT NULL DEFAULT \'\', "auth_method" TEXT NOT NULL DEFAULT \'\', "credential_masked" TEXT NOT NULL DEFAULT \'\', "action" TEXT NOT NULL DEFAULT \'\', "method" TEXT NOT NULL DEFAULT \'\', "path" TEXT NOT NULL DEFAULT \'\', "request_id" TEXT NOT NULL DEFAULT \'\', "status_code" INTEGER NOT NULL DEFAULT 0, "latency_ms" BIGINT NOT NULL DEFAULT 0, "extra" JSONB NOT NULL DEFAULT \'{}\');',
            'CREATE TABLE IF NOT EXISTS "realyu_usage_history_imports" ("source_sha256" CHAR(64) PRIMARY KEY, "installation_id" TEXT NOT NULL, "manifest_sha256" CHAR(64) NOT NULL, "imported_usage_rows" BIGINT NOT NULL, "imported_attribution_rows" BIGINT NOT NULL, "imported_dedup_rows" BIGINT NOT NULL, "imported_funding_rows" BIGINT NOT NULL, "imported_legacy_rows" BIGINT NOT NULL, "source_started_at" BIGINT NOT NULL, "source_ended_at" BIGINT NOT NULL, "created_at" BIGINT NOT NULL);',
        ]
    if dialect == "mysql":
        return [
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_history_rows` (`source_table` VARCHAR(128) NOT NULL, `source_key` VARCHAR(255) NOT NULL, `row_sha256` CHAR(64) NOT NULL, `source_row` JSON NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL DEFAULT \'\', PRIMARY KEY (`source_table`, `source_key`, `row_sha256`));',
            'CREATE TABLE IF NOT EXISTS `realyu_usage_billing_dedup` (`id` BIGINT PRIMARY KEY, `request_id` VARCHAR(255) NOT NULL, `api_key_id` BIGINT NOT NULL, `request_fingerprint` VARCHAR(64) NOT NULL, `created_at` BIGINT NOT NULL, `archived_at` BIGINT NOT NULL DEFAULT 0, UNIQUE KEY `uq_realyu_dedup_request_key` (`request_id`, `api_key_id`));',
            'CREATE TABLE IF NOT EXISTS `realyu_usage_billing_dedup_archive` (`request_id` VARCHAR(255) NOT NULL, `api_key_id` BIGINT NOT NULL, `request_fingerprint` VARCHAR(64) NOT NULL, `created_at` BIGINT NOT NULL, `archived_at` BIGINT NOT NULL, PRIMARY KEY (`request_id`, `api_key_id`));',
            'CREATE TABLE IF NOT EXISTS `realyu_funding_requests` (`request_id` VARCHAR(256) NOT NULL, `api_key_id` BIGINT NOT NULL, `actor_user_id` BIGINT NOT NULL, `payer_user_id` BIGINT NOT NULL, `team_id` BIGINT NOT NULL DEFAULT 0, `subscription_id` BIGINT NOT NULL DEFAULT 0, `weekly_reset_at` BIGINT NOT NULL DEFAULT 0, `request_fingerprint` VARCHAR(255) NOT NULL, `status` VARCHAR(16) NOT NULL, `subscription_quota` BIGINT NOT NULL DEFAULT 0, `wallet_quota` BIGINT NOT NULL DEFAULT 0, `target_quota` BIGINT NOT NULL DEFAULT 0, `allow_wallet_overflow` BOOLEAN NOT NULL DEFAULT FALSE, `member_cap_exempt` BOOLEAN NOT NULL DEFAULT FALSE, `overage_quota` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL, `updated_at` BIGINT NOT NULL, PRIMARY KEY (`request_id`, `api_key_id`));',
            'CREATE TABLE IF NOT EXISTS `realyu_legacy_self_usage` (`source_log_id` BIGINT PRIMARY KEY, `actor_user_id` BIGINT NOT NULL, `scope` TEXT NOT NULL, `model` TEXT NOT NULL, `input_tokens` BIGINT NOT NULL, `output_tokens` BIGINT NOT NULL, `cost_quota` BIGINT NOT NULL, `duration_ms` BIGINT NOT NULL, `created_at` BIGINT NOT NULL, `fact_sha256` CHAR(64) NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_legacy_team_usage` (`source_log_id` BIGINT PRIMARY KEY, `team_id` BIGINT NOT NULL, `actor_user_id` BIGINT NOT NULL, `model` TEXT NOT NULL, `input_tokens` BIGINT NOT NULL, `output_tokens` BIGINT NOT NULL, `cost_quota` BIGINT NOT NULL, `duration_ms` BIGINT NOT NULL, `created_at` BIGINT NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_legacy_team_usage_orphans` (`source_log_id` BIGINT PRIMARY KEY, `source_team_id` BIGINT NOT NULL, `source_owner_id` BIGINT NOT NULL, `source_actor_id` BIGINT NOT NULL DEFAULT 0, `source_token_id` BIGINT NOT NULL, `model` TEXT NOT NULL, `input_tokens` BIGINT NOT NULL, `output_tokens` BIGINT NOT NULL, `cost_quota` BIGINT NOT NULL, `duration_ms` BIGINT NOT NULL, `created_at` BIGINT NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL, `reason_code` TEXT NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_legacy_usage_details` (`source_log_id` BIGINT PRIMARY KEY, `cache_read_tokens` BIGINT, `cache_creation_tokens` BIGINT, `input_tokens_total` BIGINT, `usage_semantic` TEXT NOT NULL, `fact_sha256` CHAR(64) NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_legacy_deleted_actor_usage` (`source_log_id` BIGINT PRIMARY KEY, `source_actor_id` BIGINT NOT NULL, `model` TEXT NOT NULL, `input_tokens` BIGINT NOT NULL, `output_tokens` BIGINT NOT NULL, `cost_quota` BIGINT NOT NULL, `duration_ms` BIGINT NOT NULL, `created_at` BIGINT NOT NULL, `fact_sha256` CHAR(64) NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_payment_audit_logs` (`id` BIGINT PRIMARY KEY, `order_id` VARCHAR(64) NOT NULL, `action` VARCHAR(50) NOT NULL, `operator` VARCHAR(100) NOT NULL, `created_at` BIGINT NOT NULL, UNIQUE KEY `uq_realyu_payment_audit` (`order_id`, `action`));',
            'CREATE TABLE IF NOT EXISTS `realyu_history_audit_logs` (`id` BIGINT PRIMARY KEY, `created_at` BIGINT NOT NULL, `actor_user_id` BIGINT NOT NULL DEFAULT 0, `actor_email` TEXT NOT NULL, `actor_role` TEXT NOT NULL, `auth_method` TEXT NOT NULL, `credential_masked` TEXT NOT NULL, `action` TEXT NOT NULL, `method` TEXT NOT NULL, `path` TEXT NOT NULL, `request_id` TEXT NOT NULL, `status_code` INTEGER NOT NULL DEFAULT 0, `latency_ms` BIGINT NOT NULL DEFAULT 0, `extra` JSON NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_usage_history_imports` (`source_sha256` CHAR(64) PRIMARY KEY, `installation_id` TEXT NOT NULL, `manifest_sha256` CHAR(64) NOT NULL, `imported_usage_rows` BIGINT NOT NULL, `imported_attribution_rows` BIGINT NOT NULL, `imported_dedup_rows` BIGINT NOT NULL, `imported_funding_rows` BIGINT NOT NULL, `imported_legacy_rows` BIGINT NOT NULL, `source_started_at` BIGINT NOT NULL, `source_ended_at` BIGINT NOT NULL, `created_at` BIGINT NOT NULL);',
        ]
    raise ValueError(f"Unsupported history target dialect {dialect}")


def _dc9_source_archive_ddl(dialect: str) -> list[str]:
    """Create typed, read-only DC9 source surfaces for fields without a
    native New API equivalent.

    The generic history envelope is the lossless fallback. These tables make
    the high-value source-only state directly queryable for admin reconciliation
    and future runtime adapters without exposing it through public DTOs.
    """
    if dialect == "sqlite":
        return [
            "CREATE TABLE IF NOT EXISTS realyu_dc9_source_settings (setting_key TEXT PRIMARY KEY, setting_value TEXT NOT NULL DEFAULT '', updated_at INTEGER NOT NULL DEFAULT 0, value_sha256 TEXT NOT NULL, redacted INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_announcement_reads (id INTEGER PRIMARY KEY, announcement_id INTEGER NOT NULL, user_id INTEGER NOT NULL, read_at INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_api_key_state (api_key_id INTEGER PRIMARY KEY, source_user_id INTEGER NOT NULL, source_group_id INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT '', rate_limit_1d INTEGER NOT NULL DEFAULT 0, rate_limit_5h INTEGER NOT NULL DEFAULT 0, rate_limit_7d INTEGER NOT NULL DEFAULT 0, usage_1d INTEGER NOT NULL DEFAULT 0, usage_5h INTEGER NOT NULL DEFAULT 0, usage_7d INTEGER NOT NULL DEFAULT 0, window_1d_start INTEGER NOT NULL DEFAULT 0, window_5h_start INTEGER NOT NULL DEFAULT 0, window_7d_start INTEGER NOT NULL DEFAULT 0, last_used_at INTEGER NOT NULL DEFAULT 0, expires_at INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, deleted_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_account_state (account_id INTEGER PRIMARY KEY, platform TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT '', schedulable INTEGER NOT NULL DEFAULT 0, concurrency INTEGER NOT NULL DEFAULT 0, rate_multiplier TEXT NOT NULL DEFAULT '1', load_factor TEXT NOT NULL DEFAULT '0', priority INTEGER NOT NULL DEFAULT 0, rate_limited_at INTEGER NOT NULL DEFAULT 0, rate_limit_reset_at INTEGER NOT NULL DEFAULT 0, overload_until INTEGER NOT NULL DEFAULT 0, temp_unschedulable_until INTEGER NOT NULL DEFAULT 0, temp_unschedulable_reason TEXT NOT NULL DEFAULT '', session_window_start INTEGER NOT NULL DEFAULT 0, session_window_end INTEGER NOT NULL DEFAULT 0, session_window_status TEXT NOT NULL DEFAULT '', parent_account_id INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, deleted_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_key_scopes (api_key_id INTEGER PRIMARY KEY, actor_user_id INTEGER NOT NULL DEFAULT 0, payer_user_id INTEGER NOT NULL DEFAULT 0, team_id INTEGER NOT NULL DEFAULT 0, access_mode TEXT NOT NULL DEFAULT '', access_mode_managed INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_personal_access (user_id INTEGER PRIMARY KEY, default_key_id INTEGER NOT NULL DEFAULT 0, default_managed INTEGER NOT NULL DEFAULT 0, funding_group_id INTEGER NOT NULL DEFAULT 0, funding_managed INTEGER NOT NULL DEFAULT 0, gemini_key_id INTEGER NOT NULL DEFAULT 0, gemini_managed INTEGER NOT NULL DEFAULT 0, gemini_setup_ambiguous INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_order_states (order_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL DEFAULT 0, order_type TEXT NOT NULL DEFAULT '', raw_status TEXT NOT NULL DEFAULT '', normalized_status TEXT NOT NULL DEFAULT '', payment_type TEXT NOT NULL DEFAULT '', payment_provider TEXT NOT NULL DEFAULT '', provider_key TEXT NOT NULL DEFAULT '', provider_instance_id TEXT NOT NULL DEFAULT '', out_trade_no TEXT NOT NULL DEFAULT '', payment_trade_no TEXT NOT NULL DEFAULT '', amount TEXT NOT NULL DEFAULT '0', pay_amount TEXT NOT NULL DEFAULT '0', fee_rate TEXT NOT NULL DEFAULT '0', bonus_amount TEXT NOT NULL DEFAULT '0', refund_amount TEXT NOT NULL DEFAULT '0', plan_id INTEGER NOT NULL DEFAULT 0, subscription_group_id INTEGER NOT NULL DEFAULT 0, subscription_days INTEGER NOT NULL DEFAULT 0, expires_at INTEGER NOT NULL DEFAULT 0, paid_at INTEGER NOT NULL DEFAULT 0, completed_at INTEGER NOT NULL DEFAULT 0, failed_at INTEGER NOT NULL DEFAULT 0, refund_at INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, provider_snapshot TEXT NOT NULL DEFAULT '', snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_subscription_state (subscription_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL DEFAULT 0, group_id INTEGER NOT NULL DEFAULT 0, starts_at INTEGER NOT NULL DEFAULT 0, expires_at INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '', daily_window_start INTEGER NOT NULL DEFAULT 0, weekly_window_start INTEGER NOT NULL DEFAULT 0, monthly_window_start INTEGER NOT NULL DEFAULT 0, daily_usage_usd TEXT NOT NULL DEFAULT '0', weekly_usage_usd TEXT NOT NULL DEFAULT '0', monthly_usage_usd TEXT NOT NULL DEFAULT '0', assigned_by INTEGER NOT NULL DEFAULT 0, assigned_at INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, deleted_at INTEGER NOT NULL DEFAULT 0, realyu_archived_term TEXT NOT NULL DEFAULT '', weekly_limit_override_usd TEXT NOT NULL DEFAULT '0', snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_subscription_projection_state (subscription_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL DEFAULT 0, team_id INTEGER NOT NULL DEFAULT 0, amount_total INTEGER NOT NULL DEFAULT 0, amount_used INTEGER NOT NULL DEFAULT 0, weekly_amount INTEGER NOT NULL DEFAULT 0, weekly_used INTEGER NOT NULL DEFAULT 0, weekly_reset_at INTEGER NOT NULL DEFAULT 0, start_time INTEGER NOT NULL DEFAULT 0, end_time INTEGER NOT NULL DEFAULT 0, purchase_price_cents INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', allow_wallet_overflow INTEGER NOT NULL DEFAULT 0, purchase_title TEXT NOT NULL DEFAULT '', group_id INTEGER NOT NULL DEFAULT 0, billing_user_id INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_team_state (team_id INTEGER PRIMARY KEY, owner_user_id INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL DEFAULT '', historical_quota TEXT NOT NULL DEFAULT '0', closed_at INTEGER NOT NULL DEFAULT 0, seat_limit INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_redemption_history (redemption_id INTEGER PRIMARY KEY, code_sha256 TEXT NOT NULL DEFAULT '', code_present INTEGER NOT NULL DEFAULT 0, type TEXT NOT NULL DEFAULT '', value TEXT NOT NULL DEFAULT '0', status TEXT NOT NULL DEFAULT '', used_by INTEGER NOT NULL DEFAULT 0, used_at INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', group_id INTEGER NOT NULL DEFAULT 0, validity_days INTEGER NOT NULL DEFAULT 0, expires_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_affiliate_state (user_id INTEGER PRIMARY KEY, aff_code TEXT NOT NULL DEFAULT '', inviter_id INTEGER NOT NULL DEFAULT 0, aff_count INTEGER NOT NULL DEFAULT 0, aff_quota INTEGER NOT NULL DEFAULT 0, aff_history_quota INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, aff_rebate_rate_percent TEXT NOT NULL DEFAULT '0', aff_code_custom TEXT NOT NULL DEFAULT '', aff_frozen_quota INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_team_audit (id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL DEFAULT 0, actor_user_id INTEGER NOT NULL DEFAULT 0, target_user_id INTEGER NOT NULL DEFAULT 0, action TEXT NOT NULL DEFAULT '', old_value TEXT NOT NULL DEFAULT '', new_value TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_team_member_history (team_id INTEGER NOT NULL, user_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT '', weekly_cap_quota INTEGER NOT NULL DEFAULT 0, nickname TEXT NOT NULL DEFAULT '', weekly_cap_unlimited INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '', PRIMARY KEY(team_id, user_id));",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_team_invite_history (source_key TEXT PRIMARY KEY, team_id INTEGER NOT NULL, code_hash TEXT NOT NULL DEFAULT '', expires_at INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL DEFAULT 0, encrypted_code_present INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '');",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_legacy_identity_history (source_user_id INTEGER NOT NULL, user_id INTEGER NOT NULL, login_name TEXT NOT NULL DEFAULT '', email_verified_at INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL DEFAULT 0, snapshot_sha256 TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '', PRIMARY KEY(source_user_id, user_id, login_name));",
            "CREATE TABLE IF NOT EXISTS realyu_dc9_legacy_record_index (source_table TEXT NOT NULL, source_key TEXT NOT NULL, row_sha256 TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL DEFAULT '', PRIMARY KEY(source_table, source_key, row_sha256));",
        ]
    if dialect == "postgres":
        return [
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_source_settings" ("setting_key" VARCHAR(255) PRIMARY KEY, "setting_value" TEXT NOT NULL DEFAULT \'\', "updated_at" BIGINT NOT NULL DEFAULT 0, "value_sha256" CHAR(64) NOT NULL, "redacted" BOOLEAN NOT NULL DEFAULT FALSE, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_announcement_reads" ("id" BIGINT PRIMARY KEY, "announcement_id" BIGINT NOT NULL, "user_id" BIGINT NOT NULL, "read_at" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_api_key_state" ("api_key_id" BIGINT PRIMARY KEY, "source_user_id" BIGINT NOT NULL, "source_group_id" BIGINT NOT NULL DEFAULT 0, "name" TEXT NOT NULL DEFAULT \'\', "status" TEXT NOT NULL DEFAULT \'\', "rate_limit_1d" BIGINT NOT NULL DEFAULT 0, "rate_limit_5h" BIGINT NOT NULL DEFAULT 0, "rate_limit_7d" BIGINT NOT NULL DEFAULT 0, "usage_1d" BIGINT NOT NULL DEFAULT 0, "usage_5h" BIGINT NOT NULL DEFAULT 0, "usage_7d" BIGINT NOT NULL DEFAULT 0, "window_1d_start" BIGINT NOT NULL DEFAULT 0, "window_5h_start" BIGINT NOT NULL DEFAULT 0, "window_7d_start" BIGINT NOT NULL DEFAULT 0, "last_used_at" BIGINT NOT NULL DEFAULT 0, "expires_at" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "deleted_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_account_state" ("account_id" BIGINT PRIMARY KEY, "platform" TEXT NOT NULL DEFAULT \'\', "name" TEXT NOT NULL DEFAULT \'\', "status" TEXT NOT NULL DEFAULT \'\', "schedulable" BOOLEAN NOT NULL DEFAULT FALSE, "concurrency" BIGINT NOT NULL DEFAULT 0, "rate_multiplier" TEXT NOT NULL DEFAULT \'1\', "load_factor" TEXT NOT NULL DEFAULT \'0\', "priority" BIGINT NOT NULL DEFAULT 0, "rate_limited_at" BIGINT NOT NULL DEFAULT 0, "rate_limit_reset_at" BIGINT NOT NULL DEFAULT 0, "overload_until" BIGINT NOT NULL DEFAULT 0, "temp_unschedulable_until" BIGINT NOT NULL DEFAULT 0, "temp_unschedulable_reason" TEXT NOT NULL DEFAULT \'\', "session_window_start" BIGINT NOT NULL DEFAULT 0, "session_window_end" BIGINT NOT NULL DEFAULT 0, "session_window_status" TEXT NOT NULL DEFAULT \'\', "parent_account_id" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "deleted_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_key_scopes" ("api_key_id" BIGINT PRIMARY KEY, "actor_user_id" BIGINT NOT NULL DEFAULT 0, "payer_user_id" BIGINT NOT NULL DEFAULT 0, "team_id" BIGINT NOT NULL DEFAULT 0, "access_mode" TEXT NOT NULL DEFAULT \'\', "access_mode_managed" BOOLEAN NOT NULL DEFAULT FALSE, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_personal_access" ("user_id" BIGINT PRIMARY KEY, "default_key_id" BIGINT NOT NULL DEFAULT 0, "default_managed" BOOLEAN NOT NULL DEFAULT FALSE, "funding_group_id" BIGINT NOT NULL DEFAULT 0, "funding_managed" BOOLEAN NOT NULL DEFAULT FALSE, "gemini_key_id" BIGINT NOT NULL DEFAULT 0, "gemini_managed" BOOLEAN NOT NULL DEFAULT FALSE, "gemini_setup_ambiguous" BOOLEAN NOT NULL DEFAULT FALSE, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_order_states" ("order_id" BIGINT PRIMARY KEY, "user_id" BIGINT NOT NULL DEFAULT 0, "order_type" TEXT NOT NULL DEFAULT \'\', "raw_status" TEXT NOT NULL DEFAULT \'\', "normalized_status" TEXT NOT NULL DEFAULT \'\', "payment_type" TEXT NOT NULL DEFAULT \'\', "payment_provider" TEXT NOT NULL DEFAULT \'\', "provider_key" TEXT NOT NULL DEFAULT \'\', "provider_instance_id" TEXT NOT NULL DEFAULT \'\', "out_trade_no" TEXT NOT NULL DEFAULT \'\', "payment_trade_no" TEXT NOT NULL DEFAULT \'\', "amount" TEXT NOT NULL DEFAULT \'0\', "pay_amount" TEXT NOT NULL DEFAULT \'0\', "fee_rate" TEXT NOT NULL DEFAULT \'0\', "bonus_amount" TEXT NOT NULL DEFAULT \'0\', "refund_amount" TEXT NOT NULL DEFAULT \'0\', "plan_id" BIGINT NOT NULL DEFAULT 0, "subscription_group_id" BIGINT NOT NULL DEFAULT 0, "subscription_days" BIGINT NOT NULL DEFAULT 0, "expires_at" BIGINT NOT NULL DEFAULT 0, "paid_at" BIGINT NOT NULL DEFAULT 0, "completed_at" BIGINT NOT NULL DEFAULT 0, "failed_at" BIGINT NOT NULL DEFAULT 0, "refund_at" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "provider_snapshot" TEXT NOT NULL DEFAULT \'\', "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_subscription_state" ("subscription_id" BIGINT PRIMARY KEY, "user_id" BIGINT NOT NULL DEFAULT 0, "group_id" BIGINT NOT NULL DEFAULT 0, "starts_at" BIGINT NOT NULL DEFAULT 0, "expires_at" BIGINT NOT NULL DEFAULT 0, "status" TEXT NOT NULL DEFAULT \'\', "daily_window_start" BIGINT NOT NULL DEFAULT 0, "weekly_window_start" BIGINT NOT NULL DEFAULT 0, "monthly_window_start" BIGINT NOT NULL DEFAULT 0, "daily_usage_usd" TEXT NOT NULL DEFAULT \'0\', "weekly_usage_usd" TEXT NOT NULL DEFAULT \'0\', "monthly_usage_usd" TEXT NOT NULL DEFAULT \'0\', "assigned_by" BIGINT NOT NULL DEFAULT 0, "assigned_at" BIGINT NOT NULL DEFAULT 0, "notes" TEXT NOT NULL DEFAULT \'\', "created_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "deleted_at" BIGINT NOT NULL DEFAULT 0, "realyu_archived_term" TEXT NOT NULL DEFAULT \'\', "weekly_limit_override_usd" TEXT NOT NULL DEFAULT \'0\', "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_subscription_projection_state" ("subscription_id" BIGINT PRIMARY KEY, "user_id" BIGINT NOT NULL DEFAULT 0, "team_id" BIGINT NOT NULL DEFAULT 0, "amount_total" BIGINT NOT NULL DEFAULT 0, "amount_used" BIGINT NOT NULL DEFAULT 0, "weekly_amount" BIGINT NOT NULL DEFAULT 0, "weekly_used" BIGINT NOT NULL DEFAULT 0, "weekly_reset_at" BIGINT NOT NULL DEFAULT 0, "start_time" BIGINT NOT NULL DEFAULT 0, "end_time" BIGINT NOT NULL DEFAULT 0, "purchase_price_cents" BIGINT NOT NULL DEFAULT 0, "status" TEXT NOT NULL DEFAULT \'\', "source" TEXT NOT NULL DEFAULT \'\', "allow_wallet_overflow" BOOLEAN NOT NULL DEFAULT FALSE, "purchase_title" TEXT NOT NULL DEFAULT \'\', "group_id" BIGINT NOT NULL DEFAULT 0, "billing_user_id" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_team_state" ("team_id" BIGINT PRIMARY KEY, "owner_user_id" BIGINT NOT NULL DEFAULT 0, "name" TEXT NOT NULL DEFAULT \'\', "historical_quota" TEXT NOT NULL DEFAULT \'0\', "closed_at" BIGINT NOT NULL DEFAULT 0, "seat_limit" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_redemption_history" ("redemption_id" BIGINT PRIMARY KEY, "code_sha256" CHAR(64) NOT NULL DEFAULT \'\', "code_present" BOOLEAN NOT NULL DEFAULT FALSE, "type" TEXT NOT NULL DEFAULT \'\', "value" TEXT NOT NULL DEFAULT \'0\', "status" TEXT NOT NULL DEFAULT \'\', "used_by" BIGINT NOT NULL DEFAULT 0, "used_at" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "notes" TEXT NOT NULL DEFAULT \'\', "group_id" BIGINT NOT NULL DEFAULT 0, "validity_days" BIGINT NOT NULL DEFAULT 0, "expires_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_affiliate_state" ("user_id" BIGINT PRIMARY KEY, "aff_code" TEXT NOT NULL DEFAULT \'\', "inviter_id" BIGINT NOT NULL DEFAULT 0, "aff_count" BIGINT NOT NULL DEFAULT 0, "aff_quota" BIGINT NOT NULL DEFAULT 0, "aff_history_quota" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "aff_rebate_rate_percent" TEXT NOT NULL DEFAULT \'0\', "aff_code_custom" TEXT NOT NULL DEFAULT \'\', "aff_frozen_quota" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_team_audit" ("id" BIGINT PRIMARY KEY, "team_id" BIGINT NOT NULL DEFAULT 0, "actor_user_id" BIGINT NOT NULL DEFAULT 0, "target_user_id" BIGINT NOT NULL DEFAULT 0, "action" TEXT NOT NULL DEFAULT \'\', "old_value" TEXT NOT NULL DEFAULT \'\', "new_value" TEXT NOT NULL DEFAULT \'\', "created_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_team_member_history" ("team_id" BIGINT NOT NULL, "user_id" BIGINT NOT NULL, "status" TEXT NOT NULL DEFAULT \'\', "weekly_cap_quota" BIGINT NOT NULL DEFAULT 0, "nickname" TEXT NOT NULL DEFAULT \'\', "weekly_cap_unlimited" BOOLEAN NOT NULL DEFAULT FALSE, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\', PRIMARY KEY("team_id", "user_id"));',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_team_invite_history" ("source_key" VARCHAR(255) PRIMARY KEY, "team_id" BIGINT NOT NULL, "code_hash" TEXT NOT NULL DEFAULT \'\', "expires_at" BIGINT NOT NULL DEFAULT 0, "updated_at" BIGINT NOT NULL DEFAULT 0, "encrypted_code_present" BOOLEAN NOT NULL DEFAULT FALSE, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\');',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_legacy_identity_history" ("source_user_id" BIGINT NOT NULL, "user_id" BIGINT NOT NULL, "login_name" TEXT NOT NULL DEFAULT \'\', "email_verified_at" BIGINT NOT NULL DEFAULT 0, "created_at" BIGINT NOT NULL DEFAULT 0, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', "source_sha256" CHAR(64) NOT NULL DEFAULT \'\', PRIMARY KEY("source_user_id", "user_id", "login_name"));',
            'CREATE TABLE IF NOT EXISTS "realyu_dc9_legacy_record_index" ("source_table" VARCHAR(128) NOT NULL, "source_key" VARCHAR(255) NOT NULL, "row_sha256" CHAR(64) NOT NULL, "snapshot_sha256" CHAR(64) NOT NULL DEFAULT \'\', PRIMARY KEY("source_table", "source_key", "row_sha256"));',
        ]
    if dialect == "mysql":
        return [
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_source_settings` (`setting_key` VARCHAR(255) PRIMARY KEY, `setting_value` TEXT NOT NULL, `updated_at` BIGINT NOT NULL DEFAULT 0, `value_sha256` CHAR(64) NOT NULL, `redacted` BOOLEAN NOT NULL DEFAULT FALSE, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_announcement_reads` (`id` BIGINT PRIMARY KEY, `announcement_id` BIGINT NOT NULL, `user_id` BIGINT NOT NULL, `read_at` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_api_key_state` (`api_key_id` BIGINT PRIMARY KEY, `source_user_id` BIGINT NOT NULL, `source_group_id` BIGINT NOT NULL DEFAULT 0, `name` TEXT NOT NULL, `status` TEXT NOT NULL, `rate_limit_1d` BIGINT NOT NULL DEFAULT 0, `rate_limit_5h` BIGINT NOT NULL DEFAULT 0, `rate_limit_7d` BIGINT NOT NULL DEFAULT 0, `usage_1d` BIGINT NOT NULL DEFAULT 0, `usage_5h` BIGINT NOT NULL DEFAULT 0, `usage_7d` BIGINT NOT NULL DEFAULT 0, `window_1d_start` BIGINT NOT NULL DEFAULT 0, `window_5h_start` BIGINT NOT NULL DEFAULT 0, `window_7d_start` BIGINT NOT NULL DEFAULT 0, `last_used_at` BIGINT NOT NULL DEFAULT 0, `expires_at` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `deleted_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_account_state` (`account_id` BIGINT PRIMARY KEY, `platform` TEXT NOT NULL, `name` TEXT NOT NULL, `status` TEXT NOT NULL, `schedulable` BOOLEAN NOT NULL DEFAULT FALSE, `concurrency` BIGINT NOT NULL DEFAULT 0, `rate_multiplier` TEXT NOT NULL DEFAULT \'1\', `load_factor` TEXT NOT NULL DEFAULT \'0\', `priority` BIGINT NOT NULL DEFAULT 0, `rate_limited_at` BIGINT NOT NULL DEFAULT 0, `rate_limit_reset_at` BIGINT NOT NULL DEFAULT 0, `overload_until` BIGINT NOT NULL DEFAULT 0, `temp_unschedulable_until` BIGINT NOT NULL DEFAULT 0, `temp_unschedulable_reason` TEXT NOT NULL, `session_window_start` BIGINT NOT NULL DEFAULT 0, `session_window_end` BIGINT NOT NULL DEFAULT 0, `session_window_status` TEXT NOT NULL, `parent_account_id` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `deleted_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_key_scopes` (`api_key_id` BIGINT PRIMARY KEY, `actor_user_id` BIGINT NOT NULL DEFAULT 0, `payer_user_id` BIGINT NOT NULL DEFAULT 0, `team_id` BIGINT NOT NULL DEFAULT 0, `access_mode` TEXT NOT NULL, `access_mode_managed` BOOLEAN NOT NULL DEFAULT FALSE, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_personal_access` (`user_id` BIGINT PRIMARY KEY, `default_key_id` BIGINT NOT NULL DEFAULT 0, `default_managed` BOOLEAN NOT NULL DEFAULT FALSE, `funding_group_id` BIGINT NOT NULL DEFAULT 0, `funding_managed` BOOLEAN NOT NULL DEFAULT FALSE, `gemini_key_id` BIGINT NOT NULL DEFAULT 0, `gemini_managed` BOOLEAN NOT NULL DEFAULT FALSE, `gemini_setup_ambiguous` BOOLEAN NOT NULL DEFAULT FALSE, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_order_states` (`order_id` BIGINT PRIMARY KEY, `user_id` BIGINT NOT NULL DEFAULT 0, `order_type` TEXT NOT NULL, `raw_status` TEXT NOT NULL, `normalized_status` TEXT NOT NULL, `payment_type` TEXT NOT NULL, `payment_provider` TEXT NOT NULL, `provider_key` TEXT NOT NULL, `provider_instance_id` TEXT NOT NULL, `out_trade_no` TEXT NOT NULL, `payment_trade_no` TEXT NOT NULL, `amount` TEXT NOT NULL, `pay_amount` TEXT NOT NULL, `fee_rate` TEXT NOT NULL, `bonus_amount` TEXT NOT NULL, `refund_amount` TEXT NOT NULL, `plan_id` BIGINT NOT NULL DEFAULT 0, `subscription_group_id` BIGINT NOT NULL DEFAULT 0, `subscription_days` BIGINT NOT NULL DEFAULT 0, `expires_at` BIGINT NOT NULL DEFAULT 0, `paid_at` BIGINT NOT NULL DEFAULT 0, `completed_at` BIGINT NOT NULL DEFAULT 0, `failed_at` BIGINT NOT NULL DEFAULT 0, `refund_at` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `provider_snapshot` TEXT NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_subscription_state` (`subscription_id` BIGINT PRIMARY KEY, `user_id` BIGINT NOT NULL DEFAULT 0, `group_id` BIGINT NOT NULL DEFAULT 0, `starts_at` BIGINT NOT NULL DEFAULT 0, `expires_at` BIGINT NOT NULL DEFAULT 0, `status` TEXT NOT NULL, `daily_window_start` BIGINT NOT NULL DEFAULT 0, `weekly_window_start` BIGINT NOT NULL DEFAULT 0, `monthly_window_start` BIGINT NOT NULL DEFAULT 0, `daily_usage_usd` TEXT NOT NULL, `weekly_usage_usd` TEXT NOT NULL, `monthly_usage_usd` TEXT NOT NULL, `assigned_by` BIGINT NOT NULL DEFAULT 0, `assigned_at` BIGINT NOT NULL DEFAULT 0, `notes` TEXT NOT NULL, `created_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `deleted_at` BIGINT NOT NULL DEFAULT 0, `realyu_archived_term` TEXT NOT NULL, `weekly_limit_override_usd` TEXT NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_subscription_projection_state` (`subscription_id` BIGINT PRIMARY KEY, `user_id` BIGINT NOT NULL DEFAULT 0, `team_id` BIGINT NOT NULL DEFAULT 0, `amount_total` BIGINT NOT NULL DEFAULT 0, `amount_used` BIGINT NOT NULL DEFAULT 0, `weekly_amount` BIGINT NOT NULL DEFAULT 0, `weekly_used` BIGINT NOT NULL DEFAULT 0, `weekly_reset_at` BIGINT NOT NULL DEFAULT 0, `start_time` BIGINT NOT NULL DEFAULT 0, `end_time` BIGINT NOT NULL DEFAULT 0, `purchase_price_cents` BIGINT NOT NULL DEFAULT 0, `status` TEXT NOT NULL, `source` TEXT NOT NULL, `allow_wallet_overflow` BOOLEAN NOT NULL DEFAULT FALSE, `purchase_title` TEXT NOT NULL, `group_id` BIGINT NOT NULL DEFAULT 0, `billing_user_id` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_team_state` (`team_id` BIGINT PRIMARY KEY, `owner_user_id` BIGINT NOT NULL DEFAULT 0, `name` TEXT NOT NULL, `historical_quota` TEXT NOT NULL, `closed_at` BIGINT NOT NULL DEFAULT 0, `seat_limit` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_redemption_history` (`redemption_id` BIGINT PRIMARY KEY, `code_sha256` CHAR(64) NOT NULL, `code_present` BOOLEAN NOT NULL DEFAULT FALSE, `type` TEXT NOT NULL, `value` TEXT NOT NULL, `status` TEXT NOT NULL, `used_by` BIGINT NOT NULL DEFAULT 0, `used_at` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `notes` TEXT NOT NULL, `group_id` BIGINT NOT NULL DEFAULT 0, `validity_days` BIGINT NOT NULL DEFAULT 0, `expires_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_affiliate_state` (`user_id` BIGINT PRIMARY KEY, `aff_code` TEXT NOT NULL, `inviter_id` BIGINT NOT NULL DEFAULT 0, `aff_count` BIGINT NOT NULL DEFAULT 0, `aff_quota` BIGINT NOT NULL DEFAULT 0, `aff_history_quota` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `aff_rebate_rate_percent` TEXT NOT NULL, `aff_code_custom` TEXT NOT NULL, `aff_frozen_quota` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_team_audit` (`id` BIGINT PRIMARY KEY, `team_id` BIGINT NOT NULL DEFAULT 0, `actor_user_id` BIGINT NOT NULL DEFAULT 0, `target_user_id` BIGINT NOT NULL DEFAULT 0, `action` TEXT NOT NULL, `old_value` TEXT NOT NULL, `new_value` TEXT NOT NULL, `created_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_team_member_history` (`team_id` BIGINT NOT NULL, `user_id` BIGINT NOT NULL, `status` TEXT NOT NULL, `weekly_cap_quota` BIGINT NOT NULL DEFAULT 0, `nickname` TEXT NOT NULL, `weekly_cap_unlimited` BOOLEAN NOT NULL DEFAULT FALSE, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL, PRIMARY KEY (`team_id`, `user_id`));',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_team_invite_history` (`source_key` VARCHAR(255) PRIMARY KEY, `team_id` BIGINT NOT NULL, `code_hash` TEXT NOT NULL, `expires_at` BIGINT NOT NULL DEFAULT 0, `updated_at` BIGINT NOT NULL DEFAULT 0, `encrypted_code_present` BOOLEAN NOT NULL DEFAULT FALSE, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL);',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_legacy_identity_history` (`source_user_id` BIGINT NOT NULL, `user_id` BIGINT NOT NULL, `login_name` TEXT NOT NULL, `email_verified_at` BIGINT NOT NULL DEFAULT 0, `created_at` BIGINT NOT NULL DEFAULT 0, `snapshot_sha256` CHAR(64) NOT NULL, `source_sha256` CHAR(64) NOT NULL, PRIMARY KEY (`source_user_id`, `user_id`, `login_name`));',
            'CREATE TABLE IF NOT EXISTS `realyu_dc9_legacy_record_index` (`source_table` VARCHAR(128) NOT NULL, `source_key` VARCHAR(255) NOT NULL, `row_sha256` CHAR(64) NOT NULL, `snapshot_sha256` CHAR(64) NOT NULL, PRIMARY KEY (`source_table`, `source_key`, `row_sha256`));',
        ]
    raise ValueError(f"Unsupported source archive target dialect {dialect}")


def _dc9_perf_metrics_ddl(dialect: str) -> str:
    """Create the native model-availability aggregate table for frozen history.

    The runtime writes this table on successful relays.  A frozen DC9 replay
    must seed the same read path from consumed logs so the dashboard can show
    historical availability immediately after cutover.
    """
    if dialect == "sqlite":
        return (
            'CREATE TABLE IF NOT EXISTS perf_metrics ('
            'id INTEGER PRIMARY KEY, model_name TEXT NOT NULL, "group" TEXT NOT NULL DEFAULT \'\','
            'bucket_ts INTEGER NOT NULL, request_count INTEGER NOT NULL DEFAULT 0,'
            'success_count INTEGER NOT NULL DEFAULT 0, total_latency_ms INTEGER NOT NULL DEFAULT 0,'
            'ttft_sum_ms INTEGER NOT NULL DEFAULT 0, ttft_count INTEGER NOT NULL DEFAULT 0,'
            'output_tokens INTEGER NOT NULL DEFAULT 0, generation_ms INTEGER NOT NULL DEFAULT 0,'
            'UNIQUE(model_name, "group", bucket_ts));'
        )
    if dialect == "postgres":
        return (
            'CREATE TABLE IF NOT EXISTS "perf_metrics" ('
            '"id" BIGSERIAL PRIMARY KEY, "model_name" VARCHAR(128) NOT NULL, "group" VARCHAR(64) NOT NULL DEFAULT \'\','
            '"bucket_ts" BIGINT NOT NULL, "request_count" BIGINT NOT NULL DEFAULT 0,'
            '"success_count" BIGINT NOT NULL DEFAULT 0, "total_latency_ms" BIGINT NOT NULL DEFAULT 0,'
            '"ttft_sum_ms" BIGINT NOT NULL DEFAULT 0, "ttft_count" BIGINT NOT NULL DEFAULT 0,'
            '"output_tokens" BIGINT NOT NULL DEFAULT 0, "generation_ms" BIGINT NOT NULL DEFAULT 0,'
            'UNIQUE("model_name", "group", "bucket_ts"));'
        )
    if dialect == "mysql":
        return (
            'CREATE TABLE IF NOT EXISTS `perf_metrics` ('
            '`id` BIGINT AUTO_INCREMENT PRIMARY KEY, `model_name` VARCHAR(128) NOT NULL, `group` VARCHAR(64) NOT NULL DEFAULT \'\','
            '`bucket_ts` BIGINT NOT NULL, `request_count` BIGINT NOT NULL DEFAULT 0,'
            '`success_count` BIGINT NOT NULL DEFAULT 0, `total_latency_ms` BIGINT NOT NULL DEFAULT 0,'
            '`ttft_sum_ms` BIGINT NOT NULL DEFAULT 0, `ttft_count` BIGINT NOT NULL DEFAULT 0,'
            '`output_tokens` BIGINT NOT NULL DEFAULT 0, `generation_ms` BIGINT NOT NULL DEFAULT 0,'
            'UNIQUE KEY `uq_perf_model_group_bucket` (`model_name`, `group`, `bucket_ts`));'
        )
    raise ValueError(f"Unsupported perf metrics target dialect {dialect}")


def _apply_dc9_history_native_streaming(target: Any, history_bundle: dict[str, Any]) -> dict[str, int]:
    """Replay additive native history without materializing one giant SQL script.

    The full authoritative migration intentionally builds one transaction so it
    can reconcile every compatibility surface together.  A history-only replay
    runs against a live database and only needs the native dashboard rows.  It
    therefore writes bounded batches while preserving the same deterministic
    IDs and upsert semantics.
    """

    for table in ("logs", "quota_data", "workspace_usage_attributions"):
        if target.dialect == "sqlite":
            exists = target.query_json(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
        elif target.dialect == "postgres":
            exists = target.query_json(
                f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema='public' AND table_name='{table}'"
            )
        else:
            exists = target.query_json(
                f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='{table}'"
            )
        if not exists:
            raise RuntimeError(f"target is missing native history table {table}")

    pending = _dc9_history_ddl(target.dialect) + _dc9_source_archive_ddl(target.dialect) + [_dc9_perf_metrics_ddl(target.dialect)]
    if target.dialect == "sqlite":
        native_columns = {row.get("name") for row in target.query_json("PRAGMA table_info(\"logs\")")}
    elif target.dialect == "postgres":
        native_columns = {
            row.get("column_name")
            for row in target.query_json(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='logs'"
            )
        }
    else:
        native_columns = {
            row.get("column_name")
            for row in target.query_json(
                "SELECT column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='logs'"
            )
        }
    missing_log_columns = {
        "workspace_user_id": "INTEGER NOT NULL DEFAULT 0",
        "workspace_username": "VARCHAR(64) NOT NULL DEFAULT ''",
        "workspace_display_name": "VARCHAR(100) NOT NULL DEFAULT ''",
        "funding_user_id": "INTEGER NOT NULL DEFAULT 0",
        "funding_team_id": "INTEGER NOT NULL DEFAULT 0",
    }
    for column, ddl_type in missing_log_columns.items():
        if column not in native_columns:
            pending.append(
                f"ALTER TABLE {_quote_ident('logs', target.dialect)} ADD COLUMN {_quote_ident(column, target.dialect)} {ddl_type};"
            )
    pending.append(
        f"DELETE FROM {_quote_ident('quota_data', target.dialect)} WHERE {_quote_ident('node_name', target.dialect)} = {_sql_literal('dc9-history', target.dialect)};"
    )
    target.execute_script(pending)

    source_logs = history_bundle.get("logs", [])
    log_ids = [int(row.get("id") or 0) for row in source_logs]
    if any(source_id <= 0 for source_id in log_ids):
        raise ValueError("DC9 history log rows require a positive source id")
    if log_ids:
        lo = min(log_ids) + DC9_HISTORY_LOG_ID_OFFSET
        hi = max(log_ids) + DC9_HISTORY_LOG_ID_OFFSET
        if target.dialect == "sqlite":
            existing_logs = target.query_json(f"SELECT id, other FROM logs WHERE id >= {lo} AND id <= {hi}")
        elif target.dialect == "postgres":
            existing_logs = target.query_json(f'SELECT id, other FROM "logs" WHERE id >= {lo} AND id <= {hi}')
        else:
            existing_logs = target.query_json(f"SELECT id, other FROM `logs` WHERE id >= {lo} AND id <= {hi}")
        unsafe_conflicts = [
            int(row.get("id") or 0)
            for row in existing_logs
            if '"history_source":"dc9"' not in str(row.get("other") or "")
        ]
        if unsafe_conflicts:
            sample = ", ".join(str(value) for value in unsafe_conflicts[:10])
            raise RuntimeError(
                "refusing DC9 history replay because target logs already use remapped IDs "
                f"without a DC9 history marker: {sample}"
            )

    def write_batches(
        table: str,
        columns: list[str],
        conflicts: list[str],
        rows: list[dict[str, Any]],
        *,
        transform: Any | None = None,
    ) -> None:
        batch_size = 5000
        for start in range(0, len(rows), batch_size):
            chunk = []
            for row in rows[start : start + batch_size]:
                item = dict(row)
                if transform is not None:
                    item = transform(item)
                chunk.append(item)
            target.execute_script(build_upsert_sql(table, columns, conflicts, chunk, target.dialect))

    log_cols = [
        "id", "user_id", "workspace_user_id", "workspace_username", "workspace_display_name", "funding_user_id", "funding_team_id",
        "created_at", "type", "content", "username", "token_name", "model_name", "quota",
        "prompt_tokens", "completion_tokens", "use_time", "is_stream", "channel_id", "channel_name", "token_id",
        "group", "ip", "request_id", "upstream_request_id", "other",
    ]

    def remap_log(row: dict[str, Any]) -> dict[str, Any]:
        row["id"] = int(row["id"]) + DC9_HISTORY_LOG_ID_OFFSET
        return row

    write_batches("logs", log_cols, ["id"], source_logs, transform=remap_log)
    quota_rows = history_bundle.get("quota_data", [])
    write_batches(
        "quota_data",
        [
            "id", "user_id", "username", "model_name", "created_at", "use_group", "token_id", "channel_id",
            "node_name", "token_used", "count", "quota", "cache_read_tokens", "cache_creation_tokens",
        ],
        ["id"],
        quota_rows,
    )
    attribution_rows = history_bundle.get("workspace_usage_attributions", [])
    write_batches(
        "workspace_usage_attributions",
        [
            "request_id", "token_id", "actor_user_id", "funding_user_id", "funding_team_id", "funding_group",
            "funding_source", "quota", "created_at",
        ],
        ["request_id"],
        attribution_rows,
    )

    perf_rows = build_dc9_perf_rows(
        source_logs, id_offset=DC9_HISTORY_PERF_ID_OFFSET
    )
    write_batches(
        "perf_metrics",
        [
            "id", "model_name", "group", "bucket_ts", "request_count", "success_count",
            "total_latency_ms", "ttft_sum_ms", "ttft_count", "output_tokens", "generation_ms",
        ],
        ["model_name", "group", "bucket_ts"],
        perf_rows,
    )

    receipt = history_bundle.get("receipt") or {}
    table_receipts = receipt.get("tables") if isinstance(receipt.get("tables"), dict) else {}
    source_sha = hashlib.sha256(json.dumps(table_receipts, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    manifest_sha = hashlib.sha256(json.dumps(receipt.get("manifest", {}), sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    created = [int(row.get("created_at") or 0) for row in source_logs]
    receipt_row = {
        "source_sha256": source_sha,
        "installation_id": "dc9-history-stream",
        "manifest_sha256": manifest_sha,
        "imported_usage_rows": len(source_logs),
        "imported_attribution_rows": len(attribution_rows),
        "imported_dedup_rows": 0,
        "imported_funding_rows": 0,
        "imported_legacy_rows": 0,
        "source_started_at": min(created) if created else 0,
        "source_ended_at": max(created) if created else 0,
        "created_at": int(dt.datetime.now(dt.timezone.utc).timestamp()),
    }
    target.execute_script(
        build_upsert_sql("realyu_usage_history_imports", list(receipt_row), ["source_sha256"], [receipt_row], target.dialect)
    )
    return {
        "logs": len(source_logs),
        "quota_data": len(quota_rows),
        "workspace_usage_attributions": len(attribution_rows),
        "perf_metrics": len(perf_rows),
        "history_import_receipt": 1,
    }


def apply_dc9_history(
    target: Any,
    history_bundle: dict[str, Any],
    *,
    authoritative_replace: bool = False,
    remap_log_ids: bool = False,
) -> dict[str, int]:
    """Apply the transformed DC9 historical bundle idempotently.

    Authoritative replacement remains one transaction. Additive history-only
    replay uses bounded transactions so a live target cannot be exhausted by a
    single generated SQL script.
    """

    if remap_log_ids and not authoritative_replace:
        return _apply_dc9_history_native_streaming(target, history_bundle)

    for table in ("logs", "quota_data", "workspace_usage_attributions"):
        if target.dialect == "sqlite":
            exists = target.query_json(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
        elif target.dialect == "postgres":
            exists = target.query_json(f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema='public' AND table_name='{table}'")
        else:
            exists = target.query_json(f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='{table}'")
        if not exists:
            raise RuntimeError(f"target is missing native history table {table}")

    compat = history_bundle.get("compat") or {}
    stmts = _dc9_history_ddl(target.dialect) + _dc9_source_archive_ddl(target.dialect)
    stmts.append(_dc9_perf_metrics_ddl(target.dialect))
    if authoritative_replace:
        # The history bundle is also authoritative for the frozen dashboard.
        # Clear old native rows and compatibility envelopes before replay so
        # stale rehearsal rows cannot keep the UI at an incorrect total.
        history_replace_tables = (
            "logs",
            "quota_data",
            "workspace_usage_attributions",
            "perf_metrics",
            "realyu_dc9_history_rows",
            "realyu_usage_billing_dedup",
            "realyu_usage_billing_dedup_archive",
            "realyu_funding_requests",
            "realyu_legacy_self_usage",
            "realyu_legacy_team_usage",
            "realyu_legacy_team_usage_orphans",
            "realyu_legacy_usage_details",
            "realyu_legacy_deleted_actor_usage",
            "realyu_payment_audit_logs",
            "realyu_history_audit_logs",
            "realyu_usage_history_imports",
            "realyu_dc9_source_settings",
            "realyu_dc9_announcement_reads",
            "realyu_dc9_api_key_state",
            "realyu_dc9_account_state",
            "realyu_dc9_key_scopes",
            "realyu_dc9_personal_access",
            "realyu_dc9_order_states",
            "realyu_dc9_team_audit",
            "realyu_dc9_team_member_history",
            "realyu_dc9_team_invite_history",
            "realyu_dc9_legacy_identity_history",
            "realyu_dc9_legacy_record_index",
            "realyu_dc9_subscription_state",
            "realyu_dc9_subscription_projection_state",
            "realyu_dc9_team_state",
            "realyu_dc9_redemption_history",
            "realyu_dc9_affiliate_state",
        )
        for table in history_replace_tables:
            stmts.append(f"DELETE FROM {_quote_ident(table, target.dialect)};")
        # Tasks are runtime artifacts rather than DC9 snapshot data. A frozen
        # authoritative replace must not carry synthetic or pre-cutover media
        # tasks, upstream URLs, or credentials into the new runtime.
        for table in ("tasks", "system_tasks"):
            if target.dialect == "sqlite":
                exists = target.query_json(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
            elif target.dialect == "postgres":
                exists = target.query_json(f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema='public' AND table_name='{table}'")
            else:
                exists = target.query_json(f"SELECT table_name AS name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='{table}'")
            if exists:
                stmts.append(f"DELETE FROM {_quote_ident(table, target.dialect)};")
    # The history runner may be used against a database initialized by an
    # older New API binary. Add the actor/funding columns before upserting
    # logs, so the offline migration remains self-sufficient.
    if target.dialect == "sqlite":
        native_columns = {row.get("name") for row in target.query_json("PRAGMA table_info(\"logs\")")}
    elif target.dialect == "postgres":
        native_columns = {
            row.get("column_name")
            for row in target.query_json("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='logs'")
        }
    else:
        native_columns = {
            row.get("column_name")
            for row in target.query_json("SELECT column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='logs'")
        }
    missing_log_columns = {
        "workspace_user_id": "INTEGER NOT NULL DEFAULT 0",
        "workspace_username": "VARCHAR(64) NOT NULL DEFAULT ''",
        "workspace_display_name": "VARCHAR(100) NOT NULL DEFAULT ''",
        "funding_user_id": "INTEGER NOT NULL DEFAULT 0",
        "funding_team_id": "INTEGER NOT NULL DEFAULT 0",
    }
    for column, ddl_type in missing_log_columns.items():
        if column not in native_columns:
            stmts.append(f"ALTER TABLE {_quote_ident('logs', target.dialect)} ADD COLUMN {_quote_ident(column, target.dialect)} {ddl_type};")
    logs = [dict(row) for row in history_bundle.get("logs", [])]
    if remap_log_ids and not authoritative_replace:
        for row in logs:
            source_id = int(row.get("id") or 0)
            if source_id <= 0:
                raise ValueError("DC9 history log rows require a positive source id")
            row["id"] = source_id + DC9_HISTORY_LOG_ID_OFFSET
    if logs and not authoritative_replace:
        log_ids = [int(row.get("id") or 0) for row in logs]
        lo, hi = min(log_ids), max(log_ids)
        if target.dialect == "sqlite":
            existing_logs = target.query_json(f"SELECT id, other FROM logs WHERE id >= {lo} AND id <= {hi}")
        elif target.dialect == "postgres":
            existing_logs = target.query_json(f'SELECT id, other FROM "logs" WHERE id >= {lo} AND id <= {hi}')
        else:
            existing_logs = target.query_json(f"SELECT id, other FROM `logs` WHERE id >= {lo} AND id <= {hi}")
        unsafe_conflicts = [
            int(row.get("id") or 0)
            for row in existing_logs
            if '"history_source":"dc9"' not in str(row.get("other") or "")
        ]
        if unsafe_conflicts:
            sample = ", ".join(str(value) for value in unsafe_conflicts[:10])
            raise RuntimeError(
                "refusing DC9 history replay because target logs already use source IDs "
                f"without a DC9 history marker: {sample}"
            )
    # The history tag makes a re-run replace only the frozen DC9 dashboard
    # buckets.  Native per-request logs and source-keyed compatibility rows use
    # deterministic primary keys and are upserted in place.
    stmts.append(f"DELETE FROM {_quote_ident('quota_data', target.dialect)} WHERE {_quote_ident('node_name', target.dialect)} = {_sql_literal('dc9-history', target.dialect)};")
    log_cols = [
        "id", "user_id", "workspace_user_id", "workspace_username", "workspace_display_name", "funding_user_id", "funding_team_id",
        "created_at", "type", "content", "username", "token_name", "model_name", "quota",
        "prompt_tokens", "completion_tokens", "use_time", "is_stream", "channel_id", "channel_name", "token_id",
        "group", "ip", "request_id", "upstream_request_id", "other",
    ]
    stmts.extend(build_upsert_sql("logs", log_cols, ["id"], logs, target.dialect))
    quota_cols = [
        "id", "user_id", "username", "model_name", "created_at", "use_group", "token_id", "channel_id",
        "node_name", "token_used", "count", "quota", "cache_read_tokens", "cache_creation_tokens",
    ]
    stmts.extend(build_upsert_sql("quota_data", quota_cols, ["id"], history_bundle.get("quota_data", []), target.dialect))
    attribution_cols = [
        "request_id", "token_id", "actor_user_id", "funding_user_id", "funding_team_id", "funding_group",
        "funding_source", "quota", "created_at",
    ]
    stmts.extend(build_upsert_sql("workspace_usage_attributions", attribution_cols, ["request_id"], history_bundle.get("workspace_usage_attributions", []), target.dialect))

    # Consumed DC9 logs are successful requests by construction. Seed the
    # native availability table for every replay mode. Authoritative replace
    # owns the table and may use the native ID range. Additive replay keeps
    # live rows and uses the reserved high range with a model/group/bucket
    # conflict key so repeated runs remain idempotent.
    perf_rows = build_dc9_perf_rows(
        logs,
        id_offset=0 if authoritative_replace else DC9_HISTORY_PERF_ID_OFFSET,
    )
    perf_cols = [
        "id", "model_name", "group", "bucket_ts", "request_count", "success_count",
        "total_latency_ms", "ttft_sum_ms", "ttft_count", "output_tokens", "generation_ms",
    ]
    perf_conflicts = ["id"] if authoritative_replace else ["model_name", "group", "bucket_ts"]
    stmts.extend(build_upsert_sql("perf_metrics", perf_cols, perf_conflicts, perf_rows, target.dialect))

    compat_specs: dict[str, tuple[list[str], list[str]]] = {
        "realyu_usage_billing_dedup": (["id", "request_id", "api_key_id", "request_fingerprint", "created_at", "archived_at"], ["id"]),
        "realyu_usage_billing_dedup_archive": (["request_id", "api_key_id", "request_fingerprint", "created_at", "archived_at"], ["request_id", "api_key_id"]),
        "realyu_funding_requests": (["request_id", "api_key_id", "actor_user_id", "payer_user_id", "team_id", "subscription_id", "weekly_reset_at", "request_fingerprint", "status", "subscription_quota", "wallet_quota", "target_quota", "allow_wallet_overflow", "member_cap_exempt", "overage_quota", "created_at", "updated_at"], ["request_id", "api_key_id"]),
        "realyu_legacy_self_usage": (["source_log_id", "actor_user_id", "scope", "model", "input_tokens", "output_tokens", "cost_quota", "duration_ms", "created_at", "fact_sha256", "snapshot_sha256"], ["source_log_id"]),
        "realyu_legacy_team_usage": (["source_log_id", "team_id", "actor_user_id", "model", "input_tokens", "output_tokens", "cost_quota", "duration_ms", "created_at", "snapshot_sha256"], ["source_log_id"]),
        "realyu_legacy_team_usage_orphans": (["source_log_id", "source_team_id", "source_owner_id", "source_actor_id", "source_token_id", "model", "input_tokens", "output_tokens", "cost_quota", "duration_ms", "created_at", "snapshot_sha256", "reason_code"], ["source_log_id"]),
        "realyu_legacy_usage_details": (["source_log_id", "cache_read_tokens", "cache_creation_tokens", "input_tokens_total", "usage_semantic", "fact_sha256", "snapshot_sha256"], ["source_log_id"]),
        "realyu_legacy_deleted_actor_usage": (["source_log_id", "source_actor_id", "model", "input_tokens", "output_tokens", "cost_quota", "duration_ms", "created_at", "fact_sha256", "snapshot_sha256"], ["source_log_id"]),
        "realyu_payment_audit_logs": (["id", "order_id", "action", "operator", "created_at"], ["id"]),
        "realyu_history_audit_logs": (["id", "created_at", "actor_user_id", "actor_email", "actor_role", "auth_method", "credential_masked", "action", "method", "path", "request_id", "status_code", "latency_ms", "extra"], ["id"]),
    }
    for table, (columns, conflicts) in compat_specs.items():
        rows = [dict(row) for row in compat.get(table, [])]
        if table == "realyu_history_audit_logs":
            for row in rows:
                if isinstance(row.get("extra"), (dict, list)):
                    row["extra"] = json.dumps(row["extra"], ensure_ascii=False, separators=(",", ":"))
        stmts.extend(build_upsert_sql(table, columns, conflicts, rows, target.dialect))

    source_archive_specs: dict[str, tuple[list[str], list[str]]] = {
        "realyu_dc9_source_settings": (
            ["setting_key", "setting_value", "updated_at", "value_sha256", "redacted", "snapshot_sha256"],
            ["setting_key"],
        ),
        "realyu_dc9_announcement_reads": (
            ["id", "announcement_id", "user_id", "read_at", "created_at", "snapshot_sha256"],
            ["id"],
        ),
        "realyu_dc9_api_key_state": (
            ["api_key_id", "source_user_id", "source_group_id", "name", "status", "rate_limit_1d", "rate_limit_5h", "rate_limit_7d", "usage_1d", "usage_5h", "usage_7d", "window_1d_start", "window_5h_start", "window_7d_start", "last_used_at", "expires_at", "created_at", "updated_at", "deleted_at", "snapshot_sha256"],
            ["api_key_id"],
        ),
        "realyu_dc9_account_state": (
            ["account_id", "platform", "name", "status", "schedulable", "concurrency", "rate_multiplier", "load_factor", "priority", "rate_limited_at", "rate_limit_reset_at", "overload_until", "temp_unschedulable_until", "temp_unschedulable_reason", "session_window_start", "session_window_end", "session_window_status", "parent_account_id", "created_at", "updated_at", "deleted_at", "snapshot_sha256"],
            ["account_id"],
        ),
        "realyu_dc9_key_scopes": (
            ["api_key_id", "actor_user_id", "payer_user_id", "team_id", "access_mode", "access_mode_managed", "snapshot_sha256"],
            ["api_key_id"],
        ),
        "realyu_dc9_personal_access": (
            ["user_id", "default_key_id", "default_managed", "funding_group_id", "funding_managed", "gemini_key_id", "gemini_managed", "gemini_setup_ambiguous", "snapshot_sha256"],
            ["user_id"],
        ),
        "realyu_dc9_order_states": (
            ["order_id", "user_id", "order_type", "raw_status", "normalized_status", "payment_type", "payment_provider", "provider_key", "provider_instance_id", "out_trade_no", "payment_trade_no", "amount", "pay_amount", "fee_rate", "bonus_amount", "refund_amount", "plan_id", "subscription_group_id", "subscription_days", "expires_at", "paid_at", "completed_at", "failed_at", "refund_at", "created_at", "updated_at", "provider_snapshot", "snapshot_sha256"],
            ["order_id"],
        ),
        "realyu_dc9_subscription_state": (
            ["subscription_id", "user_id", "group_id", "starts_at", "expires_at", "status", "daily_window_start", "weekly_window_start", "monthly_window_start", "daily_usage_usd", "weekly_usage_usd", "monthly_usage_usd", "assigned_by", "assigned_at", "notes", "created_at", "updated_at", "deleted_at", "realyu_archived_term", "weekly_limit_override_usd", "snapshot_sha256", "source_sha256"],
            ["subscription_id"],
        ),
        "realyu_dc9_subscription_projection_state": (
            ["subscription_id", "user_id", "team_id", "amount_total", "amount_used", "weekly_amount", "weekly_used", "weekly_reset_at", "start_time", "end_time", "purchase_price_cents", "status", "source", "allow_wallet_overflow", "purchase_title", "group_id", "billing_user_id", "snapshot_sha256", "source_sha256"],
            ["subscription_id"],
        ),
        "realyu_dc9_team_state": (
            ["team_id", "owner_user_id", "name", "historical_quota", "closed_at", "seat_limit", "snapshot_sha256", "source_sha256"],
            ["team_id"],
        ),
        "realyu_dc9_redemption_history": (
            ["redemption_id", "code_sha256", "code_present", "type", "value", "status", "used_by", "used_at", "created_at", "notes", "group_id", "validity_days", "expires_at", "snapshot_sha256", "source_sha256"],
            ["redemption_id"],
        ),
        "realyu_dc9_affiliate_state": (
            ["user_id", "aff_code", "inviter_id", "aff_count", "aff_quota", "aff_history_quota", "created_at", "updated_at", "aff_rebate_rate_percent", "aff_code_custom", "aff_frozen_quota", "snapshot_sha256", "source_sha256"],
            ["user_id"],
        ),
        "realyu_dc9_team_audit": (
            ["id", "team_id", "actor_user_id", "target_user_id", "action", "old_value", "new_value", "created_at", "snapshot_sha256"],
            ["id"],
        ),
        "realyu_dc9_team_member_history": (
            ["team_id", "user_id", "status", "weekly_cap_quota", "nickname", "weekly_cap_unlimited", "snapshot_sha256", "source_sha256"],
            ["team_id", "user_id"],
        ),
        "realyu_dc9_team_invite_history": (
            ["source_key", "team_id", "code_hash", "expires_at", "updated_at", "encrypted_code_present", "snapshot_sha256", "source_sha256"],
            ["source_key"],
        ),
        "realyu_dc9_legacy_identity_history": (
            ["source_user_id", "user_id", "login_name", "email_verified_at", "created_at", "snapshot_sha256", "source_sha256"],
            ["source_user_id", "user_id", "login_name"],
        ),
        "realyu_dc9_legacy_record_index": (
            ["source_table", "source_key", "row_sha256", "snapshot_sha256"],
            ["source_table", "source_key", "row_sha256"],
        ),
    }
    source_archive_values = {
        "realyu_dc9_source_settings": history_bundle.get("source_settings", []),
        "realyu_dc9_announcement_reads": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_announcement_reads", history_bundle.get("announcement_reads", [])),
        "realyu_dc9_api_key_state": history_bundle.get("api_key_state", []),
        "realyu_dc9_account_state": history_bundle.get("account_state", []),
        "realyu_dc9_key_scopes": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_key_scopes", history_bundle.get("key_scopes", [])),
        "realyu_dc9_personal_access": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_personal_access", history_bundle.get("personal_access", [])),
        "realyu_dc9_order_states": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_order_states", history_bundle.get("order_states", [])),
        "realyu_dc9_subscription_state": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_subscription_state", []),
        "realyu_dc9_subscription_projection_state": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_subscription_projection_state", []),
        "realyu_dc9_team_state": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_team_state", []),
        "realyu_dc9_redemption_history": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_redemption_history", []),
        "realyu_dc9_affiliate_state": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_affiliate_state", []),
        "realyu_dc9_team_audit": history_bundle.get("team_audit", []),
        "realyu_dc9_team_member_history": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_team_member_history", []),
        "realyu_dc9_team_invite_history": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_team_invite_history", []),
        "realyu_dc9_legacy_identity_history": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_legacy_identity_history", []),
        "realyu_dc9_legacy_record_index": (history_bundle.get("surface_compat") or {}).get("realyu_dc9_legacy_record_index", []),
    }
    for table, (columns, conflicts) in source_archive_specs.items():
        stmts.extend(build_upsert_sql(table, columns, conflicts, source_archive_values.get(table, []), target.dialect))

    extra_rows = [
        row
        for rows in (
            list((history_bundle.get("extra_compat") or {}).values())
            + list((history_bundle.get("snapshot_compat") or {}).values())
        )
        for row in rows
    ]
    stmts.extend(
        build_upsert_sql(
            "realyu_dc9_history_rows",
            ["source_table", "source_key", "row_sha256", "source_row", "snapshot_sha256"],
            ["source_table", "source_key", "row_sha256"],
            extra_rows,
            target.dialect,
        )
    )

    receipt = history_bundle.get("receipt") or {}
    table_receipts = receipt.get("tables") if isinstance(receipt.get("tables"), dict) else {}
    source_sha = hashlib.sha256(json.dumps(table_receipts, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    manifest_sha = hashlib.sha256(json.dumps(receipt.get("manifest", {}), sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    created = [int(row.get("created_at") or 0) for row in logs]
    compat_rows = sum(len(rows) for rows in compat.values())
    extra_rows_count = len(extra_rows)
    receipt_row = {
        "source_sha256": source_sha,
        "installation_id": "dc9-history",
        "manifest_sha256": manifest_sha,
        "imported_usage_rows": len(logs),
        "imported_attribution_rows": len(history_bundle.get("workspace_usage_attributions", [])),
        "imported_dedup_rows": len(compat.get("realyu_usage_billing_dedup", [])),
        "imported_funding_rows": len(compat.get("realyu_funding_requests", [])),
        "imported_legacy_rows": compat_rows + extra_rows_count,
        "source_started_at": min(created) if created else 0,
        "source_ended_at": max(created) if created else 0,
        "created_at": int(dt.datetime.now(dt.timezone.utc).timestamp()),
    }
    stmts.extend(build_upsert_sql("realyu_usage_history_imports", list(receipt_row), ["source_sha256"], [receipt_row], target.dialect))
    target.execute_script(stmts)
    counts = {
        "logs": len(logs),
        "quota_data": len(history_bundle.get("quota_data", [])),
        "workspace_usage_attributions": len(history_bundle.get("workspace_usage_attributions", [])),
        "perf_metrics": len(perf_rows),
        **{table: len(rows) for table, rows in compat.items()},
        "realyu_dc9_history_rows": extra_rows_count,
        "realyu_dc9_source_settings": len(history_bundle.get("source_settings", [])),
        "realyu_dc9_announcement_reads": len(source_archive_values.get("realyu_dc9_announcement_reads", [])),
        "realyu_dc9_api_key_state": len(history_bundle.get("api_key_state", [])),
        "realyu_dc9_account_state": len(history_bundle.get("account_state", [])),
        "realyu_dc9_key_scopes": len(source_archive_values.get("realyu_dc9_key_scopes", [])),
        "realyu_dc9_personal_access": len(source_archive_values.get("realyu_dc9_personal_access", [])),
        "realyu_dc9_order_states": len(source_archive_values.get("realyu_dc9_order_states", [])),
        "realyu_dc9_subscription_state": len(source_archive_values.get("realyu_dc9_subscription_state", [])),
        "realyu_dc9_subscription_projection_state": len(source_archive_values.get("realyu_dc9_subscription_projection_state", [])),
        "realyu_dc9_team_state": len(source_archive_values.get("realyu_dc9_team_state", [])),
        "realyu_dc9_redemption_history": len(source_archive_values.get("realyu_dc9_redemption_history", [])),
        "realyu_dc9_affiliate_state": len(source_archive_values.get("realyu_dc9_affiliate_state", [])),
        "realyu_dc9_team_audit": len(history_bundle.get("team_audit", [])),
        "realyu_dc9_team_member_history": len(source_archive_values.get("realyu_dc9_team_member_history", [])),
        "realyu_dc9_team_invite_history": len(source_archive_values.get("realyu_dc9_team_invite_history", [])),
        "realyu_dc9_legacy_identity_history": len(source_archive_values.get("realyu_dc9_legacy_identity_history", [])),
        "realyu_dc9_legacy_record_index": len(source_archive_values.get("realyu_dc9_legacy_record_index", [])),
        "history_import_receipt": 1,
    }
    return counts


def _affiliate_ledger_reconcile_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    """Normalize every persisted AffiliateLedger field for exact parity checks."""

    def decimal_value(value: Any) -> Decimal:
        try:
            return Decimal(str(value or 0)).quantize(Decimal("0.00000001"))
        except Exception:
            return Decimal("-999999999999.99999999")

    def optional_operation_id(value: Any) -> str | None:
        text = str(value or "").strip()
        return text or None

    return (
        int(row.get("user_id") or 0),
        int(row.get("source_user_id") or 0),
        int(row.get("source_order_id") or 0),
        str(row.get("source_order_type") or ""),
        str(row.get("trade_no") or ""),
        str(row.get("action") or ""),
        int(row.get("amount") or 0),
        decimal_value(row.get("payment_amount")),
        str(row.get("payment_currency") or "").upper(),
        decimal_value(row.get("rebate_rate_percent")),
        int(row.get("frozen_until") or 0),
        optional_operation_id(row.get("operation_id")),
        int(row.get("balance_after") or 0),
        int(row.get("aff_quota_after") or 0),
        int(row.get("aff_frozen_quota_after") or 0),
        int(row.get("aff_history_quota_after") or 0),
        int(row.get("created_at") or 0),
        int(row.get("updated_at") or 0),
    )


def reconcile_target(target: Any, snapshot: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """Verify 100% mathematical & key-level parity between Sub2API snapshot and target NewAPI DB."""
    dialect = target.dialect
    qkey = _quote_ident("key", dialect)
    platform_quota_table = resolve_platform_quota_table(target)

    synthetic_team_uids = synthetic_team_principal_ids(snapshot)
    s2a_real_users = [u for u in snapshot.get("users", []) if int(u["id"]) not in synthetic_team_uids]
    s2a_active_users = [u for u in s2a_real_users if u.get("deleted_at") is None]
    s2a_balance_sum_usd = sum(Decimal(str(u.get("balance") or 0)) for u in s2a_active_users)

    db_user_agg = target.query_json(
        "SELECT COUNT(*) AS total_users, "
        "SUM(CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END) AS active_users, "
        "COALESCE(SUM(CASE WHEN deleted_at IS NULL THEN quota ELSE 0 END), 0) AS active_quota_sum "
        "FROM users"
    )[0]
    db_total_users = int(db_user_agg["total_users"])
    db_active_users = int(db_user_agg["active_users"])
    db_active_quota_sum = int(db_user_agg["active_quota_sum"])
    db_balance_sum_usd = Decimal(db_active_quota_sum) / QUOTA_DECIMAL
    wallet_diff_usd = abs(s2a_balance_sum_usd - db_balance_sum_usd)

    expected_registration_sites = {
        int(u["id"]): str(u.get("registration_site") or "") for u in bundle["users"]
    }
    actual_registration_sites = {
        int(u["id"]): str(u.get("registration_site") or "")
        for u in target.query_json("SELECT id, registration_site FROM users")
    }
    registration_site_mismatches = sum(
        1
        for uid, expected in expected_registration_sites.items()
        if actual_registration_sites.get(uid) != expected
    ) + sum(1 for uid in actual_registration_sites if uid not in expected_registration_sites)

    expected_pricing_sites = {
        int(u["id"]): str(u.get("pricing_site") or "main").strip().lower() or "main" for u in bundle["users"]
    }
    actual_pricing_sites = {
        int(u["id"]): str(u.get("pricing_site") or "main").strip().lower() or "main"
        for u in target.query_json("SELECT id, pricing_site FROM users")
    }
    pricing_site_mismatches = sum(
        1
        for uid, expected in expected_pricing_sites.items()
        if actual_pricing_sites.get(uid) != expected
    ) + sum(1 for uid in actual_pricing_sites if uid not in expected_pricing_sites)

    # High-risk legacy policy fields must be exact before cutover. Compare the
    # persisted values rather than a UI summary so defaults cannot pass silently.
    expected_user_compat = {
        int(row["id"]): (
            int(row.get("frozen_balance") or 0), str(row.get("signup_source") or "email"),
            int(row.get("concurrency") or 0), int(row.get("last_active_at") or 0),
            bool(row.get("restrict_public_groups")), str(row.get("allowed_groups") or "[]"),
            bool(row.get("balance_notify_enabled")), str(row.get("balance_notify_threshold_type") or "fixed"),
            int(row.get("balance_notify_threshold") or 0), str(row.get("balance_notify_extra_emails") or "[]"),
            int(row.get("total_recharged") or 0), int(row.get("rpm_limit") or 0),
        )
        for row in bundle["users"]
    }
    actual_user_compat = {
        int(row["id"]): (
            int(row.get("frozen_balance") or 0), str(row.get("signup_source") or "email"),
            int(row.get("concurrency") or 0), int(row.get("last_active_at") or 0),
            parse_bool(row.get("restrict_public_groups")), str(row.get("allowed_groups") or "[]"),
            parse_bool(row.get("balance_notify_enabled"), default=True), str(row.get("balance_notify_threshold_type") or "fixed"),
            int(row.get("balance_notify_threshold") or 0), str(row.get("balance_notify_extra_emails") or "[]"),
            int(row.get("total_recharged") or 0), int(row.get("rpm_limit") or 0),
        )
        for row in target.query_json(
            "SELECT id, frozen_balance, signup_source, concurrency, last_active_at, restrict_public_groups, "
            "allowed_groups, balance_notify_enabled, balance_notify_threshold_type, balance_notify_threshold, "
            "balance_notify_extra_emails, total_recharged, rpm_limit FROM users"
        )
    }
    user_compat_mismatches = sum(
        1 for uid, expected in expected_user_compat.items() if actual_user_compat.get(uid) != expected
    ) + sum(1 for uid in actual_user_compat if uid not in expected_user_compat)

    expected_allowed_groups = {
        (int(row["user_id"]), int(row["group_id"])): str(row.get("group_name") or "")
        for row in bundle.get("user_allowed_groups", [])
    }
    actual_allowed_groups = {
        (int(row["user_id"]), int(row["group_id"])): str(row.get("group_name") or "")
        for row in target.query_json("SELECT user_id, group_id, group_name FROM user_allowed_groups")
    }
    allowed_group_mismatches = sum(
        1 for key, expected in expected_allowed_groups.items() if actual_allowed_groups.get(key) != expected
    ) + sum(1 for key in actual_allowed_groups if key not in expected_allowed_groups)

    def _quota_row_signature(row: dict[str, Any]) -> tuple[Any, ...]:
        def nullable_int(value: Any) -> int | None:
            return None if value in (None, "") else int(value)
        return (
            int(row.get("user_id") or 0), str(row.get("platform") or ""),
            nullable_int(row.get("daily_limit")), nullable_int(row.get("weekly_limit")), nullable_int(row.get("monthly_limit")),
            int(row.get("daily_usage") or 0), int(row.get("weekly_usage") or 0), int(row.get("monthly_usage") or 0),
            int(row.get("daily_window_start") or 0), int(row.get("weekly_window_start") or 0), int(row.get("monthly_window_start") or 0),
            str(row.get("deleted_at") or "") or "",
        )

    expected_platform_quotas = {
        (int(row["user_id"]), str(row["platform"])): _quota_row_signature(row)
        for row in bundle.get("user_platform_quotas", [])
    }
    actual_platform_quotas = {
        (int(row["user_id"]), str(row["platform"])): _quota_row_signature(row)
        for row in target.query_json(
            "SELECT user_id, platform, daily_limit, weekly_limit, monthly_limit, daily_usage, weekly_usage, "
            "monthly_usage, daily_window_start, weekly_window_start, monthly_window_start, deleted_at "
            f"FROM {_quote_ident(platform_quota_table, dialect)}"
        )
    }
    platform_quota_mismatches = sum(
        1 for key, expected in expected_platform_quotas.items() if actual_platform_quotas.get(key) != expected
    ) + sum(1 for key in actual_platform_quotas if key not in expected_platform_quotas)

    # Verify 100% active API key parity
    s2a_active_keys = {
        int(k["id"]): str(k["key"])
        for k in snapshot.get("api_keys", [])
        if k.get("deleted_at") is None
    }
    db_tokens = target.query_json(f"SELECT id, {qkey} AS token_key, deleted_at FROM tokens")
    db_active_tokens = {int(r["id"]): str(r["token_key"]) for r in db_tokens if r.get("deleted_at") is None}

    key_mismatches = 0
    for kid, orig_key in s2a_active_keys.items():
        got_body = db_active_tokens.get(kid)
        if got_body is None:
            key_mismatches += 1
            continue
        reconstructed = ("sk-" + got_body) if orig_key.startswith("sk-") else got_body
        if reconstructed != orig_key:
            key_mismatches += 1

    # Active subscriptions parity
    server_unix = bundle["server_unix"]
    s2a_active_subs = [
        s for s in bundle["user_subscriptions"] if s["status"] == "active" and int(s["end_time"]) > server_unix
    ]
    s2a_rem_total_quota = sum(max(0, int(s["amount_total"]) - int(s["amount_used"])) for s in s2a_active_subs)
    s2a_rem_weekly_quota = sum(max(0, int(s["weekly_amount"]) - int(s["weekly_used"])) for s in s2a_active_subs)

    db_subs = target.query_json(
        f"SELECT id, amount_total, amount_used, weekly_amount, weekly_used, status, end_time "
        f"FROM user_subscriptions WHERE status = 'active' AND end_time > {server_unix}"
    )
    db_rem_total_quota = sum(max(0, int(r["amount_total"]) - int(r["amount_used"])) for r in db_subs)
    db_rem_weekly_quota = sum(max(0, int(r["weekly_amount"]) - int(r["weekly_used"])) for r in db_subs)

    # Teams & members parity
    db_teams_cnt = int(target.query_json("SELECT COUNT(*) AS c FROM workspace_teams")[0]["c"])
    db_members = target.query_json("SELECT user_id, team_id, weekly_quota_limit, weekly_quota_used FROM workspace_members")
    expected_members = {
        (int(m["team_id"]), int(m["user_id"])): (int(m["weekly_quota_limit"]), int(m["weekly_quota_used"]))
        for m in bundle["workspace_members"]
    }
    actual_members = {
        (int(m["team_id"]), int(m["user_id"])): (int(m["weekly_quota_limit"]), int(m["weekly_quota_used"]))
        for m in db_members
    }

    db_topups_cnt = int(target.query_json("SELECT COUNT(*) AS c FROM top_ups")[0]["c"])
    db_sub_orders_cnt = int(target.query_json("SELECT COUNT(*) AS c FROM subscription_orders")[0]["c"])
    db_redeems_cnt = int(target.query_json("SELECT COUNT(*) AS c FROM redemptions")[0]["c"])

    # Verify the persisted affiliate policy as well as the row-level ledger.
    # A source preflight can be correct while a target options row is stale or
    # manually changed, which would alter the user-visible rebate behavior.
    source_policy = bundle.get("affiliate_policy_reconciliation")
    source_policy_observed = source_policy.get("observed", {}) if isinstance(source_policy, dict) else {}
    target_policy_rows = {
        str(row.get("key") or ""): str(row.get("value") or "").strip()
        for row in target.query_json(
            "SELECT \"key\", \"value\" FROM options WHERE \"key\" IN "
            "('affiliate_setting.enabled', 'affiliate_setting.rebate_rate_percent', 'affiliate_setting.freeze_hours')"
        )
    }

    def normalized_bool(value: Any) -> str:
        text = str(value or "").strip().lower()
        return "true" if text in {"1", "true", "yes", "on"} else "false"

    def normalized_decimal(value: Any) -> Decimal | None:
        try:
            return Decimal(str(value).strip()).quantize(Decimal("0.0001"))
        except Exception:
            return None

    def normalized_integer(value: Any) -> int | None:
        try:
            parsed = Decimal(str(value).strip())
            if parsed != parsed.to_integral_value():
                return None
            return int(parsed)
        except Exception:
            return None

    expected_policy_values = {
        "affiliate_setting.enabled": normalized_bool(source_policy_observed.get("affiliate_enabled")),
        "affiliate_setting.rebate_rate_percent": normalized_decimal(source_policy_observed.get("affiliate_rebate_rate")),
        "affiliate_setting.freeze_hours": normalized_integer(source_policy_observed.get("affiliate_rebate_freeze_hours")),
    }
    actual_policy_values = {
        "affiliate_setting.enabled": normalized_bool(target_policy_rows.get("affiliate_setting.enabled")),
        "affiliate_setting.rebate_rate_percent": normalized_decimal(
            target_policy_rows.get("affiliate_setting.rebate_rate_percent")
        ),
        "affiliate_setting.freeze_hours": normalized_integer(target_policy_rows.get("affiliate_setting.freeze_hours")),
    }
    policy_mismatches = sum(
        1
        for key, expected in expected_policy_values.items()
        if actual_policy_values.get(key) != expected
    )
    expected_affiliate_users = {
        int(row["id"]): (
            int(row.get("aff_quota") or 0),
            int(row.get("aff_frozen_quota") or 0),
            int(row.get("aff_history") or 0),
            None if row.get("aff_rebate_rate_percent") in (None, "") else float(row["aff_rebate_rate_percent"]),
        )
        for row in bundle["users"]
    }
    actual_affiliate_users = {
        int(row["id"]): (
            int(row.get("aff_quota") or 0),
            int(row.get("aff_frozen_quota") or 0),
            int(row.get("aff_history") or 0),
            None if row.get("aff_rebate_rate_percent") in (None, "") else float(row["aff_rebate_rate_percent"]),
        )
        for row in target.query_json(
            "SELECT id, aff_quota, aff_frozen_quota, aff_history, aff_rebate_rate_percent FROM users"
        )
    }
    affiliate_user_mismatches = 0
    for uid, expected in expected_affiliate_users.items():
        actual = actual_affiliate_users.get(uid)
        if actual is None or actual[:3] != expected[:3] or (
            actual[3] is None and expected[3] is not None
        ) or (
            actual[3] is not None and expected[3] is None
        ) or (
            actual[3] is not None and expected[3] is not None and abs(actual[3] - expected[3]) > 0.0001
        ):
            affiliate_user_mismatches += 1
    affiliate_user_mismatches += sum(1 for uid in actual_affiliate_users if uid not in expected_affiliate_users)
    expected_affiliate_ledgers = {
        int(row["id"]): _affiliate_ledger_reconcile_signature(row)
        for row in bundle.get("affiliate_ledgers", [])
    }
    actual_affiliate_ledgers = {
        int(row["id"]): _affiliate_ledger_reconcile_signature(row)
        for row in target.query_json(
            "SELECT id, user_id, source_user_id, source_order_id, source_order_type, trade_no, action, amount, "
            "payment_amount, payment_currency, rebate_rate_percent, frozen_until, operation_id, balance_after, "
            "aff_quota_after, aff_frozen_quota_after, aff_history_quota_after, created_at, updated_at "
            "FROM affiliate_ledgers"
        )
    }
    affiliate_ledger_mismatches = sum(
        1 for ledger_id, expected in expected_affiliate_ledgers.items() if actual_affiliate_ledgers.get(ledger_id) != expected
    ) + sum(1 for ledger_id in actual_affiliate_ledgers if ledger_id not in expected_affiliate_ledgers)

    expected_legacy_aliases = {
        (str(row.get("alias") or ""), int(row.get("user_id") or 0), str(row.get("source") or ""))
        for row in bundle.get("legacy_login_aliases", [])
    }
    actual_legacy_aliases = {
        (str(row.get("alias") or ""), int(row.get("user_id") or 0), str(row.get("source") or ""))
        for row in target.query_json("SELECT alias, user_id, source FROM legacy_login_aliases")
    }
    legacy_alias_mismatches = len(expected_legacy_aliases - actual_legacy_aliases) + len(
        actual_legacy_aliases - expected_legacy_aliases
    )

    checks = {
        "users_total_match": db_total_users == len(s2a_real_users),
        "users_active_match": db_active_users == len(s2a_active_users),
        "registration_sites_exact_match": registration_site_mismatches == 0,
        "pricing_sites_exact_match": pricing_site_mismatches == 0,
        "user_compatibility_fields_exact_match": (
            len(actual_user_compat) == len(expected_user_compat) and user_compat_mismatches == 0
        ),
        "user_allowed_groups_exact_match": (
            len(actual_allowed_groups) == len(expected_allowed_groups) and allowed_group_mismatches == 0
        ),
        "user_platform_quotas_exact_match": (
            len(actual_platform_quotas) == len(expected_platform_quotas) and platform_quota_mismatches == 0
        ),
        "wallet_sum_within_0_0001_usd": float(wallet_diff_usd) < 0.0001,
        "tokens_total_match": len(db_tokens) == len(snapshot.get("api_keys", [])),
        "tokens_active_100pct_exact_key_match": (len(db_active_tokens) == len(s2a_active_keys) and key_mismatches == 0),
        "active_subscriptions_count_match": len(db_subs) == len(s2a_active_subs),
        "active_subscriptions_remaining_quota_match": (
            db_rem_total_quota == s2a_rem_total_quota and db_rem_weekly_quota == s2a_rem_weekly_quota
        ),
        "teams_count_match": db_teams_cnt == len(bundle["workspace_teams"]),
        "team_members_limits_and_usage_match": actual_members == expected_members,
        "orders_and_redemptions_match": (
            db_topups_cnt == len(bundle["top_ups"])
            and db_sub_orders_cnt == len(bundle["subscription_orders"])
            and db_redeems_cnt == len(bundle["redemptions"])
        ),
        "affiliate_user_balances_exact_match": (
            len(actual_affiliate_users) == len(expected_affiliate_users) and affiliate_user_mismatches == 0
        ),
        "affiliate_policy_exact_match": (
            isinstance(source_policy, dict)
            and bool(source_policy.get("passed"))
            and policy_mismatches == 0
        ),
        "affiliate_ledger_exact_match": (
            len(actual_affiliate_ledgers) == len(expected_affiliate_ledgers) and affiliate_ledger_mismatches == 0
        ),
        "legacy_login_aliases_exact_match": (
            len(actual_legacy_aliases) == len(expected_legacy_aliases) and legacy_alias_mismatches == 0
        ),
    }

    return {
        "all_passed": all(checks.values()),
        "dialect": dialect,
        "checks": checks,
        "metrics": {
            "sub2api_real_users_total": len(s2a_real_users),
            "newapi_users_total": db_total_users,
            "sub2api_active_users": len(s2a_active_users),
            "newapi_active_users": db_active_users,
            "registration_site_mismatches": registration_site_mismatches,
            "pricing_site_mismatches": pricing_site_mismatches,
            "user_compatibility_mismatches": user_compat_mismatches,
            "user_allowed_groups_mismatches": allowed_group_mismatches,
            "user_platform_quotas_mismatches": platform_quota_mismatches,
            "user_allowed_groups_total": len(actual_allowed_groups),
            "user_platform_quotas_total": len(actual_platform_quotas),
            "sub2api_synthetic_team_principals_remapped": len(synthetic_team_uids),
            "sub2api_wallet_sum_usd": float(round(s2a_balance_sum_usd, 8)),
            "newapi_wallet_sum_usd": float(round(db_balance_sum_usd, 8)),
            "wallet_abs_diff_usd": float(round(wallet_diff_usd, 10)),
            "sub2api_api_keys_total": len(snapshot.get("api_keys", [])),
            "newapi_tokens_total": len(db_tokens),
            "active_keys_count": len(s2a_active_keys),
            "active_key_mismatches": key_mismatches,
            "active_subscriptions_count": len(db_subs),
            "active_subscriptions_remaining_total_quota": db_rem_total_quota,
            "active_subscriptions_remaining_weekly_quota": db_rem_weekly_quota,
            "workspace_teams_count": db_teams_cnt,
            "workspace_members_active_or_disabled": len(db_members),
            "top_ups_count": db_topups_cnt,
            "subscription_orders_count": db_sub_orders_cnt,
            "redemptions_count": db_redeems_cnt,
            "affiliate_ledger_expected": len(expected_affiliate_ledgers),
            "affiliate_ledger_actual": len(actual_affiliate_ledgers),
            "affiliate_ledger_mismatches": affiliate_ledger_mismatches,
            "affiliate_user_mismatches": affiliate_user_mismatches,
            "affiliate_policy_mismatches": policy_mismatches,
            "legacy_login_aliases_expected": len(expected_legacy_aliases),
            "legacy_login_aliases_actual": len(actual_legacy_aliases),
            "legacy_login_aliases_mismatches": legacy_alias_mismatches,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate & reconcile Sub2API database snapshot into NewAPI.")
    parser.add_argument("--snapshot-json", type=pathlib.Path, required=True, help="Path to read-only Sub2API snapshot JSON")

    tgt = parser.add_mutually_exclusive_group()
    tgt.add_argument("--sqlite-path", type=pathlib.Path, help="Target NewAPI SQLite database path")
    tgt.add_argument("--postgres-dsn", help="Target NewAPI PostgreSQL DSN (postgres://...)")
    tgt.add_argument("--mysql-dsn", help="Target NewAPI MySQL DSN (user:pass@tcp(host:port)/db)")

    parser.add_argument("--pg-bin", type=pathlib.Path, help="Optional directory containing psql binary")
    parser.add_argument("--mysql-bin", type=pathlib.Path, help="Optional directory containing mysql binary")
    parser.add_argument("--sub2api-totp-key", default="", help="Optional 64-hex Sub2API TOTP/invite AES-256 key")
    parser.add_argument("--crypto-secret", default="", help="Optional target NewAPI CRYPTO_SECRET for invite re-encryption")
    parser.add_argument(
        "--dc9-history-dir",
        type=pathlib.Path,
        help=(
            "Optional read-only history bundle exported from the frozen DC9 dump. "
            "When supplied, usage_logs, attribution, billing dedup, funding, "
            "legacy usage, and sanitized audit rows are replayed after the base ETL."
        ),
    )
    parser.add_argument(
        "--preserve-payment-gateways",
        action="store_true",
        help="Preserve payment gateway settings (disabled by default so rehearsals never hit live payment callbacks)",
    )
    parser.add_argument(
        "--authoritative-replace",
        action="store_true",
        help=(
            "Replace user, team, wallet, order and history rows on the dedicated target "
            "with the frozen DC9 snapshot before applying it"
        ),
    )
    parser.add_argument(
        "--history-only",
        action="store_true",
        help=(
            "Replay only the frozen DC9 history bundle into an existing target. "
            "Preserves current users, keys, balances and post-cutover logs. "
            "Requires --dc9-history-dir and cannot be combined with --authoritative-replace."
        ),
    )
    parser.add_argument("--dry-run", action="store_true", help="Transform in memory without writing to target DB")
    parser.add_argument("--verify", action="store_true", help="Run reconciliation verification against target DB")
    parser.add_argument("--verify-only", action="store_true", help="Only run reconciliation without applying writes")
    parser.add_argument("--report-json", type=pathlib.Path, help="Optional path to write redacted JSON report")

    args = parser.parse_args(argv)
    if args.history_only and not args.dc9_history_dir:
        parser.error("--history-only requires --dc9-history-dir")
    if args.history_only and args.authoritative_replace:
        parser.error("--history-only cannot be combined with --authoritative-replace")
    if args.history_only and (args.verify or args.verify_only):
        parser.error("--history-only does not support full snapshot reconciliation; verify the history receipt separately")
    snapshot = json.loads(args.snapshot_json.read_text(encoding="utf-8"))

    bundle = transform_sub2api_to_newapi(
        snapshot,
        preserve_payment_gateways=args.preserve_payment_gateways,
        sub2api_totp_key=args.sub2api_totp_key,
        newapi_crypto_secret=args.crypto_secret,
    )
    dc9_history_bundle: dict[str, Any] | None = None
    if args.dc9_history_dir:
        history_source = load_dc9_history(args.dc9_history_dir)
        # Bind the history envelope to the exact business snapshot used by the
        # same run. The exporter may have been generated separately, so make
        # the relation explicit in every archived row and receipt.
        snapshot_sha256 = hashlib.sha256(args.snapshot_json.read_bytes()).hexdigest()
        history_manifest = history_source.setdefault("receipt", {}).setdefault("manifest", {})
        history_manifest["snapshot_sha256"] = snapshot_sha256
        dc9_history_bundle = transform_dc9_history(snapshot, bundle, history_source)

    # The public package catalog and affiliate policy are launch contracts.
    # Never apply a bundle while a confirmed CNY price point is missing, a
    # superseded card is still saleable, or the source affiliate policy was not
    # exported.  Dry-run remains useful because it prints exact blocking
    # preflight results and exits non-zero for CI gating.
    price_preflight = bundle.get("subscription_price_reconciliation")
    affiliate_preflight = bundle.get("affiliate_policy_reconciliation")
    failed_preflights: dict[str, Any] = {}
    if isinstance(price_preflight, dict) and not price_preflight.get("passed", False):
        failed_preflights["subscription_price_reconciliation"] = price_preflight
    if isinstance(affiliate_preflight, dict) and not affiliate_preflight.get("passed", False):
        failed_preflights["affiliate_policy_reconciliation"] = affiliate_preflight
    migration_audit = bundle.get("migration_audit")
    if isinstance(migration_audit, dict) and migration_audit.get("affiliate_ledger_skips"):
        failed_preflights["affiliate_ledger_reconciliation"] = {
            "passed": False,
            "skipped_rows": migration_audit["affiliate_ledger_skips"],
            "reason": "affiliate ledger rows would be omitted from the target",
        }
    if isinstance(migration_audit, dict) and migration_audit.get("affiliate_operation_id_remaps"):
        failed_preflights["affiliate_operation_id_reconciliation"] = {
            "passed": False,
            "remapped_rows": migration_audit["affiliate_operation_id_remaps"],
            "reason": "duplicate source operation IDs require manual review",
        }
    # Synthetic team billing principals are intentionally omitted from the
    # target users table and therefore their allowlist rows are expected to be
    # absent. Real-user and real-platform omissions remain a hard block.
    native_team_uids = synthetic_team_principal_ids(snapshot)
    compatibility_skips = {}
    accepted_compatibility_skips = {}
    for key in ("user_allowed_group_skips", "user_platform_quota_skips"):
        rows = migration_audit.get(key, []) if isinstance(migration_audit, dict) else []
        if not rows:
            continue
        accepted = [row for row in rows if int(row.get("user_id") or 0) in native_team_uids]
        unexpected = [row for row in rows if int(row.get("user_id") or 0) not in native_team_uids]
        if accepted:
            accepted_compatibility_skips[key] = accepted
        if unexpected:
            compatibility_skips[key] = unexpected
    if compatibility_skips:
        failed_preflights["compatibility_field_reconciliation"] = {
            "passed": False,
            "skipped_rows": compatibility_skips,
            "accepted_synthetic_team_principal_rows": accepted_compatibility_skips,
            "reason": "compatibility rows for real users would be omitted from the target",
        }
    if failed_preflights:
        blocked = {
            "migration_blocked": "migration_preflight_failed",
            **failed_preflights,
        }
        serialized = json.dumps(blocked, ensure_ascii=False, indent=2)
        leaks = s2a_upstreams.scan_text_for_secrets(serialized)
        if leaks:
            raise RuntimeError(f"Secret scan blocked price preflight output: {leaks}")
        print(serialized)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(serialized + "\n", encoding="utf-8")
        return 2

    if args.dry_run:
        summary = {k: len(v) for k, v in bundle.items() if isinstance(v, (list, dict))}
        output = {
            "dry_run": True,
            "planned_counts": summary,
            "migration_audit": bundle.get("migration_audit", {}),
        }
        if dc9_history_bundle is not None:
            output["dc9_history"] = {
                "planned_counts": dc9_history_bundle.get("receipt", {}).get("mapped_counts", {}),
                "usage_total_cost_usd": dc9_history_bundle.get("receipt", {}).get("usage_total_cost_usd", "0"),
                "usage_actual_cost_usd": dc9_history_bundle.get("receipt", {}).get("usage_actual_cost_usd", "0"),
                "missing_optional_tables": dc9_history_bundle.get("receipt", {}).get("missing_optional_tables", []),
            }
        serialized = json.dumps(output, ensure_ascii=False, indent=2)
        leaks = s2a_upstreams.scan_text_for_secrets(serialized)
        if leaks:
            raise RuntimeError(f"Secret scan blocked dry-run output: {leaks}")
        print(serialized)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(serialized + "\n", encoding="utf-8")
        return 0

    if args.sqlite_path:
        target: Any = SQLiteTarget(args.sqlite_path)
    elif args.postgres_dsn:
        target = PostgresPSQLTarget(args.postgres_dsn, pg_bin=args.pg_bin)
    elif args.mysql_dsn:
        target = MySQLCLITarget(args.mysql_dsn, mysql_bin=args.mysql_bin)
    else:
        raise RuntimeError("Specify one of --sqlite-path, --postgres-dsn, or --mysql-dsn (or --dry-run)")

    applied_counts: dict[str, int] | None = None
    history_counts: dict[str, int] | None = None
    if not args.verify_only:
        if not args.history_only:
            applied_counts = apply_transformed_data(
                target,
                bundle,
                authoritative_replace=args.authoritative_replace,
            )
        if dc9_history_bundle is not None:
            history_counts = apply_dc9_history(
                target,
                dc9_history_bundle,
                authoritative_replace=args.authoritative_replace,
                remap_log_ids=args.history_only,
            )

    reconciliation: dict[str, Any] | None = None
    if args.verify or args.verify_only:
        reconciliation = reconcile_target(target, snapshot, bundle)

    output = {
        "authoritative_replace": bool(args.authoritative_replace),
        "applied": applied_counts,
        "dc9_history_applied": history_counts,
        "dc9_history": (
            {
                "planned_counts": dc9_history_bundle.get("receipt", {}).get("mapped_counts", {}),
                "usage_total_cost_usd": dc9_history_bundle.get("receipt", {}).get("usage_total_cost_usd", "0"),
                "usage_actual_cost_usd": dc9_history_bundle.get("receipt", {}).get("usage_actual_cost_usd", "0"),
                "missing_optional_tables": dc9_history_bundle.get("receipt", {}).get("missing_optional_tables", []),
            }
            if dc9_history_bundle is not None
            else None
        ),
        "reconciliation": reconciliation,
        "migration_audit": bundle.get("migration_audit", {}),
    }
    serialized = json.dumps(output, ensure_ascii=False, indent=2)
    leaks = s2a_upstreams.scan_text_for_secrets(serialized)
    if leaks:
        raise RuntimeError(f"Secret scan blocked reconciliation output: {leaks}")
    print(serialized)

    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(serialized + "\n", encoding="utf-8")

    if reconciliation is not None and not reconciliation["all_passed"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
