# DC9 字段迁移历史态复核

更新时间为 2026-12-19。本文以 DC9 [Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL 只读快照为唯一事实源，复核当前隔离 [New API](https://github.com/QuantumNous/new-api) 目标库的逐域覆盖。旧 SQLite、synthetic rehearsal 和旧前端截图只作为差异参照。

## 结论

当前迁移已经覆盖身份资产、API Key、站点字段、钱包汇总、返利流水、订阅实例、团队主表、可用成员、订单数量和兑换码。迁移报告 v5 的核心对账项全部通过，目标库已经不再是两用户夹具。

完整字段迁移仍未完成，当前不能放行切换。影响放行的缺口集中在历史用量、幂等扣费、团队分账归因、在途资金请求、订单源状态和账号级调度语义。截图中能看到的历史使用记录、团队请求明细和真实账单，在当前目标库里仍然没有等价历史明细。

## 事实锚点

| 项目 | 事实 |
|---|---|
| DC9 dump | [`realyu_production.dump`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump) |
| dump SHA-256 | `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60` |
| 业务清单 | [`sub2api_snapshot.json`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/sub2api_snapshot.json) |
| 业务清单 SHA-256 | `45d5f91e417da660085c026c780a3381bcca7800c41ee257207928b8779cbf62` |
| 当前目标 | [`preview.db`](C:/srv/realyu-newapi-preview-1218/preview.db) |
| 迁移报告 | [`dc9-migration-report-v5.json`](C:/srv/realyu-dc9-preview-1219/dc9-migration-report-v5.json) |
| 证据标签 | `DC9_ISOLATED` |

当前目标是 DC9 隔离回放实例，不代表生产切换，也没有完成真实上游、真实支付或真实扣款验收。display_name 在 DC9 快照中为空，目标用登录名作为昵称回退并保留 username。这个决定符合当前源数据事实，但不能当作源昵称已迁移。

## 规模与已对账资产

| 领域 | DC9 快照 | 当前目标 | 结果 |
|---|---:|---:|---|
| users | 500，含 7 个团队技术计费主体 | 493 个登录用户 | 7 个技术主体有团队 owner 映射，不能当作普通用户丢失 |
| API Key | 667 | 667 tokens | 数量一致，活动 Key 原串校验通过 |
| registration_site | 281 条非空，5 个入口 | 281 条非空，5 个入口 | 精确一致 |
| pricing_site | 2 个站点 | 2 个站点 | 精确一致 |
| user affiliate | 259 | 写入 users 兼容字段 | 邀请人、累计和冻结字段已写入 |
| affiliate ledger | 82，accrue 41、transfer 41 | 82 | 逐笔对账通过 |
| subscription plans | 39 | 40 | 目标保留一个 New API 基线计划，源计划映射已记录 |
| user subscriptions | 29 | 29 | 数量和剩余额度对账通过 |
| payment_orders | 127 | top_ups 112 + subscription_orders 15 | 数量一致，源状态细节仍有损失 |
| redeem_codes | 363 | 363 | 数量一致 |
| teams | 7 | 7 | 主表数量一致，关闭状态未保留为独立字段 |
| active/disabled members | 46 | 46 | 当前成员数量一致 |
| removed members | 15 | 0 | 未进入运行目标，需归档 |
| team invites | 6 | 5 | 关闭团队邀请码被过滤，需归档原值 |
| channels | 114 条非删除账号转换为 105 渠道 | 105 | 9 条内部跳板合并，账号级运行字段尚未等价 |
| public models | — | 73 | 公开模型目录已生成，真实上游调用未验收 |
| announcements | 8 | 配置公告 8 | 正文被压缩到配置字段，完整正文放在扩展字段 |
| announcement_reads | 521 | 0 | 未迁移 |
| settings | 365 | 70 options，迁移脚本更新 61 项 | 公开开关仅部分有运行时映射 |

## 快照内部一致性风险

当前 DC9 证据目录中存在两套读取时点的用量摘要。manifest 记录时间为 2026-12-19T07:46:53Z，业务 JSON manifest 记录时间为 2026-12-19T07:48:06Z。`dc9-redacted-manifest.json` 统计 `usage_logs` 为 350,593 行，`actual_cost` 为 5,332.7511630794。业务 JSON 的 `usage_by_actor_key_scope` 汇总为 350,622 个请求，实际成本为 5,333.1036213654。目标迁移报告采用了业务 JSON 汇总，因此目标的已用额度与直接表计数之间存在 29 个请求和约 0.352458 的差异。

这不是金额舍入问题，属于源数据读取时点或过滤条件不一致。`user_platform_quotas` 也出现过 manifest 为 1、业务 JSON 和 v5 为 0 的差异。最终冻结必须从同一 `REPEATABLE READ READ ONLY` 事务生成 dump、逐表计数和聚合清单，不能把分时读取的 manifest、JSON 和目标对账拼在一起。
## P0 缺口

### 历史用量和扣费幂等

| 源对象 | DC9 行数 | 当前目标 | 风险 |
|---|---:|---|---|
| `usage_logs` | 350,593 | `logs` 为 0，仅写入 users/tokens 的已用额度汇总 | 管理员使用记录、模型维度账单、请求耗时、图片视频字段和真实成本无法回放 |
| `usage_billing_dedup` | 350,675 | 无等价表 | 重试或迟到回调缺少请求指纹，可能重复扣费 |
| `realyu_usage_attribution` | 143,978 | `workspace_usage_attributions` 为 0 | 团队 actor、payer、team 和 funding source 归因消失，成员分账与后台请求明细不等价 |
| `realyu_funding_requests` | 23,765，其中 settled 23,106、refunded 202、reserved 457 | 无等价表 | hold、capture、release 和团队额度预扣没有历史状态，457 条 reserved 不能直接清零 |

当前目标把 usage 聚合成本写入用户和 Key 的 `used_quota`，这能支持余额总额对账，不能替代上述明细和幂等表。截图中的全部调用记录、累计 Token 和请求明细在目标端无法重建。

### 账号级调度与倍率

DC9 共记录 149 条账号，非删除快照转换了 114 条。目标创建 105 个渠道，67 个启用，38 个待命。9 条内部视频跳板被展开或合并，属于已解释的拓扑转换。

源账号包含 `concurrency`、`rate_multiplier`、`rate_limited_at`、`rate_limit_reset_at`、`overload_until`、`temp_unschedulable_until` 和调度状态。源有 3 条非 1.0 账号倍率，目标渠道没有这些运行字段，也没有证明倍率参与真实成本计算。历史 usage 中已经出现非 1.0 账号的请求，因此这不是理论字段。

放行前必须完成以下三项

- 账号并发、冷却、限流窗口和等待队列进入目标运行时
- 账号倍率进入真实账单，并与源模型价卡、分组倍率分层核对
- 账号状态和 9 条跳板合并关系生成可回放映射，禁用账号不能被调度

### 团队分账和 Key scope

源 `realyu_key_scopes` 有 395 条，包含 actor、payer、team、access mode 和 managed 标记。当前目标没有等价 scope 表，主要依赖 `workspace_user_id` 和成员表推断。这个映射足以支持部分页面展示，不能证明 owner Key、member Key 和个人 Key 的资金归属完全一致。

源 `realyu_personal_access` 有 269 条，目标 `workspace_personal_keys` 有 187 条，当前没有逐行 exact reconciliation。默认 Key、Gemini Key 和管理托管标记需要逐行保留，避免一把 hybrid key 在图片、视频或任务插件上落到错误付款主体。

### 订单状态与幂等快照

127 笔订单的数量已经拆分为 112 笔充值和 15 笔订阅。源状态为 `COMPLETED`、`CANCELLED`、`EXPIRED`，目标将取消和过期都归并为 `expired`。源 `provider_snapshot` 有 125 条非空记录，目标订阅订单的 `provider_payload` 当前为空，目标也没有支付审计和源状态扩展表。

这会影响查单、重复回调、退款审计和订单归因。支付能力先保持关闭或隔离，直到源状态、provider snapshot、回调幂等和退款字段有兼容读取路径。真实 [ZPay](https://zpayz.cn) 测试应在此之后进行。

### 平台额度和冻结资金

`dc9-redacted-manifest.json` 在早先只读统计中记录 `user_platform_quotas=1`。随后业务 JSON、迁移报告和目标对账都记录为 0。这个冲突必须在最终冻结窗口以两次只读查询和同一事务 dump 重新确认。目标目前为 0，不能把一次空读数当成字段完成。

源 `frozen_balance` 汇总为 0，但 `realyu_funding_requests` 仍有 457 条 reserved。冻结余额空集不等于在途 hold 空集。hold、capture、release 的运行时和恢复策略仍是 P0。

## P1 用户可见历史态

### 公告

8 条公告已经转换到 New API 配置公告。长正文会被截断到配置字段的长度限制，完整正文写入扩展字段。`announcement_reads` 的 521 条已读记录没有迁移，139 个用户的已读状态会丢失。targeting、starts_at、ends_at 和 notify mode 也没有独立表结构，前端只能看到兼容后的通知。

### 团队历史

源有 15 条 removed member 关系。目标只写 active/disabled 46 条，成员退出历史和历史归因无法查询。源有 2 个关闭团队，目标保留 7 个团队主表但没有 `closed_at` 字段。服务端必须显式阻止关闭团队继续发放邀请码、读取用量或创建新 Key。

### 旧迁移与审计记录

源 `realyu_legacy_records` 有 25,050 条，另有 legacy identity、团队用量和历史明细对象。目标没有对应存档表。它们可以采用只读归档，不能在迁移审计中标成“已迁移”。`audit_logs`、监控 rollup、支付审计、工单和运维表也需要表级行数清单和保存策略。

## 运行设置覆盖

以下公开设置已经写入目标并可用于隔离回放

- 注册开启
- 用户名注册开启
- 邮箱验证开启
- 最低充值为 5
- 微信支付显示开启，支付宝显示关闭
- 余额支付开关保持关闭状态
- 订阅开关和模型广场值已保存
- 站点地址和站点名称已保存
- affiliate 开关、返利率和冻结时长已保存

以下设置仍只是 `realyu_source.*` 兼容值，目标运行时没有完成等价 gate

- `subscription_enabled`
- `purchase_subscription_enabled`
- `model_plaza_enabled`
- `model_plaza_require_auth`
- `plugin_management_enabled`
- `BALANCE_PAYMENT_DISABLED`

365 个源 settings 里还有通知、监控、调度和认证配置。支付凭据、通知凭据和 OAuth secret 有意不写入隔离库，这是安全策略，不算用户数据迁移完成。OAuth 继续延期符合当前要求。

## 价卡与上游字段

源 groups 有 178 条，channel model pricing 有 135 条，pricing intervals 有 171 条。目标把它们压缩到 GroupRatio、billing expression、abilities 和渠道模型列表。公开模型数量为 73，目标拥有 944 条 ability 记录。

压缩方案需要真实计费复核。尤其要核对

- Claude 2.4 折、GPT 1.25 折、Gemini 1.6 折以及 DeepSeek 8 折
- 图片、视频、语音和音乐入口的模型分类
- 视频按模型、分辨率和时长的计费项
- 账号倍率与分组倍率的组合顺序
- 失败退款、流式中断和任务取消时的扣费结果

当前 target 没有 usage 明细和真实上游账单，所以价卡配置通过不能代表真实账单通过。

## 安全归档和本地污染数据

旧 synthetic DB、旧 SQLite 发布库和当前 DC9 目标都必须保留清晰名称。当前未删除任何旧库，原因是需要保留审计证据。可以在最终冻结完成后把旧 synthetic runtime 移入 `retired` 目录，并生成路径、SHA-256、用途和停用时间清单。删除动作不应触及 DC9 dump、schema、业务 JSON 和迁移报告。

上线运行只能指向当前 DC9 隔离目标的重建副本或最终切换副本。任何只含两用户或旧本机账本的数据库都不能重新挂到 3310。

## 最终冻结的最小对账集

同一个只读事务需要同时产出以下结果，并写入同一 manifest

- 每张 P0 表的行数、主键最小值、最大值和 SHA-256
- `usage_logs` 的请求数、`total_cost`、`actual_cost`、输入输出 Token、图片视频计数
- `usage_billing_dedup` 的请求指纹数和 `(request_id, api_key_id)` 唯一性
- `realyu_usage_attribution` 的 actor、payer、team 分组汇总
- `realyu_funding_requests` 的 settled、refunded、reserved 及各额度汇总
- users、tokens、subscriptions、orders、affiliate ledger 的金额和状态分布
- accounts 的调度状态、并发、倍率和冷却时间分布
- `user_platform_quotas` 两次读数与 dump 行数
- announcements 与 announcement_reads 的主键集合

目标回放完成后，用相同字段生成 target manifest。任意 P0 行数、主键集合、金额或状态分布不一致都停止切换。
## 放行门禁

以下条件全部满足后才允许切换

1. 用量日志、dedup、usage attribution 和 funding requests 完成目标表导入或不可变只读归档，并通过行数、主键集合、成本和请求数对账
2. 账号并发、冷却、倍率、路由优先级和供应商脱敏通过真实调用验证
3. owner/member/personal Key 的 scope、付款主体和 404 隔离通过五类后端冒烟
4. 订单源状态、provider snapshot、支付回调幂等和退款字段完成兼容存储
5. 平台额度最终冻结读数稳定为 0，或补齐日/周/月窗口、缓存和 flusher
6. 关闭团队、removed member、历史邀请码和公告已读状态有存档或运行时兼容路径
7. 73 个公开模型至少完成文本、图片、视频、音频和任务的真实小额验证，长任务完成取消、重试、重启恢复和工件权限验证
8. 普通用户视角完成响应、流式事件、任务下载、账单和错误路径的供应商脱敏检查

当前放行结论为 **BLOCKED**。已通过的核心资产对账不能替代上述历史态和运行时门禁。





## 2026-12-19 权威回放修正

本文件前文中“历史用量尚未导入目标”的段落属于回放前状态。最新权威结果以 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md) 和 [`dc9-history-authoritative-preview-3310-report-20261219.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-history-authoritative-preview-3310-report-20261219.json) 为准。当前 3310 已写入 350,597 条 logs、143,969 条 usage attribution、350,679 条扣费幂等、23,765 条资金请求和 383,991 条快照兼容行，供应商渠道 105 条、能力 944 条、公开模型 73 个。`announcement_reads`、removed members、关闭邀请和敏感 provider 字段保留在不可变兼容层，尚未宣称为原生运行时字段。生产切换仍需真实五类 Key、媒体恢复、倍率账单和支付验收。
