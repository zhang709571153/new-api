# DC9 字段级完整性审计

> 本文件为早期字段审计。字段终检与最新 typed archive 清单请以 [`REALYU-DC9-FIELD-COMPLETENESS-FINAL-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-FIELD-COMPLETENESS-FINAL-20261219.md) 和 `lab/artifacts/dc9-field-completeness-field-closure.json` 为准。

更新时间为 2026-12-19。本审计只读取冻结的 DC9 [Sub2API](https://github.com/Wei-Shaw/sub2api) JSON、历史导出和隔离 [New API](https://github.com/QuantumNous/new-api) `preview.db`，没有读取 live DC9，也没有向预览库写入测试数据。

## 审计入口

- 冻结业务快照 [`sub2api_snapshot.json`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/sub2api_snapshot.json)
- 冻结历史目录 [`history-20261219`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/history-20261219)
- 隔离运行库 [`preview.db`](C:/srv/realyu-newapi-preview-1218/preview.db)
- 只读验证脚本 [`verify_dc9_field_completeness.py`](C:/srv/realyu-newapi-rebased-20261218/lab/verify_dc9_field_completeness.py)
- 机器可读结果 [`dc9-field-completeness-20261219.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-field-completeness-20261219.json)

执行命令如下，脚本使用 SQLite `mode=ro`，不会修改目标库。

```powershell
python lab\verify_dc9_field_completeness.py --json
```

## 复核结果

脚本返回 `passed=true`，20 个字段和映射检查全部通过。

| 领域 | 冻结源 | 原生运行表 | 不可变兼容层 | 结论 |
| --- | ---: | ---: | ---: | --- |
| users | 500 | 493 | 500 | 7 个 `realyu_native_teams` 技术分账主体不进入登录用户，均保留快照 |
| API Key | 667 | 667 | 667 | 数量一致，活动 Key 逐条保留 |
| team members | 61 | 46 | 61 | 46 条 active/disabled 进入运行表，15 条 removed 归档 |
| team invites | 6 | 5 | 6 | 关闭团队或过期邀请不进入可用入口，1 条归档 |
| closed teams | 2 | 2 | 7 | `workspace_teams.closed_at` 已保留，运行时禁止 invite/join/key/usage |
| personal access | 269 | 187 | 269 | 186 条 exact default binding，1 条安全 fallback，其他历史/删除主体只读归档 |
| key scopes | 395 | token 字段承接 | 395 | payer 与 actor 语义逐条一致，managed/access_mode 保留在归档 |
| orders | 127 | 112 top-ups + 15 subscriptions | 127 | `COMPLETED -> success`，`EXPIRED/CANCELLED -> expired`，原状态完整归档 |
| settings | 365 | 72 options | 365 | 19 个关键公开设置均可读，未映射设置保留 `realyu_source.*` 或归档 |
| announcements | 8 | 8 visible announcements | 8 | 正文可见，`announcement_reads` 521 条只读归档 |
| legacy | 25,050 records + 276 identities | — | 全量归档 | 不激活旧凭据，不伪造新用户 |
| history | 350,597 logs、143,969 attribution、350,679 dedup、23,765 funding requests 等 | 原生/兼容表 | 与历史文件逐表一致 | 11 张历史表行数全部一致 |

### 可安全直接使用的字段

以下字段已经在原生运行时承接，前端和后台可以直接读取。

- 用户、注销时间、注册站点、昵称回退、邀请人和返利余额
- Token 的资金主体 `tokens.user_id`、团队成员主体 `tokens.workspace_user_id`
- 团队 active/disabled 成员、周限额、周已用和重置时间
- 可用团队邀请的 hash、过期时间和加密码
- 充值与订阅订单的用户、金额、支付方式、provider、标准化状态和时间
- 公开价卡选项、倍率表达式、公告正文和关键站点设置
- 历史 `logs`、`quota_data`、`workspace_usage_attributions`、billing dedup 和 funding requests

### 必须兼容读取或保持归档的字段

这些字段不适合直接写进当前运行表，否则会把历史关系误当成当前可用关系。

1. `announcement_reads` 521 条。当前公告 UI 可以显示 8 条正文，已读状态仍应从 `realyu_dc9_history_rows` 做只读兼容读取，不能默认所有用户未读。
2. `realyu_team_members.status=removed` 的 15 条成员历史。不能重新插入 `workspace_members`，否则成员会重新获得 Key 或分账权限。
3. 关闭或过期的 1 条邀请。不能回填到 `workspace_invites` 的可用集合。
4. `realyu_teams.closed_at` 的 2 个关闭团队。它们保留在 `workspace_teams` 供审计，但必须拒绝新邀请、加入、Key 读取、成员修改和工作台用量读取。
5. `realyu_personal_access` 的 managed 标记、Gemini Key 选择和 ambiguous 标记。当前 187 条运行绑定安全，269 条源字段仍需在审计或设置页兼容读取。
6. `realyu_key_scopes.access_mode_managed`。当前 payer/actor/team 已由 Token 字段等价承接，managed 标志只做审计字段。
7. 订单 `provider_snapshot`、支付 URL、二维码、充值码、邮箱和客户端 IP。目标兼容层只保存存在性和 SHA-256，`provider_payload` 继续为空，支付保持 fail-closed。
8. 旧 `realyu_legacy_records`、旧用量孤儿行和已注销 actor 用量。只能读档，不能挂到管理员或团队 owner。
9. 365 个源设置中没有直接 New API 等价物的调度、通知、OAuth 和支付密钥。公开非秘密开关已写入 `realyu_source.*`，敏感设置不写入运行库。OAuth 按要求延期。

## 特别发现

- personal access 不是简单的 269 对 187 丢失。按用户、Key 活跃状态和 `workspace_user_id=0` 复算后有 186 条 exact default binding，另有 1 条安全 fallback 绑定。其余记录对应注销用户、技术分账主体或无可用默认 Key，全部保留在兼容层。
- key scopes 的 395 条 payer/actor/team 关系与 Token 运行字段逐条一致，因此团队 owner/member 资金归属可以继续使用当前运行契约。`access_mode_managed` 仍不应被页面当成授权开关。
- 订单源状态没有丢失。运行表做了有意的标准化，原始 `COMPLETED`、`EXPIRED`、`CANCELLED` 仍在快照兼容层。支付查单、重复回调和退款审计仍需要真实 [ZPay](https://zpayz.cn) E2E 证据。
- 当前 `user_platform_quotas` 冻结源为空。不能据此声称日、周、月额度运行时已经完成。后续冻结窗口出现非空行时，必须重新阻断切换并补齐缓存、窗口重置和 flusher。

## 仍然阻塞放行的项目

字段级回放与归档检查已经通过，但这不等于生产可切换。

- 账号并发、冷却、等待队列、非 1.0 账号倍率和毛利保护尚无真实上游闭环
- 普通 Key、团队 owner Key、团队 member Key 五类真实请求与账单仍需 `REAL_E2E`
- 图片、视频、音频长任务的取消、重试、重启恢复、工件权限和公网脱敏仍需 `REAL_E2E`
- 真实 [ZPay](https://zpayz.cn) 微信支付、查单、金额绑定、重复回调和退款仍需小额实单
- 公告已读、removed 成员和历史邀请目前是兼容读取语义，不是当前 New API 原生关系表

因此，数据字段层面可以标记为 **DC9 快照已完整回放，兼容字段已保全**。生产切换继续保持 **BLOCKED**，直到上述运行时和真实 E2E 门禁完成。
