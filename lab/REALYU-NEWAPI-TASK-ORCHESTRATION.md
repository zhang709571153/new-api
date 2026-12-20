# RealYu → [New API](https://github.com/QuantumNous/new-api) 迁移任务编排

## 目标

在用户体验保持不变的前提下，把 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的用户、模型、图片、视频、语音与音乐、团队 Key、订单、返利和公告能力迁移到 [New API](https://github.com/QuantumNous/new-api) 内核。当前站点承诺是一把 hybrid key 可以调用文本、图片、视频和任务能力。上线前必须用同一用户 Key 做端到端调用与结算核对。

## 主线与分支

| 任务线 | 负责人 | 交付边界 | 合并门槛 |
|---|---|---|---|
| 后端主线 | 当前主对话 | 模型路由、倍率数据库、调用 API、图片/视频/任务插件、团队成员范围、账单、邀请返利、ZPay、迁移 ETL、供应商脱敏和冒烟测试 | Go 包测试、账单数学测试、回调幂等测试、迁移 SQLite rehearsal、真实环境只读探测 |
| 前端迁移分支 | 独立前端对话 | 复用 [New API](https://github.com/QuantumNous/new-api) 原生页面骨架，适配 [Sub2API](https://github.com/Wei-Shaw/sub2api) 布局、价卡、钱包、公告、返利和后台页面 | 只消费已经通过契约测试的 API。不得为了页面方便改变后端字段语义 |
| 价卡与公告模块 | 已并入后端迁移材料 | 价卡政策、历史公告 ETL、公告显示 helper、三类媒体入口测试 | 价格预检通过，公告数量和 active 状态在源快照回读一致 |
| ZPay 微信支付模块 | 独立后端模块 | ZPay 配置选择、GET 查单、回调签名后 provider 二次核验、本地订单金额和支付方式绑定、重复通知幂等 | provider 查询失败、金额不一致、方式不一致和 RSA 配置均 fail closed |
| 邀请返利模块 | 独立后端模块 | frozen quota、用户返利率、订单归因、ledger、转余额、到期解冻、用户和管理员查询 | 并发回调只生成一条 accrual，事务回滚不留下半笔账，迁移逐笔 reconcile |

## 调度规则

1. 后端主线先定义稳定的请求、响应、权限和账单契约。
2. 分支任务只修改自己的模块，发现协议缺口时提交契约变更提案，由主线统一落地。
3. 前端分支只接入已经存在的接口，禁止在前端模拟成功支付、模拟返利或绕过管理员权限。
4. 每个分支必须提供提交、文件清单、测试命令、测试结果和未完成依赖。
5. 主线在合并前重新运行包级测试、迁移 rehearsal、前端构建和安全扫描。

## 编排审查结论

当前拆分是合理的，原因是后端主线掌握唯一的契约与结算真相，独立前端对话只消费已稳定的接口。为避免多个对话同时改同一层，采用下面的依赖顺序。

```text
契约冻结
  ├─ Type 59 OAuth 停用与公开模型过滤
  ├─ 模型倍率、媒体能力和团队 actor/scope
  ├─ 返利账本、支付回调和迁移 reconcile
  └─ 公开响应脱敏与错误语义
          ↓
后端包级测试 + SQLite rehearsal + 价卡预检
          ↓
独立前端对话接入 [New API](https://github.com/QuantumNous/new-api) 原生页面骨架
          ↓
页面构建、契约测试、普通用户视角回归
          ↓
[RealYu API](https://api.realyu.fun) 只读探测、真实小额计费、ZPay 支付和团队五类能力验收
```

模块交付采用以下边界。

| 模块 | 任务输入 | 主线验收输出 | 允许前端依赖 |
|---|---|---|---|
| 模型与 API | 上游快照、渠道映射、倍率策略 | 模型列表、请求协议、失败降级、扣款事实 | 模型列表、调用错误和用量接口 |
| 团队与媒体任务 | workspace、成员 Key、插件路由 | owner/member scope、actor、图片/视频/任务、工件权限 | 团队 Key、任务列表和工件页面 |
| 返利与支付 | 源 ledger、订单、支付设置 | 冻结、解冻、订单归因、幂等回调、余额转移 | 返利工作台、订单状态和钱包页面 |
| 迁移与公开面 | 只读源快照、公开字段白名单 | ETL、逐笔 reconcile、Type 59 过滤、供应商脱敏 | 用户、价卡、公告和后台展示 |

主线负责解决协议缺口和所有会影响扣款、权限或数据迁移的问题。分支任务只能提交模块变更和测试证据，不能在页面中模拟后端成功状态。前端对话完成后，主线会按上述顺序做二次验收，再决定是否合并。

## 当前任务状态

| 任务 | 状态 | 现阶段结论 |
|---|---|---|
| Type 59 OAuth 停用 | 已完成，已回收 | OAuth 按决定延后，Type 59 保留审计状态，公开模型、价卡和 apply 路径均排除 |
| 模型同步、倍率与价卡预检 | 已完成，已回收 | Claude、GPT、Gemini、DeepSeek 目标倍率已写入策略，套餐六档预检 fail closed，视频分辨率和时长等待源价卡回读 |
| 图片、视频、任务与团队成员范围 | 已完成，已回收 | 成员 Key、actor、workspace scope 和工件权限已有定向测试，仍需真实 Key 五类能力验收 |
| 注册站点与用户字段 | 已完成，已回收 | `registration_site` 与 `pricing_site` 由服务端/ETL 保留，普通更新不可覆盖，完整源快照回读仍是发布门槛 |
| 邀请返利账本 | 已完成，已回收 | frozen quota、用户返利率、订单归因、幂等、解冻、转余额和管理员 API 已落地，源策略缺失时 ETL 阻断 |
| ZPay 微信支付 | 已完成，已回收 | HTTPS provider 查单、金额、方式、订单号绑定和重复通知幂等已有测试，真实小额订单未执行 |
| 历史公告 | 已完成，已回收 | 源公告转换和通知 UI helper 已落地，源快照数量、时间和 active 状态仍需回读 |
| 原生前端迁移 | 独立对话已完成定向交付，主线复核中 | 返利账本、钱包、注册站点和管理员入口已落地，5 个定向 Vitest 文件 41/41、Rsbuild 和生产文件定向 oxlint 通过，Bun 当前不可用，完整 controller 包测试仍未形成通过证据 |

已回收的 agent 不再并行修改同一模块。任何新发现先提交到后端主线的契约缺口清单，再由主线决定是否重新派发小任务。

## 后端主线当前状态

- Type 59 Antigravity OAuth 行已强制停用，公开模型列表、价卡和桥接模板均排除。OAuth 按用户决定延后。
- `registration_site` 记录注册 Host，`pricing_site` 独立保留价卡站点，普通更新不能覆盖，迁移和管理员查询保留这两个字段。
- 团队成员 Key 可进入图片、视频和任务接口，任务保存 `workspace_user_id` 并按成员隔离查询。账单归属仍按 owner 和团队额度规则核对。
- `AffiliateLedger`、`aff_frozen_quota`、用户专属返利率、订单归因、幂等 accrue、解冻和转余额已落地。
- ZPay 微信支付已加入独立查单和本地订单绑定。生产查单只接受 HTTPS ZPay endpoint。
- 图片协议输出只保留宿主定义的公开字段，插件 metadata 不会直接进入下游响应。
- Type 60 音频请求已复用 OpenAI adaptor，Suno 音乐继续走原生 task plugin。Type 60/61 remix 已补 task plugin context 注入。
- 历史原生插件债务已完成审计。图片、视频、Responses、任务、工件和请求插件统一走 [New API](https://github.com/QuantumNous/new-api) 宿主，旧 `.s2plugin`、旧视频桥和旧图片桥不再是生产主路径。`incho`、`typesafe`、Files、Batches、Fine-tunes 和 Images variations 没有现网承诺时保持未激活，不能把全目录安装误判为能力验收。
- 官方插件市场与当前源码已完成版本和 hash 对照。`alibaba`、`doubao`、`vidu` 的 RealYu 定制差异有单独记录，Gemini helium thinking-level 上游补丁已应用并通过 `relaykit` 全量测试。
- 历史公告和六档套餐已加入 ETL。六档金额固定为 ¥98、¥198、¥398、¥698、¥1398、¥2598。视频分辨率、时长价卡仍需以当前源库回读，不使用旧归档替代。

## 合并前阻塞项

| 阻塞项 | 判定条件 |
|---|---|
| 模型和账单 | 每个目标模型的倍率来自数据库，真实请求的扣款与 [RealYu API](https://api.realyu.fun) 对齐 |
| Hybrid key | 同一个人 Key 和团队成员 Key 分别通过文本、图片、视频、任务请求，成功、失败、轮询和下载路径均通过 |
| 返利 | 源快照有 `affiliate_enabled`、全局返利率、冻结期和逐笔 ledger。目标用户余额、冻结余额、历史余额和 ledger 完全回读 |
| 支付 | ZPay provider 查单、金额、方式、trade number 和本地订单一致。并发重复回调只充值一次 |
| 迁移 | 价格预检、用户、Key、团队、订单、返利 ledger 和公告 reconcile 全部通过 |
| 保密 | 普通用户视角检查成功响应、错误响应、流式事件、任务、媒体下载、账单、公开模型页和文档，不出现供应商账号、Key、内部路由或签名参数 |

## 主线最新复跑

- 前后端当前工作树已重新 build，服务重启于 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/)，状态和首页均返回 200。支付方式解析已兼容数字 `min_topup`，定时 options sync 不再因迁移 JSON 类型失败。
- Synthetic 数据库 apply、二次 apply、pricing_site、registration_site、兼容字段和逐笔 AffiliateLedger reconcile 在 [`current-db-rehearsal-rerun.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-rerun.json) 中为全通过。
- 普通、团队 owner 和团队 member Key 的模型列表、chat、Responses、图片、视频、任务和音频冒烟结果在 [`current-backend-five-capability-smoke.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-backend-five-capability-smoke.json)。当前预览库只有普通 Key 和团队 owner Key，普通账户没有余额，owner 使用不可达 synthetic 上游。成员 scope 由定向 controller 测试覆盖，团队成员读取自己提交的任务返回 200，读取其他成员提交的任务返回 404。这份报告不能作为真实调用和账单通过证据。
- `user_platform_quotas` 的运行时 eligibility、窗口和 usage flusher，以及 `frozen_balance` 的图片批处理 hold/capture/release 仍是生产切换阻塞。旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 快照出现对应非空数据时，不得依赖仅迁移字段放行。

## 资料

- [主线工作区记忆](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MAINLINE-MEMORY.md)
- [跟随 New API 社区能力的升级方案](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md)
- [初始需求对齐与进度](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-REQUIREMENTS-ALIGNMENT-STATUS.md)
- [迁移开发计划](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MIGRATION-DEVELOPMENT-PLAN.md)
- [用户面与数据面调研](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md)
- [价卡与公告对账](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-PRICING-ANNOUNCEMENT-MIGRATION-RECONCILIATION.md)
- [ZPay 微信支付迁移](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-ZPAY-WECHAT-MIGRATION.md)
- [数据库迁移运行手册](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DB-MIGRATION-RUNBOOK.md)



## 事实漂移纠偏门禁（2026-12-19）

- DC9 PostgreSQL 是唯一源事实。任何分支提交必须标记证据等级 `DC9_ISOLATED`、`SYNTHETIC` 或 `REAL_E2E`，不得用 synthetic 数字覆盖 DC9 数字。
- 已完成的偏差审计见 [`REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md)。它纠正了旧任务中 3310、用户数、Key 数、供应商 apply 和 OAuth 事实的混用。
- 当前 DC9 隔离目标已 apply 105 个渠道，3310 已切换到该目标。后续 agent 不得把“供应商拓扑尚未 apply”作为现状，也不得把 `/v1/models` 200 当作真实扣款通过。
- 任务放行仍被历史 usage/幂等/attribution/公告已读、公开 settings、订单源状态、账号级调度与倍率、真实五类请求、长媒体任务、ZPay 和冻结窗口回读阻塞。
- team member 读取其他成员任务返回 404 是预期安全契约，相关测试不得改成跨成员可读。
