"""Reproduce plan and model comparisons; no network, credentials, or paid calls.

Run with Python 3: python lab/research/compare_pricing.py
Plan prices/caps are the user's supplied 2026-09-26 comparison material.
0.8 assumes an eligible OpenAI Pro route at the same official model base price;
PAYGO eligibility remains unverified. See the accompanying source report.
"""
import csv
from decimal import Decimal as D
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PLANS = [
    ('PAYGO', '9.90', None, None, 50),
    ('Accelerate', '44.90', 50, 100, 430),
    ('Advanced', '66.60', 80, 150, 640),
    ('Ultra', '89.90', 100, 200, 860),
    ('Apex', '109.90', 150, 250, 1080),
    ('Zenith', '149.90', 200, 333, 1450),
    ('Galaxy', '179.90', 300, 420, 1800),
    ('Quantum', '429.90', 300, 1000, 4285),
]


def number(value):
    return '' if value is None else format(D(value).quantize(D('.000001')), 'f')


def write_csv(name, rows):
    with (HERE/name).open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    manifest = json.loads((LAB/'realyu-pricing-20260924.json').read_text(encoding='utf-8'))
    currency = json.loads((LAB/'realyu-currency.json').read_text(encoding='utf-8'))
    exchange = D(str(currency['cny_per_usd']))
    realyu = exchange * D(str(manifest['discount']))
    rows = []
    for name, price, daily, weekly, allowance in PLANS:
        k = D(price)*exchange*D('.8')/D(allowance)
        row = dict(plan=name, paid_usd=price, paid_cny=number(D(price)*exchange),
                   daily_credit_usd=daily, weekly_credit_usd=weekly, total_credit_usd=allowance,
                   assumed_pro_multiplier='0.8', pro_eligibility='unverified' if name=='PAYGO' else 'conditional_model_route')
        row.update({f'cny_per_official_usd_at_{u}_percent':number(k/(D(u)/100)) for u in (100, 75, 50, 25)})
        row['effective_official_multiplier_full']=number(k/exchange)
        row['break_even_utilization_percent_vs_realyu']=number(k/realyu*100)
        row['realyu_premium_percent_vs_full']=number((realyu/k-1)*100)
        rows.append(row)
    write_csv('20260926-plan-comparison.csv', rows)

    models=[]
    for model, rates in manifest['models'].items():
        row={'model':model, 'context':'short', 'service_tier':'standard', 'discount':str(manifest['discount'])}
        for category in ('input','cached_input','cache_write','output'):
            rate=rates[category]
            row[category+'_usd_per_million']=number(rate)
            row[category+'_realyu_cny_per_million']=number(D(str(rate))*realyu) if rate is not None else ''
        models.append(row)
    write_csv('20260926-realyu-model-prices.csv', models)

    # Aggregate independent Standard requests, each <=272K input tokens.
    # Cached tokens are part of total input, not extra input.
    base=(D(200000)*10+D(800000)*1+D(100000)*50)/1000000
    assert base==D('7.8') and base*realyu==D('5.46')
    assert D('9.9')*7*D('.8')/50==D('1.1088')
    assert D('70')/7*500000==D('5000000')
    assert D('1400')/realyu==D('2000')
    evidence={
        'date':'2026-09-26', 'cny_per_usd':str(exchange), 'realyu_multiplier':str(manifest['discount']),
        'assumptions':'No taxes/fees beyond listed; identical base prices and actual token categories; subscription full utilization is a lower bound, not a guarantee.',
        'worked_gpt6_astra':{'scope':'Aggregate independent Standard requests, each input <=272K',
                             'uncached_input':200000,'cached_input':800000,'output':100000,
                             'official_usd':str(base),'realyu_cny':str(base*realyu)},
        'cost_scenarios':[
            {'upstream_usd_per_month':200,'other_cost_cny':0,'target_margin':0,
             'required_revenue_cny':'1400','required_sold_official_usd':'2000'},
            {'upstream_usd_per_month':200,'other_cost_cny':200,'target_margin':0.2,
             'required_revenue_cny':number(D(1600)/D('.8')),
             'required_sold_official_usd':number(D(1600)/D('.8')/realyu)}],
        'checks_passed':4,
    }
    (HERE/'20260926-calculation-checks.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Generated 8 plan rows, 7 model rows, and 4 arithmetic checks.')


if __name__=='__main__':
    main()
