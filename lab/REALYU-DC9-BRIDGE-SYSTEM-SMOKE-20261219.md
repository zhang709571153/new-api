# RealYu DC9 桥接系统冒烟报告（2026-12-19）

## 结论

本次检查以 DC9 冻结快照为唯一数据源，运行目标为 `127.0.0.1:3310` 的隔离 [New API](https://github.com/QuantumNous/new-api) 实例。旧的合成 SQLite 库没有参与检查。

结论是 **数据主体桥接已对齐，生产放行仍然阻塞**。身份、Key、团队主数据、站点字段、返利账本、订单拆分、公开模型和原生视频插件已经能在隔离目标中复核。历史调用与账单、任务工件、团队历史归因、部分设置和真实上游调用仍未形成等价运行时证据。

证据标签只使用以下口径。

- `DC9_ISOLATED` 表示来自 DC9 快照和隔离目标的可重复结果。
- `SYNTHETIC` 表示旧合成数据库，只作为审计备份，不能作为上线证据。
- `REAL_E2E` 表示真实上游或真实支付端到端结果，本轮没有产生新的 `REAL_E2E` 证据。

## 执行对象

- DC9 快照：`C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json`
- 隔离数据库：`C:\srv\realyu-newapi-preview-1218\preview.db`
- 服务入口：[RealYu API](https://api.realyu.fun) 的本地隔离副本 `http://127.0.0.1:3310`
- 冒烟脚本：`lab/smoke_dc9_bridge_system.py`
- 脱敏结果：`lab/artifacts/dc9-bridge-smoke-20261219.json`
- 路由规则测试：`go test ./router -run 'TestAccessTokenRouteRulesCoverEveryDashboardRoute|TestTaskRouterRoutes' -count=1`

脚本只读数据库和 HTTP 接口，选择 Key 后只在进程内使用，不打印 Key、密码、邮箱、供应商地址、订单号或上游响应内容。

## DC9 对账结果

| 能力 | DC9 源 | 隔离目标 | 结果 |
|---|---:|---:|---|
| 用户 | 500 | 493 | 通过，7 个技术主体按团队 owner 映射排除登录用户 |
| API Key | 667 | 667 tokens | 通过，活动 Key 精确对齐 |
| 登录兼容 alias | 690 | 690 | 通过，精确对齐 |
| 团队 | 7 | 7 | 通过 |
| 团队成员 | 61 | 46 | 部分通过，源端 15 个 removed 成员尚未归档进目标 |
| 团队邀请 | 6 | 5 | 部分通过，源端 1 条已关闭或过期邀请未进入运行表 |
| 站点字段 | 281 个非空注册入口、500 个非空价卡站点 | 保留用户逐行核对 | 通过，保留用户 registration_site/pricing_site 不匹配为 0 |
| 返利账本 | 82 | 82 | 通过，accrue/transfer 数量一致 |
| 充值订单和订阅订单 | 127 | 112 + 15 | 通过，拆分后总数一致 |
| 兑换码 | 363 | 363 | 通过 |
| 平台额度 | 0 | 0 | 数据为空一致，运行时窗口和 flusher 尚未证明 |
| 公告 | 8 | `/api/status` 返回 8 | 内容可见，announcement_reads 521 条未迁移 |
| 供应商账号到通道 | 114 | 105 | 已应用 105，9 条跳过原因仍需上线前逐条审计 |

用户、Key、返利、订单和站点字段与迁移报告 `dc9-migration-report-v5.json` 的对账结果一致，钱包合计差异约 `0.00001166 USD`，在当前迁移阈值内。

## 访问和桥接冒烟

| 检查 | 结果 |
|---|---|
| 未认证 `/api/status` | HTTP 200 |
| 未认证 `/api/pricing` | HTTP 200，73 个公开模型 |
| 未认证 `/api/home_page_content` | HTTP 200 |
| 未认证 `/v1/models` | HTTP 401，符合密钥保护预期 |
| 普通 Key `/v1/models` | HTTP 200，73 个模型 |
| 团队 owner Key `/v1/models` | HTTP 200，73 个模型 |
| 团队 member Key `/v1/models` | HTTP 200，73 个模型 |
| 三类 Key `/api/usage/token/` | HTTP 200 |
| 三类 Key `/api/log/token` | HTTP 200，但返回 0 条记录 |
| API Key 访问浏览器 session `/api/user/self` | HTTP 401，符合两种认证边界 |
| 每个团队 Key 只挂一个团队 | 0 个多团队关联 |
| 每个团队成员行都有对应 Key | 0 个悬空成员行 |
| Dashboard 路由 AccessToken 规则 | Go 定向测试通过 |

团队成员互相读取任务的拒绝语义本轮无法用真实任务验证，因为 DC9 任务表当前没有迁入任务行。对未知任务的 HTTP 404 也不能替代跨成员真实任务 404，因此这项仍标记为待验收。

## Type 59、OAuth 和插件

- 目标中 Type 59 通道数量为 0。
- Type 57 通道有 3 条，但全部为停用状态，启用数量为 0。
- 通道名称和元数据中没有 `antigravity`。
- 原生任务插件 `realyu-video` 已安装、启用并激活，版本为 `1.4.0`。
- `/api/pricing` 返回 73 个模型，价格倍率为 `core=0.1`、`default=0.125`、`iplk=0.2`、`picture=0.14`。
- 公开 `/api/status` 的 `api_info` 为空，当前脱敏扫描没有发现 API Key、Bearer 值、secret、provider_payload 或 base_url 形式的可疑公开内容。

OAuth 继续不迁移。Type 59 强制停用和公开模型移除规则在隔离目标上已满足，仍需在真实切换前增加启动时和管理 API 的回归断言。

## 生产阻塞

### P0 历史使用和真实账单缺失

目标的 `logs`、`quota_data` 和 `workspace_usage_attributions` 均为 0。DC9 快照已经有按 API Key 和 actor/scope 聚合的使用证据，远端源库还存在约 35 万条调用历史。于是当前 `/api/log/token` 虽然路由返回 200，用户使用记录和后台全部调用记录仍无法与旧站相等，真实账单也不能宣布等价。

同时，`usage_billing_dedup`、订单归因和历史 funding requests 没有进入目标运行库。没有这些数据，重复回调、重试结算和历史订单归因不能做幂等对账。

### P0 真实上游和媒体任务未验收

本轮只验证通道拓扑、公开模型和插件注册，没有发起真实模型请求，也没有创建图片、视频、音频或通用任务。长任务取消、重试、重启恢复、工件权限、公网脱敏和唯一结算均没有 `REAL_E2E` 证据。

### P1 团队历史和访问模型缺口

源端 15 个 removed 成员、1 个已关闭或过期邀请、key scope、legacy key 和 personal access 的历史语义没有完整归档。当前 46 个运行成员和 187 个 personal key 只能证明可运行集合，不能声明逐列全量迁净。

### P1 设置运行时语义缺口

源端 365 个设置只映射了当前运行需要的主要 61 项。注册、密码注册、邮箱验证、最低充值、微信支付展示和站点入口已映射。订阅、模型广场、插件管理等开关目前有 `realyu_source.*` 兼容值，尚未全部接入 [New API](https://github.com/QuantumNous/new-api) 的运行时 gate。

### P1 供应商账号级策略缺口

目标已经有 105 个通道，但通道 `other` 为空。源账号的并发、冷却、临时不可调度、毛利保护和账号级倍率没有形成可查询的运行时等价字段。用户级 concurrency 已保存，不能代表供应商账号级策略已经迁移。

## 对前序任务的重新定锚

此前把“本地预览有数据”误当成“DC9 已迁入”的结论已经废止。后续任务必须从 DC9 快照和 `DC9_ISOLATED` 报告开始，任何 `SYNTHETIC` 结果只能作为回归夹具。前端截图所示的使用记录、团队请求明细、订单、模型健康和视频统计页面，只有在历史 usage、归因和任务数据补齐后才可以宣布等价。

旧合成数据库 `C:\srv\realyu-newapi-preview-1218\preview.synthetic-before-dc9.db` 保留为审计备份，不再被 3310 运行进程引用。删除本地污染数据前，应先保留 DC9 dump、校验和、ETL 报告和本次脱敏结果。

## 放行判断

当前结论为 **BLOCKED**。可以继续进行前端布局对齐和无副作用的后端修复，不能把 3310 隔离实例切成生产入口。最低放行顺序是：

1. 迁入并对账 usage logs、billing dedup、usage attribution、funding requests、announcement_reads 和团队历史归档。
2. 完成普通 Key、owner Key、member Key 的真实文本调用和真实账单对账。
3. 完成原生图片、视频、音频任务的真实提交、状态、取消、重试、重启恢复、工件权限和脱敏。
4. 完成账号级并发、冷却、倍率、预扣和失败释放的运行时测试。
5. 在冻结快照上做双读校验，再以真实 `REAL_E2E` 证据决定切换。

## 2026-12-19 权威回放修正

本文件前面的 P0 历史使用缺失段落记录的是回放前状态。当前 3310 已写入 350,597 条 `logs`、15,905 条 `quota_data`、143,969 条 `workspace_usage_attributions`、350,679 条 `realyu_usage_billing_dedup`、23,765 条 `realyu_funding_requests`、支付审计、管理员审计和 383,991 条不可变快照兼容行。供应商渠道仍为 105 条，能力 944 条，`/api/pricing` 和 `/v1/models` 为 73 个模型。公告已读、removed member、关闭邀请和敏感 provider snapshot 已进入兼容层，仍未伪装成原生运行时能力。请以 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md) 为当前状态。
