# RealYu New API 人民币计费基线

更新时间：2026-12-19

## 目标

充值、支付确认、订单记录和公开状态全部使用人民币面值。用户输入 5 时，[ZPay](https://zpayz.cn) 的订单金额必须是 5.00，前端不能再把它展示或提交成 35.00。

## 实现口径

- CNY 站点的公开充值倍率固定为 1。`GetStatus` 返回的 `price` 为 1，充值金额接口和 [ZPay](https://zpayz.cn) 下单接口均按用户输入的人民币面值计算。
- 新建易支付订单写入 `currency=CNY`，`amount` 是人民币面值，`money` 是实际支付人民币金额。
- 结算时，新订单只在钱包入账边界将人民币面值转换为现有内部 quota 单位一次。这个兼容层不会进入前端金额、支付订单或用户可见账单，也不会改写历史余额和历史用量。
- 历史订单 `currency` 为空时保持原有语义。这样可以保留已经完成的余额与账单，避免迁移时将旧额度重复放大或缩小。
- 充值记录对新 CNY 订单直接显示 `amount`，历史空币种订单继续使用旧的 quota 到本地货币换算。
- `USDExchangeRate=7` 仍作为历史 quota 存储的兼容参数和用户余额显示参数使用。充值表单、支付确认和支付金额接口不再使用它把输入金额乘 7。

## 已验证

- `go test ./controller -run 'Test(CNYFaceValueTopUp|TopUpQuota|RequestAmount)' -count=1`
- `go test ./model -run 'TestRechargeEpay(CNYFaceValue|CreditsQuotaExactlyOnce|KeepsRedis|UpdatesPaymentMethod|Rejects|EnforcesFinal)' -count=1`
- `pnpm exec vitest run src/features/wallet/__tests__/copy.test.tsx src/features/wallet/__tests__/subscription-orders-and-plans.test.tsx`
- 钱包前端回归包含 CNY 面值断言。`currency_baseline=true` 时，输入 5 的摘要与确认按钮显示 `¥5.00`，不会出现 `¥35`。
- `pnpm exec rsbuild build`
- 运行数据库 `PRAGMA integrity_check` 返回 `ok`
- 运行数据库 `Price=1`，`USDExchangeRate=7`
- 本地 `http://127.0.0.1:3310/api/status` 已返回 `price=1`、`quota_display_type=CNY` 和 `usd_exchange_rate=7`
- 最新运行二进制 SHA-256 为 `903B22286356318B9362926995B7B94CD189F78842837C82457B92475AB4CC81`，3310 已重启并回读该基线。

## 数据保护

在修改运行数据库前已生成快照：

`C:\srv\realyu-newapi-preview-1218\preview.db.before-cny-face-value-20261219.bak`

旧的已支付订单仍按原订单语义保留。此前支付回调指向旧的 [RealYu API](https://api.realyu.fun) 运行实例，旧订单不能当作新的 CNY 面值订单重复解释。公网回调切换完成前，真实支付回调仍需单独验收。

## 放行边界

本基线允许在本地 3310 做 5 元人民币的支付金额验收。生产切换仍需确认公网回调指向当前 [New API](https://github.com/QuantumNous/new-api) 实例，并完成一次真实回调和重复回调幂等测试。

## 2026-12-19 全部可见账单币种复核

- 用量列表、请求详情、任务详情和模型费率详情统一调用配置的 billing currency formatter。当前 `quota_display_type=CNY` 时，历史 quota 会以人民币显示，模型费率和消费总额不再显示美元。
- 用量前端定向测试 16 个文件、347 个用例通过。钱包定向测试 2 个文件、10 个用例通过。变更文件 oxlint 通过。
- 3310 已停止旧进程并由最新嵌入前端的二进制接管。当前二进制 SHA-256 为 `0A71B294812CE8C8C4F26F380E7E9E647FD96B5D1220A91AFFFA6436FDC8B218`。实际 HTTP 回读 CSS `index.578d2e3ca3.css`、主脚本 `index.e079defc68.js`，与当前构建一致，旧合规阻断文案不在钱包脚本中。
- `/api/status` 回读 `price=1`、`quota_display_type=CNY`、`usd_exchange_rate=7`。`7` 只保留历史 quota 存储兼容，不参与新充值面值或页面支付金额。

## 2026-12-19 DC9 消费人民币参考系校正

- DC9 的客户可见消费、用量日志、团队用量、工作台汇总、运营概况和调用记录都以人民币为基线。历史 `quota` 只是数据库存储刻度，消费金额应按 `quota / quotaPerUnit` 解释，不得再乘 `USDExchangeRate=7`。
- 旧工作台示例 `¥94,617.64` 已按 DC9 口径校正为约 `¥13,516.81`（`94,617.64 / 7`，按界面精度显示）。同一规则已覆盖工作台实际消费与趋势、模型和用户图表、调用详情、团队用量、管理员运营图表及日志费率展示。
- 充值面值是独立语义。输入 `5` 仍然提交并显示 `¥5.00`，不会因为历史 quota 兼容参数变成 `¥35`。旧的空币种订单继续保留原始金额和状态，不进行追溯重解释。
- 本轮保留 `USDExchangeRate=7` 供历史余额和套餐额度兼容读取，余额与套餐可用额度没有在本轮批量重算。消费显示已完成 DC9 人民币校正，存量余额全面重基准仍是独立迁移事项。
- 验证结果。相关前端全量定向套件 38 个文件、608 个用例通过，核心回归 6 个文件、79 个用例通过，`pnpm exec rsbuild build` 通过。`tsc -b` 未执行成功，因为当前工作区没有可用的 `tsc` 命令。`flow-charts.tsx` 保留一个与本轮无关的既有 oxlint `react(set-state-in-effect)` 错误。
- 3310 已由新二进制接管，二进制 SHA-256 为 `36B947A33CC694BEA462C2418FD50393F88045F5BCFBB9317DDA8501D48106BC`。`/api/status` 回读 `price=1`、`quota_display_type=CNY`、`usd_exchange_rate=7`，钱包懒加载脚本已包含 `currency_baseline` 且不含旧合规阻断文案。刷新 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) 后读取最新构建。
- 本记录只证明本地 [New API](https://github.com/QuantumNous/new-api) 预览口径已校正，不代表已经完成生产或 DC9 切换，也不代表真实 [ZPay](https://zpayz.cn) 回调已在公网闭环。
