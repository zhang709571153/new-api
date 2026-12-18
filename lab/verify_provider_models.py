"""Two bounded model checks on this suite's disabled disposable member only."""
import argparse
import json
from pathlib import Path
import sqlite3
import time

from verify_provider_release import API, ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--accounts', type=Path, required=True)
    parser.add_argument('--admin-config', type=Path, required=True)
    args = parser.parse_args()
    path = args.accounts.resolve(strict=True)
    if not path.is_relative_to((ROOT / '.lab').resolve()) or not path.parent.name.startswith('e2e'):
        raise ValueError('Only this suite disposable accounts may be used')
    users = json.loads(path.read_text(encoding='utf-8'))
    cfg = json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    db_path = args.admin_config.parent / 'new-api.db'
    token_id = json.loads((ROOT / 'lab/results' / path.parent.name / 'public-e2e.json').read_text())['token_id']
    report = {'models': {}, 'all_passed': False, 'cleanup': {}, 'max_real_requests': 2, 'client_proxy': False}
    original = {}

    def ledger():
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            owner = dict(db.execute('select id,quota,used_quota from users where id=?', (users['owner']['id'],)).fetchone())
            token = dict(db.execute('select id,remain_quota,used_quota from tokens where id=?', (token_id,)).fetchone())
            rows = [dict(row) for row in db.execute('select id,channel_id,model_name,quota,other from logs where token_id=? and type=2 order by id', (token_id,))]
            return owner, token, rows

    admin = API()
    admin.login(cfg['admin_username'], cfg['admin_password'])
    try:
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            for role in ('owner', 'member'):
                name, status = db.execute('select username,status from users where id=?', (users[role]['id'],)).fetchone()
                if name != path.parent.name + '_' + role or status != 2:
                    raise ValueError('Expected a disabled, suite-owned account')
                original[role] = status
        for role in original:
            admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'enable'})
        before_owner, before_token, before_rows = ledger()
        relay = API(users['member']['api_key'])
        for model in ('gpt-6-sol', 'gpt-6-astra'):
            started = time.monotonic()
            status, _, _, body = relay.request('/v1/responses', {'model': model, 'instructions': 'Reply briefly.',
                'input': [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'Reply exactly OK.'}]}],
                'stream': True, 'store': False, 'max_output_tokens': 64, 'reasoning': {'effort': 'low'}})
            events = []
            for line in body.splitlines():
                if line.startswith(b'data:'):
                    try:
                        events.append(json.loads(line[5:].strip()))
                    except ValueError:
                        pass
            completed = [e for e in events if e.get('type') == 'response.completed']
            text = ''.join(e.get('delta', '') for e in events if e.get('type') == 'response.output_text.delta')
            passed = status == 200 and len(completed) == 1 and completed[0]['response'].get('status') == 'completed' and 'OK' in text
            report['models'][model] = {'http_status': status, 'completed': passed, 'seconds': round(time.monotonic() - started, 3)}
            print(json.dumps({model: report['models'][model]}), flush=True)
            if not passed:
                raise AssertionError('Requested model did not complete')
        before_ids = {r['id'] for r in before_rows}
        for _ in range(30):
            owner, token, all_rows = ledger()
            rows = [r for r in all_rows if r['id'] not in before_ids]
            charge = before_owner['quota'] - owner['quota']
            if len(rows) == 2 and charge == token['used_quota'] - before_token['used_quota'] == sum(r['quota'] for r in rows):
                break
            time.sleep(.1)
        ratios = {r['model_name']: json.loads(r['other']).get('model_ratio') for r in rows}
        report['checks'] = {'two_model_bills': len(rows) == 2,
            'ledger_reconciles': charge == token['used_quota'] - before_token['used_quota'] == sum(r['quota'] for r in rows) > 0,
            'bounded_spend': 0 < charge <= 25000,
            'requested_models_billed': {r['model_name'] for r in rows} == {'gpt-6-sol', 'gpt-6-astra'},
            'configured_multipliers_applied': ratios == {'gpt-6-sol': 3, 'gpt-6-astra': 6}}
        report['charged_usd'] = charge / 500000
        report['ratios'] = ratios
        report['log_ids'] = [r['id'] for r in rows]
        report['channels'] = [r['channel_id'] for r in rows]
        report['all_passed'] = all(report['checks'].values())
    except Exception as error:
        report['failure'] = type(error).__name__
    finally:
        for role in original:
            try:
                admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'disable'})
                with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
                    status = db.execute('select status from users where id=?', (users[role]['id'],)).fetchone()[0]
                report['cleanup'][role + '_disabled'] = status == original[role]
            except Exception:
                report['cleanup'][role + '_disabled'] = False
        report['all_passed'] = report['all_passed'] and all(report['cleanup'].values())
        output = ROOT / 'lab/results' / path.parent.name / 'models.json'
        output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2), flush=True)
    return 0 if report['all_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
