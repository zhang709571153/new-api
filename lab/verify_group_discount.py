"""Verify the configured live group price with one paid request from disabled fixtures.

Only fixtures from verify_account_usage_release may be enabled; both are disabled
in finally. No credentials or upstream account identifiers enter the report.
"""
import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import sqlite3
import time
import urllib.request

import verify_provider_release as provider
from verify_provider_release import API, BASE, ROOT, NoRedirect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--public-acceptance', action='store_true', required=True)
    parser.add_argument('--admin-config', type=Path, required=True)
    parser.add_argument('--fixture-accounts', type=Path, required=True)
    parser.add_argument('--check-currency', action='store_true')
    args = parser.parse_args()
    cfg = json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    fixture_path = args.fixture_accounts.resolve(strict=True)
    assert fixture_path.is_relative_to((ROOT/'.lab').resolve())
    users = json.loads(fixture_path.read_text(encoding='utf-8'))
    manifest = json.loads((ROOT/'lab/realyu-pricing-20260924.json').read_text(encoding='utf-8'))
    discount = Decimal(str(manifest['discount']))
    assert 0 < discount <= 1
    report = {'checks':{}, 'cleanup':{}, 'all_passed':False,
              'started_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'discount':float(discount),
              'fixture_management_url':'http://127.0.0.1:18300', 'public_url':BASE}
    report_file=ROOT/f'lab/results/group-discount-{int(discount*100):03d}.json'
    if args.check_currency:
        report_file=ROOT/'lab/results/cny-billing-20260926.json'
    provider.BASE=report['fixture_management_url']
    admin=API()
    enabled=[]
    currency_grant=0

    def check(name, passed):
        report['checks'][name]=bool(passed)
        print(name, bool(passed), flush=True)
        if not passed:
            raise AssertionError(name)

    def read_logs(token_id):
        with sqlite3.connect((args.admin_config.parent/'new-api.db').as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            return [dict(row) for row in db.execute('SELECT id,prompt_tokens,completion_tokens,quota,other,request_id FROM logs WHERE token_id=? AND type=2 ORDER BY id',(token_id,))]

    try:
        with sqlite3.connect((args.admin_config.parent/'new-api.db').as_uri()+'?mode=ro',uri=True) as db:
            for user in users.values():
                assert user['username'].startswith('usage') or (fixture_path.parent.name.startswith('e2e') and user['username'].startswith(fixture_path.parent.name+'_'))
                assert db.execute('SELECT username,status FROM users WHERE id=?',(user['id'],)).fetchone()==(user['username'],2)
            check('fixture_team_has_member_allowance',db.execute('SELECT count(*) FROM tokens WHERE user_id=? AND workspace_user_id=? AND status=1 AND remain_quota>0',(users['owner']['id'],users['member']['id'])).fetchone()[0]==1)
        admin.login(cfg['admin_username'],cfg['admin_password'])
        for role,user in users.items():
            admin.call('/api/user/manage',{'id':user['id'],'action':'enable'})
            enabled.append(role)
        owner,member=API(),API()
        owner.login(users['owner']['username'],users['owner']['password'])
        member.login(users['member']['username'],users['member']['password'])
        key=member.call('/api/workspace/key/reveal',{})['api_key']
        token_id=member.call('/api/workspace')['api_key']['id']
        provider.BASE=BASE
        report['version']=member.call('/api/status')['version']
        check('only_default_group',admin.call('/api/group/')==['default'])
        groups=member.call('/api/user/self/groups')
        check('default_group_name_and_price',list(groups)==['default'] and groups['default']['ratio']==float(discount) and groups['default']['desc']=='默认分组')
        http,pricing,_,_=member.request('/api/pricing')
        check('public_pricing_configured_rate',http==200 and pricing['group_ratio']=={'default':float(discount)})
        options={row['key']:row['value'] for row in admin.call('/api/option/')}
        if args.check_currency:
            currency=json.loads((ROOT/'lab/realyu-currency.json').read_text(encoding='utf-8'))
            status=member.call('/api/status')
            check('cny_display_fixed_exchange',status['quota_display_type']=='CNY' and status['usd_exchange_rate']==7)
            check('face_value_topup_configuration',all(options[k]==v for k,v in currency['options'].items()))
            check('ledger_unit_preserved',status['quota_per_unit']==500000)
            grant_before=owner.call('/api/user/self')['quota']
            grant_quota=int(Decimal('70')/7*500000)
            admin.call('/api/user/manage',{'id':users['owner']['id'],'action':'add_quota','mode':'add','value':grant_quota})
            currency_grant=grant_quota
            credited=owner.call('/api/user/self')['quota']-grant_before
            check('admin_70_cny_credits_70_cny',credited==grant_quota and Decimal(credited)/500000*7==70)
            check('member_cannot_credit_self',member.denied('/api/user/manage',{'id':users['member']['id'],'action':'add_quota','mode':'add','value':grant_quota}))
        check('image_fee_preserved',Decimal(str(json.loads(options['tool_price_setting.prices'])['image_generation']))*discount/1000==Decimal('.15'))
        check('member_denied_channel_monitor',member.denied('/api/channel/2/codex/usage'))
        usage=admin.call('/api/channel/2/codex/usage')
        window=usage.get('rate_limit',{}).get('primary_window') or {}
        check('channel_usage_from_upstream',isinstance(window.get('used_percent'),(int,float)) and 0<=window['used_percent']<=100 and window.get('reset_at',0)>0)
        report['subscription_window']={k:window.get(k) for k in ('used_percent','limit_window_seconds','reset_at')}
        before=owner.call('/api/user/self')['quota']
        previous={row['id'] for row in read_logs(token_id)}
        payload={'model':'gpt-6-astra','stream':True,'store':False,'service_tier':'default','reasoning':{'effort':'low'},
                 'instructions':'Follow the request.','input':[{'role':'user','content':'Reply with exactly OK.'}]}
        req=urllib.request.Request(BASE+'/v1/responses',data=json.dumps(payload).encode(),headers={
            'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream','User-Agent':'Realyu-Codex-Images/1.0'})
        response=None
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=120) as stream:
            for line in stream:
                if not line.startswith(b'data:') or line[5:].strip()==b'[DONE]':
                    continue
                event=json.loads(line[5:])
                if event.get('type')=='response.completed':
                    response=event['response']; break
                if event.get('type') in ('error','response.failed','response.incomplete'):
                    raise RuntimeError('Upstream request failed; no automatic retry')
        check('public_text_completed',response and response.get('status')=='completed' and response.get('model')=='gpt-6-astra')
        for _ in range(10):
            rows=[row for row in read_logs(token_id) if row['id'] not in previous]
            if rows: break
            time.sleep(1)
        check('single_charge',len(rows)==1)
        row=rows[0]; other=json.loads(row['other']); actual=response['usage']; details=actual.get('input_tokens_details') or {}
        p=actual['input_tokens']; c=actual['output_tokens']; cr=details.get('cached_tokens',0); cc=details.get('cache_write_tokens',0)
        rates=manifest['models']['gpt-6-astra']
        raw=(Decimal(p-cr-cc)*Decimal(str(rates['input']))+Decimal(cr)*Decimal(str(rates['cached_input']))+Decimal(cc)*Decimal(str(rates['cache_write']))+Decimal(c)*Decimal(str(rates['output'])))
        assert p<=272000 and response.get('service_tier') in (None,'default')
        expected=int((raw*discount/2).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
        check('upstream_usage_exact',row['prompt_tokens']==p and row['completion_tokens']==c and other['cache_tokens']==cr)
        check('official_price_times_configured_rate',row['quota']==expected and other['group_ratio']==float(discount))
        check('wallet_matches_request',before-owner.call('/api/user/self')['quota']==expected)
        report['request_id']=row['request_id']; report['charged_usd']=expected/500000
        if args.check_currency:
            report['charged_cny']=float(Decimal(expected)/500000*7)
            report['cny_per_usd']=7
            workspace=owner.call('/api/workspace')
            check('workspace_preserves_usd_transport',Decimal(str(workspace['paygo_balance_usd']))==Decimal(owner.call('/api/user/self')['quota'])/500000)
        report['usage']={'input':p,'output':c,'cached_input':cr,'cache_write':cc}
    except Exception as error:
        report['failure_type']=type(error).__name__
        if isinstance(error,urllib.error.HTTPError):
            report['failure_http_status']=error.code
        print('Acceptance failed:',type(error).__name__,flush=True)
    finally:
        provider.BASE=report['fixture_management_url']
        if currency_grant:
            try:
                admin.call('/api/user/manage',{'id':users['owner']['id'],'action':'add_quota','mode':'subtract','value':currency_grant})
                report['cleanup']['temporary_cny_grant']=True
            except Exception:
                report['cleanup']['temporary_cny_grant']=False
        for role in enabled:
            try:
                admin.call('/api/user/manage',{'id':users[role]['id'],'action':'disable'})
                report['cleanup'][role]=True
            except Exception:
                report['cleanup'][role]=False
        report['all_passed']='failure_type' not in report and all(report['checks'].values()) and all(report['cleanup'].values())
        report_file.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print('PASS' if report['all_passed'] else 'FAIL', report_file, flush=True)
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
