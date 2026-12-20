#!/usr/bin/env python3
"""Read-only DC9 bridge smoke. Prints sanitized facts only."""
from __future__ import annotations
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from collections import Counter

TARGET_DB = r"C:\\srv\\realyu-newapi-preview-1218\\preview.db"
SOURCE_JSON = r"C:\\srv\\realyu-dc9-snapshots\\dc9-postgres-20261219T074100Z\\sub2api_snapshot.json"
BASE = "http://127.0.0.1:3310"


def http_json(path: str, row=None):
    headers = {"Accept": "application/json"}
    if row:
        headers["Authorization"] = "Bearer " + row["key"]
    req = urllib.request.Request(BASE + path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read()
            try:
                payload = json.loads(body)
            except Exception:
                payload = None
            return {"status": resp.status, "payload": payload}
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            payload = json.loads(body)
        except Exception:
            payload = None
        return {"status": exc.code, "payload": payload}
    except Exception as exc:
        return {"status": "ERR", "error": type(exc).__name__}


def shape(result):
    p = result.get("payload")
    out = {"status": result.get("status")}
    if isinstance(p, dict):
        out["keys"] = sorted(p.keys())[:12]
        out["success"] = p.get("success")
        out["code"] = p.get("code")
        data = p.get("data")
        if isinstance(data, list):
            out["data_len"] = len(data)
        elif isinstance(data, dict):
            out["data_keys"] = sorted(data.keys())[:16]
    return out


def count(db, table):
    return db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]


def main():
    with open(SOURCE_JSON, encoding="utf-8") as fh:
        source = json.load(fh)
    db = sqlite3.connect(TARGET_DB)
    db.row_factory = sqlite3.Row
    out = {
        "evidence": "DC9_ISOLATED",
        "target_db": TARGET_DB,
        "source_snapshot": SOURCE_JSON,
        "source_counts": {k: len(source.get(k, [])) for k in (
            "users", "api_keys", "accounts", "announcements", "announcement_reads",
            "user_platform_quotas", "user_affiliate_ledger", "payment_orders", "redeem_codes",
            "realyu_teams", "realyu_team_members", "realyu_team_invites", "realyu_key_scopes",
            "realyu_personal_access", "realyu_legacy_keys", "realyu_legacy_identities",
            "usage_by_actor_key_scope", "usage_by_api_key")},
        "target_counts": {},
        "checks": {},
        "http": {},
    }
    target_tables = [
        "users", "tokens", "legacy_login_aliases", "workspace_teams", "workspace_members",
        "workspace_personal_keys", "workspace_invites", "channels", "abilities", "task_plugins",
        "options", "affiliate_ledgers", "top_ups", "subscription_orders", "redemptions",
        "user_subscriptions", "user_platform_quota", "workspace_usage_attributions", "logs",
        "quota_data", "tasks", "system_tasks",
    ]
    for table in target_tables:
        out["target_counts"][table] = count(db, table)

    # exact migration invariants from the DC9 frozen source and ETL report
    out["checks"].update({
        "users_expected_after_technical_principal_exclusion": out["target_counts"]["users"] == 493,
        "api_keys_to_tokens_exact": out["source_counts"]["api_keys"] == out["target_counts"]["tokens"] == 667,
        "legacy_aliases_exact": out["target_counts"]["legacy_login_aliases"] == 690,
        "teams_exact": out["target_counts"]["workspace_teams"] == out["source_counts"]["realyu_teams"] == 7,
        "active_or_disabled_members_after_removed_archive_boundary": out["target_counts"]["workspace_members"] == 46,
        "orders_split_exact": out["target_counts"]["top_ups"] + out["target_counts"]["subscription_orders"] == out["source_counts"]["payment_orders"],
        "redemptions_exact": out["target_counts"]["redemptions"] == out["source_counts"]["redeem_codes"],
        "affiliate_ledger_exact": out["target_counts"]["affiliate_ledgers"] == out["source_counts"]["user_affiliate_ledger"],
        "source_quota_empty_and_target_empty": out["source_counts"]["user_platform_quotas"] == out["target_counts"]["user_platform_quota"] == 0,
        "no_target_usage_log_rows": out["target_counts"]["logs"] == 0,
        "no_target_quota_rows": out["target_counts"]["quota_data"] == 0,
        "no_target_usage_attribution_rows": out["target_counts"]["workspace_usage_attributions"] == 0,
        "no_target_media_tasks": out["target_counts"]["tasks"] == 0,
    })
    # source user fields are compared for every source user retained in the target
    source_users = {int(u["id"]): u for u in source["users"]}
    target_users = {int(r["id"]): r for r in db.execute("SELECT id,registration_site,pricing_site FROM users")}
    site_mismatches = []
    for uid, row in target_users.items():
        src = source_users.get(uid)
        if not src:
            site_mismatches.append(uid)
            continue
        if (row["registration_site"] or "") != (src.get("registration_site") or "") or (row["pricing_site"] or "") != (src.get("pricing_site") or ""):
            site_mismatches.append(uid)
    out["checks"]["registration_and_pricing_site_exact_for_retained_users"] = not site_mismatches
    out["checks"]["site_mismatch_count"] = len(site_mismatches)

    # topology and forced guards
    ch = db.execute("SELECT type,status,name,other FROM channels").fetchall()
    out["channel_topology"] = {
        "total": len(ch),
        "enabled": sum(1 for r in ch if r["status"] == 1),
        "disabled": sum(1 for r in ch if r["status"] != 1),
        "type_status": {f"{k[0]}:{k[1]}": v for k,v in Counter((r["type"], r["status"]) for r in ch).items()},
        "type59_total": sum(1 for r in ch if r["type"] == 59),
        "type57_enabled": sum(1 for r in ch if r["type"] == 57 and r["status"] == 1),
        "antigravity_name_or_metadata": sum(1 for r in ch if "antigravity" in ((r["name"] or "") + (r["other"] or "")).lower()),
        "oauth_name_or_metadata": sum(1 for r in ch if "oauth" in ((r["name"] or "") + (r["other"] or "")).lower()),
    }
    out["checks"].update({
        "provider_channels_expected_after_sync": len(ch) == 105,
        "type59_forced_disabled_or_absent": sum(1 for r in ch if r["type"] == 59 and r["status"] == 1) == 0,
        "type57_oauth_not_enabled": out["channel_topology"]["type57_enabled"] == 0,
        "no_antigravity_channel": out["channel_topology"]["antigravity_name_or_metadata"] == 0,
    })
    plugins = db.execute("SELECT key,enabled,active,version FROM task_plugins").fetchall()
    out["task_plugins"] = [{"key": r["key"], "enabled": r["enabled"], "active": r["active"], "version": r["version"]} for r in plugins]
    out["checks"]["native_realyu_video_plugin_active"] = any(r["key"] == "realyu-video" and r["enabled"] == 1 and r["active"] == 1 for r in plugins)

    # key category model and API read-only smoke. Keys are selected from the target DB and never printed.
    ordinary = db.execute("SELECT t.* FROM tokens t LEFT JOIN workspace_members m ON m.token_id=t.id WHERE t.status=1 AND m.token_id IS NULL ORDER BY t.id LIMIT 1").fetchone()
    owner = db.execute("SELECT t.*,wt.id team_id FROM tokens t JOIN workspace_members m ON m.token_id=t.id JOIN workspace_teams wt ON wt.id=m.team_id WHERE t.status=1 AND m.user_id=wt.owner_user_id ORDER BY t.id LIMIT 1").fetchone()
    member = db.execute("SELECT t.*,wt.id team_id FROM tokens t JOIN workspace_members m ON m.token_id=t.id JOIN workspace_teams wt ON wt.id=m.team_id WHERE t.status=1 AND m.user_id<>wt.owner_user_id ORDER BY t.id LIMIT 1").fetchone()
    categories = {"ordinary": ordinary, "owner": owner, "member": member}
    out["selected_key_categories"] = {k: {"token_id": int(v["id"]), "user_id": int(v["user_id"]), "team_id": int(v["team_id"]) if "team_id" in v.keys() else None} for k,v in categories.items() if v}
    for name, row in categories.items():
        if not row:
            out["http"][name] = {"missing": True}
            continue
        models = http_json("/v1/models", row)
        usage = http_json("/api/usage/token/", row)
        logs = http_json("/api/log/token", row)
        # session-only routes must reject an API key rather than silently treating it as a browser session
        session_route = http_json("/api/user/self", row)
        artifact_route = http_json("/api/task/dc9-smoke-unknown/artifacts", row)
        out["http"][name] = {
            "models": shape(models),
            "token_usage": shape(usage),
            "token_logs": shape(logs),
            "session_self_with_api_key": shape(session_route),
            "unknown_task_artifacts_with_api_key": shape(artifact_route),
        }
    out["checks"].update({
        "ordinary_owner_member_models_200": all(out["http"].get(k, {}).get("models", {}).get("status") == 200 for k in categories),
        "ordinary_owner_member_models_73": all(out["http"].get(k, {}).get("models", {}).get("data_len") == 73 for k in categories),
        "token_usage_route_200": all(out["http"].get(k, {}).get("token_usage", {}).get("status") == 200 for k in categories),
        "token_log_route_200": all(out["http"].get(k, {}).get("token_logs", {}).get("status") == 200 for k in categories),
        "token_log_rows_present": any(out["http"].get(k, {}).get("token_logs", {}).get("data_len", 0) > 0 for k in categories),
        "api_key_cannot_be_used_as_browser_session": all(out["http"].get(k, {}).get("session_self_with_api_key", {}).get("status") == 401 for k in categories),
    })
    # Public routes and redaction scan
    for path in ("/api/status", "/api/pricing", "/api/home_page_content"):
        result = http_json(path)
        out["http"]["public" + path.replace("/", "_")] = shape(result)
    pricing = http_json("/api/pricing").get("payload") or {}
    status = http_json("/api/status").get("payload") or {}
    out["public_summary"] = {
        "pricing_models": len(pricing.get("data", [])) if isinstance(pricing.get("data"), list) else None,
        "pricing_group_ratio": pricing.get("group_ratio"),
        "pricing_vendors": len(pricing.get("vendors", [])) if isinstance(pricing.get("vendors"), list) else None,
        "status_announcements": len((status.get("data") or {}).get("announcements", [])) if isinstance(status.get("data"), dict) else None,
        "status_api_info_count": len((status.get("data") or {}).get("api_info", [])) if isinstance(status.get("data"), dict) and isinstance((status.get("data") or {}).get("api_info"), list) else None,
    }
    serialized = json.dumps({"pricing": pricing, "status": status}, ensure_ascii=False)
    suspicious = re.findall(r"sk-[A-Za-z0-9_-]{12,}|Bearer\s+[A-Za-z0-9._-]{16,}|(?i:(?:api[_-]?key|secret|password|provider_payload|base_url))\s*[:=]\s*\"[^\"]+\"", serialized)
    out["public_summary"]["redaction_suspicious_match_count"] = len(suspicious)
    out["checks"]["public_api_info_is_empty"] = out["public_summary"]["status_api_info_count"] == 0
    out["checks"]["public_redaction_scan_clean"] = len(suspicious) == 0

    # relational scope invariants, no task rows means live cross-team task 404 cannot be proven here
    multi_team_tokens = db.execute("SELECT count(*) FROM (SELECT token_id FROM workspace_members GROUP BY token_id HAVING count(DISTINCT team_id)>1)").fetchone()[0]
    missing_member_token = db.execute("SELECT count(*) FROM workspace_members m LEFT JOIN tokens t ON t.id=m.token_id WHERE t.id IS NULL").fetchone()[0]
    out["scope_invariants"] = {"multi_team_token_rows": multi_team_tokens, "member_rows_without_token": missing_member_token}
    out["checks"].update({
        "each_team_key_belongs_to_one_team": multi_team_tokens == 0,
        "each_member_row_has_token": missing_member_token == 0,
        "cross_team_live_task_404_verified": False,
    })
    db.close()
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
