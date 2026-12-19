# RealYu 迁移到 [New API](https://github.com/QuantumNous/new-api) 的上线前开发与验收总计划

本文件把 [Sub2API](https://github.com/Wei-Shaw/sub2api) 到 [New API](https://github.com/QuantumNous/new-api) 的用户面、数据面、图片视频能力和上线门禁合并成一个执行基线。目标是保留 [RealYu API](https://api.realyu.fun) 当前用户体验，同时把请求、路由、计费、任务和媒体内核迁移到 [New API](https://github.com/QuantumNous/new-api)。

本文件基于候选分支 `codex/realyu-newapi-rebased-20261218`，当前基线提交为 `7ed1cf06347bb5dc96085481ec4d70941fe93d95`。候选代码和生产快照必须分开解释。候选能通过静态检查或本地测试的能力，不能直接当作生产迁移已完成。

## 1. 已确认的产品边界

| 项目 | 本轮决定 |
| --- | --- |
| Antigravity OAuth | 暂不使用，也不迁移。Type 59 记录可保留审计信息，但必须停用、不得参与路由、不得进入公开模型和价卡。 |
| 用户 Key | 保留当前一把 `sk` hybrid key 调用文本、图片和视频的统一体验。Claude、GPT、Gemini、DeepSeek、图片和视频都必须用同一把普通用户 Key 做端到端验收。 |
| 视频内核 | 继续使用候选 [New API](https://github.com/QuantumNous/new-api) 的 `/v1/videos`、Responses、任务插件、工件和媒体代理链路，统一旧视频桥接入口。 |
| 图片内核 | 优先接入候选 [New API](https://github.com/QuantumNous/new-api) 原生 Images、Responses 和任务插件能力。旧 `lab/image_bridge.py` 只保留为实验回归样例和应急 fallback。 |
| 管理后台 | 复用 [New API](https://github.com/QuantumNous/new-api) 管理后台能力。注册站点、昵称、邀请人、返利和站点范围等 RealYu 自定义字段必须补齐，不能以后台页面能打开作为迁移完成。 |
| 首页与价卡 | 继续使用 [New API](https://github.com/QuantumNous/new-api) 动态模型和价卡基础能力，补齐旧站点必要的公开目录、视频价卡和站点归属语义。 |

## 2. 当前证据与限制

### 2.1 候选分支

- 候选路径为 [`C:/srv/realyu-newapi-rebased-20261218`](C:/srv/realyu-newapi-rebased-20261218)。
- 已具备统一的渠道、Responses、Images、Videos、Tasks、插件、工件和团队计费骨架。
- 已有迁移脚本 [`lab/migrate_sub2api_db.py`](C:/srv/realyu-newapi-rebased-20261218/lab/migrate_sub2api_db.py) 与上游同步脚本 [`lab/sync_sub2api_upstreams.py`](C:/srv/realyu-newapi-rebased-20261218/lab/sync_sub2api_upstreams.py)。
- 当前候选没有完整生产迁移快照。`lab/results` 中的早期结果只有小样本用户、Key 和日志证据，旧 rc 版本的矩阵不能代替本次 rehearsal。

### 2.2 生产快照

- 最近维护快照显示候选生产任务处于禁用状态，当前没有监听服务，后端与桥接探针没有通过。
- 当前释放根目录来自早期版本，不能证明候选分支已经线上接管。
- 迁移前必须重新做只读快照、全量 dry-run、目标库回读和公网入口复验。

### 2.3 已完成验证

| 验证 | 结果 |
| --- | --- |
| Type 59 同步与迁移单元测试 | `test_sync_sub2api_upstreams` 11/11 通过。与 `test_migrate_sub2api_db` 合计 13/13 通过。 |
| Python 编译与 diff 检查 | 通过。 |
| Go 构建 | `GOWORK=off go build ./...` 通过。 |
| Go 静态检查 | `GOWORK=off go vet ./...` 通过。 |
| 团队、工作区、订阅定向测试 | 通过。 |
| 前端类型检查 | 1,598 个文件通过。 |
| 前端构建 | 通过。 |
| 前端全量测试 | 263 个文件中 5 个文件失败，合计 168 个测试失败。失败集中在 usage、icon、command menu、model badge 和 dashboard 夹具，需要在发布门禁前处理。 |
| Go 全量测试 | 存在一个 Windows 网络错误断言失败，`relay/channel/TestUpstreamGetBody_HTTP2CannotRetryWithoutGetBody` 单独运行可通过。需要修复测试环境或代码行为后再放行。 |

## 3. Type 59 OAuth 停用规则

实现位置在 [`lab/sync_sub2api_upstreams.py`](C:/srv/realyu-newapi-rebased-20261218/lab/sync_sub2api_upstreams.py) 与 [`lab/test_sync_sub2api_upstreams.py`](C:/srv/realyu-newapi-rebased-20261218/lab/test_sync_sub2api_upstreams.py)。

### 3.1 规则

1. `platform=antigravity` 且渠道类型为 Type 59 时，始终生成 `status=2`。
2. 即使账号状态 active、可调度且已绑定分组，也不能进入路由。
3. 这类记录不进入 `enabled_public_models`，不进入公开模型和价卡。
4. `_meta.oauth_deferred=true` 与 `defer_reason=antigravity_oauth_deferred` 保留审计原因。
5. `antigravity_bridge_url` 生成的模板也必须停用。
6. live apply 跳过停用 OAuth 记录，不检查空 API Key、不创建渠道、不进入状态批量更新。
7. dry-run 和 live apply 都报告 `oauth_deferred_skipped`。
8. 普通非 deferred 渠道的空凭据仍然报错，防止真实渠道静默生成空 Key。

### 3.2 二次验收结论

该规则已经通过 active、schedulable、已分组、带桥地址、脱敏和无 API Key 的回归用例。OAuth 本轮不迁移，后续若要启用，必须另立设计、真实上游验证、密钥轮换和回滚方案，不能直接删除停用守卫。

## 4. 用户体验不变的核心不变量

| 不变量 | 验收口径 |
| --- | --- |
| 一把普通用户 Key 覆盖全部公开能力 | 同一个 Key 依次调用 Claude、GPT、Gemini、DeepSeek、Images 和 Videos，模型、协议、余额、用量和错误语义都可回读。 |
| 公开模型只来自启用渠道 | `/v1/models`、首页、价卡、文档和模型筛选不能出现停用 Type 59、私有 SKU、内部别名或供应商名称。 |
| 用户计费保持一致 | 输入、输出、缓存读写、图片数量、视频秒数、分辨率、失败退款和重试扣款都与旧站价卡逐笔对齐。 |
| 任务结果可持续访问 | 提交、进度、查询、完成事件、工件列表、内容下载、HEAD、Range、过期 capability 和重启恢复有确定行为。 |
| 管理字段不丢失 | 注册站点、显示昵称、邀请人、邀请返利、站点价格归属和团队范围均可迁移、回读和管理。 |
| 供应商保持内部 | 成功、失败、SSE、任务查询、图片 JSON、视频内容、账单、公开页面和文档不出现供应商名、账号标识、渠道地址、签名 URL 或内部 SKU。 |

## 5. 字段与管理后台迁移矩阵

| [Sub2API](https://github.com/Wei-Shaw/sub2api) 语义 | 候选 [New API](https://github.com/QuantumNous/new-api) 状态 | 上线要求 |
| --- | --- | --- |
| `registration_site` | `model.User`、Admin DTO、迁移脚本和前端均缺失 | P0 新增列、索引、注册入口写入、管理员筛选、导出、站点范围控制和回读测试。 |
| `pricing_site` | 只用于选择 `group`，原始字段和不可变站点归属丢失 | P0 保留原字段或可审计等价物，禁止仅用 group 推断注册站点。 |
| 旧登录名 | 迁移脚本已有 legacy identity 回退逻辑 | 全量 rehearsal 验证大小写、重复邮箱、删除用户和登录回读。 |
| `display_name` | 候选已有并能承接旧显示名 | 需要确认它是否就是用户所说的昵称。若登录名和昵称需要并存，应新增独立 `nickname` 字段。 |
| `inviter_id` | 候选已有，部分 synthetic team 归因会清零 | 保留原始归因备份，报告被清零行数，回读邀请链。 |
| `aff_code`、`aff_count`、`aff_quota`、`aff_history` | 候选已有基础字段 | 只能证明汇总迁移，不能证明旧返利账本迁移。 |
| 冻结额度、返利率、订单返利 ledger | 候选没有等价表和后台视图 | P0 决定迁移明细或明确降级。继续承诺旧返利前必须补 ledger、订单归因、冻结状态和管理员审计。 |
| `RealYuScope` personal/team | 候选有底层 workspace 关系，Key 页面缺同等展示 | P0 补 scope、团队名称、可配置性和扣款归属展示。 |
| 团队 member Key 的视频与任务权限 | 当前 middleware 拒绝非 owner，视频文档承诺 team key | P0 统一产品策略。若延续旧体验，补真实成员权限与任务归属。若明确不支持，必须同步文档、首页、Key 页面和错误码。 |

旧字段证据和页面矩阵见 [`REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md)。

## 6. 图片与视频统一架构

详细证据见 [`IMAGE-VIDEO-MIGRATION-RESEARCH.md`](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md)。

### 6.1 已具备的部分

- `/v1/images/generations`、`/v1/images/edits`、`/v1/responses`、`/v1/videos`、`/v1/tasks` 和工件内容路由已经进入候选统一路由层。
- Alibaba、Doubao 及多个任务插件已经声明 Images、Responses 或 OpenAI Video 能力。
- `realyu-video` 已有公开模型、分辨率、时长、任务状态、进度、工件和内容代理逻辑。
- 视频结果可以走宿主工件 URL、HMAC capability、Range、HEAD 和 `VideoProxy`。
- 图片和任务计费代码已有预扣、完成结算、退款及用量事实结构。

### 6.2 上线阻塞

1. 宿主没有统一清洗插件 metadata。Alibaba 会返回 `artifactData(task)`，Doubao、`realyu-video` 和多个插件仍返回 `metadata.vendor`。供应商信息泄露必须在宿主响应层一次性关闭。
2. 图片请求 `b64_json` 下载失败时会回退为 URL。该行为既可能违反请求格式，也可能泄露签名 URL。上线前应采用失败闭合或宿主短时工件地址。
3. 图片和视频的成功 JSON、SSE、错误 JSON、任务查询和媒体下载要使用同一公开字段白名单。
4. 真实 Key、长任务、取消、超时、重试、重复回调、下载中断和真实账单尚未形成闭环证据。

### 6.3 公开字段白名单

公开结果只允许宿主校验后的 ID、创建时间、公开模型、公开状态、公开进度、工件类型、MIME、宽高、时长、token、图片数量和视频用量。`metadata` 默认返回空对象。上游 URL、签名参数、节点、内部 SKU、供应商名、成本字段和原始错误 body 必须丢弃。

## 7. 价卡、订阅与使用记录

### 7.1 当前目标

用户给出的目标是 Claude 2.4 折、GPT 1.25 折、Gemini 1.6 折、DeepSeek 8 折，其他视频模型约 5 至 8 折。本文暂按中文“折”解释为倍率 0.24、0.125、0.16 和 0.8。GPT 1.25 折与 Gemini 1.6 折的含义需要产品确认，不能直接写入生产数据库。

### 7.2 当前证据

- [`lab/realyu-pricing-20260924.json`](C:/srv/realyu-newapi-rebased-20261218/lab/realyu-pricing-20260924.json) 是 2026-09-24 的旧文字价卡快照，不能覆盖当前图片、视频和用户目标倍率。
- 旧套餐文档存在两组六档历史卡，分别是 ¥98/198/398/698/1398/2598 与 ¥99/199/399/899/1799/2599。生产权威还没有锁定。
- 候选 [New API](https://github.com/QuantumNous/new-api) 具备动态计价表达式、图片缓存、任务用量和分组倍率能力。能力存在不等于旧价卡已逐笔一致。
- 通用 usage log 能承载 token、缓存、渠道、模型、组、任务和 funding source。旧站的注册站点、scope、操作者昵称、视频汇总和 legacy/native coverage 仍需要兼容层或明确降级。

### 7.3 价卡验收

1. 先导出权威生产价卡，锁定套餐价格、额度、周期、席位、周限额、币种和每个模型的输入、输出、缓存、图片、分辨率、时长价格。
2. 用同一把普通用户 Key 做 Claude、GPT、Gemini、DeepSeek、图片和视频请求，保存余额前后值、usage log、模型和计费表达式。
3. 对失败、取消、超时、重试和重复回调检查退款与幂等。
4. 价卡页面、首页模型卡、`/v1/models`、usage 明细和实际扣款必须来自同一份数据库配置。

## 8. 开发任务拆分与当前状态

| 任务 | 交付物 | 状态 |
| --- | --- | --- |
| Type 59 OAuth 强制停用 | 同步守卫、公开模型排除、空 Key 跳过、回归测试 | 已完成，13/13 迁移与同步测试通过 |
| 图片与视频能力探底 | [`IMAGE-VIDEO-MIGRATION-RESEARCH.md`](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md) | 已完成，未修改业务代码 |
| 用户面与数据面探底 | [`REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md) | 已完成，未修改业务代码 |
| registration_site 与站点范围 | User 列、迁移、注册 Host 映射、后台筛选、报表和回读 | 待开发，P0 |
| hybrid key 全模型路由 | 个人 Key 全链路，团队 owner/member 策略和任务归属 | 待定策略后开发，P0 |
| 公开 metadata 清洗 | 宿主统一白名单、图片 b64 失败闭合、供应商扫描测试 | 待开发，P0 |
| 邀请返利账本 | 旧 affiliate ledger、返利率、冻结状态、订单归因和后台视图 | 待定是否保持旧返利后开发，P0 |
| 价卡与套餐校准 | 权威快照、数据库表达式、页面、账单和退款回读 | 待产品确认价格后开发，P0 |
| usage 兼容层 | site、scope、actor、昵称、视频汇总、legacy/native coverage | 待定历史保留范围后开发，P1 |
| 首页和文档补齐 | 视频分辨率价卡、时长试算、Key 范围文案和失败扣费说明 | 待定体验范围后开发，P1 |
| 严格后端冒烟 | A1-A16 用例、隔离数据、实账和脱敏扫描 | 待执行，发布门禁 |

## 9. 后端严格冒烟门禁

每个用例都要保存请求模型、Key scope、用户和团队、扣款前后余额、日志 ID、任务最终状态和响应摘要。报告中不得写入明文 Key、签名 URL、供应商域名或账号标识。

| 编号 | 场景 | 必须通过的断言 |
| --- | --- | --- |
| A1 | `/v1/models`、首页和价卡 | 只出现启用公开模型，Type 59 OAuth、私有 SKU、内部别名和供应商信息均不存在。 |
| A2 | Images `n=1` URL | 返回宿主工件地址，日志和图片数量一致，不含上游签名参数。 |
| A3 | Images `n=1` `b64_json` | 返回真实 base64 和正确 MIME。下载失败时请求失败闭合，不回退上游 URL。 |
| A4 | Images `n=2` 与部分失败 | 部分成功策略、预扣、结算、退款和日志数量一致。 |
| A5 | Images edit | multipart、参考图、mask、尺寸和不支持组合有稳定结果，错误不泄露原图和上游 body。 |
| A6 | Images stream | 支持的模型输出稳定完成事件和终止事件，不支持时返回稳定错误。 |
| A7 | Responses 图片工具 | 输入图、生成、编辑、流式、非流式和 response 查询结果一致，metadata 只有白名单字段。 |
| A8 | Video 文生视频 | 提交、进度、完成、查询、工件和内容下载贯通，只返回宿主内容地址。 |
| A9 | Video 图生视频与 remix | 输入图权限、尺寸、时长、remix 关系和最终工件一致。 |
| A10 | 视频下载 | GET、HEAD、Range、过期 capability、失败任务、重复读取、跨域重定向均符合策略。 |
| A11 | 任务重复与回调 | 重复请求、轮询和回调不重复创建、不重复扣费，取消和超时有确定退款。 |
| A12 | 个人 Key、团队 owner Key、团队 member Key | 按最终产品策略验证五类能力、扣款 owner、actor、周限额、scope 和日志归属。 |
| A13 | 余额、订阅、钱包和分组倍率 | 文本 token、图片数量、视频秒数、分辨率、失败退款和渠道用量一致。 |
| A14 | 全链路脱敏 | 成功、异常、SSE、任务查询、工件列表、图片 base64、视频内容、账单和公开文档均无内部供应商信息。 |
| A15 | 重启与回滚 | 任务可继续查询或进入确定失败，回滚不破坏已有工件、账单和 capability。 |
| A16 | 小样本并发 | 图片、短视频和 Responses 并发观察 p50、p95、失败率、接管、重复扣费和超时。 |

## 10. Cutover 与回滚顺序

1. 从只读快照开始，保存源库哈希、行数、模型集合、价卡、用户字段和渠道映射摘要。
2. 在隔离目标库执行 dry-run，确认 registration_site、pricing_site、display_name、inviter、Key、订单、返利和日志的逐列差异。
3. 先修 P0 字段、权限、metadata、图片 b64 语义和价卡，不以页面能打开作为放行条件。
4. 在候选环境执行 A1-A16，保存脱敏报告和账单前后值。真实 Key 验收必须覆盖普通用户和团队 owner/member。
5. 先按只读或小流量方式观察模型列表、错误率、p95、扣款和任务工件，再切换主入口。
6. 保留旧站路由和数据库备份，设置明确回滚点。出现模型错配、价卡错配、供应商泄露、重复扣费或任务工件丢失时立即恢复旧入口。
7. 切换后从公网入口重新验证登录、注册、Key、首页、文档、Images、Videos、usage、订单和管理员后台。

## 11. 必须由产品确认的问题

1. `registration_site` 是否必须作为不可变字段长期保留。站点集合是否只有 `main` 与 `iplk`，还是包含图片和视频入口。该字段是否同时决定登录后的价卡、模型目录和后台范围。
2. 用户所说的昵称是否等同候选 `display_name`。如果登录名和昵称要并存，是否新增独立 `nickname`。
3. 团队成员 Key 是否必须和个人 Key 一样调用图片、视频和任务插件。若答案为是，当前 middleware 限制必须列为 P0 修复。若答案为否，前端文档和 Key 页面必须同步收窄。
4. 20% CNY 邀请返利是否继续有效。是否迁移历史返利明细、订单 ledger、冻结额度和管理员调整记录。
5. 六档套餐以哪一组价格为生产权威。套餐额度、28 天周期、席位和周限额是否完全保持。
6. Claude 2.4 折、GPT 1.25 折、Gemini 1.6 折和 DeepSeek 8 折中的“折”是否分别按 0.24、0.125、0.16 和 0.8 解释。视频模型按模型、分辨率和时长的最终价卡是什么。
7. 旧 usage 明细需要保留多久。是否必须继续提供站点、scope、操作者昵称、上游路由、视频 overview 和 legacy/native coverage 查询。
8. 首页是否必须保持旧视频分辨率价卡、官方价对比和时长试算器。

在上述问题确认前，可以继续完成代码探测、字段方案、测试夹具和脱敏修复。生产切换与价卡写入必须等待这些口径收敛。
