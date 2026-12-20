# DC9 历史桥接实现说明（[Sub2API](https://github.com/Wei-Shaw/sub2api) → [New API](https://github.com/QuantumNous/new-api)）

## 输入与安全边界

- 唯一输入是冻结的 DC9 PostgreSQL dump 和其隔离 replay 导出的 history bundle。
- 迁移命令通过 `--dc9-history-dir` 接入 bundle。缺少 12 张核心表会失败，额外业务表缺失会写入 `missing_optional_tables` 收据。
- `preview.db`、生产数据库和实时 DC9 均未在本阶段写入。
- 导出器采用字段白名单，不复制凭据、代理认证、客户端 IP、User-Agent、请求体、上游正文和工单正文。

## 目标映射

1. `usage_logs` 写入原生 `logs`，用户扣费金额由 `total_cost` 转换为 New API quota，`actual_cost` 作为管理员可见账单事实保存在 `other.admin_info`。
2. 同一批 usage 按用户、模型、小时、分组、Key、渠道聚合写入原生 `quota_data`。
3. `realyu_usage_attribution` 写入原生 `workspace_usage_attributions`，团队技术主体映射到 owner，成员身份保留在 workspace 字段。
4. dedup、funding、legacy usage、payment audit、audit log 写入同名兼容表。
5. 其他 42 张业务/运维表（含已验证为空的表）写入 `realyu_dc9_history_rows`。三元主键为 `source_table + source_key + row_sha256`，支持重复执行和源版本共存。
6. `realyu_usage_history_imports` 记录 bundle 表级 SHA、manifest SHA、行数和时间范围。

## 运行与幂等

```powershell
python lab/migrate_sub2api_db.py `
  --snapshot-json C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json `
  --dc9-history-dir C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\history-20261219 `
  --dry-run
```

写入前会拒绝覆盖已有目标日志 ID，除非已有记录带有 DC9 history marker。Quota dashboard 行只删除 `node_name = dc9-history` 的旧批次，其他目标数据不受影响。

## 已验证结果

- `python -m py_compile lab/migrate_sub2api_db.py lab/export_dc9_history_local.py`
- `python -m unittest lab/test_dc9_history_bridge.py -v`，5/5 通过
- `python -m unittest test_migrate_sub2api_db.py -v`（在 `lab` 目录运行），14/14 通过
- `go test ./model`，通过
- 冻结 bundle dry-run，350,597 logs、15,905 quota_data、143,969 attributions、350,679 dedup、23,765 funding、384,814 generic compatibility rows、27,388 surface rows、28,768 typed archive rows，`missing_optional_tables=[]`
- usage `total_cost = 42190.2275932195 USD`，`actual_cost = 5332.6558233214 USD`，request ID 唯一性通过

## 尚未放行事项

- 已在 `lab/artifacts/dc9-history-compat-rehearsal.db` 隔离副本执行完整 `--authoritative-replace --verify`。原始 preview/生产库没有被本阶段改写。
- 原始 `payment_audit_logs.detail`、管理员 entitlement before/after 和 legacy record source_row 被安全策略省略。若运营需要检索原文，应先定义脱敏规范。
- 运维自由 JSON（alert dimensions/filters、system log extra）也只保留白名单摘要，不进入运行时兼容表。
- bundle 导出产物在冻结快照目录，不纳入代码仓库。执行导入前必须再次校验 manifest 中每张表的 count 和 SHA-256。
- 历史桥接完成不代表真实支付、媒体任务和普通/团队 Key E2E 已放行，这些属于主线的独立冒烟门槛。
- 当前 CLI 的 native `logs` replay 面向 SQLite、PostgreSQL 和 MySQL 主库。若部署把 `LOG_SQL_DSN` 指向 ClickHouse，必须另行实现 ClickHouse bulk load 和 count/hash 对账，不能把本适配器结果直接视为日志库已迁移。


## 已补的字段级兼容面

在冻结快照与最终 preview 数据库的只读审计后，适配器补充了可查询的只读来源表。原生 `workspace_members` 仍只服务可用成员，removed 成员与关闭团队邀请码不会混入授权路径。

- `realyu_dc9_announcement_reads` 保留 521 条用户已读记录。
- `realyu_dc9_team_member_history` 保留 61 条成员快照，包含 15 条 `removed`。
- `realyu_dc9_team_invite_history` 保留 6 条邀请码的 team、hash、过期和更新时间，只写 `encrypted_code_present`，不写 `code_encrypted`。
- `realyu_dc9_order_states` 保留 127 条订单的状态、支付方式、交易号、provider key/instance、金额、退款和时间字段。`provider_snapshot` 固定为空，禁止商户凭据、回调 URL、二维码进入目标。
- `realyu_dc9_key_scopes` 保留 395 条 actor/payer/team/access mode。
- `realyu_dc9_personal_access` 保留 269 条托管、默认 Key、Gemini Key 和歧义标志。
- `realyu_dc9_legacy_identity_history` 保留 276 条旧登录别名证据。
- `realyu_dc9_legacy_record_index` 保留冻结 DC9 bundle 的 25,050 条 source table/key/hash 索引，不复制 `source_row`。
- `realyu_dc9_subscription_state` 保留 29 条原始订阅的日/周/月窗口、用量、分配者、备注、归档 term 和 override 字段。
- `realyu_dc9_subscription_projection_state` 保留 25 条投影订阅的 purchase price/title、billing user、team、quota 和状态字段。
- `realyu_dc9_team_state` 保留 7 个团队的 `historical_quota`、关闭时间和 seat limit。
- `realyu_dc9_redemption_history` 保留 363 个兑换码的类型、价值、状态、分组和过期信息，原始 code 只写存在性与 SHA-256。
- `realyu_dc9_affiliate_state` 保留 259 条邀请关系的 custom code、inviter、返利率、冻结额度和累计额度。

这些表与 `realyu_dc9_history_rows` 使用确定性主键或 upsert，重复回放不会增加重复行。新增 `lab/audit_dc9_final_preview_fields.py` 以只读模式生成字段级差异报告 `lab/REALYU-DC9-FINAL-PREVIEW-FIELD-GAP-AUDIT-20261219.md`。


- 在 `lab/artifacts/dc9-history-compat-rehearsal.db` 的 preview 副本上执行完整 `--authoritative-replace --verify` 回放，未触碰原始 preview。结果为 `logs=350597`、`quota_data=15905`、`workspace_usage_attributions=143969`、`realyu_dc9_announcement_reads=521`、`realyu_dc9_team_member_history=61`、`realyu_dc9_team_invite_history=6`、`realyu_dc9_order_states=127`、`realyu_dc9_subscription_state=29`、`realyu_dc9_subscription_projection_state=25`、`realyu_dc9_team_state=7`、`realyu_dc9_redemption_history=363`、`realyu_dc9_affiliate_state=259`、`realyu_dc9_key_scopes=395`、`realyu_dc9_personal_access=269`、`realyu_dc9_legacy_identity_history=276`、`realyu_dc9_legacy_record_index=25050`。邀请码 ciphertext 不在目标表中，订单 `provider_snapshot` 为空，reconciliation `all_passed=true`。

字段终检矩阵和遗漏原因见 [`REALYU-DC9-FIELD-COMPLETENESS-FINAL-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-FIELD-COMPLETENESS-FINAL-20261219.md)。

## 2026-12-19 权威目标库修正

目标 `C:\srv\realyu-newapi-preview-1218\preview.db` 已在停止服务后重新执行 `--authoritative-replace --verify`。新的回放清除了旧目标中的设置值，再写入冻结快照。敏感设置按 key 做脱敏，`smtp_password` 与 `notification_email_unsubscribe_secret` 仅保留存在性和 SHA-256 指纹。支付订单中的商户号、二维码、支付 URL、退款请求信息和 provider snapshot 同样只保留脱敏摘要。

重放结果仍为 `reconciliation.all_passed=true`，`missing_optional_tables=[]`。当前 3310 使用的二进制和数据库均对应这次修正后的目标库。
