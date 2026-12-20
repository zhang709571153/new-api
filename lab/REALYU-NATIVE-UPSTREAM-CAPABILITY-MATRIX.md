# RealYu 原生上游与插件能力矩阵

> **核对时间** 2026-12-19 UTC
> **核对基线** `C:\srv\realyu-newapi-rebased-20261218`，分支 `codex/realyu-newapi-rebased-20261218`
> **目标** 在用户无感的前提下，把 [Sub2API](https://github.com/Wei-Shaw/sub2api) 时代的模型、媒体、任务和计费链路迁到 [New API](https://github.com/QuantumNous/new-api) 的原生 relay、channel、task-plugin 和 billing 主线上。
> **本文件范围** 只审计模型与插件上游能力，不改业务代码。团队资金、注册站点、邀请返利、价卡和支付等 RealYu 业务语义仍属于迁移主线的独立审计。

## 结论摘要

1. **核心文本协议已经具备原生入口。** OpenAI Chat Completions、Completions、Responses、Responses Compact、Anthropic Messages、Gemini、Realtime、Embeddings、Rerank、Moderations 以及搜索工具都走 [New API](https://github.com/QuantumNous/new-api) relay。Responses 的同步、流式、后台任务和 WebSocket 由 `openai_responses` host protocol 处理。
2. **图片和视频已经具备统一的原生任务宿主。** `/v1/images/generations`、`/v1/images/edits` 走 `openai_image`，`/v1/videos`、查询和内容下载走 `openai_video`。当前 `realyu-video` 插件承接 RealYu 对外模型名、文生视频、图生视频、remix、分辨率映射、任务轮询和工件下载。旧 `lab/image_bridge.py` 及旧视频桥只应作为故障回退，默认关闭，不应再作为主路径。
3. **音频目前是兼容适配路径。** Type 60 NewAPI adaptor 的 `ConvertAudioRequest` 已委托 OpenAI adaptor，因此语音合成、转写和翻译可以转发。官方插件宿主目前没有 `openai_audio` 协议，[New API issue #7896](https://github.com/QuantumNous/new-api/issues/7896) 仍在请求音频 host protocol。音频不能被描述成已接入原生任务插件，首发应保留适配器并用真实上游做端到端验收。
4. **本地插件目录基本跟随官方市场。** 本地内置插件与 [New API 官方插件市场](https://github.com/QuantumNous/new-api-plugins) 的覆盖高度一致。版本差异是本地 `alibaba`、`doubao` 各为 `1.5.1`，官方索引为 `1.5.0`。本地另有 RealYu 专用 `realyu-video 1.4.0`，缺少官方 `incho 1.0.2` 和 `typesafe 1.2.0`。这两个缺失插件不属于当前用户承诺的 P0 能力。
5. **任务计费和失败退款已有统一代码路径。** 任务提交先预扣，完成时按 usage facts 结算差额，最终失败按 `BillingSession.Refund` 退回预扣。代码和单元测试覆盖了多种失败情况，真实供应商、长任务、工件下载和团队 Key 的组合仍未完成端到端证据。
6. **仍有明确的协议缺口。** `/v1/images/variations`、Files、Fine-tunes、模型删除、OpenAI Batches 没有可用 relay。当前若前端只使用 URL、base64 或 multipart 图片并通过视频任务提交，这些缺口不阻塞 P0。若要兼容依赖 file id、batch 或 fine-tune 的客户端，应在承诺前单列 P1/P2。
7. **上线结论不能只看路由存在。** P0 还需要真实上游的普通 Key、团队 owner Key、团队 member Key 各跑文本、图片、视频、音频和任务状态，检查账单、退款、工件、权限边界及供应商脱敏。未完成前只能标记“代码路径已具备”，不能标记“生产已放行”。

## 核对依据

| 证据 | 用途 |
|---|---|
| `router/relay-router.go` | 公共 relay 路由、显式未实现路由、协议格式 |
| `router/task-plugin-protocol-router.go` | `openai_responses`、`openai_image`、`openai_video` host protocol 宿主 |
| `router/plugin-router.go`、`pkg/jsplugin/`、`plugins/tasks/` | 动态插件发现、模型 claim、路由 pin、任务读写和工件能力 |
| `relay/channel/newapi/adaptor.go` | Type 60 NewAPI channel 的音频兼容转换 |
| `controller/plugin_protocol.go`、`relay/relay_task.go` | 任务提交、观察、持久化、结算和失败处理 |
| `service/billing_session.go`、`service/funding_source.go`、`relay/request_billing.go` | 预扣、差额结算、退款和幂等 |
| `lab/REALYU-NEWAPI-CAPABILITY-LUT.md` | 现有路由和迁移面全量清单 |
| `lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md` | 图片、视频桥和旧桥回退边界 |
| `lab/REALYU-AUDIO-MIGRATION-RESEARCH.md` | 音频适配器与音频 host protocol 缺口 |
| `lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md` | [Sub2API](https://github.com/Wei-Shaw/sub2api) 自定义面与等价迁移边界 |
| [New API plugin API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md) | 官方插件契约、host protocol 和版本策略 |
| [New API plugin API reference](https://github.com/QuantumNous/new-api-docs-v1/blob/main/content/docs/en/plugins/api-reference.mdx) | 官方 API reference 与任务生命周期说明 |

## 状态定义

| 状态 | 含义 |
|---|---|
| 原生已接入 | 入口由 [New API](https://github.com/QuantumNous/new-api) 核心 relay 或 host protocol 提供，当前分支没有再维护旧桥作为主路径 |
| 原生插件已接入 | 使用官方插件 API 的任务插件，支持模型 claim、提交、查询或工件路由 |
| RealYu 插件已接入 | 使用相同官方插件契约的本地定制插件，用于保留 RealYu 公共模型名、价格维度或上游映射 |
| 兼容适配 | 入口可以工作，但当前上游没有对应 host protocol，依靠标准 adaptor 转发 |
| 明确缺口 | 当前路由显式返回未实现，或者没有公开的状态、工件和计费链路 |
| 代码已具备，待实单 | 静态代码、单元测试或合成测试存在，真实上游、真实账单或团队权限证据尚未形成 |

## 协议与能力矩阵

| 能力 | 下游入口 | 当前实现 | 任务与工件 | 计费与失败处理 | 当前状态 |
|---|---|---|---|---|---|
| OpenAI Chat Completions | `POST /v1/chat/completions` | `RelayFormatOpenAI`，渠道选择、重试、请求插件和普通 billing | 同步或 SSE，无独立任务工件 | 文本 usage 结算，最终失败退款 | 原生已接入，待真实上游矩阵 |
| OpenAI Completions | `POST /v1/completions` | `RelayFormatOpenAI` | 同步或流式 | 文本 usage 结算和失败退款 | 原生已接入，待实单 |
| OpenAI Responses | `POST /v1/responses` | `openai_responses.create` host protocol，插件可声明 sync、stream、background | 任务状态、Responses retrieve、SSE、后台观察 | 任务预扣、完成差额结算、失败退款 | 原生插件已接入，待长任务实单 |
| Responses Compact | `POST /v1/responses/compact` | `RelayFormatOpenAIResponsesCompaction`，可配 request-filter | 无媒体工件 | 文本计费 | 原生已接入，需验证真实模型 |
| Responses WebSocket | `GET /v1/responses` | `ResponsesWebSocket`，首个 `response.create` 后选择渠道 | WS 事件流 | 事件 usage 统一结算 | 原生已接入，需验证断线和重连 |
| Anthropic Messages | `POST /v1/messages` | `RelayFormatClaude` | 同步或 SSE | Claude 价格和 usage 结算，失败退款 | 原生已接入，需验证 Claude 真实渠道 |
| Gemini native | `POST /v1beta/models/*` | `RelayFormatGemini`，含 `generateContent`、流式和插件声明的 Veo 路径 | Gemini 任务由 provider 或 task plugin 决定 | Gemini usage 结算 | 原生已接入，需验证 countTokens 负路径和 Veo |
| Gemini OpenAI compatible | `POST /v1/engines/:model/embeddings`、`/v1beta/openai/models` | Gemini adaptor 和模型列表 | 同步 | Embedding 或文本 usage | 原生已接入 |
| 图片生成 | `POST /v1/images/generations` | `openai_image.generate` host protocol，未 claim 的模型回退普通 relay | 插件异步任务在请求内轮询，生成 `b64_json` 或 URL 结果，异步任务保留工件 | 图片预扣、按图片数量或插件 usage 结算，失败退款 | 原生插件已接入，待真实图像上游 |
| 图片编辑 | `POST /v1/images/edits`、兼容 `POST /v1/edits` | `openai_image.edit` host protocol，兼容旧 relay edit | multipart、图片下载和结果工件 | 图片计费和失败退款 | 原生插件已接入，待真实编辑实单 |
| 图片 variation | `POST /v1/images/variations` | `RelayNotImplemented` | 无 | 无 | 明确缺口，除非现网承诺 variation，否则 P2 |
| 视频生成 | `POST /v1/videos` | `openai_video.create` host protocol，`realyu-video` 以及官方视频插件 claim | 文生视频、图生视频、multipart 输入、任务状态和 content | 视频按秒、分辨率、尺寸等 usage facts 结算，失败退款 | 原生插件已接入，待真实长任务 |
| 视频查询 | `GET /v1/videos/:id` | `openai_video.retrieve`，按插件解析状态 | `queued`、`in_progress`、`completed`、`failed` 映射为统一状态 | 查询不重复扣费 | 原生插件已接入，待跨重启和超时 |
| 视频 remix | `POST /v1/videos/:id/remix` | `realyu-video` 的 `action=remix`，通过同一 host protocol 提交 | 复用 origin task，完成后 content | remix usage 由插件定义，当前代码对 action 返回空 usage，需要实单确认是否按现网零增量 | 代码已接入，计费口径是上线阻塞核对项 |
| 视频内容下载 | `GET/HEAD /v1/videos/:id/content` | `openai_video.content` 和 `VideoProxy` | gateway 代理字节，隐藏上游签名 URL | 不产生重复任务费用 | 原生插件已接入，待公网 HEAD、范围请求和过期 URL |
| 通用任务 | `/v1/tasks/:key`、`/v1/tasks/:key/artifacts` | task plugin runtime、任务读取和工件服务 | plugin task 状态、artifact list、download | 任务统一结算和失败退款 | 原生已接入，待并发与重启 |
| 音频语音合成 | `POST /v1/audio/speech` | Type 60 `ConvertAudioRequest` 委托 OpenAI adaptor | 同步媒体响应，无 task host protocol | 音频 usage 结算，失败退款 | 兼容适配，真实供应商待验收 |
| 音频转写 | `POST /v1/audio/transcriptions` | Type 60 委托 OpenAI multipart adaptor | 同步文本响应 | 音频 usage 结算，失败退款 | 兼容适配，真实供应商待验收 |
| 音频翻译 | `POST /v1/audio/translations` | Type 60 委托 OpenAI adaptor | 同步文本响应 | 音频 usage 结算，失败退款 | 兼容适配，真实供应商待验收 |
| Suno 音乐 | `POST /suno/submit`、`/suno/fetch` 及 Responses claim | `sunoapi` task plugin | 音频 artifact、任务查询、下载 | 插件 usage schema 与任务结算 | 原生插件已接入，需验证音频工件和供应商脱敏 |
| Incho 音乐 | 官方插件 `incho_music` | 官方市场有 `incho 1.0.2`，本地未嵌入 | 未接入 | 未接入 | P1 候选，只有在价卡或下游承诺该模型时才阻塞 |
| Embeddings | `POST /v1/embeddings`、Gemini batch embedding | OpenAI、Gemini adaptor | 同步，无任务工件 | token 或 provider usage 结算 | 原生已接入，待模型逐个实单 |
| Rerank | `POST /v1/rerank` | `RelayFormatRerank` | 同步 | token 或请求计费，失败退款 | 原生已接入，待渠道实单 |
| Moderations | `POST /v1/moderations` | `RelayFormatOpenAI`，可叠加 `content-moderation` 请求处理插件 | 同步 | 文本计费 | 原生已接入，待规则和误拦截验证 |
| Web search | `POST /v1/alpha/search`、`POST /v1/tools/search`、`POST /v1/tools/fetch` | Codex Alpha Search、DeepSeek Tools relay，`request-filter` 可拦截 | 同步工具结果，无通用 artifact | 工具调用计数进入结算，失败退款 | 原生已接入，需验证 provider 返回和脱敏 |
| Realtime | `GET /v1/realtime` | OpenAI Realtime relay | WS 事件，无持久任务 | 事件 usage 结算 | 原生已接入，需真实双向事件与断线测试 |
| Midjourney | `/mj/*` | 原生 MJ relay | `mj` task、图像代理 | legacy MJ billing 和失败退款 | 原生已接入，需确认是否仍在公开承诺范围 |
| 文件 | `GET/POST/DELETE /v1/files`、`GET /v1/files/:id/content` | `RelayNotImplemented` | 无 | 无 | 明确缺口，file id 客户端兼容需 P1 |
| Batch API | `/v1/batches` | 当前 router 无公开 OpenAI batch route | 无 | 无 | 明确缺口，当前无 P0 证据 |
| Fine-tunes | `/v1/fine-tunes*` | `RelayNotImplemented` | 无 | 无 | 明确缺口，P2 |
| 模型删除 | `DELETE /v1/models/:model` | `RelayNotImplemented` | 无 | 无 | 明确缺口，公开 API 通常不需要，P2 |

## 内置插件与官方市场对照

本地扫描 `plugins/tasks/*/plugin.js` 得到以下版本。官方版本来自 [New API 官方插件市场索引](https://raw.githubusercontent.com/QuantumNous/new-api-plugins/main/index.json)。

| 插件 | 本地版本 | 官方索引版本 | 作用 | 状态 |
|---|---:|---:|---|---|
| `alibaba` | 1.5.1 | 1.5.0 | Alibaba Responses、图片和视频 | 本地领先一个补丁版本，需保留变更说明 |
| `auto-reasoning` | 1.0.0 | 1.0.0 | 推理请求处理 | 对齐 |
| `content-moderation` | 1.0.0 | 1.0.0 | 内容审核处理 | 对齐 |
| `doubao` | 1.5.1 | 1.5.0 | Doubao Responses、图片和视频 | 本地领先一个补丁版本，需保留变更说明 |
| `google` | 1.2.0 | 1.2.0 | Gemini、Veo | 对齐 |
| `hailuo` | 1.5.0 | 1.5.0 | Hailuo 视频 | 对齐 |
| `image-compress` | 1.0.0 | 1.0.0 | 图片压缩请求处理 | 对齐 |
| `incho` | 未嵌入 | 1.0.2 | Incho 音乐生成 | P1 候选 |
| `jimeng` | 1.2.0 | 1.2.0 | 即梦视频与 Responses | 对齐 |
| `kling` | 1.2.1 | 1.2.1 | Kling 视频 | 对齐 |
| `param-override` | 1.0.0 | 1.0.0 | 参数覆盖 | 对齐 |
| `request-filter` | 1.0.0 | 1.0.0 | 请求过滤、Alpha Search 和 Responses Compact | 对齐 |
| `request-redact` | 1.0.0 | 1.0.0 | 响应脱敏 | 对齐 |
| `sora` | 1.1.0 | 1.1.0 | Sora Responses 和视频 | 对齐 |
| `sunoapi` | 1.1.0 | 1.1.0 | Suno 音乐任务和工件 | 对齐 |
| `typesafe` | 未嵌入 | 1.2.0 | TypeSafe System One JSON/multipart 模型 | P1 候选，当前 RealYu 价卡未承诺 |
| `vertex-ai` | 1.3.1 | 1.3.1 | Vertex Veo、Gemini Omni | 对齐 |
| `vidu` | 1.2.0 | 1.2.0 | Vidu 视频 | 对齐 |
| `xai` | 1.2.0 | 1.2.0 | xAI Responses 和视频 | 对齐 |
| `realyu-video` | 1.4.0 | 非官方 | RealYu 公共视频模型映射、分辨率 SKU、remix、脱敏 | 必须保留，需独立版本和回归 |

### 插件接入原则

- 官方插件使用不可变版本路径和 `CHANGELOG`。升级时先对比 [官方插件市场](https://github.com/QuantumNous/new-api-plugins) 的版本、API version 和变更说明，再跑插件契约和真实模型冒烟。
- `realyu-video` 只保留无法由通用官方插件表达的内容。它目前负责 RealYu 对外模型名、按分辨率映射供应商 SKU、部分上游的 duration 类型归一化、remix 和供应商 URL 代理。供应商名称、私有 SKU、密钥不能写进 `meta.models`、日志、工件 metadata 或公共响应。
- `realyu-video` 的 `renderFinal` 当前返回产品级 `vendor: "sora"` 元数据。它不包含凭据，但仍需按普通客户视角验证该字段是否属于用户承诺。若无需该字段，应在插件层过滤或统一为稳定的产品标识，不能暴露内部上游名称。
- 请求插件和任务插件都是独立生命周期。请求过滤、重写、脱敏、压缩和参数覆盖应在真实上游上验证顺序，避免插件组合改变计费输入。

## 计费、任务状态和退款审计

### 统一生命周期

1. `GenRelayInfo` 生成请求身份、模型、组和价格快照。
2. task protocol 进入 `ResolveOriginTask` 和 `ApplyOriginTaskAffinity`，建立任务与 owner/member 作用域。
3. `BillingSession` 或任务 billing 预扣额度，保存 request id，保证重试和退款幂等。
4. 插件提交成功后持久化 task。客户端断开不能取消已提交的任务、持久化和结算。
5. 轮询或 provider 回调解析状态和 usage facts。完成时 `Settle` 只结算实际消耗与预扣的差额。
6. 最终失败、请求插件拒绝、空响应和符合 `no_charge_empty_failure` 的失败走 `Refund`。资金来源先退款，再清理 token 预扣，失败会记录日志供补偿。
7. 内容下载只读取已有 artifact，不重复创建任务或重复扣费。

### 必须核对的账单事实

| 检查项 | 期望 |
|---|---|
| 普通 Key | `user_id`、`token_id`、模型、组、请求 id、预扣、实际 usage、结算额度一致 |
| 团队 owner Key | funding owner 是团队负责人，workspace owner 和账单主体一致 |
| 团队 member Key | `WorkspaceUserID` 是成员，资金归属按团队规则落到负责人，成员不能读取另一成员任务 |
| 同一任务重复 retrieve | 不重复扣费，不重复退款，状态和 artifact 稳定 |
| provider 失败 | 预扣完整退回，失败日志含内部原因但公共响应不含供应商信息 |
| provider 长时间 pending | 保留任务和预扣，超时策略明确，不能静默丢单 |
| 结算失败 | 不将任务伪装成成功，保留可重试或人工补偿记录 |
| 图片同步轮询 | 上游任务失败退回预扣，成功按实际图片数量结算 |
| 视频 remix | 明确是否零增量、按秒或按任务计费，并与现网账单比对 |
| 音频 | 语音合成按音频时长或 provider usage，转写和翻译按现网口径，不能因 adaptor 缺失 usage 而默认为零 |

## 团队 owner/member 权限矩阵

| 场景 | 普通 Key | 团队 owner Key | 团队 member Key | 预期 |
|---|---|---|---|---|
| Chat、Responses、Claude、Gemini | 自己可见 | 团队资金主体 | 代表成员发起，按团队资金规则结算 | 任务查询只能看自己的任务或授权范围 |
| 图片生成、编辑 | 自己可见 | 团队资金主体 | 成员可调用团队承诺的图片能力 | 成员拿到自己的 task id，不能读取其他成员 task |
| 视频创建、查询、下载 | 自己可见 | 团队资金主体 | 成员可创建并读取自己任务 | 任务 API 按 actor 和 workspace 作用域检查 |
| 音频、Suno | 自己可见 | 团队资金主体 | 成员可调用和下载自己的 artifact | 结果不能带上游 URL、密钥或供应商 metadata |
| 任务列表和用量 | 仅自己的 | owner 可看团队规则允许的范围 | 只能自己的提交和聚合视图 | 另一成员提交的任务读取必须返回 404 或等价不可见结果 |
| 账单和退款 | 自己的额度 | owner 负责资金来源 | member 不可查看 owner 钱包明细 | 账单归因可由后台管理员查看，普通成员不可越权 |

这里的成员不可读取另一成员提交任务是预期隔离规则。测试应确认 404 或等价不可枚举响应，同时不能通过 artifact、retrieve、日志或下载 URL 绕过。

## 仍走旧桥或自维护分叉的路径

| 路径 | 当前判断 | 处理 |
|---|---|---|
| `lab/image_bridge.py` | 历史图片桥仍在仓库，当前不应作为主路径 | 默认关闭，仅保留故障回退。回退必须有显式开关、告警和过期计划 |
| 旧 Sub2API 视频桥 | 当前视频已由 `openai_video` + `realyu-video` 承接 | 保留只读兼容或迁移脚本，不参与正常路由 |
| Type 60 音频 adaptor | 自维护兼容层，因官方暂时没有 audio host protocol | 保留最小委托逻辑，跟随 OpenAI adaptor，禁止再复制一套音频任务引擎 |
| `realyu-video` | RealYu 专用插件分叉 | 按官方插件 API 隔离，测试、版本、变更说明和供应商脱敏必须独立 |
| 团队资金、邀请返利、注册站点和价卡字段 | 业务语义分叉，不是模型 relay 分叉 | 保留在业务层，尽量复用 [New API](https://github.com/QuantumNous/new-api) 原生用户、钱包、订阅、日志和管理能力 |
| 供应商 SKU 和分辨率映射 | 当前由 `realyu-video` 和渠道 `model_mapping` 表达 | 不写死在 host。变更通过渠道配置和价卡版本迁移 |

## 最小迁移方案

### P0 上线前必须完成

1. 以 `openai_responses`、`openai_image`、`openai_video` 为唯一公共主路径，确认普通 Key 和团队 Key 不会回落到旧桥。
2. 保持 Type 60 音频 adaptor 的最小委托实现，补齐真实 speech、transcription、translation 三类上游实单和 usage 对账。
3. 固定 `realyu-video` 版本，校验 `meta.models`、resolution mapping、duration normalization、remix、状态、工件和响应 metadata。
4. 完成普通 Key、团队 owner Key、团队 member Key 的五类后端冒烟。五类按文本、图片、视频、音频、任务查询/工件下载划分，每类包含成功、失败、重复查询和退款。
5. 对每种成功和失败响应做供应商脱敏。覆盖 headers、JSON、SSE、Responses events、任务状态、工件 metadata、下载跳转和日志展示。
6. 真实账单与模型倍率数据库逐笔对账。至少覆盖 Claude 2.4 折、GPT 1.25 折、Gemini 1.6 折、DeepSeek 8 折、视频按模型/分辨率/时长价卡，以及团队资金归属。
7. 完成数据库迁移演练和任务旧数据转换。迁移后任务 owner、workspace、model、status、artifact、billing snapshot 均可查询，旧视频桥任务不能造成重复扣费。

### P1 仅在产品承诺需要时接入

- 官方 `incho` 音乐插件，前提是价卡和下游确实公开 `incho_music`。
- 官方 `typesafe` 插件，前提是模型目录和客户 SDK 需要该模型。
- Files API，前提是客户通过 file id 上传图片、音频或视频，而不是 URL、base64 或 multipart 直传。
- 独立订单、批量任务、更多视频供应商的专属 native routes，前提是现网已有公开承诺。

### P2 可延期

- Images variations
- Fine-tunes
- OpenAI Batches
- 模型删除 API
- 与当前下游无关的 Midjourney 扩展动作

## 严格冒烟矩阵

下表是上线前必须有日志、账单和响应快照的最小矩阵。敏感凭据和上游地址不得写入快照。

| 维度 | 用例 | 断言 |
|---|---|---|
| 普通 Key 文本 | Chat、Responses sync、Responses stream、Claude、Gemini 各 1 次 | 200、正确模型、usage、价格快照、无供应商泄漏 |
| 普通 Key Responses | background 创建、retrieve、重复 retrieve、超时失败 | task id 稳定、状态单调、结算一次、失败退款一次 |
| 普通 Key 图片 | generations、edits、成功、上游失败、下载结果 | 图片结果可读、b64 或 gateway URL、失败退款、无签名上游 URL |
| 普通 Key 视频 | text-to-video、image-to-video、multipart、remix、retrieve、content | 状态映射正确、工件可下载、HEAD 不泄露、remix 账单符合口径 |
| 普通 Key 音频 | speech、transcription、translation | OpenAI adaptor 透传成功、音频或文本结果正确、usage 非零且可对账 |
| 普通 Key 音乐 | Suno submit、fetch、artifact | 任务完成、音频可下载、artifact metadata 脱敏、计费一次 |
| 团队 owner Key | 五类能力各成功一次 | owner 资金来源、workspace 归因、团队额度一致 |
| 团队 member Key | 五类能力各成功一次 | 成员可调用承诺能力，账单归 owner，成员只见自己的任务 |
| 成员越权 | member A retrieve/list/download member B task | 404 或等价不可见，不能枚举 artifact 或下载地址 |
| 失败退款 | provider 4xx、5xx、空响应、超时、任务失败、请求插件拒绝 | 预扣退回，不能二次退款，失败日志可追溯 |
| 重试切换 | 主渠道失败、备渠道成功、全部失败 | 只结算成功尝试实际 usage，失败尝试不重复扣费 |
| 任务重启 | 提交后重启 worker 或进程，再 retrieve 和 content | task 不丢失，状态可恢复，结算和退款幂等 |
| 供应商脱敏 | 成功、失败、流式、任务、工件、日志、管理端详情 | 不出现供应商主机、签名 URL、渠道 key、私有 SKU |
| 价格对账 | 逐模型、逐分辨率、逐时长、逐组、逐团队来源 | 数据库倍率、价卡展示、真实账单三者一致 |
| 旧桥禁用 | 关闭旧图片桥和视频桥开关后重复以上媒体用例 | 所有请求仍走 host protocol，旧桥只在显式回退时出现 |

## 上游同步与升级策略

1. 每次同步 [New API](https://github.com/QuantumNous/new-api) 主线前，记录 commit、Go 模块版本、插件 API version 和官方插件市场索引快照。
2. 每个官方插件按不可变版本升级，先跑插件 metadata、host protocol、route claim、状态解析和 artifact 契约测试，再跑真实 provider smoke。
3. `realyu-video` 只在官方契约无法表达 RealYu 业务需求时变更。每次变更必须附模型映射、计费表达式、失败退款和脱敏测试。
4. 任何公共路由变更都要跑普通 Key、团队 owner Key、团队 member Key 三组矩阵。成员隔离用 404 或等价不可枚举语义验收。
5. 任何计费代码变更都要和真实账单样本对账，覆盖预扣、差额、退款、重试和订阅/钱包资金来源。不能只用 HTTP 200 作为验收。
6. 如果官方新增 `openai_audio` host protocol，应先评估 Type 60 adaptor 是否可以收敛到官方协议。迁移前后必须保持客户端响应、usage、错误和退款语义一致。
7. 升级失败时回滚到上一个已验收的插件集合和数据库快照。旧桥不会自动恢复，恢复动作必须显式并记录告警。

## 放行判定

### 可以标记为“代码能力具备”

- host protocol 路由存在并能通过合成测试
- 插件版本、模型 claim 和协议能力清单可复现
- 旧桥默认关闭
- 任务状态、工件、结算和退款有单元测试或集成测试
- 团队 member 任务隔离测试通过

### 只有以下条件全部满足才可标记为“生产放行”

- 真实普通 Key、团队 owner Key、团队 member Key 的五类后端冒烟通过
- 真实供应商成功、失败、超时和长任务样本齐全
- 真实价卡和账单逐笔对账无差异，视频 remix 计费口径已经定案
- 数据库迁移演练和冻结快照转换通过，旧任务没有重复扣费
- 所有公共返回、流式事件、任务查询、工件下载和日志都完成供应商脱敏复验
- 音频三类接口已经有真实 usage 证据，且没有把兼容适配误报为 native task protocol
- 回滚快照、插件版本、旧桥开关和告警路径已经记录

**当前审计结论**  当前代码已经具备以 [New API](https://github.com/QuantumNous/new-api) 原生 relay 和任务插件为主线的 P0 架构，视频桥统一方向成立，图片和视频不需要再维护独立主引擎。音频仍是兼容适配，Files、Batches、Fine-tunes 和 Images variations 明确未实现。真实供应商、真实团队 Key、长任务、工件、账单和脱敏证据尚未在本矩阵中形成，因此本文件不授予最终生产放行，只给出最小阻塞清单和验收边界。
