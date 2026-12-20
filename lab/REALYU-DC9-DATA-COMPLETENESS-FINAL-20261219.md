# RealYu DC9 数据接入最终验收

## 目标和边界

本轮以 [Sub2API](https://github.com/Wei-Shaw/sub2api) DC9 冻结快照作为唯一业务真源，将数据接入 [New API](https://github.com/QuantumNous/new-api) 运行库。目标服务是本地 [RealYu API](https://api.realyu.fun) 预览实例 `http://127.0.0.1:3310/`。

本轮只使用一次性冻结快照，没有读取 live DC9，也没有建立实时同步。OAuth 按要求延期。

## 冻结证据

- PostgreSQL dump 位于 `C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\realyu_production.dump`
- dump SHA-256 为 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`
- 业务快照位于 `C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json`
- 历史 bundle 位于 `C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\history-20261219`
- 目标库位于 `C:\srv\realyu-newapi-preview-1218\preview.db`

## 已接入的运行数据

| 数据面 | 行数 | 结果 |
| --- | ---: | --- |
| 用户 | 493 | 源 500 行中 7 个技术主体按团队 owner 归档并做运行时映射 |
| 旧登录别名 | 690 | 全量保留，登录名和昵称分离 |
| Key | 667 | 活跃 Key 原串、状态和 scope 对账通过 |
| 注册站点 | 493 | 所有非空入口原样保留 |
| 返利账本 | 82 | 逐笔、余额和返利政策对账通过 |
| 团队 | 7 | owner、成员限额和当前用量对账通过 |
| 可运行团队成员 | 46 | 已启用和禁用关系进入运行表 |
| 团队成员历史 | 61 | 其中 15 条已移除关系进入只读历史 |
| 团队邀请 | 5 | 可运行邀请进入运行表 |
| 团队邀请历史 | 6 | 关闭或过期邀请完整存档 |
| 充值记录 | 112 | 状态、金额、订单号进入运行表 |
| 订阅订单 | 15 | 订单投影和订阅状态进入运行表 |
| 兑换码 | 363 | 运行状态和历史完整对账 |
| 用量日志 | 350,597 | 写入 `logs`，保留来源模型、渠道名、账单字段和归因字段 |
| 用量聚合 | 15,905 | 写入 `quota_data` |
| 团队用量归因 | 143,969 | 写入 `workspace_usage_attributions` |
| 扣费幂等 | 350,679 | 写入 `realyu_usage_billing_dedup` |
| 资金请求 | 23,765 | 写入 `realyu_funding_requests` |
| 模型可用性小时桶 | 7,455 | 由冻结日志确定性聚合到原生 `perf_metrics` |
| 不可变历史 envelope | 384,814 | 绑定同一快照指纹 |
| typed source archive | 28,768 | 覆盖设置、Key、账号、scope、订单、订阅、团队、返利和旧记录索引 |

日志的 `other.admin_info` 保留 `source_total_cost_usd`、`source_actual_cost_usd`、`rate_multiplier`、模型映射链、缓存计费和媒体计费字段。账单详情可以从原生日志和只读历史表回读，扣费幂等与订单归因也已经在目标库中形成稳定主键。

## 验收结果

- 字段完整性审计 30/30 通过
- `reconciliation.all_passed=true`
- 钱包总额差异为 `0.00001166 USD`
- 注册站点差异为 0
- 价卡站点差异为 0
- 用户兼容字段差异为 0
- 允许分组差异为 0
- 平台额度差异为 0，DC9 源本身为 0 行
- 活跃 Key 原串差异为 0
- 活跃订阅剩余额度差异为 0
- 团队成员限额和当前用量差异为 0
- 返利账本差异为 0
- 旧登录别名差异为 0
- 敏感设置和支付供应商字段没有进入运行明文表
- 用户昵称、团队名称和日志渠道名已用 UTF-8 字节及字符码点抽查，源目标一致。此前看到的乱码来自终端渲染

验收脚本为 [`verify_dc9_field_completeness.py`](C:/srv/realyu-newapi-rebased-20261218/lab/verify_dc9_field_completeness.py)，权威回放为 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。

## 运行状态

- 3310 版本为 `dc9-rebased-20261219`
- `/api/status` 正常返回 8 条历史公告
- `/api/pricing` 正常返回 73 个模型
- 前端重新构建并重新嵌入目标 exe
- Go 全量测试通过
- 迁移、历史 bridge 和字段审计 Python 单元测试 21/21 通过
- 前端迁移相关测试 7 个文件、250 个测试通过
- authoritative replace 会先清空 `tasks` 和 `system_tasks`，避免把本地旧运行时任务、媒体工件或上游残留带入 DC9 快照。重启后服务只生成 3 条当前启动周期的系统调度记录，旧任务和旧工件没有恢复。
- 3310 的 `/api/status` 与 `/api/pricing` 公开响应未发现 Key、Authorization、密码、secret 或非空支付二维码字段

全量前端测试为 266 个文件、3,226 个测试，其中 3 个旧 UI 夹具的 7 个排序、命令菜单和可访问性断言失败。这些失败没有涉及 DC9 数据、账单、团队、公告、价卡或用量读路径，已记录在 `lab/artifacts/web-test-final.log`，需要单独作为前端回归任务处理。

## 仍需真实环境完成的放行项

以下项目已经有数据和接口骨架，当前没有真实环境证据，因此生产切换保持 BLOCKED。

1. 普通 Key、团队 owner Key、团队 member Key 的五类真实上游调用和真实扣费闭环
2. 长媒体任务、取消、重试、重启恢复、工件权限和公网脱敏
3. [ZPay](https://zpayz.cn) 微信支付的小额下单、查单、金额绑定和重复回调
4. DC9 当前 `user_platform_quotas` 为空，日、周、月窗口需要在非空数据上做运行时验收
5. `frozen_balance` 汇总为 0，457 条 reserved funding request 的 hold、capture、release 需要真实账单验收
6. 账号并发、等待队列、短冷却、非 1.0 倍率和毛利保护需要真实上游样本
7. 公告已读状态当前保存为只读快照，尚未形成独立运行时读写表
8. provider snapshot、支付回调原文和上游凭据按安全边界只保留存在性和哈希摘要

支付页面继续遵循原生 fail-closed。原因是冻结快照中的供应商密钥和支付敏感字段没有直接恢复到目标运行配置，避免未复核的支付配置被误启用。完成 [ZPay](https://zpayz.cn) 配置和小额实单后再进行真实支付验收。迁移不再增加合规确认门控。

## 运行时污染处理

本轮发现预览库曾残留少量不属于 DC9 快照的本地任务记录。已在最新 authoritative replace 中加入清理门禁，并重新执行快照回放。回放基线的 `tasks` 为 0，启动后只产生当前周期的系统调度记录。随后为验收真实模型和媒体链路，预览库有意新增了 2 条短视频冒烟任务和少量日志增量。它们不是 DC9 业务历史，已单独记录在 [`REALYU-DC9-REAL-E2E-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-REAL-E2E-SMOKE-20261219.md)，需要纯快照切换时再次执行 authoritative replace。

真实冒烟结果包括普通、团队 owner 和额度充足的团队 member Key 文本调用，GPT、Claude、Gemini、DeepSeek、Responses、Anthropic Messages、图片、音频和短视频。视频完成任务的 HEAD 和 Range Content 已通过，错误 scope 读取任务返回 `task_not_exist`。媒体 HEAD 兼容回退的实现和全量 Go 回归也已经完成。

## 逐行字段哈希终检（2026-12-19）

新增只读审计 [`verify_dc9_snapshot_field_exactness.py`](C:/srv/realyu-newapi-rebased-20261218/lab/verify_dc9_snapshot_field_exactness.py)，按和迁移器相同的脱敏、稳定主键和规范 JSON 规则逐行重算快照字段哈希。结果为 9,019/9,019 行，37 个业务 section 全部匹配，缺失 0、意外 0、无效行 0、快照指纹不一致 0。报告见 [`dc9-snapshot-field-exactness-final.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-snapshot-field-exactness-final.json)。这证明 DC9 快照字段没有在兼容 envelope 中被静默截断或漏行，敏感叶子仍按既定策略只保留存在性和哈希摘要。

字段完整性审计与原生运行时接管是两项独立门槛。New API 原生路径已经接管用户、Key、团队、订阅、订单、返利、日志、用量归因、扣费幂等、perf_metrics 和公开价卡。源侧账号调度细节、平台额度窗口、冻结余额 hold/capture/release、公告已读写入和支付敏感原文仍保存在只读兼容归档，并继续作为上线阻塞项逐项补齐。
