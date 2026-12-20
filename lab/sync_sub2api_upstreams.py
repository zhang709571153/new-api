#!/usr/bin/env python3
"""Idempotent Sub2API -> NewAPI upstream topology converter, exporter, and live sync tool.

Security invariants:
1. Production sources (DC9 Sub2API PostgreSQL & Video NewAPI MySQL) are accessed
   strictly READ-ONLY (`SELECT` queries only, bounded SSH timeout).
2. `--export-redacted` scrubs every API key, OAuth access/refresh/id token, email,
   private IP, password, and DSN to `"<REDACTED>"`, and runs a strict secret-leak
   regex assertion before writing any byte to disk.
3. Gemini model integrity gate rejects any cross-family downgrade mapping such as
   `gemini-4-carbon*` or `gemini-4-neon*` -> `*hydrogen*`.
4. Priority reversal matches `model/channel_cache.go` (`GetPriority() DESC`, higher
   integer wins in NewAPI vs lower integer wins in Sub2API):
   `newapi_priority = PRIORITY_ANCHOR - effective_sub2api_priority` (`1000 - p`).
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import fnmatch
import http.cookiejar
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

# NewAPI channel type constants (`constant/channel.go`)
CHANNEL_TYPE_OPENAI = 1
CHANNEL_TYPE_ANTHROPIC = 14
CHANNEL_TYPE_GEMINI = 24
CHANNEL_TYPE_MINIMAX = 35
CHANNEL_TYPE_DEEPSEEK = 43
CHANNEL_TYPE_SORA = 55
CHANNEL_TYPE_CODEX = 57
CHANNEL_TYPE_SUB2API = 59
CHANNEL_TYPE_NEWAPI = 60
CHANNEL_TYPE_TASK_PLUGIN = 61

CHANNEL_TYPE_NAMES: dict[int, str] = {
    CHANNEL_TYPE_OPENAI: "OpenAI (1)",
    CHANNEL_TYPE_ANTHROPIC: "Anthropic (14)",
    CHANNEL_TYPE_GEMINI: "Gemini (24)",
    CHANNEL_TYPE_MINIMAX: "MiniMax / Hailuo (35)",
    CHANNEL_TYPE_DEEPSEEK: "DeepSeek (43)",
    CHANNEL_TYPE_SORA: "Sora (55)",
    CHANNEL_TYPE_CODEX: "Codex OAuth (57)",
    CHANNEL_TYPE_SUB2API: "Sub2API Bridge (59)",
    CHANNEL_TYPE_NEWAPI: "NewAPI / Task Gateway (60)",
    CHANNEL_TYPE_TASK_PLUGIN: "Task Plugin (61)",
}

# NewAPI `model/channel_cache.go` sorts unique priorities in descending order
# (`sort.Reverse(sort.IntSlice(sortedUniquePriorities))`), whereas Sub2API selects
# smaller integers first (e.g. -4 > -2 > 0 > 1 > 5 > 25 > 50 > 100).
PRIORITY_ANCHOR = 1000

REDACTED = "<REDACTED>"

# Antigravity accounts are OAuth-backed in the Sub2API snapshot. OAuth is not
# used in this migration. Keep Type 59 rows for auditability, but never activate
# or apply them until a separate product decision and verification exist.
ANTIGRAVITY_OAUTH_DEFER_REASON = "antigravity_oauth_deferred"

# Public price-card policy confirmed for the NewAPI migration.  These values are
# metadata for migration/readback reports.  They must not be multiplied into
# `channel_model_pricing` a second time because the source coefficients are
# already the USD-per-million-token base used by `billing_expr`; NewAPI applies
# the selected `GroupRatio` exactly once during settlement.
REALYU_TARGET_MODEL_DISCOUNT_RATIOS: dict[str, float] = {
    "openai": 0.125,
    "anthropic": 0.24,
    "gemini": 0.16,
    "deepseek": 0.8,
}

# Six public CNY package price points.  Subscription-plan ETL preserves the
# source plan amount and the companion reconciliation helper verifies that all
# six points are present before a cutover.  Video resolution/duration prices
# remain intentionally absent until the product price card is supplied.
REALYU_PACKAGE_PRICES_CNY: tuple[str, ...] = (
    "98",
    "198",
    "398",
    "698",
    "1398",
    "2598",
)

REALYU_VIDEO_PRICING_STATUS = "blocked_pending_resolution_duration_price_card"

VIDEO_MODELS: set[str] = {
    "happywan",
    "happywan-prime",
    "wan3.0-video",
    "wan3.0-video-prime",
    "seedance-2.5",
    "seedance-2.5-flash",
    "seedance-2.0",
    "seedance-2.0-fast",
    "seedance-2.0-mini",
    "minimax-h3",
    "MiniMax-H3",
    "kling-v4.0",
    "grok-imagine-video-1.5",
    "magi-2",
    "pixverse-v7",
    "gemini-omni-1.2-flash",
}

GEMINI_4_MODELS: list[str] = [
    "gemini-4-carbon",
    "gemini-4-carbon-low",
    "gemini-4-carbon-medium",
    "gemini-4-carbon-high",
    "gemini-4-neon",
    "gemini-4-neon-low",
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-4-hydrogen",
    "gemini-4-hydrogen-low",
    "gemini-4-hydrogen-medium",
    "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh",
]

CODEX_UNSUPPORTED_MODEL_PREFIXES = (
    "gpt-image-",
    "dall-e-",
    "whisper-",
    "realyu-asr",
    "tele-speech-asr",
    "sensevoice-small",
    "gpt-4o-transcribe",
    "gpt-4o-mini-transcribe",
    "gpt-transcribe",
    "seed-",
    "suno",
    "yue2",
    "midjourney",
)

# DC9 internal Docker sidecar shims -> real upstream Sub2API account IDs.
# On DC9, Sub2API lacked NewAPI's native `hailuo` (Type 35) and `sora`/`realyu-video`
# task adaptors, so 7 local NewAPI containers bridged those accounts. When migrating
# to NewAPI directly, we unwrap the shim to the real upstream account's BaseURL + Key
# while preserving the shim's live `schedulable` status and priority.
INTERNAL_VIDEO_SHIM_TARGETS: dict[str, dict[str, Any]] = {
    "http://realyu-h3-a:3000": {"target_account_id": 105, "channel_type": CHANNEL_TYPE_MINIMAX},
    "http://realyu-h3-b:3000": {"target_account_id": 108, "channel_type": CHANNEL_TYPE_MINIMAX},
    "http://realyu-media-67:3000": {"target_account_id": 67, "channel_type": CHANNEL_TYPE_NEWAPI},
    "http://realyu-media-68:3000": {"target_account_id": 68, "channel_type": CHANNEL_TYPE_NEWAPI},
    "http://realyu-media-70:3000": {"target_account_id": 70, "channel_type": CHANNEL_TYPE_NEWAPI},
    "http://realyu-media-71:3000": {"target_account_id": 71, "channel_type": CHANNEL_TYPE_NEWAPI},
    "http://realyu-media-101:3000": {"target_account_id": 101, "channel_type": CHANNEL_TYPE_NEWAPI},
}

PRIVATE_MODEL_PATTERNS = (
    re.compile(r"^__.*__$"),
    re.compile(r"seadanc[eo]", re.IGNORECASE),
    re.compile(r"^[A-Z]{2}-", re.IGNORECASE),
    re.compile(r"^sd\d+-", re.IGNORECASE),
    re.compile(r"官网GW-", re.IGNORECASE),
    re.compile(r"-second-line-", re.IGNORECASE),
    re.compile(r"^\[AS专线\]", re.IGNORECASE),
    re.compile(r"-(?:官转|特价|满参)$"),
)

SECRET_SCAN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_or_relay_sk", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("jwt_or_oauth_eyJ", re.compile(r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}")),
    ("google_aiza", re.compile(r"\bAIza[0-9A-Za-z_-]{25,}\b")),
    ("oauth_refresh_rt", re.compile(r"\brt_[A-Za-z0-9._-]{16,}\b")),
    ("anthropic_sk_ant", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}\b")),
    ("dsn_with_password", re.compile(r"(?:postgres|postgresql|mysql|redis)://[^/\s:@]+:[^/\s@]+@", re.IGNORECASE)),
    ("email_address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

SENSITIVE_FIELD_SUBSTRINGS = (
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "id_token",
    "secret",
    "password",
    "passwd",
    "private_key",
    "client_secret",
    "webhook",
    "merchant",
    "chatgpt_account_id",
    "chatgpt_user_id",
    "account_id",
    "organization_id",
    "email",
    "cookie",
    "proxy_password",
)


def convert_priority(sub2api_priority: int | float) -> int:
    """Convert Sub2API priority (lower=first) to NewAPI priority (higher=first).

    Verified against `model/channel_cache.go`:
      `sort.Reverse(sort.IntSlice(sortedUniquePriorities))`
      `targetPriority := sortedUniquePriorities[retry]`
    """
    return PRIORITY_ANCHOR - int(round(sub2api_priority))


def normalize_base_url(raw_url: str | None, channel_type: int) -> str:
    """Normalize Sub2API account `base_url` to NewAPI's root-origin convention.

    All NewAPI channel adaptors (`openai`, `claude`, `gemini`, `minimax`, `deepseek`,
    `codex`, `sub2api`, `newapi`) append `/v1/...` or `/v1beta/...` themselves, so
    trailing `/v1` or `/v1beta` from Sub2API MUST be stripped to avoid `/v1/v1/...`.
    """
    url = (raw_url or "").strip().rstrip("/")
    if not url:
        defaults = {
            CHANNEL_TYPE_CODEX: "https://chatgpt.com",
            CHANNEL_TYPE_OPENAI: "https://api.openai.com",
            CHANNEL_TYPE_ANTHROPIC: "https://api.anthropic.com",
            CHANNEL_TYPE_GEMINI: "https://generativelanguage.googleapis.com",
            CHANNEL_TYPE_DEEPSEEK: "https://api.deepseek.com",
            CHANNEL_TYPE_MINIMAX: "https://api.minimaxi.com",
        }
        return defaults.get(channel_type, "")

    for suffix in ("/v1beta", "/v1"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break
    return url


def sanitize_display_name(name: str, fallback: str) -> str:
    """Strip accidental PII (email addresses or raw IPv4s) from channel display names."""
    cleaned = (name or "").strip()
    if not cleaned or cleaned == REDACTED:
        return fallback
    if EMAIL_RE.search(cleaned) or IPV4_RE.search(cleaned):
        return fallback
    return cleaned


def is_public_customer_model(model_name: str) -> bool:
    """Return True iff `model_name` is a clean customer-facing model identifier."""
    name = (model_name or "").strip()
    if not name:
        return False
    # Filter Sub2API resolution-bucket internal keys such as `happywan:480p`.
    if ":" in name:
        return False
    for pattern in PRIVATE_MODEL_PATTERNS:
        if pattern.search(name):
            return False
    return True


def _gemini_tier_rank(model_name: str) -> int | None:
    low = model_name.strip().lower()
    if low.startswith("gemini-4-carbon"):
        return 3
    if low.startswith("gemini-4-neon"):
        return 2
    if low.startswith("gemini-4-hydrogen"):
        return 1
    return None


def validate_gemini_model_mapping(model_mapping: dict[str, str], context: str = "") -> None:
    """Enforce RealYu Gemini model integrity rule: strictly forbid cross-family downgrades.

    Allowed:
      - `gemini-4-hydrogen-xhigh -> gemini-4-hydrogen-high` (or `gemini-4-hydrogen`)
      - `gemini-4-{carbon,neon,hydrogen}-{low,medium,high,xhigh} -> gemini-4-{same-family}*`
    Forbidden:
      - `gemini-4-carbon* -> gemini-4-neon*` or `gemini-4-hydrogen*`
      - `gemini-4-neon* -> gemini-4-hydrogen*`
      - Mapping any Claude model onto a Gemini/Antigravity channel.
    """
    prefix = f"[{context}] " if context else ""
    for src, dst in model_mapping.items():
        s_low = src.strip().lower()
        d_low = dst.strip().lower()
        if "claude" in s_low or "claude" in d_low:
            raise ValueError(f"{prefix}Claude model {src!r}->{dst!r} forbidden on Gemini/Antigravity channel")
        s_rank = _gemini_tier_rank(s_low)
        d_rank = _gemini_tier_rank(d_low)
        if s_rank is not None and d_rank is not None and d_rank < s_rank:
            raise ValueError(
                f"{prefix}Forbidden Gemini cross-family downgrade mapping detected: {src!r} -> {dst!r}"
            )


def build_codex_oauth_key(credentials: dict[str, Any], redact: bool = False) -> str:
    """Build NewAPI `ChannelTypeCodex (57)` JSON key from Sub2API OAuth credentials."""
    if redact:
        payload = {
            "access_token": REDACTED,
            "refresh_token": REDACTED,
            "id_token": REDACTED,
            "account_id": REDACTED,
            "email": REDACTED,
            "expired": str(credentials.get("expires_at") or credentials.get("expired") or ""),
            "type": "codex",
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    access_token = str(credentials.get("access_token") or "").strip()
    account_id = str(credentials.get("chatgpt_account_id") or credentials.get("account_id") or "").strip()
    payload = {
        "access_token": access_token,
        "refresh_token": str(credentials.get("refresh_token") or "").strip(),
        "id_token": str(credentials.get("id_token") or "").strip(),
        "account_id": account_id,
        "email": str(credentials.get("email") or "").strip(),
        "expired": str(credentials.get("expires_at") or credentials.get("expired") or "").strip(),
        "type": "codex",
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def map_active_groups_to_canonical(bound_group_ids: set[int], active_groups_by_id: dict[int, dict[str, Any]]) -> list[str]:
    """Compress Sub2API's 28 plan/group rows into NewAPI's compact <=64-char group set.

    `model/channel.go` declares `Group` as `varchar(64)`. Mapping Sub2API's identical-routing
    subscription plan groups onto the 4 canonical billing groups (`default`, `core`, `iplk`,
    `picture`) keeps `Channel.Group` <= 25 chars while preserving 100% of rate tiers.
    """
    canonical: list[str] = []
    for gid in sorted(bound_group_ids):
        grp = active_groups_by_id.get(gid)
        if not grp:
            continue
        name = str(grp.get("name") or "")
        rate = float(grp.get("rate_multiplier") or 0.125)
        if gid == 178 or abs(rate - 0.1) < 1e-6:
            tag = "core"
        elif gid == 76 or "Picture" in name or abs(rate - 0.14) < 1e-6:
            tag = "picture"
        elif "IPLK" in name.upper() or (58 <= gid <= 70) or abs(rate - 0.2) < 1e-6:
            tag = "iplk"
        else:
            tag = "default"
        if tag not in canonical:
            canonical.append(tag)
    if not canonical:
        canonical = ["default"]
    return canonical


def resolve_effective_sub2api_priority(
    account: dict[str, Any],
    bound_priorities: list[int],
) -> int:
    """Resolve effective Sub2API priority across bound active groups.

    In Sub2API, `account_groups.priority` overrides `accounts.priority` within each group.
    When uniform across active groups, use that exact value; when an account is Tier-1
    with varying group slots (e.g. `#13 OneAgent Claude` with `min=1, max=24 < 25`),
    use `min(bound_priorities)` so its Tier-1 precedence over peer channels is preserved.
    """
    if bound_priorities:
        return min(int(p) for p in bound_priorities)
    return int(account.get("priority") or 0)


def convert_weight(account: dict[str, Any]) -> int:
    """Convert Sub2API `load_factor` / weight into NewAPI positive channel weight."""
    lf = account.get("load_factor")
    if isinstance(lf, (int, float)) and lf > 0:
        return max(1, int(round(lf * 100))) if lf < 10 else int(round(lf))
    return 100


def _fmt_num(val: float) -> str:
    """Format floating-point USD coefficient cleanly without scientific notation."""
    rounded = round(float(val), 10)
    if abs(rounded - round(rounded)) < 1e-10:
        return str(int(round(rounded)))
    text = f"{rounded:.10f}".rstrip("0").rstrip(".")
    return text or "0"


def _token_leaf_expr(
    tier_name: str,
    in_per_tok: float | None,
    out_per_tok: float | None,
    cr_per_tok: float | None,
    cw_per_tok: float | None,
    img_out_per_tok: float | None,
    is_claude: bool,
) -> str:
    in_1m = float(in_per_tok or 0.0) * 1_000_000.0
    out_1m = float(out_per_tok or 0.0) * 1_000_000.0
    if out_1m == 0.0 and img_out_per_tok:
        # Per `pkg/billingexpr/expr.md`, Images API output tokens map to `c`.
        out_1m = float(img_out_per_tok) * 1_000_000.0
    terms = [f"p * {_fmt_num(in_1m)}", f"c * {_fmt_num(out_1m)}"]
    if cr_per_tok is not None:
        terms.append(f"cr * {_fmt_num(float(cr_per_tok) * 1_000_000.0)}")
    if cw_per_tok is not None:
        cw_1m = float(cw_per_tok) * 1_000_000.0
        terms.append(f"cc * {_fmt_num(cw_1m)}")
        if is_claude:
            # Claude 1h TTL cache creation multiplier 6 / 3.75 = 1.6x
            terms.append(f"cc1h * {_fmt_num(cw_1m * 1.6)}")
    return f'tier("{tier_name}", {" + ".join(terms)})'


def build_pricing_bundle(
    snapshot: dict[str, Any],
    price_card_channel_id: int = 1,
    active_public_models: set[str] | None = None,
) -> dict[str, dict[str, str]]:
    """Build NewAPI `billing_mode`, `billing_expr`, and `plugin_billing_expr` maps.

    Converts Sub2API `channel_model_pricing` + `channel_pricing_intervals` + active
    group overrides (e.g. `g_2` per-image `gpt-image-2*` override) into canonical
    v1 `billingexpr` expressions.
    """
    billing_mode: dict[str, str] = {}
    billing_expr: dict[str, str] = {}
    plugin_billing_expr: dict[str, str] = {}
    model_price: dict[str, float] = {}

    intervals_by_pid: dict[int, list[dict[str, Any]]] = {}
    for iv in snapshot.get("channel_pricing_intervals", []):
        intervals_by_pid.setdefault(int(iv["pricing_id"]), []).append(iv)
    for ivs in intervals_by_pid.values():
        ivs.sort(key=lambda x: (int(x.get("sort_order") or 0), int(x.get("min_tokens") or 0)))

    public_models = set(active_public_models or set())
    for route in snapshot.get("composite_model_routes", []):
        pm = str(route.get("public_model") or "").strip()
        if is_public_customer_model(pm):
            public_models.add(pm)

    rows = [
        r
        for r in snapshot.get("channel_model_pricing", [])
        if int(r.get("channel_id") or 0) == price_card_channel_id
        and str(r.get("platform") or "") != "antigravity"
    ]

    for row in rows:
        mode = str(row.get("billing_mode") or "token")
        raw_models = [str(m).strip() for m in (row.get("models") or []) if str(m).strip()]
        expanded_models: list[str] = []
        for pat in raw_models:
            if "*" in pat:
                matched = sorted(m for m in public_models if fnmatch.fnmatch(m, pat))
                base = pat.rstrip("*")
                if base and base not in matched and is_public_customer_model(base):
                    matched.append(base)
                expanded_models.extend(matched)
            elif is_public_customer_model(pat):
                expanded_models.append(pat)

        ivs = intervals_by_pid.get(int(row["id"]), [])

        if mode == "video":
            default_rate = float(row.get("per_request_price") or 0.4)
            tier_rates: list[tuple[str, float]] = []
            for iv in ivs:
                label = str(iv.get("tier_label") or "").strip().lower()
                rate = iv.get("per_request_price")
                if label and rate is not None:
                    tier_rates.append((label, float(rate)))
            if not tier_rates:
                expr = f'tier("base", u("seconds") * {_fmt_num(default_rate)})'
            elif len(tier_rates) == 1:
                lbl, rt = tier_rates[0]
                expr = f'tier("{lbl}", u("seconds") * {_fmt_num(rt)})'
            else:
                # Choose default fallback tier (`720p` or `768p` if present, else first)
                fallback_lbl, fallback_rt = tier_rates[0]
                for lbl, rt in tier_rates:
                    if lbl in ("720p", "768p"):
                        fallback_lbl, fallback_rt = lbl, rt
                        break
                branches = [
                    f'u("resolution") == "{lbl}" ? tier("{lbl}", u("seconds") * {_fmt_num(rt)})'
                    for lbl, rt in tier_rates
                    if lbl != fallback_lbl
                ]
                expr = " : ".join(branches + [f'tier("{fallback_lbl}", u("seconds") * {_fmt_num(fallback_rt)})'])

            for model_name in expanded_models:
                rounded_default = round(default_rate, 6)
                if model_name.lower() == "minimax-h3":
                    plugin_billing_expr["realyu-video::MiniMax-H3"] = expr
                    model_price["MiniMax-H3"] = rounded_default
                    model_price["minimax-h3"] = rounded_default
                    # Built-in `hailuo` uses uppercase `["768P", "2K"]` enum in `H3_USAGE_SCHEMA`
                    r_map = dict(tier_rates)
                    r_768 = r_map.get("768p", default_rate)
                    r_2k = r_map.get("2k", r_768)
                    hailuo_expr = (
                        f'u("resolution") == "2K" '
                        f'? tier("2K", u("seconds") * {_fmt_num(r_2k)}) '
                        f': tier("768P", u("seconds") * {_fmt_num(r_768)})'
                    )
                    plugin_billing_expr["hailuo::MiniMax-H3"] = hailuo_expr
                else:
                    plugin_billing_expr[f"realyu-video::{model_name}"] = expr
                    model_price[model_name] = rounded_default
            continue

        if mode == "image":
            default_req = float(row.get("per_request_price") or 0.25)
            tier_map = {
                str(iv.get("tier_label") or "").strip().upper(): float(iv["per_request_price"])
                for iv in ivs
                if iv.get("per_request_price") is not None and str(iv.get("tier_label") or "").strip()
            }
            for model_name in expanded_models:
                if model_name.startswith("gemini-"):
                    if "4K" in tier_map and abs(tier_map["4K"] - default_req) > 1e-9:
                        expr = (
                            f'(param("generationConfig.imageConfig.imageSize") == "4K" || param("image_size") == "4K" || param("quality") == "4K") '
                            f'? tier("4K", fixed({_fmt_num(tier_map["4K"])})) '
                            f': tier("standard", fixed({_fmt_num(default_req)}))'
                        )
                    else:
                        expr = f'tier("image", fixed({_fmt_num(default_req)}))'
                else:
                    expr = f'tier("image", fixed({_fmt_num(default_req)})) * image_count'
                billing_mode[model_name] = "tiered_expr"
                billing_expr[model_name] = expr
            continue

        if mode == "per_request":
            req_price = float(row.get("per_request_price") or 0.1)
            expr = f'tier("request", fixed({_fmt_num(req_price)}))'
            for model_name in expanded_models:
                billing_mode[model_name] = "tiered_expr"
                billing_expr[model_name] = expr
            continue

        # Token billing (with optional long-context interval such as GPT >272000)
        for model_name in expanded_models:
            is_claude = "claude" in model_name.lower()
            token_ivs = [iv for iv in ivs if iv.get("input_price") is not None]
            if len(token_ivs) >= 2 and token_ivs[0].get("max_tokens"):
                threshold = int(token_ivs[0]["max_tokens"])
                leaf_std = _token_leaf_expr(
                    "standard",
                    token_ivs[0].get("input_price"),
                    token_ivs[0].get("output_price"),
                    token_ivs[0].get("cache_read_price"),
                    token_ivs[0].get("cache_write_price"),
                    row.get("image_output_price"),
                    is_claude,
                )
                leaf_long = _token_leaf_expr(
                    "long_context",
                    token_ivs[1].get("input_price"),
                    token_ivs[1].get("output_price"),
                    token_ivs[1].get("cache_read_price"),
                    token_ivs[1].get("cache_write_price"),
                    row.get("image_output_price"),
                    is_claude,
                )
                expr = f"len <= {threshold} ? {leaf_std} : {leaf_long}"
            else:
                expr = _token_leaf_expr(
                    "base",
                    row.get("input_price"),
                    row.get("output_price"),
                    row.get("cache_read_price"),
                    row.get("cache_write_price"),
                    row.get("image_output_price"),
                    is_claude,
                )
            billing_mode[model_name] = "tiered_expr"
            billing_expr[model_name] = expr

    # Apply Main group #2 explicit per-image override on `gpt-image-2*` when using CH#1
    if price_card_channel_id == 1:
        for grp in snapshot.get("groups", []):
            if int(grp.get("id") or 0) == 2 and isinstance(grp.get("model_pricing"), list):
                for rule in grp["model_pricing"]:
                    if rule.get("billing_mode") == "image" and rule.get("per_request_price") is not None:
                        price = float(rule["per_request_price"])
                        for pat in rule.get("models") or []:
                            if "*" not in str(pat) and is_public_customer_model(str(pat)):
                                billing_mode[str(pat)] = "tiered_expr"
                                billing_expr[str(pat)] = f'tier("image", fixed({_fmt_num(price)})) * image_count'

    # Ensure composite route alias / companion models inherit exact family pricing
    if "claude-haiku-4-5-20251001" in billing_expr and "claude-haiku-5-5" not in billing_expr:
        billing_mode["claude-haiku-5-5"] = "tiered_expr"
        billing_expr["claude-haiku-5-5"] = billing_expr["claude-haiku-4-5-20251001"]
    if "gemini-nano-banana-3" in billing_expr and "gemini-nano-banana-3-image" not in billing_expr:
        billing_mode["gemini-nano-banana-3-image"] = "tiered_expr"
        billing_expr["gemini-nano-banana-3-image"] = billing_expr["gemini-nano-banana-3"]

    # Ensure remaining creative/audio public models have non-zero explicit expressions
    fallback_fixed: dict[str, float] = {
        "midjourney-v9": 0.8,
        "suno": 0.8,
        "yue2": 0.8,
        "yue2-cover": 0.8,
        "yue2-cover-instrumental": 0.8,
        "yue2-instrumental": 0.8,
        "seed-audio-1.5": 0.4,
        "seed-tts-3.0": 0.2,
        "gemini-3.8-flash-tts": 0.2,
    }
    for m_name, fixed_usd in fallback_fixed.items():
        if m_name in public_models and m_name not in billing_expr:
            billing_mode[m_name] = "tiered_expr"
            billing_expr[m_name] = f'tier("request", fixed({_fmt_num(fixed_usd)}))'

    return {
        "billing_mode": dict(sorted(billing_mode.items())),
        "billing_expr": dict(sorted(billing_expr.items())),
        "plugin_billing_expr": dict(sorted(plugin_billing_expr.items())),
        "model_price": dict(sorted(model_price.items())),
    }


def build_group_options(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build NewAPI `GroupRatio`, `GroupGroupRatio`, `UserUsableGroups`, `AutoGroups`."""
    group_ratio: dict[str, float] = {
        "default": 0.125,
        "core": 0.1,
        "picture": 0.14,
        "iplk": 0.2,
    }
    group_descriptions: dict[str, str] = {
        "default": "RealYu 主站标准按量与套餐组 (1.25折)",
        "core": "RealYu GPT 核心用户专属组 (1.0折)",
        "picture": "RealYu Picture 图像专线组 (1.4折)",
        "iplk": "IPLK API 标准按量与套餐组 (2.0折)",
    }
    # Also preserve exact `g_<id>` group ratios for 1-to-1 historical ledger traceability
    for grp in sorted(snapshot.get("groups", []), key=lambda g: int(g["id"])):
        if grp.get("status") != "active":
            continue
        gid = int(grp["id"])
        rate = round(float(grp.get("rate_multiplier") or 0.125), 6)
        group_ratio[f"g_{gid}"] = rate

    # GroupGroupRatio: explicit diagonal identity matrix for canonical groups so
    # user-group x token-group resolution is deterministic.
    group_group_ratio: dict[str, dict[str, float]] = {
        g: {g: r} for g, r in {"default": 0.125, "core": 0.1, "picture": 0.14, "iplk": 0.2}.items()
    }
    auto_groups = ["default", "iplk"]
    return {
        "GroupRatio": group_ratio,
        "GroupGroupRatio": group_group_ratio,
        "UserUsableGroups": group_descriptions,
        "AutoGroups": auto_groups,
    }


def build_request_policy_options(snapshot: dict[str, Any]) -> dict[str, str]:
    """Build NewAPI `RequestPolicy` options matching Sub2API failover & circuit-breaker behavior."""
    disable_keywords = [
        "insufficient_quota",
        "billing_hard_limit_reached",
        "account_deactivated",
        "invalid_api_key",
        "authentication_error",
        "permission_denied",
        "余额不足",
        "额度已用尽",
    ]
    return {
        "RetryTimes": "3",
        "AutomaticRetryStatusCodes": "403,429,500,502,503,504,520-524",
        "AutomaticDisableChannelEnabled": "true",
        "AutomaticEnableChannelEnabled": "false",
        "AutomaticDisableStatusCodes": "401,402",
        "AutomaticDisableKeywords": "\n".join(disable_keywords),
    }


def build_global_model_options(snapshot: dict[str, Any]) -> dict[str, str]:
    """Build NewAPI `global.*` options (e.g. Sub2API `openai_responses_mode=force_responses`)."""
    force_responses = any(
        isinstance(acc.get("extra"), dict)
        and acc["extra"].get("openai_responses_mode") == "force_responses"
        for acc in snapshot.get("accounts", [])
    )
    policy = {
        "enabled": bool(force_responses or True),
        "all_channels": False,
        "channel_types": [CHANNEL_TYPE_OPENAI, CHANNEL_TYPE_CODEX],
        "model_patterns": [r"^gpt-(?:5\.6|6)(?:[.-]|$)"],
    }
    return {
        "global.chat_completions_to_responses_policy": json.dumps(policy, ensure_ascii=False),
    }


def build_pricing_policy() -> dict[str, Any]:
    """Return the explicit migration price-card policy used by readback checks.

    Model-specific discounts are represented by the source model coefficients
    together with one NewAPI group ratio.  A single hybrid key therefore keeps
    one user group while each model's effective ratio remains visible in the
    expression and the public pricing API.  This metadata deliberately does not
    mutate source coefficients or invent video tiers.
    """

    return {
        "target_model_discount_ratios": dict(REALYU_TARGET_MODEL_DISCOUNT_RATIOS),
        "package_prices_cny": list(REALYU_PACKAGE_PRICES_CNY),
        "video_pricing_status": REALYU_VIDEO_PRICING_STATUS,
        "billing_contract": (
            "channel_model_pricing coefficients are USD per million tokens; "
            "NewAPI applies GroupRatio once during settlement"
        ),
    }


def convert_sub2api_snapshot(
    snapshot: dict[str, Any],
    *,
    redact: bool = False,
    price_card_channel_id: int = 1,
    antigravity_bridge_url: str = "",
) -> dict[str, Any]:
    """Pure converter: transforms a Sub2API + Video-NewAPI snapshot into full NewAPI config."""
    accounts_by_id: dict[int, dict[str, Any]] = {
        int(acc["id"]): acc for acc in snapshot.get("accounts", [])
    }
    active_groups_by_id: dict[int, dict[str, Any]] = {
        int(g["id"]): g for g in snapshot.get("groups", []) if g.get("status") == "active"
    }

    ag_by_account: dict[int, list[tuple[int, int]]] = {}
    for ag in snapshot.get("account_groups", []):
        gid = int(ag["group_id"])
        if gid in active_groups_by_id:
            ag_by_account.setdefault(int(ag["account_id"]), []).append((gid, int(ag.get("priority") or 0)))

    # Price-card channel-level mappings (`CH#1` / `CH#6`)
    channel_level_openai_map: dict[str, str] = {}
    channel_level_gemini_map: dict[str, str] = {}
    for ch in snapshot.get("channels", []):
        if int(ch.get("id") or 0) == price_card_channel_id:
            mm = ch.get("model_mapping") or {}
            if isinstance(mm.get("openai"), dict):
                channel_level_openai_map.update({str(k): str(v) for k, v in mm["openai"].items()})
            if isinstance(mm.get("gemini"), dict):
                channel_level_gemini_map.update({str(k): str(v) for k, v in mm["gemini"].items()})

    # Identify Sub2API target accounts absorbed by DC9 internal video sidecar shims
    absorbed_by_shim: dict[int, int] = {}
    for acc in snapshot.get("accounts", []):
        creds = acc.get("credentials") or {}
        raw_url = str(creds.get("base_url") or "").strip().rstrip("/")
        shim_spec = INTERNAL_VIDEO_SHIM_TARGETS.get(raw_url)
        if shim_spec and int(shim_spec["target_account_id"]) in accounts_by_id:
            absorbed_by_shim[int(shim_spec["target_account_id"])] = int(acc["id"])

    converted_channels: list[dict[str, Any]] = []
    skipped_accounts: list[dict[str, Any]] = []
    all_enabled_public_models: set[str] = set()

    for acc_id in sorted(accounts_by_id):
        acc = accounts_by_id[acc_id]
        if acc_id in absorbed_by_shim:
            skipped_accounts.append(
                {
                    "sub2api_account_id": acc_id,
                    "name": sanitize_display_name(str(acc.get("name") or ""), f"Account #{acc_id}"),
                    "reason": f"unwrapped_into_active_shim_account_{absorbed_by_shim[acc_id]}",
                }
            )
            continue

        creds = copy.deepcopy(acc.get("credentials") or {})
        raw_url = str(creds.get("base_url") or "").strip().rstrip("/")
        shim_spec = INTERNAL_VIDEO_SHIM_TARGETS.get(raw_url)
        unwrapped_from_id: int | None = None
        if shim_spec and int(shim_spec["target_account_id"]) in accounts_by_id:
            target_acc = accounts_by_id[int(shim_spec["target_account_id"])]
            target_creds = target_acc.get("credentials") or {}
            unwrapped_from_id = int(target_acc["id"])
            raw_url = str(target_creds.get("base_url") or "").strip().rstrip("/")
            if "api_key" in target_creds:
                creds["api_key"] = target_creds["api_key"]
            # Merge target account's model_mapping with shim's model_mapping
            merged_mm: dict[str, Any] = {}
            if isinstance(target_creds.get("model_mapping"), dict):
                merged_mm.update(target_creds["model_mapping"])
            if isinstance(creds.get("model_mapping"), dict):
                merged_mm.update(creds["model_mapping"])
            creds["model_mapping"] = merged_mm

        platform = str(acc.get("platform") or "").strip().lower()
        acc_type = str(acc.get("type") or "apikey").strip().lower()
        raw_mm = creds.get("model_mapping") if isinstance(creds.get("model_mapping"), dict) else {}

        # Extract public models & clean model_mapping (including `<model>:<res>` video buckets)
        clean_models: list[str] = []
        clean_mapping: dict[str, str] = {}
        resolution_buckets_by_model: dict[str, dict[str, str]] = {}
        for raw_src, raw_dst in raw_mm.items():
            src = str(raw_src).strip()
            dst = str(raw_dst).strip()
            if ":" in src:
                base_model, res_tag = src.split(":", 1)
                base_model = base_model.strip()
                res_key = res_tag.strip().lower().rstrip("p")
                if base_model in VIDEO_MODELS and dst and res_key:
                    resolution_buckets_by_model.setdefault(base_model, {})[res_key] = dst
                    if base_model not in clean_models:
                        clean_models.append(base_model)
                continue
            if not is_public_customer_model(src):
                continue
            if src not in clean_models:
                clean_models.append(src)
            if dst and dst != src:
                clean_mapping[src] = dst

        for base_model, buckets in resolution_buckets_by_model.items():
            default_dst = clean_mapping.get(base_model) or buckets.get("720") or next(iter(buckets.values()))
            parts = [f"{k}={v}" for k, v in sorted(buckets.items())]
            parts.append(f"default={default_dst}")
            clean_mapping[base_model] = "|".join(parts)

        # Determine channel type
        is_video_account = bool(clean_models) and all(m in VIDEO_MODELS for m in clean_models)
        setting_obj: dict[str, Any] = {}

        if shim_spec:
            channel_type = int(shim_spec["channel_type"])
            if channel_type == CHANNEL_TYPE_NEWAPI:
                setting_obj["task_plugin_key"] = "realyu-video"
        elif platform == "openai" and acc_type == "oauth":
            channel_type = CHANNEL_TYPE_CODEX
            clean_models = [
                m for m in clean_models if not m.startswith(CODEX_UNSUPPORTED_MODEL_PREFIXES)
            ]
            clean_mapping = {k: v for k, v in clean_mapping.items() if k in clean_models}
        elif platform == "anthropic":
            channel_type = CHANNEL_TYPE_ANTHROPIC
            if "claude-haiku-4-5-20251001" in clean_models and "claude-haiku-5-5" not in clean_models:
                clean_models.append("claude-haiku-5-5")
                clean_mapping["claude-haiku-5-5"] = clean_mapping.get(
                    "claude-haiku-4-5-20251001", "claude-haiku-4-5-20251001"
                )
        elif platform == "gemini":
            channel_type = CHANNEL_TYPE_GEMINI
            # Merge channel-level `gemini-4-hydrogen-xhigh -> gemini-4-hydrogen-high`
            for c_src, c_dst in channel_level_gemini_map.items():
                if c_src not in clean_models and (c_dst in clean_models or "gemini-4-hydrogen" in clean_models):
                    clean_models.append(c_src)
                    resolved_dst = clean_mapping.get(c_dst, c_dst if c_dst in clean_models else clean_mapping.get("gemini-4-hydrogen", "gemini-4-hydrogen"))
                    if resolved_dst != c_src:
                        clean_mapping[c_src] = resolved_dst
            if "gemini-nano-banana-3" in clean_models and "gemini-nano-banana-3-image" not in clean_models:
                clean_models.append("gemini-nano-banana-3-image")
                clean_mapping["gemini-nano-banana-3-image"] = clean_mapping.get(
                    "gemini-nano-banana-3", "gemini-nano-banana-3"
                )
            validate_gemini_model_mapping(clean_mapping, context=f"account#{acc_id}")
        elif platform == "antigravity":
            channel_type = CHANNEL_TYPE_SUB2API
            clean_models = [m for m in clean_models if m.startswith("gemini-")]
            clean_mapping = {k: v for k, v in clean_mapping.items() if k in clean_models}
            validate_gemini_model_mapping(clean_mapping, context=f"antigravity#{acc_id}")
        elif platform == "deepseek":
            channel_type = CHANNEL_TYPE_DEEPSEEK
        elif is_video_account:
            if raw_url.lower().endswith("/api/minimax"):
                channel_type = CHANNEL_TYPE_MINIMAX
            else:
                channel_type = CHANNEL_TYPE_NEWAPI
                setting_obj["task_plugin_key"] = "realyu-video"
        else:
            channel_type = CHANNEL_TYPE_OPENAI
            # Merge channel-level OpenAI GPT 5.6 -> 6.1/6.2 compatibility aliases
            for c_src, c_dst in channel_level_openai_map.items():
                if c_dst in clean_models and c_src not in clean_models:
                    clean_models.append(c_src)
                    resolved_dst = clean_mapping.get(c_dst, c_dst)
                    if resolved_dst != c_src:
                        clean_mapping[c_src] = resolved_dst

        # Harmonize `minimax-h3` (customer lowercase) and `MiniMax-H3` (canonical task plugin model)
        if channel_type in (CHANNEL_TYPE_MINIMAX, CHANNEL_TYPE_NEWAPI) and (
            "minimax-h3" in clean_models or "MiniMax-H3" in clean_models
        ):
            for spelling in ("minimax-h3", "MiniMax-H3"):
                if spelling not in clean_models:
                    clean_models.append(spelling)
            vendor_h3_target = clean_mapping.get("minimax-h3") or clean_mapping.get("MiniMax-H3") or "MiniMax-H3"
            clean_mapping["minimax-h3"] = vendor_h3_target
            if vendor_h3_target != "MiniMax-H3":
                clean_mapping["MiniMax-H3"] = vendor_h3_target
            else:
                clean_mapping.pop("MiniMax-H3", None)

        if not clean_models:
            skipped_accounts.append(
                {
                    "sub2api_account_id": acc_id,
                    "name": sanitize_display_name(str(acc.get("name") or ""), f"Account #{acc_id}"),
                    "reason": "no_public_customer_models_after_private_sentinel_filter",
                }
            )
            continue

        ags = ag_by_account.get(acc_id, [])
        bound_gids = {gid for gid, _ in ags}
        bound_prios = [prio for _, prio in ags]
        eff_sub_prio = resolve_effective_sub2api_priority(acc, bound_prios)
        newapi_prio = convert_priority(eff_sub_prio)
        canonical_groups = map_active_groups_to_canonical(bound_gids, active_groups_by_id)
        group_csv = ",".join(canonical_groups)
        if len(group_csv) > 64:
            raise ValueError(f"Channel group string exceeds varchar(64): {group_csv!r}")

        is_enabled = (
            str(acc.get("status") or "") == "active"
            and bool(acc.get("schedulable"))
            and len(bound_gids) > 0
        )
        extra_obj = acc.get("extra") if isinstance(acc.get("extra"), dict) else {}
        is_private_video_dialect = is_video_account and bool(extra_obj.get("private_video_dialect"))
        is_antigravity_oauth_deferred = (
            platform == "antigravity" and channel_type == CHANNEL_TYPE_SUB2API
        )
        status = (
            2
            if is_antigravity_oauth_deferred
            else (1 if (is_enabled and not is_private_video_dialect) else 2)
        )

        base_url = normalize_base_url(raw_url, channel_type)
        if redact and base_url and not any(
            official in base_url
            for official in (
                "chatgpt.com",
                "api.openai.com",
                "api.anthropic.com",
                "generativelanguage.googleapis.com",
                "api.deepseek.com",
                "api.siliconflow.cn",
            )
        ):
            base_url = f"https://upstream-{acc_id}.redacted.invalid"
        if channel_type == CHANNEL_TYPE_CODEX:
            key_str = build_codex_oauth_key(creds, redact=redact)
            fallback_name = f"Codex OAuth #{acc_id}"
        else:
            raw_key = str(creds.get("api_key") or "").strip()
            key_str = REDACTED if redact else raw_key
            fallback_name = f"Upstream #{acc_id}"

        display_name = (
            fallback_name
            if redact
            else sanitize_display_name(str(acc.get("name") or ""), fallback_name)
        )
        if unwrapped_from_id is not None:
            display_name = f"{display_name} [Direct<-#{unwrapped_from_id}]"

        tag = f"sub2api-acc-{acc_id}"
        weight = convert_weight(acc)

        if status == 1:
            all_enabled_public_models.update(clean_models)

        channel_meta: dict[str, Any] = {
            "sub2api_account_id": acc_id,
            "unwrapped_from_account_id": unwrapped_from_id,
            "sub2api_platform": platform,
            "sub2api_type": acc_type,
            "sub2api_effective_priority": eff_sub_prio,
            "newapi_priority": newapi_prio,
            "bound_active_group_count": len(bound_gids),
            "private_video_dialect": is_private_video_dialect,
        }
        if is_antigravity_oauth_deferred:
            channel_meta.update(
                {
                    "oauth_deferred": True,
                    "defer_reason": ANTIGRAVITY_OAUTH_DEFER_REASON,
                }
            )

        channel_record: dict[str, Any] = {
            "name": f"[S2A#{acc_id}] {display_name}",
            "tag": tag,
            "type": channel_type,
            "type_label": CHANNEL_TYPE_NAMES.get(channel_type, str(channel_type)),
            "status": status,
            "priority": newapi_prio,
            "weight": weight,
            "group": group_csv,
            "base_url": base_url,
            "models": ",".join(clean_models),
            "model_mapping": json.dumps(clean_mapping, ensure_ascii=False, sort_keys=True) if clean_mapping else "",
            "setting": json.dumps(setting_obj, ensure_ascii=False, sort_keys=True) if setting_obj else "",
            "auto_ban": 1,
            "key": key_str,
            "remark": (
                f"sub2api_id={acc_id}; plat={platform}; sub2api_prio={eff_sub_prio}; "
                f"sched={bool(acc.get('schedulable'))}"
                + ("; private_video_dialect=disabled" if is_private_video_dialect else "")
                + (
                    f"; defer_reason={ANTIGRAVITY_OAUTH_DEFER_REASON}"
                    if is_antigravity_oauth_deferred
                    else ""
                )
            )[:250],
            "_meta": channel_meta,
        }
        converted_channels.append(channel_record)

    # Optional audit-only Antigravity OAuth -> Sub2API bridge template (Type 59).
    # OAuth is not enabled in this migration and the row must remain disabled.
    antigravity_bridge_template = {
        "name": "[Disabled] Antigravity OAuth (Gemini Only)",
        "tag": "sub2api-antigravity-gemini-bridge",
        "type": CHANNEL_TYPE_SUB2API,
        "type_label": CHANNEL_TYPE_NAMES[CHANNEL_TYPE_SUB2API],
        # OAuth is intentionally deferred.  Keep the template disabled even if
        # a bridge URL is supplied so it cannot enter routing or public models.
        "status": 2,
        "priority": convert_priority(1),  # 999 > MX-AI #17 (960)
        "weight": 100,
        "group": "default,core,iplk",
        "base_url": normalize_base_url(antigravity_bridge_url or "https://sub2api-bridge.internal", CHANNEL_TYPE_SUB2API),
        "models": ",".join(GEMINI_4_MODELS),
        "model_mapping": json.dumps({"gemini-4-hydrogen-xhigh": "gemini-4-hydrogen-high"}, sort_keys=True),
        "setting": "",
        "auto_ban": 1,
        "key": REDACTED,
        "remark": (
            "Antigravity OAuth audit record via Sub2API bridge "
            f"(Gemini-4 only; zero Claude quota; defer_reason={ANTIGRAVITY_OAUTH_DEFER_REASON})"
        ),
        "_meta": {
            "oauth_deferred": True,
            "defer_reason": ANTIGRAVITY_OAUTH_DEFER_REASON,
        },
    }
    if antigravity_bridge_url:
        converted_channels.append(copy.deepcopy(antigravity_bridge_template))

    pricing_bundle = build_pricing_bundle(
        snapshot,
        price_card_channel_id=price_card_channel_id,
        active_public_models=all_enabled_public_models,
    )
    group_options = build_group_options(snapshot)
    pricing_policy = build_pricing_policy()
    request_policy = build_request_policy_options(snapshot)
    global_model_options = build_global_model_options(snapshot)
    currency_options = {
        "general_setting.quota_display_type": "CNY",
        "USDExchangeRate": "7",
        "Price": "7",
    }

    # Sort channels by (status ASC [1 enabled first], priority DESC, tag ASC) for readability
    converted_channels.sort(key=lambda c: (int(c["status"]), -int(c["priority"]), str(c["tag"])))

    return {
        "schema_version": "1.0.0",
        "priority_formula": f"newapi_priority = {PRIORITY_ANCHOR} - effective_sub2api_priority",
        "price_card_channel_id": price_card_channel_id,
        "summary": {
            "total_sub2api_accounts": len(accounts_by_id),
            "converted_channels_total": len(converted_channels),
            "enabled_channels_count": sum(1 for c in converted_channels if c["status"] == 1),
            "standby_disabled_channels_count": sum(1 for c in converted_channels if c["status"] != 1),
            "skipped_accounts_count": len(skipped_accounts),
            "enabled_public_models_count": len(all_enabled_public_models),
            "priced_models_count": len(set(pricing_bundle["billing_expr"]) | set(pricing_bundle["model_price"])),
            "plugin_priced_entries_count": len(pricing_bundle["plugin_billing_expr"]),
        },
        "group_options": group_options,
        "pricing_policy": pricing_policy,
        "currency_options": currency_options,
        "global_model_options": global_model_options,
        "request_policy": request_policy,
        "pricing": pricing_bundle,
        "task_plugins": [
            {
                "key": "realyu-video",
                "source_path": "plugins/tasks/realyu-video/plugin.js",
                "coexists_with_builtin_hailuo": True,
            }
        ],
        "antigravity_bridge_template": antigravity_bridge_template,
        "channels": converted_channels,
        "skipped_accounts": skipped_accounts,
    }


def is_deferred_antigravity_oauth_channel(channel: dict[str, Any]) -> bool:
    """Return whether a Type 59 OAuth row is intentionally excluded from apply."""
    meta = channel.get("_meta")
    return (
        int(channel.get("type") or 0) == CHANNEL_TYPE_SUB2API
        and isinstance(meta, dict)
        and bool(meta.get("oauth_deferred"))
    )


def scan_text_for_secrets(text: str) -> list[str]:
    """Scan serialized text for accidental secret/token/DSN/email leaks."""
    findings: list[str] = []
    for label, pattern in SECRET_SCAN_PATTERNS:
        for match in pattern.finditer(text):
            snippet = match.group(0)
            masked = snippet[:6] + "..." if len(snippet) > 8 else "***"
            findings.append(f"{label}: {masked}")
    return findings


def deep_redact(obj: Any) -> Any:
    """Recursively scrub all credentials, emails, tokens, and private DSNs."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if kl == "key" or any(tok in kl for tok in SENSITIVE_FIELD_SUBSTRINGS):
                out[k] = REDACTED if v not in (None, "", {}, []) else v
            else:
                out[k] = deep_redact(v)
        return out
    if isinstance(obj, list):
        return [deep_redact(item) for item in obj]
    if isinstance(obj, str):
        if any(p.search(obj) for _, p in SECRET_SCAN_PATTERNS):
            return REDACTED
        return obj
    return obj


DC9_READONLY_DUMP_SCRIPT = r"""
import json, subprocess

pg_containers = [
    c.strip()
    for c in subprocess.check_output(
        ["docker", "ps", "--filter", "name=postgres", "--format", "{{.Names}}"],
        text=True,
        timeout=10,
    ).splitlines()
    if c.strip()
]
if not pg_containers:
    raise RuntimeError("No running postgres container found on DC9")
pg_container = pg_containers[0]

def pg_query(sql):
    wrapped = f"SELECT COALESCE(json_agg(t), '[]'::json) FROM ({sql}) t;"
    cmd = [
        "docker", "exec", "-i", pg_container,
        "sh", "-c", 'psql -U "${POSTGRES_USER:-postgres}" -d realyu_production -t -A -c "$1"',
        "sh", wrapped,
    ]
    out = subprocess.check_output(cmd, text=True, timeout=30).strip()
    return json.loads(out) if out else []

payload = {
    "accounts": pg_query(
        "SELECT id, name, platform, type, credentials, extra, concurrency, load_factor, "
        "priority, rate_multiplier, status, schedulable FROM accounts WHERE deleted_at IS NULL ORDER BY id"
    ),
    "groups": pg_query(
        "SELECT id, name, platform, rate_multiplier, is_exclusive, status, subscription_type, "
        "model_routing_enabled, model_routing, model_pricing FROM groups WHERE deleted_at IS NULL ORDER BY id"
    ),
    "account_groups": pg_query(
        "SELECT account_id, group_id, priority FROM account_groups ORDER BY group_id, priority, account_id"
    ),
    "channels": pg_query(
        "SELECT id, name, status, model_mapping, billing_model_source, restrict_models "
        "FROM channels ORDER BY id"
    ),
    "channel_groups": pg_query("SELECT channel_id, group_id FROM channel_groups ORDER BY channel_id, group_id"),
    "channel_model_pricing": pg_query(
        "SELECT id, channel_id, platform, models, billing_mode, input_price, output_price, "
        "cache_write_price, cache_read_price, image_output_price, per_request_price "
        "FROM channel_model_pricing ORDER BY channel_id, id"
    ),
    "channel_pricing_intervals": pg_query(
        "SELECT id, pricing_id, min_tokens, max_tokens, tier_label, input_price, output_price, "
        "cache_write_price, cache_read_price, per_request_price, sort_order "
        "FROM channel_pricing_intervals ORDER BY pricing_id, sort_order, id"
    ),
    "composite_model_routes": pg_query(
        "SELECT group_id, public_model, match_type, target_platform, upstream_model, endpoint, priority, enabled "
        "FROM composite_model_routes WHERE enabled = true ORDER BY group_id, public_model, priority"
    ),
}
print(json.dumps(payload, ensure_ascii=False))
"""


def fetch_dc9_snapshot_readonly(
    ssh_host: str = "144.34.156.127",
    ssh_user: str = "root",
    ssh_key: str = "~/.ssh/id_ed25519_realyu_dc9_20261018",
    timeout_sec: int = 60,
) -> dict[str, Any]:
    """Fetch live Sub2API topology read-only over SSH into process memory (never written to disk)."""
    expanded_key = os.path.expanduser(ssh_key)
    target = ssh_host if "@" in ssh_host else f"{ssh_user}@{ssh_host}"
    cmd = [
        "ssh",
        "-i",
        expanded_key,
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ConnectTimeout=15",
        target,
        "python3 -",
    ]
    proc = subprocess.run(
        cmd,
        input=DC9_READONLY_DUMP_SCRIPT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_sec,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Read-only SSH query failed (rc={proc.returncode}): {proc.stderr.strip()[:300]}")
    raw = proc.stdout.strip()
    idx = raw.find("{")
    if idx < 0:
        raise RuntimeError("Read-only SSH query returned non-JSON output")
    return json.loads(raw[idx:])


def render_migration_markdown(plan: dict[str, Any]) -> str:
    """Render redacted architecture & mapping documentation (`lab/REALYU-UPSTREAM-MIGRATION.md`)."""
    s = plan["summary"]
    lines: list[str] = [
        "# RealYu Sub2API -> NewAPI 全量上游迁移拓扑与自动化同步规范",
        "",
        "## 1. 核心架构与安全红线",
        "",
        f"- **优先级方向精确反转**：核实 `model/channel_cache.go`（`sort.Reverse(sort.IntSlice(sortedUniquePriorities))`），NewAPI 为**数值越大优先级越高**，Sub2API 为数值越小优先级越高。转换公式固定为：`{plan['priority_formula']}`（例如 Sub2API `p=-4 -> 1004`、`p=0 -> 1000`、`p=1 -> 999`、`p=5 -> 995`、`p=25 -> 975`、`p=50 -> 950`）。",
        "- **BaseURL 根路径归一化**：NewAPI 各渠道适配器（OpenAI `1`、Anthropic `14`、Gemini `24`、MiniMax `35`、DeepSeek `43`、Codex `57`、Sub2API `59`、NewAPI `60`）均自行拼接 `/v1/...` 或 `/v1beta/...`，转换器自动剥离 Sub2API 存量的 `/v1` 与 `/v1beta` 后缀，杜绝 `/v1/v1/...` 404。",
        "- **GPT Responses 自动协议升级（对齐 `openai_responses_mode: force_responses`）**：通过 NewAPI 原生全局选项 `global.chat_completions_to_responses_policy` 对 OpenAI (`1`) 与 Codex (`57`) 渠道上的 `^gpt-(?:5\\.6|6)(?:[.-]|$)` 模型开启 `/v1/chat/completions -> /v1/responses` 自动协议转换，同时将 `403` 纳入 `AutomaticRetryStatusCodes` 故障自动降档。",
        "- **Gemini 型号完整性铁律**：强制拦截任何 `gemini-4-carbon*` / `gemini-4-neon*` 向 `hydrogen` 的跨档降级映射；保留 `gemini-4-hydrogen-xhigh -> gemini-4-hydrogen-high` 与同族 `-low` 基名映射；对外统一标准 `/v1beta`；严禁在 Gemini / Antigravity 桥接渠道暴露 Claude 模型。",
        "- **视频双插件零冲突协同与内网 Shim 解包**：",
        "  - 内置 `plugins/tasks/realyu-video/plugin.js`（v1.4.0）仅在 `meta.models` 声明 15 个纯净对客型号（使用 `MiniMax-H3` 标准大小写与内置 `hailuo` 零冲突共存，渠道侧同时挂载 `minimax-h3,MiniMax-H3`），所有上游分辨率别名全部收敛至数据库渠道级 `model_mapping` 表达式内部，源码与公开接口 **零供应商域名、零私有别名泄露**。",
        "  - 原 Sub2API 内部 7 个视频容器跳板（`realyu-h3-a/b`、`realyu-media-67/68/70/71/101`）已自动解包直连目标上游（原生 `/api/minimax` 路径走 `Type 35 MiniMax + hailuo`；标准 `/v1/videos` 网关走 `Type 60 NewAPI + realyu-video`），脱离旧内网容器依赖。",
        "- **分组紧凑映射（兼容 MySQL/PostgreSQL `varchar(64)` 约束）**：将 Sub2API 28 个同路由套餐组收敛为 4 个核心计费组：`default`（主站 `0.125`）、`core`（GPT 核心 1 折 `0.1`）、`picture`（图像专线 `0.14`）、`iplk`（IPLK 站 `0.2`），同时在 `GroupRatio` 完整保留 `g_<id>` 映射。",
        "",
        "## 2. 现网盘点与转换汇总",
        "",
        f"- Sub2API 盘点非删除上游账号总数：**{s['total_sub2api_accounts']}**",
        f"- 转换生成 NewAPI 渠道总数：**{s['converted_channels_total']}**（启用调度 `status=1`：**{s['enabled_channels_count']}**；热备待命 `status=2`：**{s['standby_disabled_channels_count']}**）",
        f"- 内网跳板合并 / 内部占位跳过数：**{s['skipped_accounts_count']}**",
        f"- 启用对客公开模型数：**{s['enabled_public_models_count']}**；`tiered_expr` 定价覆盖模型数：**{s['priced_models_count']}**；视频插件专属定价条目：**{s['plugin_priced_entries_count']}**",
        "",
        "## 3. 启用中主力上游渠道映射表（全部凭据已脱敏）",
        "",
        "| Tag | 渠道名称 | NewAPI 类型 | Sub2API Prio -> NewAPI Prio | 分组 | Base URL | 对客模型（摘要） |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for ch in plan["channels"]:
        if int(ch["status"]) != 1:
            continue
        meta = ch.get("_meta") or {}
        models_list = ch["models"].split(",")
        models_preview = ", ".join(models_list[:4]) + (f" (+{len(models_list) - 4})" if len(models_list) > 4 else "")
        lines.append(
            f"| `{ch['tag']}` | {ch['name']} | `{ch['type_label']}` | "
            f"`{meta.get('sub2api_effective_priority')} -> {ch['priority']}` | "
            f"`{ch['group']}` | `{ch['base_url']}` | `{models_preview}` |"
        )

    lines.extend(
        [
            "",
            "## 4. 热备 / 待命渠道清单（`status=2`，含 Codex OAuth Type 57 与明确停用的 Antigravity Type 59 记录）",
            "",
            "| Tag | 渠道名称 | NewAPI 类型 | NewAPI Prio | Base URL | 说明 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for ch in plan["channels"]:
        if int(ch["status"]) == 1:
            continue
        lines.append(
            f"| `{ch['tag']}` | {ch['name']} | `{ch['type_label']}` | "
            f"`{ch['priority']}` | `{ch['base_url']}` | `{ch['remark']}` |"
        )
    tpl = plan["antigravity_bridge_template"]
    lines.append(
        f"| `{tpl['tag']}` | {tpl['name']} | `{tpl['type_label']}` | "
        f"`{tpl['priority']}` | `{tpl['base_url']}` | `{tpl['remark']}` |"
    )

    lines.extend(
        [
            "",
            "## 5. 常用运维命令",
            "",
            "```powershell",
            "# 1. 从脱敏快照或 DC9 只读生成脱敏拓扑 JSON 与本文档",
            "python lab/sync_sub2api_upstreams.py --from-dc9-ssh --export-redacted lab/realyu-upstream-topology.redacted.json --export-doc lab/REALYU-UPSTREAM-MIGRATION.md",
            "",
            "# 2. Dry-run 预检全量 NewAPI 写入计划",
            "python lab/sync_sub2api_upstreams.py --from-dc9-ssh --apply-newapi --newapi-url http://127.0.0.1:3325 --dry-run",
            "",
            "# 3. 幂等实装同步到目标 NewAPI 实例（按 tag/name upsert，绝不重复建渠道）",
            "$env:NEWAPI_ADMIN_PASS = '<ephemeral-admin-password>'",
            "python lab/sync_sub2api_upstreams.py --from-dc9-ssh --apply-newapi --newapi-url http://127.0.0.1:3325 --admin-user root",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


class NewAPIAdminClient:
    """Minimal stdlib HTTP client for NewAPI root management endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        access_token: str = "",
        user_id: int = 1,
        timeout: int = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token.strip()
        self.user_id = user_id
        self.timeout = timeout
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookie_jar))

    def request(self, method: str, path: str, payload: Any = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        body_bytes = None
        headers = {
            "Accept": "application/json",
            "New-Api-User": str(self.user_id),
        }
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if payload is not None:
            body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} on {method} {path}: {err_body[:400]}") from exc

        parsed = json.loads(raw) if raw.strip() else {}
        if isinstance(parsed, dict) and parsed.get("success") is False:
            raise RuntimeError(f"API error on {method} {path}: {parsed.get('message') or str(parsed)[:300]}")
        return parsed

    def login(self, username: str, password: str) -> None:
        res = self.request("POST", "/api/user/login", {"username": username, "password": password})
        data = res.get("data") or {}
        if isinstance(data, dict):
            if data.get("access_token"):
                self.access_token = str(data["access_token"]).strip()
            user_obj = data.get("user") if isinstance(data.get("user"), dict) else data
            if isinstance(user_obj, dict) and user_obj.get("id"):
                self.user_id = int(user_obj["id"])

    def list_all_channels(self) -> list[dict[str, Any]]:
        channels: list[dict[str, Any]] = []
        page = 1
        page_size = 100
        while True:
            res = self.request("GET", f"/api/channel/?p={page}&page_size={page_size}")
            data = res.get("data")
            if isinstance(data, dict):
                items = data.get("items") or data.get("data") or []
            elif isinstance(data, list):
                items = data
            else:
                items = []
            if not items:
                break
            channels.extend(items)
            if len(items) < page_size:
                break
            page += 1
        return channels


def apply_plan_to_newapi(
    plan: dict[str, Any],
    client: NewAPIAdminClient,
    *,
    repo_root: pathlib.Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Idempotently apply task plugin, channels, group ratios, pricing, and request policy."""
    stats = {
        "dry_run": dry_run,
        "plugin_synced": False,
        "channels_created": 0,
        "channels_updated": 0,
        "oauth_deferred_skipped": 0,
        "enabled_ids": 0,
        "disabled_ids": 0,
        "options_updated": 0,
        "request_policy_updated": False,
    }
    deferred_channels = [ch for ch in plan["channels"] if is_deferred_antigravity_oauth_channel(ch)]
    stats["oauth_deferred_skipped"] = len(deferred_channels)
    if dry_run:
        stats["planned_channels"] = len(plan["channels"])
        stats["planned_priced_models"] = len(plan["pricing"]["billing_expr"])
        return stats

    # 1. Ensure `realyu-video` task plugin is present (embedded factory or uploaded override)
    plugin_list_res = client.request("GET", "/api/plugin/task")
    plugin_items = plugin_list_res.get("data") or []
    if isinstance(plugin_items, dict):
        plugin_items = plugin_items.get("items") or plugin_items.get("plugins") or []
    has_realyu_video = any(
        isinstance(p, dict) and p.get("key") == "realyu-video" and p.get("enabled", True)
        for p in plugin_items
    )
    if not has_realyu_video:
        plugin_js_path = repo_root / "plugins" / "tasks" / "realyu-video" / "plugin.js"
        source = plugin_js_path.read_text(encoding="utf-8")
        client.request(
            "POST",
            "/api/plugin/task",
            {"source": source, "enabled": True, "remark": "RealYu multi-vendor video task plugin"},
        )
        stats["plugin_synced"] = True

    # 2. Upsert Group & Currency options first so channel groups are registered
    option_pairs: list[tuple[str, str]] = [
        ("GroupRatio", json.dumps(plan["group_options"]["GroupRatio"], ensure_ascii=False)),
        ("GroupGroupRatio", json.dumps(plan["group_options"]["GroupGroupRatio"], ensure_ascii=False)),
        ("UserUsableGroups", json.dumps(plan["group_options"]["UserUsableGroups"], ensure_ascii=False)),
        ("AutoGroups", json.dumps(plan["group_options"]["AutoGroups"], ensure_ascii=False)),
    ]
    for k, v in plan["currency_options"].items():
        option_pairs.append((k, str(v)))
    for k, v in plan.get("global_model_options", {}).items():
        option_pairs.append((k, str(v)))

    for opt_key, opt_val in option_pairs:
        client.request("PUT", "/api/option/", {"key": opt_key, "value": opt_val})
        stats["options_updated"] += 1

    # 3. Idempotent Channel Upsert by `tag` (fallback `name`)
    existing_channels = client.list_all_channels()
    by_tag: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for item in existing_channels:
        tag_val = str(item.get("tag") or "").strip()
        name_val = str(item.get("name") or "").strip()
        if tag_val:
            by_tag[tag_val] = item
        if name_val:
            by_name[name_val] = item

    want_enabled_ids: list[int] = []
    want_disabled_ids: list[int] = []

    for ch in plan["channels"]:
        if is_deferred_antigravity_oauth_channel(ch):
            # OAuth is intentionally deferred. Do not require a key or create a
            # disabled placeholder because either would block the rest of sync.
            continue
        key_val = str(ch.get("key") or "").strip()
        if not key_val or key_val == REDACTED:
            raise RuntimeError(
                f"Refusing to apply redacted or empty credential for channel {ch['tag']} ({ch['name']})"
            )

        existing = by_tag.get(ch["tag"]) or by_name.get(ch["name"])
        payload_common = {
            "name": ch["name"],
            "tag": ch["tag"],
            "type": int(ch["type"]),
            "priority": int(ch["priority"]),
            "weight": int(ch["weight"]),
            "group": ch["group"],
            "base_url": ch["base_url"],
            "models": ch["models"],
            "model_mapping": ch["model_mapping"],
            "setting": ch["setting"],
            "auto_ban": int(ch.get("auto_ban", 1)),
            "key": key_val,
            "remark": ch.get("remark", ""),
        }
        if existing:
            ch_id = int(existing["id"])
            # Note: NewAPI `UpdateChannel` (`PUT /api/channel/`) forbids `"status"` in JSON body!
            update_body = dict(payload_common, id=ch_id)
            client.request("PUT", "/api/channel/", update_body)
            stats["channels_updated"] += 1
        else:
            create_body = {
                "mode": "single",
                "channel": dict(payload_common, status=int(ch["status"])),
            }
            res = client.request("POST", "/api/channel/", create_body)
            ids = ((res.get("data") or {}).get("ids")) or []
            if not ids:
                raise RuntimeError(f"POST /api/channel/ returned no channel id for {ch['tag']}")
            ch_id = int(ids[0])
            stats["channels_created"] += 1

        if int(ch["status"]) == 1:
            want_enabled_ids.append(ch_id)
        else:
            want_disabled_ids.append(ch_id)

    if want_enabled_ids:
        client.request("POST", "/api/channel/status/batch", {"ids": want_enabled_ids, "status": 1})
        stats["enabled_ids"] = len(want_enabled_ids)
    if want_disabled_ids:
        client.request("POST", "/api/channel/status/batch", {"ids": want_disabled_ids, "status": 2})
        stats["disabled_ids"] = len(want_disabled_ids)

    # 4. Sync Model Pricing (`ModelPrice` for video display + `plugin_billing_expr` + `billing_expr` + `billing_mode`)
    for pricing_key, pricing_map in (
        ("ModelPrice", plan["pricing"]["model_price"]),
        ("billing_setting.plugin_billing_expr", plan["pricing"]["plugin_billing_expr"]),
        ("billing_setting.billing_expr", plan["pricing"]["billing_expr"]),
        ("billing_setting.billing_mode", plan["pricing"]["billing_mode"]),
    ):
        client.request("PUT", "/api/option/", {"key": pricing_key, "value": json.dumps(pricing_map, ensure_ascii=False)})
        stats["options_updated"] += 1

    # 5. Sync Request & Health Policy (`PATCH /api/option/request_policy`)
    client.request("PATCH", "/api/option/request_policy", {"options": plan["request_policy"]})
    stats["request_policy_updated"] = True

    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync Sub2API upstreams & pricing to NewAPI.")
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--input-json", type=pathlib.Path, help="Path to Sub2API snapshot JSON")
    src_group.add_argument("--from-dc9-ssh", action="store_true", help="Read-only SSH snapshot from DC9")

    parser.add_argument("--ssh-host", default=os.environ.get("REALYU_DC9_SSH_HOST", "144.34.156.127"), help="DC9 SSH host")
    parser.add_argument("--ssh-user", default=os.environ.get("REALYU_DC9_SSH_USER", "root"), help="DC9 SSH user")
    parser.add_argument(
        "--ssh-key",
        default="~/.ssh/id_ed25519_realyu_dc9_20261018",
        help="Read-only SSH private key path",
    )
    parser.add_argument("--price-card-channel", type=int, default=1, choices=(1, 6), help="Sub2API price card ID (1=Main, 6=IPLK)")
    parser.add_argument("--antigravity-bridge-url", default="", help="Optional transitional Sub2API Gemini bridge URL")

    parser.add_argument("--export-redacted", type=pathlib.Path, help="Write redacted topology JSON to path")
    parser.add_argument("--export-doc", type=pathlib.Path, help="Write migration markdown documentation to path")

    parser.add_argument("--apply-newapi", action="store_true", help="Apply configuration to a NewAPI instance")
    parser.add_argument("--newapi-url", default="http://127.0.0.1:3000", help="Target NewAPI base URL")
    parser.add_argument("--admin-user", default="root", help="NewAPI root username")
    parser.add_argument("--admin-pass", default="", help="NewAPI root password (or set NEWAPI_ADMIN_PASS)")
    parser.add_argument("--access-token", default="", help="NewAPI root access token (or set NEWAPI_ACCESS_TOKEN)")
    parser.add_argument("--user-id", type=int, default=1, help="NewAPI root user id")
    parser.add_argument("--dry-run", action="store_true", help="Validate and preview NewAPI apply without writing")

    args = parser.parse_args(argv)
    repo_root = pathlib.Path(__file__).resolve().parent.parent

    if args.from_dc9_ssh:
        snapshot = fetch_dc9_snapshot_readonly(
            ssh_host=args.ssh_host,
            ssh_user=args.ssh_user,
            ssh_key=args.ssh_key,
        )
    else:
        raw_text = args.input_json.read_text(encoding="utf-8")
        snapshot = json.loads(raw_text[raw_text.index("{") :])

    if args.export_redacted or args.export_doc:
        redacted_plan = deep_redact(
            convert_sub2api_snapshot(
                snapshot,
                redact=True,
                price_card_channel_id=args.price_card_channel,
                antigravity_bridge_url=args.antigravity_bridge_url,
            )
        )
        redacted_json = json.dumps(redacted_plan, ensure_ascii=False, indent=2) + "\n"
        leaks = scan_text_for_secrets(redacted_json)
        if leaks:
            raise RuntimeError(f"Secret leak guard blocked export: {leaks}")
        if args.export_redacted:
            args.export_redacted.parent.mkdir(parents=True, exist_ok=True)
            args.export_redacted.write_text(redacted_json, encoding="utf-8")
            print(f"[OK] Exported redacted topology -> {args.export_redacted}")
        if args.export_doc:
            md_text = render_migration_markdown(redacted_plan)
            md_leaks = scan_text_for_secrets(md_text)
            if md_leaks:
                raise RuntimeError(f"Secret leak guard blocked markdown export: {md_leaks}")
            args.export_doc.parent.mkdir(parents=True, exist_ok=True)
            args.export_doc.write_text(md_text, encoding="utf-8")
            print(f"[OK] Exported migration doc -> {args.export_doc}")

    if args.apply_newapi:
        live_plan = convert_sub2api_snapshot(
            snapshot,
            redact=False,
            price_card_channel_id=args.price_card_channel,
            antigravity_bridge_url=args.antigravity_bridge_url,
        )
        access_token = args.access_token or os.environ.get("NEWAPI_ACCESS_TOKEN", "")
        admin_pass = args.admin_pass or os.environ.get("NEWAPI_ADMIN_PASS", "")
        client = NewAPIAdminClient(args.newapi_url, access_token=access_token, user_id=args.user_id)
        if not args.dry_run and not access_token:
            if not admin_pass:
                raise RuntimeError("Provide --admin-pass / NEWAPI_ADMIN_PASS or --access-token / NEWAPI_ACCESS_TOKEN")
            client.login(args.admin_user, admin_pass)
        stats = apply_plan_to_newapi(live_plan, client, repo_root=repo_root, dry_run=args.dry_run)
        print(json.dumps({"apply_result": stats, "summary": live_plan["summary"]}, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
