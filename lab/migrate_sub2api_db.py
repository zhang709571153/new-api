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

QUOTA_PER_UNIT = 500_000
QUOTA_DECIMAL = Decimal(QUOTA_PER_UNIT)
DEFAULT_USD_TO_CNY = "7"
ADMIN_GRANT_PLAN_ID = 1000
ADMIN_GRANT_PLAN_TITLE = "Realyu 月度额度（管理员开通）"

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


def format_sql_timestamp(val: Any) -> str | None:
    """Normalize optional soft-delete timestamp to UTC SQL timestamp string or None."""
    if val is None or val == "":
        return None
    ts = parse_unix_ts(val, default=0)
    if ts <= 0:
        return None
    return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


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

    groups_by_id: dict[int, dict[str, Any]] = {int(g["id"]): g for g in snapshot.get("groups", [])}
    native_team_uids: dict[int, int] = {
        int(r["user_id"]): int(r["team_id"]) for r in snapshot.get("realyu_native_teams", [])
    }
    legacy_identities: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("realyu_legacy_identities", [])
    }
    affiliates_by_uid: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("user_affiliates", [])
    }
    personal_access_by_uid: dict[int, dict[str, Any]] = {
        int(r["user_id"]): r for r in snapshot.get("realyu_personal_access", [])
    }
    allowed_groups_by_uid: dict[int, set[int]] = {}
    for ag in snapshot.get("user_allowed_groups", []):
        allowed_groups_by_uid.setdefault(int(ag["user_id"]), set()).add(int(ag["group_id"]))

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

    # Convert active Sub2API announcements into NewAPI `console_setting.announcements`
    newapi_announcements: list[dict[str, str]] = []
    for ann in sorted(snapshot.get("announcements", []), key=lambda a: int(a["id"]), reverse=True):
        if str(ann.get("status") or "").lower() != "active":
            continue
        title = str(ann.get("title") or "").strip()[:100]
        content = str(ann.get("content") or "").strip()
        if not content:
            continue
        if len(content) > 495:
            content = content[:492] + "..."
        pub_ts = parse_unix_ts(ann.get("starts_at") or ann.get("created_at"), default=server_unix)
        pub_iso = dt.datetime.fromtimestamp(pub_ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        item: dict[str, str] = {
            "content": content,
            "publishDate": pub_iso,
            "type": "default",
        }
        if title:
            item["extra"] = title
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
        u for u in snapshot.get("users", []) if int(u["id"]) not in native_team_uids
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
        if inviter_id in native_team_uids:
            inviter_id = 0
        aff_count = int(aff.get("aff_count") or 0) if aff else 0
        aff_quota = usd_to_quota(aff.get("aff_quota") or 0) if aff else 0
        aff_history = usd_to_quota(aff.get("aff_history_quota") or 0) if aff else 0

        # OAuth bindings
        ob = oauth_by_uid.get(uid, {})
        wechat_val = str(u.get("wechat") or "").strip()[:64] or ob.get("wechat_id", "")

        # User setting JSON
        setting_obj: dict[str, Any] = {
            "sidebar_modules": build_default_sidebar_config(role),
        }
        if uid in users_with_subs_or_teams:
            setting_obj["billing_preference"] = "subscription_first"
        if u.get("balance_notify_enabled"):
            setting_obj["notify_type"] = "email"
            if u.get("balance_notify_threshold") is not None:
                setting_obj["quota_warning_threshold"] = usd_to_quota(u.get("balance_notify_threshold"))

        created_at = parse_unix_ts(u.get("created_at"), default=server_unix)
        last_login_at = parse_unix_ts(u.get("last_login_at") or u.get("last_active_at"), default=0)
        remark = str(u.get("notes") or "").strip()[:255]

        migrated_users.append({
            "id": uid,
            "username": candidate_username,
            "password": str(u.get("password_hash") or ""),
            "display_name": display_name,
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
            "used_quota": used_quota,
            "request_count": request_count,
            "group": user_group,
            "aff_code": aff_code,
            "aff_count": aff_count,
            "aff_quota": aff_quota,
            "aff_history": aff_history,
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
        elif raw_uid in native_team_uids:
            team_id = native_team_uids[raw_uid]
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
        if raw_uid in native_team_uids:
            tid = native_team_uids[raw_uid]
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
                "provider_payload": "",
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
        "options": options_map,
        "users": migrated_users,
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


def apply_transformed_data(target: Any, bundle: dict[str, Any]) -> dict[str, int]:
    """Idempotently upsert all migrated tables into target database in one atomic transaction."""
    dialect = target.dialect
    stmts: list[str] = []

    if dialect == "mysql":
        # Ensure case-sensitive username uniqueness on MySQL so case-distinct legacy login names never collide
        stmts.append("ALTER TABLE `users` MODIFY COLUMN `username` VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;")
        stmts.append("ALTER TABLE `tokens` MODIFY COLUMN `key` VARCHAR(128);")
    elif dialect == "postgres":
        stmts.append('ALTER TABLE "tokens" ALTER COLUMN "key" TYPE VARCHAR(128);')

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

    migrated_team_ids = [int(t["id"]) for t in bundle["workspace_teams"]]
    if migrated_team_ids:
        tid_csv = ", ".join(str(i) for i in migrated_team_ids)
        stmts.append(f"DELETE FROM {_quote_ident('workspace_invites', dialect)} WHERE team_id IN ({tid_csv});")

    option_rows = [{"key": k, "value": v} for k, v in sorted(bundle["options"].items())]
    stmts.extend(build_upsert_sql("options", ["key", "value"], ["key"], option_rows, dialect))

    user_cols = [
        "id", "username", "password", "display_name", "role", "status", "email",
        "github_id", "discord_id", "oidc_id", "wechat_id", "telegram_id", "linux_do_id",
        "quota", "used_quota", "request_count", "group", "aff_code", "aff_count",
        "aff_quota", "aff_history", "inviter_id", "setting", "remark", "stripe_customer",
        "created_at", "last_login_at", "auth_version", "deleted_at",
    ]
    stmts.extend(build_upsert_sql("users", user_cols, ["id"], bundle["users"], dialect))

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

    team_cols = ["id", "owner_user_id", "name", "seat_limit", "created_at"]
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
        "payment_provider", "create_time", "complete_time", "status",
    ]
    stmts.extend(build_upsert_sql("top_ups", topup_cols, ["id"], bundle["top_ups"], dialect))

    sub_order_cols = [
        "id", "user_id", "plan_id", "money", "currency", "funding_scope", "seat_limit",
        "weekly_amount", "team_name", "team_id", "trade_no", "payment_method",
        "payment_provider", "status", "create_time", "complete_time", "provider_payload",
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
            "users", "tokens", "subscription_plans", "workspace_teams",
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


def reconcile_target(target: Any, snapshot: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """Verify 100% mathematical & key-level parity between Sub2API snapshot and target NewAPI DB."""
    dialect = target.dialect
    qkey = _quote_ident("key", dialect)

    native_team_uids = {int(r["user_id"]) for r in snapshot.get("realyu_native_teams", [])}
    s2a_real_users = [u for u in snapshot.get("users", []) if int(u["id"]) not in native_team_uids]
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

    checks = {
        "users_total_match": db_total_users == len(s2a_real_users),
        "users_active_match": db_active_users == len(s2a_active_users),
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
            "sub2api_synthetic_team_principals_remapped": len(native_team_uids),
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
        "--preserve-payment-gateways",
        action="store_true",
        help="Preserve payment gateway settings (disabled by default so rehearsals never hit live payment callbacks)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Transform in memory without writing to target DB")
    parser.add_argument("--verify", action="store_true", help="Run reconciliation verification against target DB")
    parser.add_argument("--verify-only", action="store_true", help="Only run reconciliation without applying writes")
    parser.add_argument("--report-json", type=pathlib.Path, help="Optional path to write redacted JSON report")

    args = parser.parse_args(argv)
    snapshot = json.loads(args.snapshot_json.read_text(encoding="utf-8"))

    bundle = transform_sub2api_to_newapi(
        snapshot,
        preserve_payment_gateways=args.preserve_payment_gateways,
        sub2api_totp_key=args.sub2api_totp_key,
        newapi_crypto_secret=args.crypto_secret,
    )

    if args.dry_run:
        summary = {k: len(v) for k, v in bundle.items() if isinstance(v, (list, dict))}
        print(json.dumps({"dry_run": True, "planned_counts": summary}, ensure_ascii=False, indent=2))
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
    if not args.verify_only:
        applied_counts = apply_transformed_data(target, bundle)

    reconciliation: dict[str, Any] | None = None
    if args.verify or args.verify_only:
        reconciliation = reconcile_target(target, snapshot, bundle)

    output = {
        "applied": applied_counts,
        "reconciliation": reconciliation,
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
