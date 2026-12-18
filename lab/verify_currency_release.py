"""Read-only verification of the published CNY release and compiled assets."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://api.realyu.fun'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', default='realyu-provider-v3.8.8-20260926')
    parser.add_argument('--output', default='v388-public-currency.json')
    parser.add_argument('--neutral-labels', action='store_true')
    args = parser.parse_args()
    if Path(args.output).name != args.output or not args.output.endswith('.json'):
        parser.error('--output must be a JSON filename within lab/results')
    report = {'release':args.release, 'checks':{},
              'checked_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'assets':{},
              'browser_visual_check':'Unavailable: existing browser tab binding timed out; no pixel-level verification.'}
    http=urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get(path):
        req=urllib.request.Request(BASE+path,headers={'User-Agent':'Realyu-Setup/1.0'})
        with http.open(req,timeout=40) as response:
            assert response.status==200
            return response.read()

    def check(name, passed):
        report['checks'][name]=bool(passed)
        print(name, bool(passed), flush=True)
        if not passed:
            raise AssertionError(name)

    try:
        status=json.loads(get('/api/status'))['data']
        check('published_release',status['version']==report['release'])
        check('cny_fixed_seven',status['quota_display_type']=='CNY' and status['usd_exchange_rate']==7 and status['price']==7)
        check('ledger_unit_retained',status['quota_per_unit']==500000)
        check('registration_retained',status['register_enabled'] and status['password_register_enabled'])
        dist=ROOT/'web/dist'
        html=get('/').decode('utf-8')
        refs=lambda text:set(re.findall(r'(?:src|href)="(/static/[^"?]+)',text))
        local_refs=refs((dist/'index.html').read_text(encoding='utf-8'))
        check('published_html_uses_new_build',bool(local_refs) and refs(html)==local_refs)
        paths=set(local_refs)
        if args.neutral_labels:
            aliases = ('Available balance', 'Initial allowance', 'Monthly allowance',
                       'Remaining allowance', 'Shared balance', 'Total spent', 'Weekly allowance')
            for locale in (ROOT/'web/src/i18n/locales').glob('*.json'):
                translations = json.loads(locale.read_text(encoding='utf-8'))['translation']
                check('neutral_currency_aliases_'+locale.stem,
                      all(translations[key+' (USD)']==translations[key] for key in aliases))
            translations = json.loads((ROOT/'web/src/i18n/locales/zh.json').read_text(encoding='utf-8'))['translation']
            check('chinese_available_balance', translations['Available balance']=='可用余额')
            # Compare the actual published locale-bearing chunks as well as source translations.
            locale_chunks = [p for p in (dist/'static/js').rglob('*.js')
                             if b'Available balance (USD)' in p.read_bytes()]
            check('legacy_aliases_compiled', bool(locale_chunks))
            paths.update('/'+p.relative_to(dist).as_posix() for p in locale_chunks)
        for marker in (b'monthly_amount',b'subscription_pre_consumed',b'/api/workspace'):
            matches=[p for p in (dist/'static/js').rglob('*.js') if marker in p.read_bytes()]
            check('compiled_feature_'+marker.decode(),bool(matches))
            paths.update('/'+p.relative_to(dist).as_posix() for p in matches)
        paths.update(['/brand/realyu-wordmark.png','/downloads/realyu/setup.ps1','/downloads/realyu/setup.sh','/downloads/realyu/models.json'])
        for path in sorted(paths):
            actual=get(path)
            matched=actual==(dist/path.lstrip('/')).read_bytes()
            report['assets'][path]={'sha256':hashlib.sha256(actual).hexdigest(),'matches_build':matched}
            check('published_bytes_'+path,matched)
    except Exception as error:
        report['failure_type']=type(error).__name__
    report['all_passed']='failure_type' not in report and all(report['checks'].values())
    (ROOT/'lab/results'/args.output).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
