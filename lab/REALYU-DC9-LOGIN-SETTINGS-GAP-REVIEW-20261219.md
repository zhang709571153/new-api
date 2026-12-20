# DC9 登录兼容与公开设置缺口复核

日期为 2026-12-19。本报告以 DC9 上的 [Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL 只读快照为事实源，目标是保证切换到 [New API](https://github.com/QuantumNous/new-api) 后原账号、登录入口和公开开关的语义保持一致。

## 结论

1. 源 `users.username` 存在 12 组重复值，共 24 行。ETL 为满足 [New API](https://github.com/QuantumNous/new-api) 的唯一约束会给部分目标用户名加 `_用户ID` 后缀。只保留后缀会破坏原用户名登录，因此已加入 `legacy_login_aliases` 兼容表和按密码择一的登录回退。
2. 旧站登录会话不能直接复用。源快照没有可验证的同构 New API `user_sessions` 刷新哈希，且会话签名依赖不同的 session secret。密码、API Key、团队关系可无感保留，网页登录 cookie 需要重新建立。切换公告需说明这一点，不能声称浏览器会话零中断。
3. 源 settings 共 365 个键，当前主 ETL 已映射 42 个核心 options。公开注册、支付显示方式、订阅开关、模型广场和最小充值等仍需显式映射或在目标增加兼容读取。SMTP、通知 delivery 和 OAuth secret 不应复制。

## 已实现的登录兼容

- 新表为 `legacy_login_aliases(alias, user_id, source)`，每个源 `username` 和 `realyu_legacy_identities.login_name` 都保留一份关系。
- 登录时先收集目标用户名和历史 alias 的候选，再验证密码和用户状态。两个候选都匹配时 fail closed，避免重复用户名把用户带入错误账户。
- 硬删除用户会清理 alias。软删除保留历史审计关系，但状态检查禁止登录。
- ETL 测试新增重复源用户名、legacy login alias 和歧义密码拒绝场景。Python 迁移子套件为 11/11。

## DC9 公开设置清单

| 源设置 | 当前事实 | 目标处理 | 级别 |
| --- | --- | --- | --- |
| `registration_enabled` | true | 映射到 `RegisterEnabled` | P0 |
| `realyu_username_registration_enabled` | true | 映射到 `PasswordRegisterEnabled` | P0 |
| `email_verify_enabled` | true | 映射到 `EmailVerificationEnabled` | P0 |
| `site_name` / `site_logo` | 已有值 | 映射到 `SystemName` / `Logo` | 已完成 |
| `frontend_url` | 现网公开入口 | 映射到 `ServerAddress`，切换时按目标入口复核 | P0 |
| `payment_enabled` | true | 目标需要独立 payment gate，不能只保留在 options | P0 |
| `ENABLED_PAYMENT_TYPES` | 仅启用 wxpay | 将 `PayMethods` 过滤到微信，并保留源 provider 标记 | P0 |
| `payment_visible_method_wxpay_enabled` | true | 与支付 gate 一起驱动钱包页面显示 | P0 |
| `payment_visible_method_alipay_enabled` | false | 不显示支付宝 | P0 |
| `MIN_RECHARGE_AMOUNT` | 5 | 映射到 `MinTopUp` | P0 |
| `subscription_enabled` | true | 目标需增加订阅可见性 gate或复用等价 native setting | P1 |
| `purchase_subscription_enabled` | false | 目标需阻止购买入口，历史订单读取不受影响 | P1 |
| `model_plaza_enabled` | true | 目标需映射模型广场可见性 | P1 |
| `model_plaza_require_auth` | false | 目标需映射模型广场访客策略 | P1 |
| `model_plaza_description` | 空 | 迁移到模型广场描述字段 | P1 |
| `plugin_management_enabled` | false | 目标需映射插件管理入口开关 | P1 |

## 会话与上线口径

- `user_sessions` 是 [New API](https://github.com/QuantumNous/new-api) 的本地刷新会话模型，源站旧 cookie 不具备可直接导入的 token hash 和 session version 语义。当前目标库的会话表只包含新启动后创建的会话。
- API Key 和密码哈希属于可迁移身份凭据，已经按 DC9 快照导入。用户首次访问切换后的网页时可能需要重新登录，登录后 API Key 客户端不需要改配置。
- 不应把“原账号无感”解释成保留旧浏览器 cookie。放行清单需要分别记录 `password/key continuity` 和 `browser session continuity`。

## 放行要求

- 先把 `legacy_login_aliases` 重新应用到最终冻结目标，并对 12 组重复用户名做计数回读。报告不得打印用户名原文。
- 公开 settings 逐项写入兼容映射并调用 `/api/status`、注册、钱包、订阅和模型广场接口核对用户可见结果。
- 在真实切换公告中明确一次性网页重新登录边界。OAuth 仍按用户决定延期。
