# RealYu Sub2API -> NewAPI 全量业务数据库零感知迁移方案与演练手册

> **2026-12-19 DC9 事实门禁**
>
> 本手册的真实数据源固定为 DC9 上只读导出的 [Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL `realyu_production`。当前冻结导出目录为 [`C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/)，dump SHA-256 为 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`。此前 synthetic rehearsal、旧 Windows SQLite 和旧 3310 数据库只能作为代码测试证据。
>
> 隔离目标已经完成 493 个可登录用户、667 把 Key、7 个团队、46 个 active/disabled 成员、82 条返利账本、112 条充值订单、15 条订阅订单、363 个兑换码、690 条历史登录别名和 105 个供应商渠道的导入与回读。3310 已切换至 [`C:/srv/realyu-newapi-preview-1218/preview.db`](C:/srv/realyu-newapi-preview-1218/preview.db) 的副本。三类 DC9 源 Key 的 `/v1/models` 均返回 200 和 73 个公开模型。
>
> 这不是生产放行。`usage_logs`、`usage_billing_dedup`、`realyu_usage_attribution`、资金请求、公告已读、订单源状态、365 个 settings 中未映射的公开开关、账号级并发/冷却/`rate_multiplier`、真实扣款、真实支付和长媒体任务仍是门禁。最终切换必须从同一冻结窗口的单事务 dump 重建，并保留未迁移对象的审计或兼容读取边界。

## 1. 目标与零影响约束

本方案与配套幂等 ETL 工具 `lab/migrate_sub2api_db.py` 用于把现网 [Sub2API](https://github.com/Wei-Shaw/sub2api)（PostgreSQL）迁移到 [New API](https://github.com/QuantumNous/new-api)（支持 SQLite、PostgreSQL 16.2、MySQL 8.4）。下面的指标是放行目标，必须在本次完整源快照和候选环境中重新证明。

1. **现网零写入 / 零中断快照演练**：生产库快照采用只读 `REPEATABLE READ READ ONLY` 事务与 `pg_dump --no-owner --no-privileges` 离线落盘至仓库外隔离目录，不改动生产任何一行数据、不重启任何容器、不触碰 Nginx/DNS。
2. **客户端 API Key 100% 原样保留（零感知）**：
   - 存量全部 `sk-...` 调用密钥原值、额度、有效期、IP 白名单、模型限制、分组及历史累计消耗 100% 保留，下游 Codex / Claude Code / Antigravity / OpenClaw / API 客户端无需改任何一行配置或更换密钥。
   - 个人工作台密钥自动绑定至 `workspace_personal_keys`，用户进入 `我的工作台 -> 一键配置` 直接复用既有个人 Key，绝不重复签发新 Key。
   - 团队成员密钥自动映射至 `workspace_members`（`tokens.user_id = team.owner_user_id`、`tokens.workspace_user_id = member.user_id`），无缝衔接三级分账（`team_subscription -> personal_subscription -> personal_wallet`）。
3. **原账号、原密码、原权限直接登录**：
   - 完整兼容 Sub2API 存量 `$argon2id$`（`$argon2id$v=19$m=19456,t=2,p=1$...` 及有界外部参数）与 `$2a$/$2b$/$2y$` bcrypt 密码哈希，历史 6~7 位短密码及长密码均原样直接校验通过。
   - 登录框同时支持 **原登录用户名（`realyu_legacy_identities.login_name` / `username`）** 与 **绑定邮箱（`email`，大小写不敏感）** 直接登录。
   - 角色权限精确映射：Sub2API `admin` -> NewAPI `RoleRootUser (100)`（完整系统设置、支付网关与渠道管理权限）；`operator` -> `RoleAdminUser (10)`；`user` -> `RoleCommonUser (1)`。

---

## 2. Go 核心兼容性加固清单

为消除 [Sub2API](https://github.com/Wei-Shaw/sub2api) 与 [New API](https://github.com/QuantumNous/new-api) 在底层字段宽度与鉴权解析上的差异，Go 侧已加入以下向后兼容补丁。三种数据库的正式演练仍属于上线门槛。

| 模块文件 | 潜在风险点（Sub2API 存量特征） | 兼容加固实现 |
| --- | --- | --- |
| `model/token.go` | Sub2API 密钥剥离前缀后长度为 64~68 字符（标准 NewAPI 早期表可能为 `char(48)`），在 MySQL 严格模式或 PostgreSQL 下会导致截断或写入失败 | `Token.Key` 定义为 `varchar(128);uniqueIndex`，并新增 `EnsureTokenKeyColumnWidth(db)` 自动扩列与 PostgreSQL `bpchar` 尾部空格清理 |
| `middleware/auth.go` | NewAPI 原 `TokenAuth` / `TokenAuthReadOnly` 在 `TrimPrefix("sk-")` 后直接 `strings.Split(key, "-")[0]` 解析管理员渠道亲和后缀；而 Sub2API 历史存量包含 45 把主体内含 `-` 的密钥及无前缀历史密钥 | 新增 `validateTokenWithHyphenCompat` 与 `lookupTokenReadOnlyWithHyphenCompat`：含 `-` 时**优先整串精确匹配**完整令牌，仅当整串不存在时才回退解析 `-<channelId>` 渠道固定后缀 |
| `model/user.go` | Sub2API 存量 `login_name` 最长 39 字符、昵称 `username` 最长 48 字符、`email` 最长 53 字符，且存在大小写区分账号对；原 `User` 结构体 `validate:"max=20"` / `max=50` 会在资料更新时拦截 | 放宽 `UserNameMaxLength = 64`、`DisplayName max=100`、`Email max=255`；`ValidateAndFill()` 优先精确大小写匹配 `username`，未命中且含 `@` 时自动回退 `FillUserByEmail()` |
| `common/crypto.go` | Sub2API 混合存在 `$argon2id$`、`bcrypt` 以及 `!` 前缀锁定占位哈希（如合成技术账号或已注销锁定号） | `ValidatePasswordAndHash` 快速拒绝空串与 `!` 锁定前缀，原生支持 `m=19456,t=2,p=1` Argon2id、有界通用 Argon2id（上限 256 MiB）及 `$2a$/$2b$/$2y$` bcrypt |

---

## 3. 核心表与字段映射规范（Schema Mapping）

| Sub2API 源表 / 视图 | NewAPI 目标表 | 关键字段与业务语义转换规则 |
| --- | --- | --- |
| `settings` + `announcements` + `channel_model_pricing` | `options` | `QuotaPerUnit=500000`；汇率 `USDExchangeRate=7`、`Price=7`、`general_setting.quota_display_type=CNY`；`GroupRatio`（`default=0.125`、`core=0.1`、`picture=0.14`、`iplk=0.2` 及 `g_<id>`）；按源快照回读全部 active 公告转入 `console_setting.announcements`；演练默认清空支付网关密钥防误回调 |
| `users` + `realyu_legacy_identities` + `user_affiliates` + `auth_identities` | `users` (+ `two_fas`) | 剔除 `realyu_native_teams` 中的合成技术计费主体；保留真实用户原 `id`；`login_name` 写入 `username`，原 `users.username` 写入 `display_name`；独立保留不可变 `pricing_site` 与 `registration_site`；剔除合成占位邮箱；`quota = round(balance * 500000)`；保留原 `aff_code`、`inviter_id` 及折算为 quota 的 `aff_quota`/`aff_frozen_quota`/`aff_history` |
| `subscription_plans` + `realyu_managed_plans` | `subscription_plans` | 完整迁移 39 个个人/团队套餐（98/198/398/698/1398/2598 及 3~30 人团队档位、IPLK 套餐），保留 `funding_scope`、`seat_limit`、`total_amount`、`weekly_amount`、`currency=CNY`；补充 `#1000` 禁用态管理员手动授权计划承载 `workspace_admin` 订阅 |
| `realyu_subscription_projection` + `user_subscriptions` | `user_subscriptions` | 保留原 `id`；将 Sub2API 挂在合成团队账号下的订阅直接归位至真实队长 `user_id = owner_user_id` + `team_id`；精确保留 `amount_total`、`amount_used`、`weekly_amount`、`weekly_used`、`weekly_reset_at`、`start_time`、`end_time`、`allow_wallet_overflow` |
| `realyu_teams` + `realyu_team_members` + `realyu_member_native_usage` + `realyu_team_invites` | `workspace_teams`、`workspace_members`、`workspace_invites` | 保留团队 `id`、`owner_user_id`、`name`、`seat_limit`；迁移全部 46 名在队成员及其 `token_id`、周限额（`weekly_cap_unlimited -> -1`）与当前周已用额度；迁移有效团队邀请码 SHA-256 `hash`（支持可选 AES-256-GCM 跨库重加密明文展示） |
| `api_keys` + `realyu_key_scopes` + `realyu_personal_access` | `tokens`、`workspace_personal_keys` | 保留全部 666 把密钥原 `id` 与原串（剥离前导 `sk-` 存入 `tokens.key`）；在队非队长成员密钥按 NewAPI 分账契约设为 `status=1, unlimited_quota=false` 以支持周限额耗尽/停用时自动回退个人订阅与个人钱包；个人默认 Key 绑定 `workspace_personal_keys` |
| `payment_orders` + `realyu_purchase_snapshots` | `top_ups`、`subscription_orders` | 111 笔余额充值订单迁入 `top_ups`，15 笔套餐购买订单迁入 `subscription_orders`，完整保留 `trade_no`、实付人民币金额、支付方式与完成时间 |
| `user_affiliate_ledger` + `user_affiliates` + `payment_orders` | `affiliate_ledgers`、`users.aff_*`、`options` | 逐笔保留旧返利账本、订单归因、返利率、冻结额度和历史累计额度。迁移前必须从源 `settings` 导出 `affiliate_enabled`、`affiliate_rebate_rate`、`affiliate_rebate_freeze_hours`，缺任一项即阻断正式写入 |
| `redeem_codes` | `redemptions` | 361 条历史兑换码全量迁入 `redemptions`，保留原码、面额 `round(value * 500000)`、使用状态与核销用户 `used_user_id` |

---

## 4. 历史演练记录（不可替代本次放行）

以下数字来自旧的脱敏演练记录，当前候选没有完整生产迁移快照。本次上线必须重新执行只读快照、ETL、逐笔返利对账、真实账单和团队请求回读，旧数字不能作为放行证据。

| 对账维度 | Sub2API 源快照 | NewAPI 迁移目标库（SQLite & PG 16.2） | 核对结论 |
| --- | --- | --- | --- |
| 真实用户总数（含软删除历史归档） | `492`（源表 `499` - 合成团队主体 `7`） | `492` | **100% 一致** |
| 活跃未删除真实用户数 | `188` | `188` | **100% 一致** |
| 活跃用户钱包余额总计（USD） | `$2,800.74730744` | `$2,800.747318`（总差值 `$0.00001056 < $0.0001`） | **精确吻合** |
| API Keys / Tokens 总数 | `666` | `666` | **100% 一致** |
| 未删除客户端有效 Key 原值逐字比对 | `280` | `280`（`0` 差异，100% 原串匹配） | **100% 零差异** |
| 个人工作台默认 Key 绑定数 | `186` | `186` | **100% 绑定** |
| 套餐定义数（`subscription_plans`） | `39`（+`1` 管理员授权模板） | `40` | **100% 覆盖** |
| 历史与当前订阅实例总数 | `29`（当前有效期内 `active`：`10`） | `29`（当前有效期内 `active`：`10`，剩余总额 `1,370,484,585` / 剩余周额 `117,166,393`） | **分毫不差（剩余总额/周额 0 误差）** |
| 团队（`workspace_teams`）与在队成员数 | `7` 个团队 / `46` 名在队成员 | `7` 个团队 / `46` 名在队成员（周限额/已用 100% 一致） | **100% 一致** |
| 历史订单（充值 + 订阅）与兑换码 | `111` 充值 + `15` 订阅 / `361` 兑换码 | `111` `top_ups` + `15` `subscription_orders` / `361` `redemptions` | **100% 一致** |
| PostgreSQL 16.2 自增序列水位 | `users_max=515` / `tokens_max=673` | `nextval=516` / `nextval=674` | **无主键碰撞风险** |
| 上游渠道与视频任务插件 | `114` 源账号 | `105` 转换渠道（`64` 启用 + `41` 热备）+ `realyu-video` 插件 | **2x 幂等同步通过** |
| 原串 Key 实测推理与三级分账归属 | 存量个人 Key + 团队成员 Key（未修改原串） | `/v1/models` (`73` 模型) `200`；`max_tokens=16` 推理 `200`；`team_subscription` -> `personal_wallet` 自动回退归属精确落库 | **端到端实测通过** |

### 4.1 当前工作树复跑记录

当前代码的 synthetic 复跑报告在 [`current-db-rehearsal-rerun.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-rerun.json)。本轮两次 apply 计数一致，`reconciliation.all_passed=true`，逐项覆盖 `pricing_site`、`registration_site`、用户兼容字段、允许分组、平台额度、钱包、Key、订阅、团队、订单和 AffiliateLedger。该报告不含密钥、密码或供应商 payload，也不替代完整源库冻结快照。

当前本地最新版在 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/)。普通、团队 owner 和团队 member Key 的模型列表、文本、Responses、图片、视频、任务和音频脱敏冒烟在 [`current-backend-five-capability-smoke.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-backend-five-capability-smoke.json)。当前预览库只有普通 Key 和团队 owner Key，成员隔离由 controller 定向测试覆盖。普通 Key 的额度拒绝符合 synthetic 账户状态，owner 的上游失败符合 synthetic endpoint 不可达状态。它们用于验证认证、路由和错误脱敏，不能作为真实账单放行。

### 4.2 现阶段硬门禁

- 源快照存在非空 `user_platform_quotas` 时，必须实现日、周、月准入、窗口重置和 usage flusher，再进行切流。
- 源站图片批处理依赖 `frozen_balance` 时，必须实现 balance 与 frozen_balance 的原子 hold、capture、release，再进行切流。
- 源快照出现组级 RPM override、允许分组 canonical collision、真实视频价卡或 usage 明细缺失时，迁移必须 fail closed。

---

## 5. 正式割接（Cutover）与回滚检查清单

### 5.1 割接前准备（不停服预热）

1. 初始化目标 NewAPI 生产 PostgreSQL 数据库（启动一次新版本 NewAPI 完成 GORM `AutoMigrate`）。
2. 执行 `lab/sync_sub2api_upstreams.py --apply-newapi` 预置全部 105 条上游渠道、模型定价表达式、分组倍率与 `realyu-video` 插件。
3. 执行一次预迁移演练并核对 `--verify` 全绿。

### 5.2 短暂维护窗口正式割接步骤（预计 < 2 分钟）

1. **入口冻结**：在网关/Nginx 层暂停旧 Sub2API 写入流量（或短暂切维护态 60 秒），确保无飞行中的扣费事务。
2. **抓取最终一致性只读快照**：导出最终时刻 Sub2API JSON 快照至服务器受控目录。
3. **执行正式幂等迁移（保留支付配置）**：
   ```powershell
   python lab/migrate_sub2api_db.py `
     --snapshot-json /path/to/final_sub2api_snapshot.json `
     --postgres-dsn "$env:NEWAPI_PROD_PG_DSN" `
     --sub2api-totp-key "$env:SUB2API_TOTP_HEX_KEY" `
     --crypto-secret "$env:NEWAPI_CRYPTO_SECRET" `
     --preserve-payment-gateways `
     --verify
   ```
4. **冒烟核验（切流前）**：
   - 确认命令退出码为 `0` 且 `reconciliation.all_passed == true`。
   - 直连新实例内网端口校验：`GET /api/status`、`GET /api/pricing`、已有 `sk-...` 密钥 `GET /v1/models` 与 `POST /v1/chat/completions`（`max_tokens=16`）返回 `200`。
   - 在后台检查原生支付网关（Epay / 微信支付回调地址）、商户配置和付款方式。迁移不增加额外合规开关。
5. **流量切换**：将 Nginx 上游指向新 NewAPI 实例，观察日志与监控大盘。

### 5.3 瞬时回滚预案

- 由于迁移全程对原 Sub2API PostgreSQL 数据库 **100% 只读零修改**，若切流后初期发现任何异常，仅需在 Nginx 将上游指回原 Sub2API 实例即可秒级回滚（若期间产生少量新充值/消费，按时间戳增量对账补录）。

## 2026-12-19 权威回放更新

本 runbook 前面的历史演练数字不替代最新结果。当前正式演练已经使用 `--authoritative-replace --verify` 在保留 105 条渠道和 944 条能力记录的 DC9 目标上完成。3310 已绑定 `preview.db`，直接历史表和 383,991 条快照兼容行均已写入。完整记录见 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。权威替换会保留原生倍率和缓存选项，避免价卡在重放后变空。真实上游、真实账单、长媒体恢复和支付仍是切换门禁。
