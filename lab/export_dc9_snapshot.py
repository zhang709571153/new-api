#!/usr/bin/env python3
"""Read-only export of the live DC9 Sub2API PostgreSQL source."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, pathlib, subprocess, sys

TABLE_QUERIES = {
    'settings': 'SELECT * FROM settings ORDER BY id',
    'users': 'SELECT * FROM users ORDER BY id',
    'api_keys': 'SELECT * FROM api_keys ORDER BY id',
    'auth_identities': 'SELECT * FROM auth_identities ORDER BY id',
    'groups': 'SELECT * FROM groups ORDER BY id',
    'accounts': 'SELECT * FROM accounts WHERE deleted_at IS NULL ORDER BY id',
    'account_groups': 'SELECT * FROM account_groups ORDER BY group_id, priority, account_id',
    'channels': 'SELECT * FROM channels ORDER BY id',
    'channel_groups': 'SELECT * FROM channel_groups ORDER BY channel_id, group_id',
    'channel_model_pricing': 'SELECT * FROM channel_model_pricing ORDER BY channel_id, id',
    'channel_pricing_intervals': 'SELECT * FROM channel_pricing_intervals ORDER BY pricing_id, sort_order, id',
    'announcements': 'SELECT * FROM announcements ORDER BY id',
    'announcement_reads': 'SELECT * FROM announcement_reads ORDER BY id',
    'user_allowed_groups': 'SELECT * FROM user_allowed_groups ORDER BY user_id, group_id',
    'user_platform_quotas': 'SELECT * FROM user_platform_quotas ORDER BY user_id, platform',
    'user_affiliates': 'SELECT * FROM user_affiliates ORDER BY user_id',
    'user_affiliate_ledger': ("SELECT l.*, p.order_type AS source_order_type, p.out_trade_no AS trade_no, "
        "COALESCE(p.pay_amount, p.amount, 0) AS payment_amount, 'CNY' AS payment_currency, "
        "COALESCE(ua.aff_rebate_rate_percent, 0) AS rebate_rate_percent "
        "FROM user_affiliate_ledger l LEFT JOIN payment_orders p ON p.id = l.source_order_id "
        "LEFT JOIN user_affiliates ua ON ua.user_id = l.user_id ORDER BY l.id"),
    'subscription_plans': 'SELECT * FROM subscription_plans ORDER BY id',
    'user_subscriptions': 'SELECT * FROM user_subscriptions ORDER BY id',
    'payment_orders': 'SELECT * FROM payment_orders ORDER BY id',
    'redeem_codes': 'SELECT * FROM redeem_codes ORDER BY id',
    'realyu_teams': 'SELECT * FROM realyu_teams ORDER BY id',
    'realyu_native_teams': 'SELECT * FROM realyu_native_teams ORDER BY team_id, user_id',
    'realyu_team_members': 'SELECT * FROM realyu_team_members ORDER BY team_id, user_id',
    'realyu_team_invites': 'SELECT * FROM realyu_team_invites ORDER BY team_id',
    'realyu_key_scopes': 'SELECT * FROM realyu_key_scopes ORDER BY api_key_id',
    'realyu_legacy_keys': 'SELECT * FROM realyu_legacy_keys ORDER BY api_key_id',
    'realyu_legacy_identities': 'SELECT * FROM realyu_legacy_identities ORDER BY user_id',
    'realyu_personal_access': 'SELECT * FROM realyu_personal_access ORDER BY user_id',
    'realyu_subscription_projection': 'SELECT * FROM realyu_subscription_projection ORDER BY id',
    'realyu_managed_plans': 'SELECT * FROM realyu_managed_plans ORDER BY plan_id',
    'realyu_purchase_snapshots': 'SELECT * FROM realyu_purchase_snapshots ORDER BY order_id',
    'realyu_native_order_groups': 'SELECT * FROM realyu_native_order_groups ORDER BY order_id',
    'realyu_member_native_usage': ('SELECT team_id, user_id, subscription_id, weekly_reset_at, used_quota '
        'FROM realyu_member_period_usage ORDER BY team_id, user_id'),
}

REMOTE_EXPORTER = r'''
import json, subprocess, time
pg = subprocess.check_output(["docker", "ps", "--filter", "name=postgres", "--format", "{{.Names}}"], text=True, timeout=15).splitlines()[0].strip()
def run_psql(sql):
    wrapped = "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;SELECT COALESCE(json_agg(t), '[]'::json) FROM (" + sql + ") t;COMMIT;"
    out = subprocess.check_output(["docker", "exec", "-i", pg, "psql", "-U", "postgres", "-d", "realyu_production", "-X", "-q", "-t", "-A", "-c", wrapped], text=True, timeout=120).strip()
    return json.loads(out) if out else []
queries = __QUERIES__
payload = {"meta": [{"server_unix": int(time.time())}]}
for name, sql in queries.items():
    payload[name] = run_psql(sql)
payload["usage_by_actor_key_scope"] = run_psql("SELECT user_id AS actor_user_id, COALESCE(SUM(COALESCE(actual_cost, total_cost, 0)), 0) AS total_actual_cost_usd, COUNT(*) AS request_count, COALESCE(EXTRACT(EPOCH FROM MAX(created_at)), 0)::bigint AS last_used_unix FROM usage_logs WHERE user_id IS NOT NULL GROUP BY user_id ORDER BY user_id")
payload["usage_by_api_key"] = run_psql("SELECT api_key_id, COALESCE(SUM(COALESCE(actual_cost, total_cost, 0)), 0) AS total_actual_cost_usd, COUNT(*) AS request_count, COALESCE(EXTRACT(EPOCH FROM MAX(created_at)), 0)::bigint AS last_used_unix FROM usage_logs WHERE api_key_id IS NOT NULL GROUP BY api_key_id ORDER BY api_key_id")
print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
'''

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=pathlib.Path, required=True)
    parser.add_argument('--ssh-host', default=os.environ.get('REALYU_DC9_SSH_HOST', '144.34.156.127'))
    parser.add_argument('--ssh-user', default=os.environ.get('REALYU_DC9_SSH_USER', 'root'))
    parser.add_argument('--ssh-key', default='~/.ssh/id_ed25519_realyu_dc9_20261018')
    args = parser.parse_args()
    out = args.out.resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    key = str(pathlib.Path(os.path.expanduser(args.ssh_key)).resolve())
    remote_script = REMOTE_EXPORTER.replace('__QUERIES__', json.dumps(TABLE_QUERIES, ensure_ascii=False, separators=(',', ':')))
    cmd = ['ssh', '-i', key, '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ConnectTimeout=15', f'{args.ssh_user}@{args.ssh_host}', 'python3 -']
    proc = subprocess.run(cmd, input=remote_script, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=900)
    if proc.returncode != 0: raise RuntimeError(f'DC9 read-only export failed with exit code {proc.returncode}: {proc.stderr[-2000:]}')
    raw = proc.stdout[proc.stdout.find('{'):]
    try: snapshot = json.loads(raw)
    except Exception as exc: raise RuntimeError('DC9 export returned invalid JSON') from exc
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    counts = {k: len(v) for k, v in snapshot.items() if isinstance(v, list)}
    manifest = {'source': 'DC9 read-only PostgreSQL realyu_production', 'captured_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'snapshot_path': str(out), 'snapshot_sha256': digest, 'counts': counts, 'read_only': True}
    manifest_path = out.with_suffix('.manifest.json'); manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'snapshot': str(out), 'manifest': str(manifest_path), 'counts': counts}, ensure_ascii=False))

if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr); raise
