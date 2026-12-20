# DC9 权威冻结回放与 3310 回读报告

更新时间为 2026-12-19。本报告以 DC9 上 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的冻结 PostgreSQL 快照为唯一数据源，目标运行时为当前 [New API](https://github.com/QuantumNous/new-api) 预览实例。没有读取 live DC9，也没有建立实时同步。

## 结论

DC9 导出的业务字段已经完成一次权威替换回放。目标库先保留已经核验过的供应商渠道和能力记录，再清理用户、Key、团队、钱包、订单、订阅、返利及历史表，最后写入冻结快照。`reconciliation.all_passed=true`，3310 已绑定到这份回放后的 `preview.db`。

本轮还修正了一个会让价卡变空的迁移缺陷。权威替换曾经清空了原生 New API 的 `ModelRatio`、缓存、图片和音频倍率选项。迁移器现在在替换前保留这些原生运行选项，再写入 DC9 源价卡和计费表达式。当前 `/api/pricing` 与 `/v1/models` 均返回 73 个模型。

## 输入与目标

| 项目 | 值 |
|---|---|
| DC9 dump | [`realyu_production.dump`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump) |
| dump SHA-256 | `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60` |
| 业务快照 | [`sub2api_snapshot.json`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/sub2api_snapshot.json) |
| 业务快照 SHA-256 | `45d5f91e417da660085c026c780a3381bcca7800c41ee257207928b8779cbf62` |
| 历史导出 | [`history-20261219`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/history-20261219) |
| 3310 数据库 | [`preview.db`](C:/srv/realyu-newapi-preview-1218/preview.db) |
| 3310 入口 | [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) |
| 当前 exe SHA-256 | `0622F0F66376E34C1628CEEA4CC8A0FB17B0831B6A9CC512330D44A0C52ECDF8C` |

实际文件哈希以部署目录的 `Get-FileHash` 输出为准。旧库已经备份到带 `before-authoritative-history` 和 `before-version` 后缀的文件，误启动生成的空 `one-api.db` 已删除。

## 运行时表回读

| 领域 | 行数 | 结果 |
|---|---:|---|
| 可登录用户 | 493 | 与源真实用户数一致。7 个团队技术分账主体映射到 owner，不进入登录用户 |
| 未删除活跃用户 | 189 | 与源一致 |
| 已注销用户 | 304 | 保留在 `users.deleted_at`，管理端可通过 Deleted 状态筛选 |
| API Key | 667 | 数量一致，活动 Key 原串对账通过 |
| 供应商渠道 | 105 | 保留既有 DC9 拓扑，67 个启用、38 个待命 |
| 能力记录 | 944 | 渠道模型能力未因历史替换丢失 |
| 用量日志 | 350,597 | 已写入 `logs` |
| 用量聚合 | 15,905 | 已写入 `quota_data` |
| 团队用量归因 | 143,969 | 已写入 `workspace_usage_attributions` |
| 扣费幂等 | 350,679 | 已写入 `realyu_usage_billing_dedup` |
| 资金请求 | 23,765 | 已写入 `realyu_funding_requests` |
| 旧个人用量 | 6,713 | 已写入只读兼容表 |
| 旧团队用量 | 24,520 | 已写入只读兼容表 |
| 旧团队孤儿行 | 4 | 已保留，未伪造成员 |
| 旧用量明细 | 31,291 | 已写入只读兼容表 |
| 已注销 actor 用量 | 58 | 已写入只读兼容表 |
| 支付审计 | 485 | 已写入 `realyu_payment_audit_logs` |
| 管理审计 | 17,835 | 已写入 `realyu_history_audit_logs` |
| 模型可用性小时桶 | 7,455 | 已从冻结消费日志确定性聚合到 `perf_metrics` |
| 返利账本 | 82 | 逐笔对账通过 |
| 充值订单 | 112 | 与源充值订单数量一致 |
| 订阅订单 | 15 | 与源订阅订单数量一致 |
| 兑换码 | 363 | 与源数量一致 |
| 不可变快照兼容行 | 384,814 | 绑定同一 snapshot SHA-256 |

## 快照兼容层

为了避免把暂时没有 New API 运行时等价物的字段静默丢掉，`realyu_dc9_history_rows` 保存了非敏感业务快照的逐行 envelope。当前覆盖以下源对象和原始行数。

- `settings` 365
- `users` 500
- `api_keys` 667
- `auth_identities` 16。OAuth 不启用，绑定只做受控存档
- `groups` 178
- `accounts` 114
- `account_groups` 2,957
- `channels` 10
- `channel_groups` 28
- `channel_model_pricing` 135
- `channel_pricing_intervals` 171
- `announcements` 8
- `announcement_reads` 521
- `user_allowed_groups` 314
- `user_platform_quotas` 0
- `user_affiliates` 259
- `user_affiliate_ledger` 82
- `subscription_plans` 39
- `user_subscriptions` 29
- `payment_orders` 127
- `redeem_codes` 363
- `realyu_teams` 7
- `realyu_native_teams` 7
- `realyu_team_members` 61
- `realyu_team_invites` 6
- `realyu_key_scopes` 395
- `realyu_legacy_keys` 109
- `realyu_legacy_identities` 276
- `realyu_personal_access` 269
- `realyu_subscription_projection` 25
- `realyu_managed_plans` 39
- `realyu_purchase_snapshots` 15
- `realyu_native_order_groups` 10
- `realyu_member_native_usage` 94

`meta` 只用于快照元数据，没有重复写入 envelope。`usage_by_actor_key_scope` 和 `usage_by_api_key` 是聚合摘要，详细用量已经由历史表承载，所以没有重复写入。密码、密码哈希、TOTP 密钥、上游凭据、支付二维码和 provider secret 等敏感字段只保存存在性与 SHA-256，不进入目标运行表。

## 对账结果

以下项目均为 `true`。

- 用户总数、活跃用户数、注册站点和价卡站点
- 用户兼容字段、允许分组和平台额度
- 钱包总额，量化误差为 `0.00001166 USD`，低于 `0.0001 USD`
- Key 总数、活动 Key 原串和状态
- 活跃订阅、剩余额度和周额度
- 团队数、成员限额和当前用量
- 订单与兑换码
- 用户返利余额、返利政策和 82 笔返利账本
- 690 条旧登录别名

对账证据为 [`dc9-history-authoritative-preview-3310-report-20261219.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-history-authoritative-preview-3310-report-20261219.json)。

## 3310 只读回读

- `/api/status` 返回 `dc9-rebased-20261219`、站点名 `RealYu API` 和 DC9 站点地址
- `/api/pricing` 返回 73 个模型
- 管理 Key 的 `/v1/models` 返回 73 个模型
- 公共模型和价卡响应扫描不到供应商域名、Key 前缀、Authorization、credential 或 secret 字样
- 页面返回的是最新嵌入式前端构建，价卡、媒体分类、品牌图标和团队成员展示改动已经进入新 exe

## 仍然不能标成“直接运行等价”的字段

这部分已经全量保存，运行时仍需后续适配。

1. `announcement_reads` 521 条目前是不可变存档，公告 UI 的已读状态还没有独立运行表。
2. 15 条 removed team member 和 1 条关闭或过期邀请已经进入快照 envelope，当前成员和邀请列表只展示可运行关系。
3. `provider_snapshot`、支付回调原文和敏感上游字段没有写入运行库，只保留脱敏审计信息。
4. DC9 当前 `user_platform_quotas` 为 0，不能从空集推导日、周、月额度运行时已经实现。冻结窗口出现非空行时必须阻断切换。
5. `frozen_balance` 当前汇总为 0，但 457 条 reserved funding request 的 hold、capture、release 运行时恢复仍需真实测试。
6. 账号并发、等待队列、短冷却、非 1.0 `rate_multiplier` 与毛利保护还没有完成真实上游和真实账单闭环。
7. 普通 Key、团队 owner Key、团队 member Key 的五类真实付费请求、长媒体任务和真实 ZPay 小额支付尚未执行。支付页面继续保持 fail-closed。
8. OAuth 按要求延期，不影响当前主线。

## 当前放行判断

数据字段层面的 DC9 权威回放已通过，3310 运行库已经接入完整历史表和不可变兼容层。生产切换仍保持 **BLOCKED**，原因是运行时调度倍率、真实账单、长媒体恢复、成员 scope 隔离和支付实单还没有 `REAL_E2E` 证据。下一步可以在这份已完整回放的 3310 上继续做真实普通、owner、member Key 冒烟，避免再回到 synthetic 数据。

## 2026-12-19 重放修正

前一版 preview 在 `realyu_dc9_source_settings` 中错误保留了两个敏感设置的通用 `value`。迁移器已经改为按设置名识别 `smtp_password` 和 `notification_email_unsubscribe_secret`，目标只保留 `present` 与 SHA-256 指纹，不保留明文。旧 preview 已执行一次新的 `--authoritative-replace`，并通过敏感设置门禁和字段完整性复核。

修正后的目标仍为 384,814 条历史 envelope、365 条源设置、521 条公告已读记录、667 条 Key 状态、114 条账号状态、395 条 Key scope、269 条个人访问、127 条订单状态、61 条团队成员历史、6 条团队邀请历史、276 条旧身份历史和 25,050 条旧记录索引。`reconciliation.all_passed=true` 保持不变。

本轮还收紧了通用历史 envelope 的脱敏规则。商户号、支付 URL、二维码、退款请求人、退款原因、上游 provider snapshot 和源主机只进入 `_redacted_fields` 的存在性与哈希摘要。它们没有进入可被运行时或前端读取的明文字段。

## 2026-12-19 最新权威回放校正

迁移脚本随后补齐了 `realyu_subscription_projection` 的 25 条订阅投影字段。目标库已经用最新脚本再次执行 `--authoritative-replace --verify`，字段审计为 30/30 通过，`reconciliation.all_passed=true`。

目标回读的关键计数为 350,597 条 `logs`、15,905 条 `quota_data`、143,969 条团队归因、7,455 个 `perf_metrics` 小时桶、350,679 条扣费幂等、23,765 条资金请求、384,814 条不可变历史 envelope、28,768 条 typed source archive，以及 25 条订阅投影归档。`snapshot_envelope_exact`、`typed_source_archive_exact` 和 `sensitive_settings_redacted` 均为 `true`。

先前 PowerShell 输出中的中文乱码是终端显示层问题。已用冻结 dump 的 UTF-8 字节和 SQLite 字符码点抽查用户昵称、团队名称，源和目标一致。迁移器没有凭猜测改名，也没有静默改写登录名。

模型可用性不再只依赖服务启动后的运行样本。历史消费日志按模型、分组和小时确定性聚合进入原生 `perf_metrics`，因此工作台、运营概况和模型可用性读取同一条原生统计链路。90 分钟窗口没有对应历史请求时仍会正确显示空态。

## 2026-12-19 最终验收回读

最终权威回放使用同一份冻结快照和同一份历史 bundle，目标为 `C:\srv\realyu-newapi-preview-1218\preview.db`。本轮没有读取 live DC9，也没有增量同步。

- `verify_dc9_field_completeness.py` 30/30 通过
- Python 迁移、历史 bridge 和字段审计单元测试 21/21 通过
- `go test ./...` 全部通过
- 前端迁移相关 Vitest 7 个文件、250 个测试全部通过
- `pnpm --dir web build` 通过，随后重新编译并重启 3310
- `/api/status` 返回 `dc9-rebased-20261219`
- `/api/pricing` 返回 73 个模型

完整回执位于 [`dc9-history-authoritative-preview-3310-final-20261219.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-history-authoritative-preview-3310-final-20261219.json)。

随后执行的真实模型、图片、音频、视频和团队成员 Key 冒烟见 [`REALYU-DC9-REAL-E2E-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-REAL-E2E-SMOKE-20261219.md)。真实冒烟会在回放基线上产生少量受控日志和任务增量，不改变冻结快照证据。

## 运行时任务清理

authoritative replace 会清理 `tasks` 和 `system_tasks`，避免本地旧任务、媒体工件或上游残留污染冻结快照。最新回放后 `tasks=0`。3310 启动时会自动写入 3 条当前周期的成功系统调度记录，这些记录属于 New API 运行时状态，没有被视为 DC9 历史数据，也没有进入字段对账。
