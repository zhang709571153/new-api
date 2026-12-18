"""Bounded public subscription + team + authentication acceptance.

Uses only a named, disabled e2e fixture; one real image and one short text.
Cancels the granted fixture subscription and disables both accounts in finally.
"""
import argparse
import base64
import json
from pathlib import Path
import secrets
import sqlite3
import time
import urllib.request
import verify_provider_release as provider
from verify_provider_release import API, ROOT, NoRedirect


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--public-acceptance', action='store_true', required=True)
    parser.add_argument('--accounts',type=Path,required=True)
    parser.add_argument('--admin-config',type=Path,required=True)
    args=parser.parse_args()
    accounts=args.accounts.resolve(strict=True)
    assert accounts.is_relative_to((ROOT/'.lab').resolve()) and accounts.parent.name.startswith('e2e')
    users=json.loads(accounts.read_text(encoding='utf-8'))
    cfg=json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    database=args.admin_config.parent/'new-api.db'
    token_id=json.loads((ROOT/'lab/results'/accounts.parent.name/'public-e2e.json').read_text())['token_id']
    report={'checks':{},'cleanup':{},'all_passed':False}
    path=ROOT/'lab/results'/('subscription-public-'+secrets.token_hex(4)+'.json')
    enabled=[];sub_id=None
    provider.BASE='http://127.0.0.1:18300'
    admin=API();admin.login(cfg['admin_username'],cfg['admin_password'])

    def check(name,passed):
        report['checks'][name]=bool(passed);print(name,bool(passed),flush=True)
        if not passed: raise AssertionError(name)

    def rows():
        with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            return [dict(row) for row in db.execute('SELECT id,quota,other,prompt_tokens,completion_tokens FROM logs WHERE token_id=? AND type=2 ORDER BY id',(token_id,))]

    def generate(image=False):
        payload={'model':'gpt-5.6-luna' if image else 'gpt-6-luna','stream':True,'store':False,
                 'instructions':'Follow the request.','input':[{'role':'user','content':'Reply exactly OK.'}]}
        if image:
            payload['input'][0]['content']='Create a friendly detailed illustration of a kitten and a fluffy white bichon running a neon barbecue shop in a cyberpunk city.'
            payload['tools']=[{'type':'image_generation','model':'gpt-image-2','quality':'auto','size':'auto','output_format':'png'}]
            payload['tool_choice']={'type':'image_generation'}
        req=urllib.request.Request(provider.BASE+'/v1/responses',data=json.dumps(payload).encode(),headers={
            'Authorization':'Bearer '+users['member']['api_key'],'Content-Type':'application/json','Accept':'text/event-stream','User-Agent':'Realyu-Codex-Images/1.0'})
        completed=None;encoded=None
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=300) as stream:
            for line in stream:
                if not line.startswith(b'data:') or line[5:].strip()==b'[DONE]': continue
                event=json.loads(line[5:].strip())
                if event.get('type') in ('error','response.failed','response.incomplete'): raise RuntimeError('Upstream did not complete; no retry')
                item=event.get('item',{})
                if item.get('type')=='image_generation_call' and item.get('result'): encoded=item['result']
                if event.get('type')=='response.completed':
                    completed=event['response']
                    for item in completed.get('output',[]):
                        if item.get('type')=='image_generation_call' and item.get('result'): encoded=item['result']
                    break
        check('image_completed' if image else 'text_completed',completed and completed.get('status')=='completed')
        if image:
            raw=base64.b64decode(encoded,validate=True)
            check('valid_image_payload',raw.startswith(b'\x89PNG\r\n\x1a\n') and len(raw)>10000)
            image_path=path.with_suffix('.png');image_path.write_bytes(raw);report['image_artifact']=image_path.name
        return completed.get('usage',{})

    try:
        with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
            for role in ('owner','member'):
                row=db.execute('SELECT username,status FROM users WHERE id=?',(users[role]['id'],)).fetchone()
                assert row==(accounts.parent.name+'_'+role,2)
        for role in ('owner','member'):
            admin.call('/api/user/manage',{'id':users[role]['id'],'action':'enable'});enabled.append(role)
        provider.BASE='https://api.realyu.fun'
        owner,member=API(),API()
        owner.login(users['owner']['username'],users['owner']['password'])
        member.login(users['member']['username'],users['member']['password'])
        for _ in range(22): owner.token=owner.call('/api/user/auth/refresh',{})['access_token']
        check('22_refreshes_not_blocked',True)
        old=owner.token;owner.call('/api/user/auth/logout',{})
        check('logout_after_refreshes_succeeds_and_revokes',API(old).denied('/api/workspace'))
        owner.login(users['owner']['username'],users['owner']['password'])
        check('login_after_logout_succeeds',True)
        url=f"/api/subscription/admin/users/{users['owner']['id']}/allowance"
        check('member_cannot_grant_allowance',member.denied(url,{'monthly_usd':200,'weekly_usd':50},'PUT'))
        sub=admin.call(url,{'monthly_usd':200,'weekly_usd':50},'PUT');sub_id=sub['id']
        check('monthly_200_weekly_50',sub['amount_total']==100000000 and sub['weekly_amount']==25000000 and sub['weekly_reset_at']==sub['start_time']+604800)
        team=member.call('/api/workspace/team')
        check('member_sees_team_usage',team['pool_balance_usd']==50 and len(team['members'])==2 and len(team['subscriptions'])==1)
        owner_row=next(r for r in team['members'] if r['user_id']==users['owner']['id'])
        check('other_member_key_not_exposed',not owner_row['masked_key'])
        check('member_cannot_change_member_allowance',member.denied(f"/api/workspace/team/members/{users['member']['id']}",{'allowance_usd':1000},'PATCH'))
        wallet_before=owner.call('/api/user/self')['quota']
        old_rows={r['id'] for r in rows()}
        usage=generate();generate(True)
        for _ in range(30):
            latest=[r for r in rows() if r['id'] not in old_rows]
            if len(latest)==2: break
            time.sleep(.2)
        check('exactly_two_billable_requests',len(latest)==2)
        details=[json.loads(r['other']) for r in latest]
        check('both_charged_to_subscription',all(d.get('billing_source')=='subscription' for d in details))
        spent=sum(r['quota'] for r in latest)
        current=owner.call('/api/workspace')['subscriptions'][0]['subscription']
        check('month_week_ledger_reconcile',current['amount_used']==spent==current['weekly_used'])
        check('paygo_wallet_untouched',owner.call('/api/user/self')['quota']==wallet_before)
        check('upstream_text_usage_preserved',latest[0]['prompt_tokens']==usage['input_tokens'] and latest[0]['completion_tokens']==usage['output_tokens'])
        check('bounded_spend',0<spent<250000)
        reduced=admin.call(url,{'monthly_usd':200,'weekly_usd':.01},'PUT')
        check('admin_edit_preserves_usage_and_expiry',reduced['amount_used']==spent and reduced['end_time']==sub['end_time'])
        status,_,_,_=API(users['member']['api_key']).request('/v1/responses',{'model':'gpt-6-luna','stream':True,'input':'Reply OK.'})
        check('exhausted_week_rejects_new_request',status==403)
        check('rejected_request_not_charged',len([r for r in rows() if r['id'] not in old_rows])==2)
        admin.call(url,{'monthly_usd':200,'weekly_usd':50},'PUT')
        check('admin_can_restore_weekly_limit',member.call('/api/workspace/team')['pool_balance_usd']>49)
        report['charged_usd']=spent/500000
        report['all_passed']=all(report['checks'].values())
    except Exception as exc:
        report['failure']={'type':type(exc).__name__,'stage':next(reversed(report['checks']),'startup')}
    finally:
        provider.BASE='http://127.0.0.1:18300'
        if sub_id:
            try: admin.call(f'/api/subscription/admin/user_subscriptions/{sub_id}/invalidate',{});report['cleanup']['subscription_cancelled']=True
            except Exception: report['cleanup']['subscription_cancelled']=False
        for role in enabled:
            try: admin.call('/api/user/manage',{'id':users[role]['id'],'action':'disable'});report['cleanup'][role+'_disabled']=True
            except Exception: report['cleanup'][role+'_disabled']=False
        report['all_passed']=report['all_passed'] and all(report['cleanup'].values())
        path.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps({'report':str(path),'passed':report['all_passed'],'failure':report.get('failure')}),flush=True)
    return not report['all_passed']


if __name__=='__main__': raise SystemExit(main())
