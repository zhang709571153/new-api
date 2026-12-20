# [RealYu API](https://api.realyu.fun) 原生插件技术债审计

审计日期为 2026-12-19。审计对象是当前 `C:\srv\realyu-newapi-rebased-20261218` 工作树，基线提交为 `e710150e`。上游 [New API](https://github.com/QuantumNous/new-api) 已配置为 `upstream`，审计时 `upstream/main` 为 `bd900c86`。本报告只做调查和上线边界判断，没有修改业务代码。

## 结论先行

当前候选已经具备一条可以替代旧视频桥的宿主链路。图片、视频、Responses、工件、任务轮询和请求插件都由 [New API](https://github.com/QuantumNous/new-api) 的原生宿主负责鉴权、持久化、重试、用量事实、扣费和媒体访问控制。`plugins/tasks/realyu-video/plugin.js` 是兼容别名插件，应该逐模型迁移到官方内置插件，只有真实上游协议或公开别名仍需要时才保留它。

旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的 `.s2plugin` 是独立进程和 gRPC 包协议，不能直接作为 [New API](https://github.com/QuantumNous/new-api) 的任务插件运行。新宿主使用单文件、同步 ECMAScript 模块和版本化插件生成。迁移行为即可，不能把旧插件运行时、旧 Python 图片桥或旧 Redis 图片作业系统继续作为首发依赖。

本次不能把“插件目录已经存在”写成“功能已经上线”。下列工作仍是上线阻塞。

1. 对完整源快照逐个模型做公开模型、渠道、插件、倍率和价卡的唯一性对账。
2. 以真实上游、真实用户 Key、普通 Key 和团队成员 Key 做文本、图片、视频、任务、音频五类端到端测试，并核对实际扣费。
3. 验证工件 URL、跨团队成员读取、供应商脱敏、插件版本回滚和失败结算。
4. 若旧站仍有用户使用异步图片或批量图片 API，需要在首发前提供兼容路由。当前代码没有证据表明旧的 `/v1/images/generations/async` 和 `/v1/images/batches` 语义已经等价存在。

OAuth 依照用户决定继续延期。Type 59 Antigravity OAuth 必须保持停用和公开模型排除，不能作为本报告的迁移缺口。

## 调查范围和依据

### 当前工作树

- [能力矩阵](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-CAPABILITY-LUT.md)
- [图片和视频迁移调研](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md)
- [音频迁移调研](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-AUDIO-MIGRATION-RESEARCH.md)
- [上游迁移说明](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-UPSTREAM-MIGRATION.md)
- [迁移开发计划](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MIGRATION-DEVELOPMENT-PLAN.md)
- [迁移主线记忆](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MAINLINE-MEMORY.md)
- [需求对齐状态](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-REQUIREMENTS-ALIGNMENT-STATUS.md)
- [任务编排记录](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-TASK-ORCHESTRATION.md)
- [数据库迁移运行手册](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DB-MIGRATION-RUNBOOK.md)
- [冻结余额审查](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-FROZEN-BALANCE-MIGRATION-REVIEW.md)
- [平台配额运行时审查](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-PLATFORM-QUOTA-RUNTIME-REVIEW.md)
- [原生上游和插件能力矩阵](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md)

### 历史 [Sub2API](https://github.com/Wei-Shaw/sub2api) 调研

- [旧内核迁移报告](C:/srv/realyu-sub2api-newapi-kernel-20261211/report.md)
- [旧插件开发协议](C:/srv/realyu-video-detox-20261209/repo/docs/PLUGIN_DEVELOPMENT.md)
- [异步图片任务](C:/srv/realyu-video-detox-20261209/repo/docs/ASYNC_IMAGE_TASKS.md)
- [批量图片 MVP](C:/srv/realyu-video-detox-20261209/repo/docs/BATCH_IMAGE_MVP.md)
- [Codex 图片语义](C:/srv/realyu-video-detox-20261209/repo/docs/OPENAI_IMAGES_CODEX.md)
- [Seedance API](C:/srv/realyu-video-detox-20261209/repo/docs/seedance-api.md)
- [平台 MCP](C:/srv/realyu-video-detox-20261209/repo/docs/mcp.md)
- [可用性监控](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-model-availability.md)
- [错误历史](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-error-history.md)
- [反馈社区](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-feedback-community.md)
- [团队购买](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-team-purchase.md)
- [团队个人资金](C:/srv/realyu-video-detox-20261209/repo/docs/REALYU_TEAM_PERSONAL_FUNDING.md)
- [注册站点和价卡站点](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-pricing-sites.md)

### [New API](https://github.com/QuantumNous/new-api) 原生契约和代码

- [任务插件 API v1](C:/srv/realyu-newapi-rebased-20261218/pluginkit/README.md)
- [任务插件协议路由](C:/srv/realyu-newapi-rebased-20261218/router/task-plugin-protocol-router.go)
- [通用任务路由](C:/srv/realyu-newapi-rebased-20261218/router/task-router.go)
- [视频路由](C:/srv/realyu-newapi-rebased-20261218/router/video-router.go)
- [插件协议宿主](C:/srv/realyu-newapi-rebased-20261218/controller/plugin_protocol.go)
- [图片协议宿主](C:/srv/realyu-newapi-rebased-20261218/controller/plugin_protocol_image.go)
- [插件协议中继](C:/srv/realyu-newapi-rebased-20261218/relay/plugin_protocol.go)
- [原生任务插件目录](C:/srv/realyu-newapi-rebased-20261218/plugins/tasks)
- [兼容视频插件](C:/srv/realyu-newapi-rebased-20261218/plugins/tasks/realyu-video/plugin.js)
- [豆包和 Seedance 插件](C:/srv/realyu-newapi-rebased-20261218/plugins/tasks/doubao/plugin.js)
- [Suno 音乐插件](C:/srv/realyu-newapi-rebased-20261218/plugins/tasks/sunoapi/plugin.js)
- [New API 官方插件市场](https://github.com/QuantumNous/new-api-plugins)
- [New API 插件 API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md)

## 旧架构和新架构的边界

| 维度 | 旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) | 当前 [New API](https://github.com/QuantumNous/new-api) | 上线处理 |
| --- | --- | --- | --- |
| 插件包 | `.s2plugin` 独立进程、gRPC、签名包和静态 UI | 单文件 JS 模块，宿主生成和 ABI 版本管理 | 不迁移旧运行时，只迁移必要的请求转换和解析行为 |
| 任务状态 | 旧站各业务作业表、Redis worker 和自定义回调 | 宿主任务记录、插件生成、轮询和终态结算 | 以宿主任务为唯一事实源 |
| 媒体结果 | 供应商 URL、对象存储和批量 ZIP 混合 | `listArtifacts` 和 `buildContentRequest` 由宿主代理 | 只向用户发宿主签名工件 URL |
| 计费 | 旧业务可能在接收、索引或成功阶段分别结算 | 插件报告用量事实，宿主统一价格表达式和结算 | 价卡和账单必须由宿主对账 |
| 权限 | 业务端点各自检查 owner、team 或 key | Token、task artifact auth 和团队宿主中间件统一检查 | 重点验收成员不能读取其他成员任务 |
| 供应商信息 | 旧错误和下载路径存在暴露风险 | 宿主事件、错误、工件和日志可统一脱敏 | 对成功、失败、流式、任务和下载逐类检查 |

## 当前插件库存和启用原则

下面是工作树中发现的任务插件。版本是源码中的 `meta.version`，并不代表已经绑定渠道或通过真实上游验收。`per_task` 和 `batch` 只描述轮询策略，不能替代公开模型、倍率、权限和供应商配置。

| 插件 | 版本 | 模式 | 角色 | 首发处理 |
| --- | --- | --- | --- | --- |
| `alibaba` | 1.5.1 | `per_task` | Bailian 的 Wan、Qwen 图片和视频 | 只有模型、分辨率、时长和倍率对齐后启用 |
| `doubao` | 1.5.1 | `per_task` | Seedance、Seedream 和 Ark 路由 | 先做 Seedance 旧别名和删除语义实测 |
| `google` | 1.2.0 | `per_task` | Gemini API Veo | 绑定真实 Gemini channel 后启用 |
| `hailuo` | 1.5.0 | `per_task` | Hailuo 视频 | 做长任务、失败和工件验收 |
| `jimeng` | 1.2.0 | `per_task` | 即梦视频 | 做内容和下载权限验收 |
| `kling` | 1.2.1 | `per_task` | Kling 视频 | 做 remix、分辨率和团队 Key 验收 |
| `sora` | 1.1.0 | `per_task` | Sora 视频 | 只在真实 Sora channel 配置后启用 |
| `vertex-ai` | 1.3.1 | `per_task` | Vertex Veo 和 Gemini Omni | 核对视频 token usage 和倍率表达式 |
| `vidu` | 1.2.0 | `per_task` | Vidu 视频 | 做真实长任务和 artifact smoke |
| `xai` | 1.2.0 | `per_task` | xAI 视频 | 核对工具错误、内容审核和脱敏 |
| `realyu-video` | 1.4.0 | `per_task` | RealYu 公共别名兼容层 | P0 只作为官方插件未覆盖模型的临时承接 |
| `sunoapi` | 1.1.0 | `batch` | Suno 音乐和歌词 | P1 做批量状态、音频/封面工件和结算 |
| `auto-reasoning` | 1.0.0 | 请求插件 | 按请求特征选择 reasoning 参数 | 作为请求策略启用，禁止改变团队 scope |
| `content-moderation` | 1.0.0 | 请求插件 | 文本、图片和文件审核 | P1 做拒绝状态、脱敏和无重复扣费 |
| `image-compress` | 1.0.0 | 请求插件 | 图片输入压缩和尺寸约束 | 以图片编辑和多图请求 fixture 验证 |
| `param-override` | 1.0.0 | 请求插件 | 管理员配置的参数覆盖 | 验证规则顺序、模型范围和审计日志 |
| `request-filter` | 1.0.0 | 请求插件 | 请求规则拒绝 | 验证绕过、错误脱敏和团队 Key scope |
| `request-redact` | 1.0.0 | 请求插件 | 文本、媒体引用和日志脱敏 | P0 验证成功、错误、流式、任务全链路 |

严禁把这份库存直接转换成“全部激活”。没有真实渠道、明确公开模型、价卡表达式和权限测试的插件必须保持未激活。重复声明同一公开模型时，启动检查应直接失败，避免同一请求在兼容插件和官方插件之间随机路由或重复计费。

官方插件市场还存在本地未嵌入的 `incho` 和 `typesafe`。它们不自动构成首发阻塞，因为当前价卡和公开模型清单没有证据承诺这两类模型。若后续产品承诺 Incho 音乐或 TypeSafe System One，应按不可变版本加入插件生成、模型倍率和五类冒烟。当前本地 `alibaba`、`doubao` 版本高于市场索引一个补丁版本，升级和回退时要保留差异说明，不能把本地补丁静默覆盖。

## 能力矩阵

状态含义为“已接入”代表代码路径存在，“部分接入”代表仍有兼容语义或真实上游证据缺失，“未接入”代表当前没有可证明的等价路径。

| 能力 | 历史行为 | 当前原生路径 | 当前状态 | 风险和严格验收 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Chat、Responses、Claude、Gemini | 旧站用统一模型 Key 和各供应商适配器 | `router/relay-router.go` 的 `/v1/chat/completions`、`/v1/responses`、`/v1/responses/compact`，供应商转换器和 channel 重试 | 部分接入 | 用真实文本、流式、函数调用、图片输入、`thought_signature` 和唯一扣费核对。OAuth 不在本轮 | P0 |
| Images 生成和编辑 | 同步 Images，以及旧桥将 Images 拆成 Responses | `openai_image.generate`、`openai_image.edit`，`controller/plugin_protocol_image.go`，`/v1/images/generations` 和 `/v1/images/edits` | 部分接入 | `b64_json`、URL、mask、`n`、错误状态、超时、失败不重复扣费。旧 `lab/image_bridge.py` 只留回滚实验 | P0 |
| Images variations | 旧站可能有图片变体入口 | 当前路由扫描显示 `/v1/images/variations` 没有可用原生 relay 或 task host | 未接入 | 只有现网客户端或价卡承诺 variation 时升为 P0。否则记录为 P2，不能在模型目录暗示已支持 | P2 |
| Codex 图片客户端语义 | 旧站使用 `X-Codex-Image-Turn-Id` 保持最终 HTTP 状态 | 当前代码有 Images task protocol 和 MCP 兼容工具 | 未证明等价 | 用真实 Codex 客户端验证该请求头、非流式最终状态和编辑失败语义。代码搜索未发现该头的等价实现 | P1 |
| 异步 Images | `POST /v1/images/generations/async`、`/edits/async`，任务 24 小时过期，所有权隔离 | 通用 `/v1/tasks/:key` 和 `openai_image` 宿主任务存在，但没有证据存在旧别名和旧过期语义 | 未证明等价 | 若旧客户端仍使用别名，必须加宿主兼容路由或完成使用量证明。验证 owner、Key、404 防枚举、超时、对象存储和终态扣费 | P1，使用中则 P0 |
| 批量 Images | `/v1/images/batches`、items、ZIP、cancel，Redis worker，索引后结算且失败项不收费 | 插件 ABI 支持 `fetchMode: "batch"`，当前内置批量实例主要是 Suno，未发现旧图片批量实现 | 未接入 | 若仍销售或存在调用，重做为原生 batch task plugin。验证 item 状态、幂等结算、部分失败、ZIP 工件、cancel、成员权限和冻结余额 | P1，使用中则 P0 |
| Videos | 旧站视频桥和供应商专用容器 | `/v1/video/generations`、`/v1/videos/:task_id`、`/v1/videos/:task_id/content`、`/v1/videos/:video_id/remix`，原生 task plugins | 部分接入 | 先将 Wan、Veo、Seedance、Kling、Sora、Vidu、Hailuo、XAI 等已匹配模型绑定官方插件，再用 `realyu-video` 承担剩余别名。真实长任务、分辨率、时长、失败和扣费必须通过 | P0 |
| 视频工件和下载 | 旧站直接返回供应商 URL 或媒体下载 | `listArtifacts`、`buildContentRequest`、`GET/HEAD /v1/tasks/:key/artifacts/:artifact_key/content` 和视频 content | 部分接入 | 只返回宿主签名 URL。验证过期、HEAD、Range、跨用户和供应商域名不外露 | P0 |
| Remix | 旧视频桥有供应商特定 remix 字段 | `/v1/videos/:video_id/remix`，插件上下文修复已落在迁移分支 | 部分接入 | 用 Type 60、Type 61 和团队成员 Key 实测原视频所有权、引用媒体、同一 task 费用和重试。当前兼容插件对 remix usage 可能返回空值，必须先确认现网是零增量还是按秒/任务结算 | P0 |
| 音频语音 | 旧站 OpenAI Audio 适配器和多种转写/翻译形式 | relay 原生 `/v1/audio/speech`、`/v1/audio/transcriptions`、`/v1/audio/translations`，Type 60 适配器复用 OpenAI。当前没有官方 `openai_audio` task host protocol | 兼容适配 | 真实 multipart、流式 speech、字幕格式、语言、失败扣费和供应商脱敏。音频不是视频插件的隐含能力。不能把适配器写成原生 task plugin | P0 |
| 音乐和歌词 | 旧站 Suno 任务和媒体下载 | `plugins/tasks/sunoapi`，`fetchMode: "batch"`，OpenAI Responses 协议和音频、封面工件 | 部分接入 | 真实 Suno channel、歌词和音频两种产物、批量轮询、工件访问、失败不收费和价格表达式 | P1 |
| Embeddings | 旧站普通 relay 端点 | `/v1/embeddings` 和 advanced custom route/plugin converter | 已接入代码 | 用文本数组、维度、usage、空输入、供应商格式转换和唯一扣费实测。无 task plugin 也不应重复造插件 | P1 |
| Moderation | 旧站可选审核和请求前置策略 | `/v1/moderations` relay，加上 `plugins/tasks/content-moderation` 请求插件 | 已接入代码 | 验证审核失败的拒绝状态、图片和文件输入脱敏、审核本身不产生错误扣费、规则顺序和绕过防护 | P1 |
| Realtime 和 Responses WebSocket | 旧站有实时协议和特定供应商桥 | `router/relay-router.go` 的 Responses WebSocket 和 `/v1/realtime` | 部分接入 | 连接建立、事件顺序、断线、重连、Key scope、usage 和供应商事件脱敏。需要真实供应商，不接受仅路由测试 | P1 |
| Web search、工具调用 | 旧站通常由供应商协议或 Responses 工具承接 | relay 的 Responses 和 channel converter。当前没有独立 web-search task plugin | 部分接入 | 按实际启用模型做工具调用和流式事件验收，禁止把供应商域名、内部 SKU 或原始工具错误返回给用户 | P1 |
| Midjourney | 旧站有 MJ 任务、图像代理和 legacy 计费 | [New API](https://github.com/QuantumNous/new-api) 原生 MJ relay 和任务状态路径 | 部分接入 | 先确认当前价卡和公开模型是否仍承诺 MJ。若承诺，补任务状态、图片代理、失败退款和脱敏实单。若未承诺，不要把原生路由误列入公开目录 | P1 |
| 文件上传、引用、下载 | 旧站在图片、Claude 和任务中混合处理 | host task artifact 和 relay multipart 路径，插件上下文传递引用。当前未发现 `/v1/files`、`/v1/files/:id/content` 的完整原生文件 API | 部分接入 | URL、base64 和 multipart 可用不等于 file-id 客户端可用。若下游使用 file id，必须补文件 API。验证大小、MIME、对象存储 TTL、同用户/Key 权限、跨成员 404、删除和供应商下载不泄露 | P1，使用中则 P0 |
| OpenAI Batches、Fine-tunes、模型删除 | 旧站没有同等公开承诺或由业务层处理 | 当前未发现可用 `/v1/batches`、`/v1/fine-tunes*` 和 `DELETE /v1/models/:model` relay | 未接入 | 只有客户 SDK 或公开文档承诺这些入口时补兼容。补齐时必须复用宿主任务和账单，不恢复第二套 worker | P2 |
| 异步任务和批量轮询 | 旧站每个业务自带 worker | `fetchMode: "per_task"` 或 `"batch"`，宿主持久化、轮询、重试和状态 | 已接入架构 | 每个插件要有 fixture、超时、取消、重试、插件版本 pin、终态幂等和账单测试。Suno 可作为 batch 参考 | P0 |
| 插件生成、上传和回滚 | 旧站运行时包和服务进程 | [New API](https://github.com/QuantumNous/new-api) 原生插件 registry、版本、activate、runtime status、dry-run | 已接入代码 | 激活新版本后新任务 pin 新 generation，旧任务继续使用旧 generation。回滚必须可验证，不能热替换导致任务语义漂移 | P0 |
| 请求过滤、参数覆盖、脱敏、压缩 | 旧站散落在中间件和适配器 | `request-filter`、`param-override`、`request-redact`、`image-compress`、`auto-reasoning` | 已接入代码 | 以供应商密钥、URL、文件和错误事件为输入，证明规则顺序、不可绕过、日志不含敏感值、团队 Key 不能扩大 scope | P0 |
| Seedance、Seedream | 旧站有 Ark `/api/v3/contents/generations/tasks` 和图像接口 | `plugins/tasks/doubao/plugin.js` 已声明 openai responses、video、image 和 Ark 路由 | 部分接入 | 逐项实测旧 `/v3`、`/v1` 别名是否仍被用户使用，GET、DELETE、图片编辑、视频输入、分辨率和成功后结算 | P1 |
| 可用性和模型状态 | 旧站有 V1/V2 主动探测、错误分类和时桶 | [New API](https://github.com/QuantumNous/new-api) channel test、性能指标和插件 runtime status | 部分接入 | 上线可先用原生 channel/runtime 状态，但要保留旧站用户看到的状态语义或明确删减。不能把 runtime healthy 当成真实上游成功率 | P1 |
| 错误历史、反馈和工单 | 旧站有用户错误历史和反馈社区 | 当前有 usage logs 和原生管理能力，未发现完整旧错误 API、ticket 等价物 | 未证明等价 | 如现网有客户端依赖，补只读兼容 API 或导出。否则放入 P2，不能阻塞插件主链路 | P2 |
| 平台 MCP 和 OAuth | 旧站 MCP 管理服务含 OAuth 工具 | [New API](https://github.com/QuantumNous/new-api) 有 OAuth 相关原生能力，用户决定本轮不启用 | 明确延期 | 保留 Type 59 停用、公开模型过滤和审计原因。没有用户重新授权前不迁移 OAuth token 或 runtime | P2 |
| 团队 Key scope | 旧站团队分账和成员隔离 | [New API](https://github.com/QuantumNous/new-api) 宿主 auth、团队 funding、task artifact auth 和当前兼容字段 | 部分接入 | 成员可以调用授权插件并按团队归属扣费，但读取其他成员 task 必须返回 404。用普通 Key、owner Key、member Key、错误成员 Key 做五类矩阵 | P0 |

## 可淘汰和必须保留的自维护代码

### 可以淘汰为生产依赖

- `lab/image_bridge.py` 只可保留为实验回归和显式回滚。它把一张 Images 请求拆成多个 Responses 调用，会改变失败原子性和计费边界。
- 旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) `.s2plugin` host、gRPC 生命周期、静态 UI bridge 和 OAuth outbound transport 不应迁移到新进程。
- 旧视频桥容器和自定义视频 worker，在对应模型已经能由内置 `alibaba`、`doubao`、`google`、`hailuo`、`jimeng`、`kling`、`sora`、`vertex-ai`、`vidu` 或 `xai` 插件承接后，应从生产路由移除。
- 每个供应商重复实现的任务状态、工件签名、下载权限和宿主重试逻辑都应删除，保留在宿主一份即可。

### 仍需保留的兼容层

- `plugins/tasks/realyu-video/plugin.js` 可暂留，用于尚未有官方插件等价路由的公共模型别名和真实上游特殊字段。它必须有明确模型清单、渠道绑定、价格表达式和退出计划。
- 该兼容插件的 `renderFinal` 当前会在响应 metadata 放入 `vendor: "sora"`。即使没有凭据，这也可能暴露内部上游标识。必须按普通客户视角确认该字段是否属于公开产品协议，不能把“没有 token”当成脱敏完成。
- 同类 `metadata.vendor` 还出现在 `plugins/tasks/alibaba/plugin.js`、`doubao/plugin.js`、`google/plugin.js`、`hailuo/plugin.js`、`jimeng/plugin.js`、`kling/plugin.js`、`sora/plugin.js`、`sunoapi/plugin.js`、`vertex-ai/plugin.js`、`vidu/plugin.js` 和 `xai/plugin.js`。供应商保密门禁必须逐个检查这些渲染结果是否会进入 JSON、SSE、任务状态、工件 metadata、日志或管理员响应。需要展示产品分类时使用稳定的公共标签，否则由宿主统一删除。
- 注册站点、昵称、邀请人、返利 ledger、冻结额度、订单归因、团队资金和价卡站点属于 [RealYu API](https://api.realyu.fun) 产品语义，不会因插件宿主而自动消失。它们应继续在数据库迁移和后端控制器中维护。
- 旧异步图片和批量图片 API 只有在确认存在真实客户端调用时才补兼容层。兼容层应薄，底层仍是原生 task host，不能恢复旧 Redis 作业系统。

## P0 上线前验收矩阵

每项必须有请求 ID、用户 ID、Key scope、插件 generation、渠道 ID、usage 事实、结算结果和供应商脱敏断言。测试只使用隔离账号和无真实凭据的 fixture，真实上游验收使用专用测试 Key。

1. **模型和插件唯一性**。从完整源快照导入后，`/v1/models`、价卡和渠道配置中每个公开模型只能命中一个启用插件或一个原生 relay 路径。Type 59 OAuth、私有 SKU、供应商域名和内部别名均不可见。
2. **普通 Key 五类能力**。文本 Responses、图片生成或编辑、视频创建和轮询、音频 speech 或 transcription、通用 task artifact 各至少一条真实成功和一条失败用例。每个成功只产生一次结算，失败不产生错误扣费。
3. **团队 Key 五类能力**。owner Key 和 member Key 分别执行上述五类请求。成员任务可被本人读取。另一个成员读取同一任务返回 404，不能用任务 ID 探测存在性。成员产生的图片、视频和音频仍按现网团队分账规则归属。
4. **工件访问**。成功任务返回宿主签名 URL。过期签名、错误 artifact key、错误用户、错误团队和无 token 请求都失败。`HEAD`、Range 和下载响应均不出现供应商 host、原始 task ID 或私有 SKU。
5. **插件版本**。创建任务时记录 generation。激活新版本后新任务使用新 generation，旧任务按旧版本完成。回滚后新的任务回到旧版本，后台轮询不能被破坏。
6. **结算和账单**。将插件 usage facts、模型倍率数据库、钱包预扣、冻结余额、返利 ledger、订单归因和真实账单逐条对账。测试重复回调、超时、部分失败、取消和进程重启，最终余额与 [Sub2API](https://github.com/Wei-Shaw/sub2api) 口径一致。
7. **脱敏**。成功、错误、流式事件、任务状态、工件下载、usage 日志、管理员视图和公开模型页面均不能显示供应商 token、供应商 host、内部渠道 ID、私有 model SKU 或请求插件内部状态。

### 可执行的验收编号

| 编号 | 场景 | 必须记录 | 通过条件 |
| --- | --- | --- | --- |
| NP-001 | 插件注册表和公开模型扫描 | plugin key、generation、model、channel、倍率 | 每个公开模型唯一命中，停用或未定价插件不参与路由 |
| NP-002 | 插件 fixture、dry-run 和 ABI | 插件版本、输入、输出、usage facts | 所有激活插件 compile、dry-run、schema 限制和错误分支通过 |
| NP-003 | 普通 Key 五类请求 | request ID、task ID、Key scope、usage、账单 | text、image、video、audio、generic task 各一成功一失败，扣费仅发生一次 |
| NP-004 | 团队 owner/member 五类请求 | user ID、team ID、source user、订单归因 | 成员允许的能力成功，分账和冻结额度符合现网，成员个人钱包不越权扣款 |
| NP-005 | 跨成员 task 和 artifact | 发起人、读取人、task ID、artifact key | 其他成员和错误团队均返回 404，不能通过状态、artifact 或下载路径探测任务 |
| NP-006 | 失败、重试、取消和重复回调 | attempt、terminal state、hold、capture、release | 超时、取消、部分失败和重复回调最终余额一致，结算幂等 |
| NP-007 | 插件 generation 切换 | 创建时 generation、轮询时 generation、回滚点 | 旧任务继续旧 generation，新任务按当前 generation，回滚后无任务漂移 |
| NP-008 | 工件内容和下载 | artifact URL、HEAD、Range、TTL、响应头 | 仅宿主签名 URL 可读，过期和越权失败，响应不含供应商 URL 或私有 ID |
| NP-009 | 供应商脱敏 | 成功、错误、SSE、日志、管理页、公开模型 | token、host、内部 SKU、渠道 ID 和插件内部异常均不外露 |
| NP-010 | 旧 Images 异步别名 | 路由、task owner、24h expiry、对象存储 | 仅在确认现网使用时作为 P0。路由仍由原生 task host 处理，不能恢复旧 worker |
| NP-011 | 旧批量 Images | batch、item、ZIP、cancel、部分结算 | 仅在确认现网使用时作为 P0。item 失败不收费，重复索引不重复结算 |
| NP-012 | Responses WS、Realtime、文件、Embeddings、Moderation | 连接/文件 ID、usage、事件序列、审计记录 | 各协议真实上游成功，断线和格式错误可恢复，文件和审核输入按权限和脱敏规则处理 |
| NP-013 | 快照和增量 | source high-water mark、delta batch、row counts | 迁移和增量可重复执行，公开模型、倍率、钱包、返利和订单对账无差异 |

所有编号都要保存机器可读结果和失败证据。只有路由单元测试或合成 provider fixture 通过时，结果只能标记为“代码通过”，不能标记为“上线通过”。

## P1 和 P2 计划

### P1

- 先核实异步图片和批量图片的现网调用日志。确认在用后，把旧路径映射到原生 task host，补 owner/Key 作用域、对象存储、幂等结算和 ZIP 工件测试。
- 补 Codex Images 兼容头和非流式最终状态测试。
- 补真实 Realtime、Embeddings、Moderation、文件和 web-search 工具调用矩阵。
- 对 Seedance、Suno、Veo、Wan、Kling、Sora、Vidu、Hailuo、XAI 和 [RealYu API](https://api.realyu.fun) 兼容插件做一次模型级路由和倍率表，删除重复路由。
- 将旧可用性监控需求映射到 channel test、性能指标和 runtime status，明确哪些用户可见字段保留。

### P2

- 反馈社区、工单和旧错误历史只读兼容层。
- 旧 `.s2plugin` 开发文档和静态 UI bridge 的历史归档。
- 平台 MCP OAuth。当前不启用，未来启用必须单独做授权、轮换、停用和回滚设计。

## 社区更新策略

以 [New API](https://github.com/QuantumNous/new-api) 上游为主线，[RealYu API](https://api.realyu.fun) 只保留产品字段、价卡、团队分账、供应商绑定和必要的兼容插件。每次上游更新都执行以下流程。

1. 固定上游 commit，运行 `git range-diff`，列出 Go、插件 ABI、路由和前端变化。
2. 运行所有插件 compile、lint、fixture、dry-run 和 registry generation 测试。
3. 运行模型目录、渠道绑定、价卡和路由快照 diff，拒绝未定价或多重绑定的公开模型。
4. 用普通 Key 和团队 Key 重跑 P0 五类能力、工件权限、账单、返利和脱敏测试。
5. 只有真实上游和真实扣款通过后，才允许替换冻结快照后的增量数据和发布版本。

审计时上游 `main` 比当前候选多一个 Gemini thinking level 提交 `bd900c86`。这说明保持小 patch 层并定期跟进上游是可行的，但也说明不能直接把上游最新代码当成已验证版本。每次跟进仍需完整跑上述矩阵。

## 最终放行意见

原生插件能力足以承接本次升级的主线，视频桥可以在完成模型级路由和真实长任务验收后退出生产。当前不能宣称“所有旧能力已经等价迁移”。真正剩余的技术债集中在旧异步和批量图片兼容、Codex 图片状态语义、真实上游和计费证据，以及团队工件权限和脱敏验收。若现网日志证明异步图片、批量图片和 Codex 头部均无人使用，P1 可排到首发后，并在发布说明中记录兼容范围。若有任何真实调用，相关项升级为 P0。

在完整源快照、真实五类 E2E、真实价卡扣费、冻结余额和供应商脱敏全部通过前，建议保持 **不放行**。OAuth 不构成阻塞，缺失的真实数据和兼容证据才是阻塞。
