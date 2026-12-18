"""Reproduce Realyu / YesCode / AIGoCode Pro-route scenarios, without network.

Site credits are not USD cash. See the source/assumption notes in the report.
Run: python lab/research/compare_pro_routes.py
"""
import csv
from decimal import Decimal as D
import json
from pathlib import Path

from compare_pricing import PLANS

HERE = Path(__file__).resolve().parent
EXCHANGE = D(7)
REALYU = D('.7')
AIGO = [('Pro', 399, 440, 110), ('Max', 899, 1040, 260), ('Ultra', 1799, 2120, 530)]


def n(value, digits=4):
    return f'{D(value):.{digits}f}'


def table(headers, rows):
    return '\n'.join(['| '+' | '.join(headers)+' |', '| '+' | '.join(['---']*len(headers))+' |'] +
                     ['| '+' | '.join(map(str, row))+' |' for row in rows])


def main():
    routes=[{'site':'Realyu','plan':'PAYGO','period':'按量','paid_cny':None,'credits':None,'k':REALYU,'subscription':False}]
    for name, price, daily, weekly, credits in PLANS:
        routes.append({'site':'YesCode','plan':name,'period':'按量' if name=='PAYGO' else '月',
                       'paid_cny':D(price)*7,'credits':D(credits),'weekly':weekly,
                       'k':D(price)*7*D('.8')/credits,'subscription':name!='PAYGO'})
    routes.append({'site':'AIGoCode','plan':'PAYGO / Pro组','period':'按量','paid_cny':None,'credits':None,'k':D('.8'),'subscription':False})
    for name, paid, credits, weekly in AIGO:
        routes.append({'site':'AIGoCode','plan':name,'period':'28天','paid_cny':D(paid),'credits':D(credits),
                       'weekly':weekly,'k':D(paid)*D('.8')/credits,'subscription':True})
    rows=[]
    for r in routes:
        k=r['k']
        rows.append({'site':r['site'],'plan':r['plan'],'billing_period':r['period'],
                     'paid_cny':n(r['paid_cny'],2) if r['paid_cny'] is not None else '',
                     'site_credits':str(r['credits'] or ''), 'cny_per_official_usd_full':n(k,8),
                     'cny_per_official_usd_at_75pct':n(k/D('.75'),8) if r['subscription'] else '',
                     'cny_per_official_usd_at_50pct':n(k*2,8) if r['subscription'] else '',
                     'break_even_utilization_pct_vs_realyu':n(k/REALYU*100) if r['subscription'] else '',
                     'gpt6_astra_input_cny_per_m':n(10*k),'gpt6_astra_cache_read_cny_per_m':n(k),
                     'gpt6_astra_cache_write_cny_per_m':n(D('12.5')*k),'gpt6_astra_output_cny_per_m':n(50*k),
                     'gpt6_sol_input_cny_per_m':n(2*k),'gpt6_sol_output_cny_per_m':n(10*k),
                     'assumption':'同官方基价/Standard/短上下文；Pro路由资格与当前分组基价需确认；不含图片/税/支付费用/一次性赠券'})
    with (HERE/'20260926-three-site-pro.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    price_rows=[]
    for r in routes:
        price_rows.append([r['site']+' '+r['plan'], '按实付' if r['paid_cny'] is None else '¥'+n(r['paid_cny'],2)+'/'+r['period'],
                           '—' if r['credits'] is None else n(r['credits'],0),
                           '¥'+n(r['k']), '—' if not r['subscription'] else '¥'+n(r['k']*2),
                           '—' if not r['subscription'] else n(r['k']/REALYU*100,2)+'%'])
    selected=[r for r in routes if r['site']!='YesCode' or r['plan'] in ('Accelerate','Galaxy')]
    model_rows=[[r['site']+' '+r['plan'],*[n(r['k']*v) for v in (D(10),D(1),D('12.5'),D(50))]] for r in selected]
    coupon_rows=[]
    for name, paid, credits, weekly in AIGO:
        k=D(paid)*D('.8')/credits
        bonus_k=D(paid)*D('.8')/(credits+weekly)
        coupon_rows.append([name,n(D(paid)/28*30,2),n(D(credits)/D('.8'),0),
                            n(D(credits)/D('.8')*REALYU,2),n(D(paid)-D(credits)/D('.8')*REALYU,2),
                            str(credits+weekly),n(bonus_k)])
    margin_rows=[]
    for r in selected:
        k=r['k']
        margin_rows.append([r['site']+' '+r['plan'],n(D(1400)/k,0),n(D(1400)/(k*D('.8')),0),
                            *[n((k*b-1400)/(k*b)*100,1)+'%' for b in (2000,3000,5000)]])
    old_base_rows=[]
    for r in routes:
        if r['site']=='AIGoCode':
            old_base_rows.append([r['plan'],n(r['k']*5,2),n(r['k']*30,2),
                                  n((r['k']*5/D('2.8')-1)*100,1)+'%',n((r['k']*30/14-1)*100,1)+'%'])
    text='''# Realyu、YesCode、AIGoCode：Pro 路线细账（2026-09-26）

本报告用于比较零售价及有条件的成本门槛，不代表竞品真实毛利。固定汇率¥7/$1是本项目口径。AIGoCode套餐名“Pro”和线路名“Codex Pro”是两层概念；下面三个套餐全部按其Codex Pro线路计算。

## 口径与证据

- Realyu生产：官方基价×0.1×7，每官方等值$1扣¥0.70，人民币实充与余额同额；无第二层充值赠送。当前月/周使用额度¥1,400/¥350是管理员开通的配额，不是已设定的收费套餐。
- YesCode：沿用用户提供的全部套餐，Pro组0.8。公式为“美元月费×7÷名义额度×0.8”；PAYGO能否使用同一Pro组未确认。[套餐](https://co.yes.vg/pricing)、[站方公告](https://t.me/s/no_yescode)。
- AIGoCode：[官网](https://aigocode.com/)确认399/440、899/1040、1799/2120，每期4周，每周110/260/530，以及每人一次、30天有效的周重置券。充值1人民币=1额度和各路线系数来自用户本次材料；[分组页](https://aigocode.com/groups)本次只能读取加载状态，未冒充登录后费率验收。
- 1额度≠1现金美元。AIGoCode Pro为0.8额度/官方等值美元，而每额度实际人民币成本取决于充值或套餐。换算完成后不能再乘7或0.1。
- 同量指未缓存输入、缓存读取、缓存创建、输出各项相同，并固定上下文长度、实际服务等级。不能以总Token数相同推定费用相同。以下单价不含图片/工具、税费及支付手续费。

## 全部套餐的真实单价

“满额”是假设每周都能及时消耗额度的价格下界；每周失效的额度不能存到下周补用。最后一列是订阅相对Realyu按量价的利用率临界点，超过100%代表正常套餐用满仍不更便宜。

'''+table(['站点/方案（均按Pro路线）','实付','站内额度','每官方$1 满额成本','只用50%时成本','比Realyu便宜所需利用率'],price_rows)+'''

YesCode月套餐满额约¥0.560–0.585/官方$1，比Realyu便宜约16.4%–20.0%；要用掉约80%–84%月额度才实现这一优势。AIGoCode Pro套餐用满仍比我们贵；Max/Ultra只有接近全额利用时略便宜。PAYGO余额不过期时，未用余额仍是后续使用权，不应像到期套餐一样人为加上50%利用率惩罚。

## AIGoCode 28天现金流与赠券

'''+table(['套餐','等效30天实付¥','正常包含官方等值$','同量在Realyu花¥','AIGoCode多付¥','券后理论最多额度','券后理论最低¥/官方$1'],coupon_rows)+'''

等效30天金额只是现金流归一化，不是站方按30天出售。28天持续续费一年约13.04期，不是12期；比较每百万Token单价无需再按周期放大，因为价款和额度已同周期相除。

**赠券列是有条件上界，不是确认可得权益。** 只有当前周额度已经完全用尽、券允许额外恢复一整周、额外额度能突破当期名义总量且全部用掉时，才可能获得表中最多25%的额外用量。如果重置前还剩R，恢复到周上限W并不等于额外送W；净增最多W−R。公开页面未确认其总限额及重置实现，故续费基准完全不计券。它是每人一次的拉新权益，不能每期折价。

## 同模型、同Token分类的人民币单价

GPT-6 Astra，Standard、每次请求输入≤272K，单位人民币/百万Token；官方基价分别10/1/12.5/50美元。[OpenAI价格](https://developers.openai.com/api/docs/pricing)

'''+table(['路线','未缓存输入¥/M','缓存读取¥/M','缓存创建¥/M','输出¥/M'],model_rows)+'''

例：一批10个独立短上下文请求，每次2万未缓存输入、8万缓存读取、1万输出，合计100万输入（含80万缓存）及10万输出。官方等值$7.80；Realyu实扣合计约¥5.46（单笔取整可能有微小差异），YesCode Accelerate满额摊销约¥4.56，AIGoCode Pro/Max/Ultra约¥5.66/¥5.39/¥5.30。若单次请求本身超过272K，必须改用长上下文整次费率，不能套这里的短上下文价格。

## GPT-5.6 Sol：基价差异不能被倍率掩盖

当前官方短上下文输入$4/M、缓存读取$0.4/M、输出$20/M，官方说明促销至少至2026-11-21；本站据此收费¥2.80/¥0.28/¥14.00。[官方模型页](https://developers.openai.com/api/docs/models/gpt-5.6-sol)

你提供的AIGoCode**混合Codex 0.7组**却是输入¥3.50、输出¥21、缓存写入¥4.375、缓存读取¥0.35，反推基价为$5/$30，输入高25%、输出高50%。这与“统一省90%”的总标签不等价。

下面仅演算“若Codex Pro组也沿用这套$5/$30基价”；尚未取得其Pro组具体模型表，不能把混合组的价格当成已核实的Pro价格。

'''+table(['AIGoCode Pro路线情景','输入¥/M','输出¥/M','比本站输入贵','比本站输出贵'],old_base_rows)+'''

所以对Astra等基价一致模型可以直接比较k；对5.6 Sol必须比较四项实际单价。这一差异比Max/Ultra约1%–3%的套餐优势大得多。当前不调整本站已核实的模型费率。

## 按同款$200上游假设，怎样反推毛利

没有第一方资料证明“叫Codex Pro”就一定使用同款x20订阅、同一sub2api实现和相同采购成本。[站方服务说明](https://aigocode.com/terms-of-service)只说明依赖第三方上游。即使暂按每号$200/月，仍要知道每号每月实际可售出的官方等值用量B。

下表统一假设：每月固定订阅成本¥1,400；路线基价与官方一致；套餐均满额交付、收入真实收取；暂不计服务器、支付费、退款、运维及备用容量。B只算成功、可收费且实际售出的等值用量，不含免费内用、失败和卖不掉的容量。毛利率=(k×B−1400)/(k×B)。这是情景，不是竞品或本站已实现业绩。

'''+table(['零售价参照','保本B（官方$/月）','20%毛利所需B','B=2000毛利率','B=3000毛利率','B=5000毛利率'],margin_rows)+'''

本站细算：若B=3000，收入3000×0.70=¥2,100，扣订阅¥1,400后余¥700，毛利33.3%；若再有¥200运营成本，余¥500，利润率23.8%。若B=2000，收入¥1,400，只够订阅；加¥200成本即亏¥200。若希望覆盖总成本¥1,600并保留20%利润，需要收入¥2,000，即B≥$2,857.14/月。

定价下限公式：**倍率≥(1400+其他月成本)÷(7×实际可售B×(1−目标利润率))**。以其他成本¥200、目标20%计，B=2000/3000/5000时倍率下限分别约0.1429/0.0952/0.0571。当前0.1能否盈利，核心是我们能否持续卖出足够的有效用量，而不是竞品标多少。

买方未用完套餐时，竞品每交付一单位用量获得的实收会更高；这解释套餐为什么可以报低的满额价。我们不应把其账面额度或假设满额价直接拿来确认自己的毛利。本轮不再降倍率，也不叠加充值赠送。

## 能力及图片的比较边界

用户材料里的AIGoCode混合、Pro、可外接是不同路线：0.7、0.8、1.2额度/官方$1。不要用0.7组价格证明纯Pro更低，也不要把外接组的生图能力自动归给Pro组。其“全站模型”宣传与[额度文档](https://docs.aigocode.com/docs/account/limits-and-credits)中部分模型可能受套餐限制的说明需结合实际Key分组核实。

外接路线写1K/2K/4K为$0.20/$0.25/$0.30每张：若这里$表示同一种站内额度，PAYGO才分别约¥0.20/¥0.25/¥0.30；如果表示现金美元，则为¥1.40/¥1.75/¥2.10。当前截图不足以独立确认图费币种、规格及是否另收文字，故不将它直接纳入Pro Token比较。本站仍是每完成图片调用¥1.05加文字费用，缺图片usage时不能宣称官方Token实报实销。

## 结论与复算

当前¥0.70/官方等值$1落在市场Pro按量/满额套餐可比较区间内。对照AIGoCode，我们没有明显需要进一步降价的证据；YesCode的满额价更低，但依赖高利用率。下一步经营判断需要完整账期的真实收款、采购/运维成本、成功可售用量及峰值剩余，竞品只能提供零售价参照。

[逐项CSV](20260926-three-site-pro.csv)和[复算脚本](compare_pro_routes.py)保留所有公式输入，未使用任何密钥。本站目前站内支付订单为0，线下实收未知，详见[上次只读核查](../results/economics-baseline-20260926.json)。[本轮界面修复](../RELEASE-20260926-V389.md)不改变收费规则。
'''
    (HERE/'20260926-three-site-pro.md').write_text(text,encoding='utf-8')
    assert D(399)*D('.8')/440 > REALYU
    assert D(899)*D('.8')/1040 < REALYU
    assert D(2120)/D('.8')*REALYU == 1855
    assert (D(20000)*10+D(80000)+D(10000)*50)/1000000*10*REALYU == D('5.46')
    summary={'date':'2026-09-26','routes':len(routes),'checks_passed':4,
             'margin_scenarios_not_actuals':True,'coupon_in_base_case':False,
             'aigo_pro_route_model_base_unverified':True,'currency':'CNY','exchange':7}
    (HERE/'20260926-three-site-pro-checks.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(f'Generated {len(routes)} Pro route scenarios; 4 arithmetic checks passed.')


if __name__=='__main__':
    main()
