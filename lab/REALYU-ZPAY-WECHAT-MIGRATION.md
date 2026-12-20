# [ZPay](https://zpayz.cn) 微信支付迁移记录

本文记录 [Sub2API](https://github.com/Wei-Shaw/sub2api) 到候选 [New API](https://github.com/QuantumNous/new-api) 的 [ZPay](https://zpayz.cn) 微信支付迁移。目标是保持 [RealYu API](https://api.realyu.fun) 用户的钱包、支付回调、余额入账和重复通知体验不变，同时避免把商户密钥或签名参数带入日志和响应。

## 旧实现与候选差异

旧站把 [ZPay](https://zpayz.cn) 作为 EasyPay 的 `compatibilityMode=zpay`。创建支付沿用 Epay 的 `submit.php` 页面，订单查询固定使用 `GET /api.php?act=order`，查询请求携带商户编号、密钥和本地订单号。成功通知在入账前再次查询上游，并严格比较商户编号、本地订单号、上游订单号、支付类型和金额。历史商户返回过 `wxpay2`，仅在精确的 `https://zpayz.cn` 起点归一化成 `wxpay`。

候选站点原先只调用通用 `go-epay` 的签名验证，成功通知直接进入余额入账。该路径没有 [ZPay](https://zpayz.cn) 的独立 GET 复核，也没有把回调金额和支付类型绑定到本地待支付订单。候选的订单入账函数本身已有数据库行锁、状态检查和重复通知幂等处理。

## 已实现

- `payment_setting.epay_compatibility_mode` 支持空值或 `easypay` 维持旧通用协议，`zpay` 开启 [ZPay](https://zpayz.cn) 兼容模式。
- [ZPay](https://zpayz.cn) 模式要求 MD5 商户密钥。选择 RSA 时在线充值保持关闭，避免产生不能查询的订单。
- 成功回调先执行一次无日志泄密的 `GET /api.php` 查询，要求 `code=1`、状态为已支付、商户编号和本地订单号完全相同、上游订单号和金额与回调完全一致、支付类型一致。
- 查询结果和回调结果再与本地待支付订单的金额和方法绑定。只要本地订单不存在、金额不一致或方法不一致，回调返回 `fail`，不会增加额度。
- 订阅和团队套餐的 Epay 通知与浏览器返回同样执行上游复核，并绑定本地订阅订单金额和方法。
- 回调仍复用候选已有的数据库行锁和状态校验，重复通知最多完成一次充值。
- `wxpay2` 和 `alipay9` 只在精确的 `https://zpayz.cn` 起点归一化。其他域名、端口和 HTTP 起点不套用别名规则。
- 钱包管理员设置页增加 [ZPay](https://zpayz.cn) 兼容模式选择。现有支付方法 JSON 仍使用 `wxpay`，无需修改用户侧选择。
- 购买参数、回调查询串和回调请求 URI 不再写入签名、密钥或完整查询参数。日志仅保留有限的订单和状态字段。

主要文件如下。

- `controller/zpay_wechat.go`
- `controller/zpay_wechat_test.go`
- `controller/topup.go`
- `controller/subscription_payment_epay.go`
- `controller/payment_webhook_availability.go`
- `setting/operation_setting/payment_setting.go`
- `web/src/features/system-settings/integrations/payment-settings-section.tsx`
- `web/src/features/system-settings/billing/section-registry.tsx`
- `web/src/features/system-settings/billing/index.tsx`
- `web/src/features/system-settings/types.ts`

## 测试

已运行并通过。

```text
go test ./controller -run 'Test(ZPay|QueryZPay|VerifyZPay|SanitizeEpay)' -count=1
go test ./controller -run '^$' -count=0
web/node_modules/.bin/vitest.exe run src/features/system-settings/integrations/__tests__/epay-sign-settings.test.tsx
```

覆盖项包括精确域名别名边界、金额精度和上限、GET 查询而非 POST、JSON 字符串包装响应、查询身份校验、已支付状态、回调金额不匹配、签名字段日志过滤，以及管理员设置页的现有签名配置回归。

## 上线前冒烟矩阵

以下项目需要在不把凭据写入日志的测试环境完成。当前没有现网商户凭据和可安全使用的支付测试账号，因此标记为 **NOT_RUN**，没有伪造通过。

| 场景 | 期望 | 状态 |
| --- | --- | --- |
| 管理员配置 [ZPay](https://zpayz.cn) 模式和微信支付方法 | 钱包显示在线充值和微信入口 | NOT_RUN |
| 创建 1 个最小金额微信订单 | 跳转或二维码可打开，订单保持 pending | NOT_RUN |
| 微信支付成功后 [ZPay](https://zpayz.cn) 回调 | 回调 GET 查询返回同订单、同金额，余额只入账一次 | NOT_RUN |
| 同一回调重放两次 | 第一次 success，第二次仍不重复加额 | NOT_RUN |
| 修改回调金额、订单号、支付类型或商户编号 | 返回 fail，不改变余额 | NOT_RUN |
| [ZPay](https://zpayz.cn) 查询超时、非 2xx、空响应或伪造 JSON | 返回 fail，不改变余额 | NOT_RUN |
| HTTP、错误端口或仿冒域名使用 `wxpay2` | 不进行别名归一化，订单不入账 | NOT_RUN |
| 普通 Epay 模式回归 | 既有支付方式仍按原协议工作 | NOT_RUN |
| 供应商字段脱敏 | 成功、失败、回调、钱包历史和下载响应不暴露上游凭据 | NOT_RUN |

上线前应保存一笔脱敏的端到端订单审计记录，包含本地订单号、结果状态、金额、回调次数和最终余额变化，不包含签名、密钥、完整支付 URL 或供应商内部标识。

## 回滚

将 `payment_setting.epay_compatibility_mode` 恢复为空值会回到通用 Epay 路径。若 [ZPay](https://zpayz.cn) 回调异常，应先停止钱包入口，再保留 pending 订单供人工核对，不能通过手工重复调用充值接口绕过订单状态和金额检查。

## 2026-12-19 本地 3310 配置与支付测试状态

本轮使用冻结的 New API 配置快照和本机私有支付配置完成了 `preview.db` 的原生字段写入。当前 3310 运行的构建为 `D59F3CCE4DA850982E92EBAF2205B4AD69BEF3637537F7FDA1EE5E5CC0586F1D`，数据库 `PRAGMA integrity_check` 为 `ok`。本节只记录是否存在和验证结果，不记录商户编号、密钥、签名或订单敏感参数。

已确认的本地结果如下。

- `PayAddress` 指向 [ZPay](https://zpayz.cn)，ZPay MD5 兼容模式已打开。
- `PayMethods` 含微信入口，最小充值金额为 5。
- `payment_setting.amount_options` 为 `[50, 100, 200, 500, 1000]`。
- 临时鉴权账号的 `GET /api/user/topup/info` 返回 `payment_ready=true`，支付方式为 `wxpay`。
- 临时鉴权账号调用创建支付接口返回 [ZPay](https://zpayz.cn) `/submit.php` 结算地址，未发生扣款。临时账号、令牌和订单已清理。
- 前端最新静态资源已替换 3310 旧构建，钱包页面不再读取自加的合规门控字段。旧的合规翻译仍存在于通用系统设置词条中，但不参与钱包显示或支付阻断。

当前仍不能宣布真实支付端到端通过。原因是当前 `CustomCallbackAddress` 和 `ServerAddress` 仍是 [RealYu API](https://api.realyu.fun)，该公网入口返回旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 服务，`/api/user/epay/notify` 没有当前 3310 的订单上下文。3310 的本地通知路由和 ZPay 查询校验已通过无参数拒绝测试，但公网回调尚未指向 3310。因此本地页面可以打开结算页，真实支付前必须先完成 DC9 切换或建立只用于验收的公网回调入口。

本地支付结果的放行条件是同一笔订单同时具备以下证据。

1. ZPay 成功通知抵达 3310 的 `/api/user/epay/notify`。
2. 3310 对 ZPay 订单做二次查询，金额、订单号、商户编号、支付方法全部匹配。
3. 余额只入账一次，重复通知保持幂等。
4. 钱包余额、订单记录和 usage 汇总在同一笔测试前后完成对账。
