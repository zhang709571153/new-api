# RealYu DC9 前端锚点审计

日期为 2026-12-19。本审计以 DC9 上 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的只读快照为唯一事实源，以 3310 隔离目标为回读对象，审查当前 [New API](https://github.com/QuantumNous/new-api) 前端能否保持原有 [RealYu API](https://api.realyu.fun) 用户体验。审计只读代码、快照和隔离数据库，不修改后端，不读取或输出凭据。

## 1. 证据口径

| 标签 | 含义 | 本次可得结论 |
| --- | --- | --- |
| `DC9_ISOLATED` | DC9 只读快照导入 3310 隔离目标后的数据库或接口回读 | 可以证明字段和资产落入目标，不代表真实上游、真实支付或公网 E2E 已通过 |
| `SYNTHETIC` | 合成 fixture、单元测试、静态代码、旧 preview 数据 | 只能证明代码形状和局部逻辑，不能证明 DC9 用户体验 |
| `REAL_E2E` | 使用隔离目标中的真实 DC9 账号、Key、上游或支付完成端到端请求 | 本次前端审计没有完成完整 `REAL_E2E`，因此不作放行证据 |

证据文件如下。

- DC9 全库只读导出 [`realyu_production.dump`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump)，SHA256 为 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`。
- DC9 适配快照 [`sub2api_snapshot.json`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/sub2api_snapshot.json)，快照 SHA256 为 `45d5f91e417da660085c026c780a3381bcca7800c41ee257207928b8779cbf62`。
- 迁移对账 [`dc9-migration-report-v5.json`](C:/srv/realyu-dc9-preview-1219/dc9-migration-report-v5.json)，`reconciliation.all_passed=true`。
- 3310 隔离数据库 [`preview.db`](C:/srv/realyu-newapi-preview-1218/preview.db)。
- 迁移事实漂移复核 [`REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md)。

## 2. 结论摘要

当前 3310 已经装载 DC9 的用户资产、Key、团队、套餐、订单、兑换码和返利账本，身份类和钱包类字段达到隔离回读要求。前端骨架也已经具备工作台、团队、用户、价卡、钱包、使用记录、模型可用性、任务插件和公告入口。

上线仍然阻塞于四个用户可见事实。

1. DC9 历史使用日志、团队归因和模型可用性历史没有进入目标。目标 `logs=0`、`workspace_usage_attributions=0`、`perf_metrics=0`，而 DC9 有约 35 万条使用日志、约 14.4 万条归因记录和约 35 万条计费去重记录。工作台、团队用量、使用记录、管理员调用记录和模型健康页会显示空或零。
2. 公告正文虽然写入 `console_setting.announcements`，历史 `announcement_reads` 521 行没有目标等价表。公告列表可以出现，已读状态和历史定位语义丢失。
3. 管理员订单页面目前只是钱包订单页的重定向。它没有截图中已有的站点、状态、支付方式和订单类型筛选，也没有完整退款和查单视图。源端 127 笔支付订单被拆成 112 笔充值和 15 笔订阅订单，需要补充可追溯的统一订单读模型。
4. 价卡和视频体验缺少 DC9 逐模型、逐表达式和真实扣款证据。当前接口返回 73 个公开模型，目标有 75 个不同能力名，源端有 135 条渠道价目和 171 条区间价。展示测试通过不能替代数据库倍率和实账校验。

因此当前结论是 **BLOCKED**。前端布局可以继续复用 [New API](https://github.com/QuantumNous/new-api) 原生骨架，但历史数据、读取语义和真实账单完成前不能宣布无感切换。

## 3. DC9 与隔离目标事实

| 领域 | DC9 快照 | 3310 隔离目标 | 证据 | 前端影响 |
| --- | ---: | ---: | --- | --- |
| 可登录用户 | 500 行源用户 | 493 行 | `DC9_ISOLATED` | 7 个技术分账主体被映射到团队 owner，不能出现在登录用户列表 |
| API Key | 667 | 667 | `DC9_ISOLATED` | 个人、owner、member 的 Key 数量已对齐，真实调用仍未完成 |
| 团队 | 7 | 7 | `DC9_ISOLATED` | 管理员团队列表应以 7 为准，历史截图中的 5 是旧时间点 |
| 团队成员 | 61 | 46 active/disabled | `DC9_ISOLATED` | removed 成员不应出现在当前成员页，历史归档仍无页面 |
| registration_site | 281 个非空用户 | 逐用户相等 | `DC9_ISOLATED` | 用户管理页可显示注册入口，必须继续保留不可变语义 |
| pricing_site | 源端全部用户有值 | 逐用户相等 | `DC9_ISOLATED` | 价卡站点和计费分组要继续按该字段选择 |
| 返利账本 | 82 | 82 | `DC9_ISOLATED` | 用户卡片和管理员账本有数据基础，真实冻结和回调仍需验收 |
| 支付订单 | 127 | 112 top-ups + 15 subscription orders | `DC9_ISOLATED` | 现有钱包 tab 可读，完整管理员订单视图缺失 |
| 公告 | 8 | active 内容写入 options | `DC9_ISOLATED` | 公告列表可读，已读关系 521 行没有等价目标 |
| 历史使用日志 | 约 350,600 | 0 | `DC9_ISOLATED` | 工作台、usage、团队用量和管理员调用记录为空 |
| usage attribution | 约 143,974 | 0 | `DC9_ISOLATED` | 团队成员消费归属和请求明细不能重现 |
| 计费去重记录 | 约 350,675 | 0 | `DC9_ISOLATED` | 旧账单审计与重复扣款追踪不能回放 |
| 模型健康历史 | 有现网请求历史 | `perf_metrics=0` | `DC9_ISOLATED` | 健康网格只能显示未知或灰色状态 |
| 平台额度 | 0 | 0 | `DC9_ISOLATED` | 本快照没有额度行，可保留为待运行时实现的低优先级项 |
| frozen_balance | 0 | 0 | `DC9_ISOLATED` | 当前快照没有冻结余额历史，不能据此证明新请求 hold/capture/release 已完成 |
| 任务历史 | 0 | 0 | `DC9_ISOLATED` | 插件管理页存在，历史任务和工件权限未得到历史数据证明 |

## 4. 用户截图到当前前端的锚点核对

### 4.1 工作台与钱包

| 用户锚点 | 当前实现 | DC9 证据 | 判定 |
| --- | --- | --- | --- |
| 工作台显示个人余额、实际消费、调用次数、Token、套餐和邀请卡 | `features/dashboard/components/overview/workspace-overview.tsx`，读取 workspace、summary、subscriptions、邀请接口 | `logs=0`、`workspace_usage_attributions=0` | **P0**。布局可用，数据源为空会把真实历史显示成零 |
| 团队工作台显示共享余额、周/月额度、成员用量 | `features/workspace/my-team.tsx`，含 members、usage、requests 三个 tab | 团队 7 个，成员限额 46 行已导入，历史 usage 未导入 | **P0**。成员结构已对齐，成本、Token、请求明细不等价 |
| 钱包显示充值、订阅订单、返利卡片和账本 | `features/wallet`、`features/affiliate` | top-ups 112、subscription orders 15、affiliate ledger 82 | **P1**。字段基础已落入目标，真实支付回调、冻结解冻和重复回调尚未证明 |
| 订单入口保持独立页面 | `/orders` 只重定向到 `/wallet?tab=orders` | 源端统一支付订单 127 行 | **P1**。用户仍能找到订单，但管理员订单筛选、退款和查单体验缺失 |

### 4.2 团队和权限

| 用户锚点 | 当前实现 | DC9 证据 | 判定 |
| --- | --- | --- | --- |
| 管理员看到全部团队和 owner、成员数、启停状态 | `features/workspace/supplier-teams.tsx` | 7 个团队，技术分账主体已映射 | **P1**。列表结构可复用，截图中的历史团队数量不能作为当前目标 |
| 团队详情有成员、团队用量、请求明细 | `features/workspace/my-team.tsx` 及 workspace API | 成员限额和使用字段静态存在，归因表为空 | **P0**。请求明细和成本汇总无法回放 |
| member Key 只能读自己提交的任务 | task/plugin API 按 `workspace_user_id` 隔离 | 当前 `tasks=0`，没有历史任务可验证 | **P1**。权限方向符合预期，必须补 owner/member 实际任务和工件 404/403 测试 |
| 团队 Key 可以调用图片、视频和任务 | 原生 endpoint、task plugin 和 workspace scope 已接入 | `REAL_E2E` 未完成 | **P0**。代码入口存在，不能把静态测试当作能力放行 |

### 4.3 用户管理与返利

| 用户锚点 | 当前实现 | DC9 证据 | 判定 |
| --- | --- | --- | --- |
| 用户管理显示昵称、注册邮箱、注册站点、邀请人、登录名和余额 | `features/users/components/users-columns.tsx` | 281 个非空 `registration_site` 逐用户相等，源端 `display_name` 为空 | **P1**。建议明确列名为登录账号，昵称采用 `display_name` 回退值 |
| 返利卡显示可用、冻结、累计和邀请额度 | affiliate summary 与 wallet card | 82 条 ledger 已对账，`frozen_balance` 源端为 0 | **P1**。历史字段已落库，运行时 hold/capture/release 和支付回调未完成 |
| 管理员按用户、订单、交易号查看返利 | `features/affiliate/components/affiliate-ledger-dialog.tsx` 与 API | 82 条账本可回读 | **P1**。接口和分页存在，真实订单归因与重复回调要补 `REAL_E2E` |

### 4.4 使用记录和系统健康

| 用户锚点 | 当前实现 | DC9 证据 | 判定 |
| --- | --- | --- | --- |
| 使用记录显示时间、用户、昵称、注册站点、Key、上游、模型、Token、请求大小、费用和耗时 | `features/usage-logs`，通用字段支持 model、token、request ID、upstream model | `logs=0`，源端历史日志未导入 | **P0**。页面可以显示列，真实行和注册站点筛选语义未对齐 |
| 工作台趋势显示实际消费、调用次数、Token | dashboard summary 与趋势 API | `logs=0` | **P0**。当前会显示零或空状态 |
| 模型可用性网格显示真实成功、失败和未知时段 | `features/monitor`，读取 pricing 和 perf metrics | `perf_metrics=0` | **P1**。网格入口存在，DC9 历史健康状态没有迁移，不能复现截图 |
| 管理员调用记录按站点、用户和模型筛选 | usage logs 只有通用 self/all 及 token、模型、分组、channel 等筛选 | `registration_site` 只在用户表，日志没有等价历史维度 | **P1**。需扩展查询或明确放弃历史站点筛选 |

### 4.5 价卡、模型与视频

| 用户锚点 | 当前实现 | DC9 证据 | 判定 |
| --- | --- | --- | --- |
| 公共首页按通用、图片与视频、其他分组展示模型 | `features/home/components/home-models.tsx` 已有三类分组测试 | `/api/pricing` 返回 73 个公开模型 | **P1**。需要以 DC9 pricing 表逐模型核对公开 allowlist |
| 价卡展示 GPT 1.25 折、Claude 2.4 折、Gemini 1.6 折及倍率 | `PricingBrandHeader` 和 `realyu-pricing-catalog.ts` 有展示值 | 源端 135 条渠道价目、171 条价区间，实账未跑 | **P0**。展示值必须由倍率数据库和实际账单证明，不能只依赖前端常量 |
| 价卡媒体入口稳定为图片、视频、语音与音乐 | `/pricing` 当前 `all/text/image/video/audio` 五 tab，音频标签为 Audio & Music | 截图和首页采用 `通用/图片与视频/其他` 口径 | **P1**。需要统一分类契约、模型识别和空结果测试 |
| 视频价卡按模型、分辨率、秒价和示例费用展示 | pricing task matrix 支持 usage schema 和 task price | 源端有视频计价区间，真实请求未完成 | **P1**。通用详情可用，截图中的视频专属首页交互没有等价证据 |
| 工作台有视频消费、出片数、秒数和按模型分布 | dashboard 只有通用 workspace overview，未发现专用视频 overview 组件 | 视频历史未导入 | **P1**。需补视频聚合 API 或明确采用旧页面冷存档 |
| 图片、视频和任务统一走一把 hybrid Key | endpoint 和 token group 代码存在 | 只有模型列表回读，`REAL_E2E` 未完成 | **P0**。需要普通、owner、member 的五类真实调用和结算矩阵 |

## 5. 需要重派的任务

### P0 重新派发

1. **历史使用数据适配器**。以 DC9 冻结快照为输入，迁移或挂接 logs、usage attribution、billing dedup、团队归属、注册站点维度和管理员聚合。输出逐表计数、时间高水位、重复导入结果和 UI 回读截图。
2. **模型倍率与真实账单**。将源端 channel pricing、pricing intervals、group ratio、account rate multiplier 和公开模型 allowlist 对齐到目标。对 GPT、Claude、Gemini、DeepSeek、图片和视频各做一成功一失败账单样本，保存扣款前后余额和日志 ID。
3. **普通、owner、member Key E2E**。每种 Key 调用文本、图片、视频、音频和任务。验证请求权限、余额预扣、最终扣款、失败退款、日志归属、团队限额、任务工件权限和成员互读拒绝。
4. **管理员订单兼容层**。把 127 笔源订单统一映射成只读订单视图，保留订单类型、站点、支付方式、状态、金额、到账金额、退款状态和查单字段。前端补筛选、详情和退款入口的权限保护。
5. **公告历史兼容层**。保留 8 条公告正文、targeting、时间语义和 521 条已读关系。可以新增适配表，也可以提供只读归档 API。当前 options 内容只能作为首发公告列表，不能当作历史等价迁移。
6. **视频专用聚合和历史回读**。为工作台提供视频消费、成功出片数、总秒数、模型分布和最近任务，统一使用 native task usage。旧视频桥只有在该链路和媒体 E2E 完成后才能停用。

### P1 重新派发

1. 统一价卡入口契约，决定首页和 `/pricing` 是否都采用 `通用/图片与视频/其他`，并给每个模型固定 modality、usage schema 和空结果行为。
2. 补 registration site、scope、actor、team、upstream route 的 usage 查询字段，或者在产品文档中明确历史 usage 只保留通用字段。
3. 补 monitor 的历史 perf metrics 导入或生成明确的迁移边界。空指标必须显示“无历史数据”，不能伪装成供应商异常。
4. 补用户页的登录账号和昵称列名测试。源端 `display_name` 为空时，昵称回退应可解释且不覆盖登录名。
5. 补团队邀请、closed invite 归档和 removed member 的只读历史边界。源端 6 个 invite，目标当前 5 个活跃或可用 invite，需要记录关闭项。

### P2 保留为后续

1. OAuth 按用户决定暂不启用。DC9 没有 antigravity 或 Type 59 OAuth 行，不能把 OAuth 作为当前前端缺口。
2. 当前 DC9 `user_platform_quotas=0`、`frozen_balance=0`、图片批处理历史为 0。可以延后历史数据迁移，但新能力正式开放前必须完成额度窗口和 hold/capture/release 运行时实现。
3. synthetic preview 数据库和早期 fixture 只能作为代码回归证据。它们应保留为审计快照，不能继续作为用户数据验收源。

## 6. 前端验收边界

### `DC9_ISOLATED` 必须通过

- 使用原账号登录后，用户 ID、登录账号、昵称、注册站点、价卡站点、余额、套餐、邀请人和 Key 数量与 DC9 逐用户回读相等。
- 管理员用户列表、团队列表、团队成员表、钱包订单和返利账本的总数与 DC9 相等。
- 首页和 `/pricing` 的公开模型集合、模型分类、折扣展示和任务计价项与目标 pricing manifest 相等。
- 团队成员用量页对没有历史日志的成员明确显示空数据，而不是把空值解释为零成本成功。

### `REAL_E2E` 必须通过

- 普通、团队 owner、团队 member Key 各完成文本、图片、视频、音频和任务请求。
- 每次请求完成成功扣款、失败退款、usage log、scope、团队限额和真实倍率核对。
- 视频长任务完成取消、重试、服务重启恢复、工件权限、成员互读拒绝和公网脱敏。
- [ZPay](https://zpayz.cn) 小额微信支付完成金额绑定、查单、完成回调、重复回调幂等和返利归因。
- 真实 [RealYu API](https://api.realyu.fun) 与 3310 的同模型、同分辨率、同秒数账单差异在预设阈值内。

### 明确不能当作放行证据

- 价卡组件单元测试通过。
- synthetic fixture 的数据库 reconcile 通过。
- `/api/pricing` 能返回模型列表。
- 页面能打开但历史日志、健康指标和订单详情为空。
- 只做 `/v1/models` 回读，没有真实调用和真实扣款。

## 7. 最终判断

当前前端可以采用 [New API](https://github.com/QuantumNous/new-api) 原生页面骨架，并继续复用已经完成的用户字段、团队布局、返利入口和动态价卡组件。以 DC9 为唯一数据源后，历史使用、团队归因、公告已读、管理员订单、视频专用聚合和真实倍率账单成为首要缺口。前端任务应按上述 P0/P1 重新派发，前端显示调整可以并行，数据适配和后端 E2E 先于最终视觉验收。

本审计不支持当前切换放行。下一次放行评审至少需要一份 DC9 同一冻结窗口的迁移回读报告、一份历史 usage/公告/订单兼容报告，以及一份普通、owner、member 五类能力的 `REAL_E2E` 和账单证据。

## 8. 3310 隔离目标只读探针

本次只做不带凭据的公开接口探针，结果用于确认前端入口和公开数据形状。

| 请求 | 结果 | 证据标签 | 说明 |
| --- | --- | --- | --- |
| `GET http://127.0.0.1:3310/api/pricing` | HTTP 200，`data=73`，`pricing_version=a42d372ccf0b5dd13ecf71203521f9d2` | `DC9_ISOLATED` | 公共价卡入口可用，仍需和源端价目逐模型核对 |
| `GET http://127.0.0.1:3310/api/status` | HTTP 200，公告 8 条，公告开关开启 | `DC9_ISOLATED` | 公告内容能显示，`announcement_reads` 仍未迁移 |
| 未带认证请求 `GET http://127.0.0.1:3310/v1/models` | HTTP 401 | `DC9_ISOLATED` | 公开模型列表保持认证边界。带真实普通、owner、member Key 的回读属于 `REAL_E2E`，本审计不代替该测试 |

该探针没有访问登录态、管理令牌、API Key 或供应商接口，也没有产生扣款和任务。
