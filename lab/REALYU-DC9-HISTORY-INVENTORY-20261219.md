# RealYu DC9 历史表清单与迁移边界

本清单以冻结的 DC9 PostgreSQL dump `dc9-postgres-20261219T074100Z` 的隔离 replay 统计为准。适配器只读取冻结导出的 JSON bundle，当前开发阶段没有写入 `preview.db`，也没有连接实时 DC9。

历史 JSON bundle 体积较大，保留在 `C:\\srv\\realyu-dc9-snapshots\\dc9-postgres-20261219T074100Z\\history-20261219` 的冻结产物目录，不纳入代码仓库。迁移前应校验 manifest 的每张表 count 和 SHA-256。

## 迁移口径

| 源表 | 冻结行数 | 目标映射 | 状态 |
| --- | ---: | --- | --- |
| `usage_logs` | 350,597 | 原生 `logs`、小时聚合 `quota_data` | 已实现适配器 |
| `realyu_usage_attribution` | 143,969 | 原生 `workspace_usage_attributions` | 已实现适配器 |
| `usage_billing_dedup` | 350,679 | `realyu_usage_billing_dedup` 兼容表 | 已实现适配器 |
| `usage_billing_dedup_archive` | 0 | `realyu_usage_billing_dedup_archive` | 已验证为空 |
| `usage_billing_entries` | 0 / 未出现在冻结 schema | 无需迁移，最终 replay manifest 仍需保留空表校验 |
| `realyu_funding_requests` | 23,765 | `realyu_funding_requests` 兼容表 | 已实现适配器 |
| `realyu_legacy_self_usage` | 6,713 | `realyu_legacy_self_usage` 兼容表 | 已实现适配器 |
| `realyu_legacy_team_usage` | 24,520 | `realyu_legacy_team_usage` 兼容表 | 已实现适配器 |
| `realyu_legacy_team_usage_orphans` | 4 | `realyu_legacy_team_usage_orphans` 兼容表 | 已实现适配器 |
| `realyu_legacy_usage_details` | 31,291 | `realyu_legacy_usage_details` 兼容表 | 已实现适配器 |
| `realyu_legacy_deleted_actor_usage` | 58 | `realyu_legacy_deleted_actor_usage` 兼容表 | 已实现适配器 |
| `payment_audit_logs` | 485 | `realyu_payment_audit_logs` 兼容表 | 已实现适配器，detail 原文不复制 |
| `audit_logs` | 17,835 | `realyu_history_audit_logs` 兼容表 | 已实现适配器，敏感请求字段不复制 |

## 其他非空业务表

这些表没有可安全宣称的原生 New API 等价物。导出器复制经过字段白名单过滤的行，迁移器写入统一的 `realyu_dc9_history_rows`，以 `source_table + source_key + row_sha256` 幂等。它们不会被伪装成当前运行时的可用额度或告警状态。

| 源表 | 冻结行数 | 说明 |
| --- | ---: | --- |
| `composite_model_routes` | 3,406 | 模型路由规则，保留为兼容审计行 |
| `idempotency_records` | 98 | 旧幂等记录，保留哈希和状态，不回放过期锁 |
| `ops_alert_events` | 504 | 历史告警事件 |
| `ops_alert_rules` | 8 | 历史告警规则，需由新告警配置重新启用 |
| `ops_error_logs` | 7,890 | 错误摘要，去除 IP、UA、请求体和上游正文 |
| `ops_ingress_reject_aggregates` | 1,017 | 入口拒绝聚合，去除客户端 IP |
| `ops_job_heartbeats` | 5 | 作业心跳摘要 |
| `ops_metrics_daily` | 407 | 日指标快照 |
| `ops_metrics_hourly` | 3,420 | 小时指标快照 |
| `ops_system_logs` | 276,238 | 系统日志元数据，去除 extra 原文 |
| `ops_system_metrics` | 47,033 | 系统指标快照 |
| `payment_provider_instances` | 1 | 支付提供商非秘密元数据，config 不复制 |
| `proxies` | 2 | 代理元数据，用户名/密码不复制 |
| `realyu_admin_entitlement_ops` | 3 | 管理员额度操作审计，before/after 原文留在源快照 |
| `realyu_group_policies` | 170 | 分组策略 |
| `realyu_legacy_records` | 25,050 | 旧表行指纹，source_row 原文不复制 |
| `realyu_legacy_user_metadata` | 65 | 已删除/旧角色元数据 |
| `realyu_legacy_payment_inbox` | 0 | 已验证为空 |
| `realyu_legacy_payment_conflicts` | 0 | 已验证为空 |
| `realyu_member_period_usage` | 94 | 团队成员周期额度快照 |
| `realyu_migration_runs` | 3 | 迁移执行收据 |
| `realyu_migration_state` | 1 | 迁移状态快照 |
| `realyu_native_admin_ops` | 20 | 原生后台操作审计 |
| `realyu_native_migrations` | 2 | 原生迁移收据 |
| `realyu_supply_import_runs` | 1 | 供应链导入收据 |
| `realyu_team_audit` | 234 | 团队操作审计 |
| `realyu_team_history_imports` | 3 | 团队历史导入收据 |
| `realyu_usage_history_imports` | 1 | 用量历史导入收据 |
| `usage_dashboard_daily` | 71 | 日用量快照 |
| `usage_dashboard_daily_users` | 1,514 | 日活跃用户关联 |
| `usage_dashboard_hourly` | 1,437 | 小时用量快照 |
| `usage_dashboard_hourly_users` | 6,522 | 小时活跃用户关联 |
| `usage_group_daily_rollups` | 522 | 分组日成本快照 |
| `user_attribute_definitions` | 1 | 用户属性定义 |
| `tickets` | 2 | 工单主题元数据 |
| `ticket_messages` | 3 | 工单消息元数据，正文不复制 |

## 已验证为空的插件/批处理表

隔离 replay 对以下表做过计数检查，均为 0 行，因此这次冻结不生成迁移行。后续新数据应直接使用 New API 原生插件表和任务表，不能依赖旧桥。

- `batch_image_jobs`
- `batch_image_items`
- `batch_image_events`
- `plugin_bindings`
- `plugin_installations`
- `provider_grants`

## 已由主快照适配器承接的 RealYu 表

以下表不在历史 bundle 中重复导出，因为它们已经进入 `sub2api_snapshot.json`，由基础 ETL 映射到 New API 原生表或兼容字段。历史报告仍需保留源计数，防止把“已进入主快照”误判为“源表不存在”。

| 源表 | 快照行数 | 目标 |
| --- | ---: | --- |
| `realyu_teams` / `realyu_native_teams` | 7 / 7 | `workspace_teams`，技术主体映射到团队 owner |
| `realyu_team_members` | 61 | `workspace_members`，成员 Key 绑定工作区 |
| `realyu_team_invites` | 6 | `workspace_invites` |
| `realyu_personal_access` | 269 | `workspace_personal_keys` |
| `realyu_legacy_identities` | 276 | 登录名兼容别名/用户字段 |
| `realyu_key_scopes` / `realyu_legacy_keys` | 395 / 109 | token scope 与旧 Key 兼容字段 |
| `realyu_subscription_projection` / `realyu_native_subscriptions` | 25 / 25 | `user_subscriptions` |
| `realyu_managed_plans` | 39 | `subscription_plans` 价格和套餐元数据 |
| `realyu_purchase_snapshots` / `realyu_native_order_groups` | 15 / 10 | `subscription_orders` 归因与套餐组 |
| `realyu_funding_subscriptions` | 10 | 资金订阅快照，兼容包保留并与 `realyu_funding_requests` 对账 |
| `usage_cleanup_tasks` | 0 | 运行清理任务为空，不回放执行中的任务 |
| `usage_dashboard_aggregation_watermark` | 1 | 聚合水位兼容保留 |
| `usage_group_rollup_state` | 1 | 分组聚合状态兼容保留 |
| `realyu_member_native_usage` | 94 | 团队成员周期额度字段 |
| `realyu_funding_subscriptions` | 10 | 订阅资金快照，需与 `realyu_funding_requests` 对账 |

## 删除账号与敏感字段

- 已删除账号本身继续由用户快照中的软删除记录承接。`realyu_legacy_deleted_actor_usage` 保留 58 条无法再绑定现存账号的历史用量，禁止把它们归属给管理员或团队所有者。
- 账单 dedup 中发现的 3 个已删除/不在用户快照中的旧 Key 只保留在 `realyu_usage_billing_dedup` 兼容表，不会伪造 token 或把它们挂到新用户。
- provider credentials、支付配置、代理用户名/密码、客户端 IP、User-Agent、请求体、错误正文、工单正文和 provider URL 不复制到运行库。
- `payment_audit_logs.detail`、管理员 entitlement 的 before/after JSON 和 legacy record 的 source_row 原文只存在于冻结源，不进入兼容表。若上线需要可检索原文，必须先做单独脱敏规范和审批。
- `ops_alert_events.dimensions`、`ops_alert_rules.filters` 和 `ops_system_logs.extra` 这类自由 JSON 字段同样不进入兼容表，只保留可用于计数、筛选和时间线的安全摘要字段。

## 当前阻塞

适配器代码已支持必需的 12 张历史表与额外表的统一兼容导入，带 source hash、表级计数、幂等主键和重放收据。尚未在目标库执行导入。必须先在隔离目标库完成整包 replay、逐表 count/hash 对账，再安排冻结窗口导入。


## 2026-12-19 最新导入状态

早期清单中的“usage 尚未导入”是历史截面。当前冻结回放已完成直接历史表导入和快照兼容归档，详见 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。3310 当前预览库已经绑定权威回放后的 `preview.db`。旧段落保留用于解释事实漂移，不作为当前状态。
