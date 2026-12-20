# 图片与视频统一到 [New API](https://github.com/QuantumNous/new-api) 的调研报告

调研对象是候选分支 `codex/realyu-newapi-rebased-20261218`，基线为 `new-api v1.0.0-rc.53`。本报告只记录代码、旧实验文档和历史 session 的证据，没有改动业务代码，也没有执行需要生产凭据的调用。文中所说的“已具备”是静态代码或单元测试结论，“通过上线验收”需要另行完成真实 API Key 的端到端冒烟。

项目入口与对照站点如下。链接只指向已核对的公开入口，不包含账号、令牌、签名参数或供应商地址。

- [New API](https://github.com/QuantumNous/new-api)
- [Sub2API](https://github.com/Wei-Shaw/sub2api)
- [RealYu API](https://api.realyu.fun/v1)

## 结论摘要

1. 候选代码已经有统一的协议宿主。`/v1/images/generations`、`/v1/images/edits`、`/v1/responses`、`/v1/videos`、`/v1/tasks` 和媒体内容路由均能进入 [New API](https://github.com/QuantumNous/new-api) 的路由层。任务插件可以声明 OpenAI Images、OpenAI Video 和 Responses 能力，完成后的媒体可由任务工件和网关代理提供。
2. 图片插件和视频插件的静态能力已经存在，Alibaba 和 Doubao 插件声明了 OpenAI Images，多个插件声明了 Responses 与 OpenAI Video。`plugins/tasks/realyu-video/plugin.js` 也已经有公开模型、分辨率和时长映射、工件输出及内容代理逻辑。
3. 仍有一个上线阻塞项。插件输出中的 `metadata` 没有统一的公开边界，图片插件可能原样返回上游响应，视频和 Responses 插件还返回 `metadata.vendor`。这会把供应商、内部 SKU、上游地址或其他内部字段带到普通客户响应、流事件、任务查询或工件视图中。静态扫描已经确认这一类泄露，必须在宿主统一清洗并补回归测试。
4. 媒体代理的 SSRF、重定向、Range、HEAD、HMAC 工件能力在代码中较完整，但尚未以真实 API Key 做跨入口验证。图片请求在 `b64_json` 下载失败时会退回 URL，这与请求者要求的响应格式和供应商信息脱敏均不够严格，应改成失败闭合或明确的产品级降级策略。
5. 计费代码已覆盖图片预扣、任务完成结算、退款、图片数量和视频用量事实，但当前没有足够的线上证据证明与 [Sub2API](https://github.com/Wei-Shaw/sub2api) 价卡和用户账单完全一致。用户提出的 Claude、GPT、Gemini、DeepSeek 及视频折扣表不能仅凭候选文档宣布迁移完成。
6. 团队成员 Key 的任务能力已按产品口径补齐。`middleware/auth.go` 不再阻止成员访问任务插件、`/v1/videos`、MJ 和 Responses 查询，任务表新增 `workspace_user_id`，公开查询、列表、工件和 Responses 读取均按成员范围过滤，禁止成员互读任务。历史零值任务不会自动归属到成员，仍需在上线回归中确认个人 Key、团队 owner Key 和成员 Key 的迁移边界。

本轮成员 Key 兼容实现已经落在候选分支。`InitTask` 将 `RelayInfo.WorkspaceUserId` 写入新字段，计费仍使用 `UserId` 作为钱包 owner。`GetTask`、视频状态和内容、任务插件 query、Responses retrieve、任务列表和 remix origin 均走成员范围过滤。成员不能通过 task id 读取同一团队其他成员的任务，owner workspace key 可继续读取其零值历史任务。未做历史任务自动回填，发布前需要在真实迁移库确认新增列已完成 AutoMigrate。

## 历史 session 与旧实验证据

### 已找回的历史记录

历史 Codex 线程 `01a28c18-91a0-73a3-9713-2e01093f1563`，标题为“分析 [New API](https://github.com/QuantumNous/new-api) 迁移架构风险”，工作目录为 `C:\Users\chunhei\Documents\ChatGPT\API 流量`。该线程的结论是先以 [Sub2API](https://github.com/Wei-Shaw/sub2api) 生产路径为基线，在 [New API](https://github.com/QuantumNous/new-api) 中隔离验证图片和任务插件，不把协议覆盖和 OAuth 未验收误写成全量迁移完成。线程列出的风险包括 `thought_signature`、函数调用、图片输入字段、媒体分辨率、缓存字段和加密内容等协议细节，以及没有完整生产数据库迁移证明。

这次检索没有找到一个标题明确为“newapi 图片插件调研”的独立历史线程。可复核的图片调研证据保存在候选仓库的实验脚本、测试和旧报告中，不能伪造为另一个 session。相关材料如下。

| 证据 | 路径 | 可复核结论 |
| --- | --- | --- |
| 旧图片边缘桥 | [`lab/image_bridge.py`](C:/srv/realyu-newapi-rebased-20261218/lab/image_bridge.py) | 把 Images 请求拆成多个 Responses SSE 调用，使用调用者 Key。仅支持 `b64_json`，没有 URL 托管、mask 和 Images 流式语义，不能作为当前原生图片插件的等价证明。 |
| 图片桥测试 | [`lab/test_image_bridge.py`](C:/srv/realyu-newapi-rebased-20261218/lab/test_image_bridge.py) | 覆盖空输出、截断、编辑、上传和 `n` 校验，共五类本地行为。没有真实上游计费或长任务验证。 |
| 本地图片工具 | [`lab/realyu_images.py`](C:/srv/realyu-newapi-rebased-20261218/lab/realyu_images.py) | 通过 `/v1/responses` 处理图片生成和编辑，单图、无 mask、20 MB 输入上限。它证明旧实验的用户路径，不证明当前候选插件的所有模型。 |
| 旧能力报告 | [`lab/REALYU-CAPABILITIES.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-CAPABILITIES.md) | 旧版本曾记录图片返回和图片计费不完全等价，文档日期为 2026-09-26，不能当作当前候选的线上验收。 |
| 旧发布迁移报告 | [`lab/RELEASE-MIGRATION.md`](C:/srv/realyu-newapi-rebased-20261218/lab/RELEASE-MIGRATION.md) | 记录过薄 Images→Responses 桥接、图片 URL 托管和计费口径待确认。该报告针对旧 rc40 实验，需与当前插件代码分开看。 |
| 当前迁移说明 | [`lab/REALYU-UPSTREAM-MIGRATION.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-UPSTREAM-MIGRATION.md) | 记录当前候选的渠道、任务插件和视频映射目标。文档中的模型数量和价卡仍需以数据库快照及真实请求复核。 |
| 当前能力 LUT | [`lab/REALYU-NEWAPI-CAPABILITY-LUT.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-CAPABILITY-LUT.md) | 列出文档页、渠道监控、价卡、账单等产品缺口。部分条目早于候选分支改动，不能直接当作代码状态。 |

历史线程还引用过 `C:\Users\chunhei\Documents\Codex\2026-12-17\gpt-antigravity-antigravity-40mb-3\outputs\Antigravity-New-API-字段回放.csv`、`Antigravity-入口缓冲-实测验收.md` 和 `Antigravity-开源方案复用决策.md`。这些文件用于说明字段回放和入口验收背景，报告中没有复制其中的凭据、账号标识或供应商明文。

## 当前协议与媒体拓扑

`router/task-plugin-protocol-router.go` 是统一协议入口。它先执行 TokenAuth、模型和用户限制、任务插件路由与分发，未命中插件时再回落到标准 Relay。当前静态路由状态如下。

| 客户端入口 | 宿主处理 | 当前代码证据 | 上线状态 |
| --- | --- | --- | --- |
| `POST /v1/images/generations` | `openai_image.generate`，插件优先，未命中时走 OpenAI Image Relay | `router/task-plugin-protocol-router.go`、`controller/plugin_protocol_image.go`、`relay/image_handler.go` | 代码具备，缺真实 Key E2E |
| `POST /v1/images/edits` | `openai_image.edit`，支持插件声明的输入图片和实现级 mask 规则 | 同上，另见 `plugins/tasks/alibaba/plugin.js` 与 `plugins/tasks/doubao/plugin.js` | 代码具备，模型和格式需逐一实测 |
| `POST /v1/responses` | `openai_responses.create`，可作为文本、图片和视频任务入口 | `router/task-plugin-protocol-router.go`、各任务插件 `decodeRequest` | 代码具备，协议字段和长任务需实测 |
| `GET /v1/responses/:response_id` | 任务插件响应查询 | `RetrieveTaskPluginResponse` | 代码具备，需验收权限和脱敏 |
| `POST /v1/videos`、`GET /v1/videos/:id` | OpenAI Video 任务提交、查询和内容代理 | `router/video-router.go`、`router/task-plugin-protocol-router.go` | 个人、团队 owner 和成员 Key 均开放，查询按 `workspace_user_id` 隔离 |
| `POST /v1/tasks/:key`、`GET /v1/tasks/:key` | 通用任务提交和查询 | `router/task-router.go` | 个人、团队 owner 和成员 Key 均开放，需验收失败、取消和重复查询 |
| `GET /v1/tasks/:key/artifacts` | 只投影宿主生成的工件，内容 URL 使用 HMAC capability | `controller/task.go`、`service/task_artifact_access.go` | 代码具备，需验收过期、越权和 Range |
| `GET /v1/videos/:id/content` | `VideoProxy` 代理上游内容或 data URL | `controller/video_proxy.go` | 代码具备，需验收跨域重定向、Range、HEAD |
| 旧 `lab/image_bridge.py` | 本地桥接器把 Images 拆成 Responses | `lab/image_bridge.py` | 仅实验 fallback，不应与原生插件并行对外发布 |

## 图片能力核对

### 已实现的静态能力

- `relay/image_handler.go` 负责通用图片转发、图片数量统计和 `PrepareImageBillingForRequest` 预扣。完成响应后使用实际图片数量或请求数量回填用量，再调用 `PostTextConsumeQuota`。
- `relay/channel/openai/relay_image.go` 支持 JSON 图片响应、`url`、`b64_json`、完成事件和 `[DONE]`。流式响应会在最终完成前保留请求数量，避免客户端提前断开时把未确认的数量当成事实。
- `controller/plugin_protocol_image.go` 会持久化任务、轮询插件、构造公开视图，并在请求 `b64_json` 时调用 `service.GetImageFromUrl` 下载图片。插件失败会通过 `TaskErrorWrapper` 隐去部分上游错误地址。
- Alibaba 插件声明 `openai_image`，覆盖其代码内的图片模型、URL/base64 输出和部分编辑输入，且把图片数量和尺寸事实交给任务计费。
- Doubao 插件声明 `openai_image`，覆盖其代码内的图片模型、尺寸、参考图片数量、URL/base64 输出和部分流式语义，并给出分尺寸的图片用量事实。

### 仍需处理的图片缺口

1. `controller/plugin_protocol_image.go` 目前信任插件 `render` 返回的任意 `metadata`。Alibaba 的 `render` 返回 `metadata: artifactData(task)`，而 `plugins/alibaba_responses_test.go` 还明确断言该 metadata 保留上游响应。即使当前上游响应没有敏感字段，宿主也没有提供长期边界。
2. Doubao 图片和 Responses 的渲染对象仍可能携带内部字段。图片的 `render` 主要返回 URL，但成功响应、失败响应和任务查询必须在同一套清洗器下验证。
3. 请求 `response_format=b64_json` 时，如果下载失败，宿主会记录错误并退回 URL。该行为可能违反调用者指定的格式，也可能把带签名参数的 URL 暴露给客户端。上线前应改为失败闭合，或者只返回由宿主生成的短时工件地址，并明确产品语义。
4. `stream`、`n`、编辑 mask、参考图片数量、图片尺寸和模型支持矩阵存在插件差异。不能用一个插件的通过结果代表全部图片模型。
5. 旧 `lab/image_bridge.py` 每张图单独创建一次 Responses 请求。若在生产启用，会改变失败和计费的原子性，不能把它视为当前原生 `/v1/images/*` 的透明替代。

## 视频与 Responses 能力核对

### 已实现的静态能力

- `plugins/tasks/realyu-video/plugin.js` 声明 Responses 与 OpenAI Video 协议，包含文本转视频、图片转视频、任务状态、进度事件、视频工件列表和内容请求。模型映射由频道级 SKU 和分辨率、时长表达式解析，客户端看到的是公开模型名。
- 视频完成事件使用宿主工件 URL，`controller/video_proxy.go` 负责任务成功校验、工件读取、data URL 解码、Range/HEAD、无缓存响应以及受保护的重定向。插件可以返回上游内容地址，但对外理想路径应是宿主内容代理。
- `controller/task.go` 只投影插件的 `ListArtifacts` 结果，内容 URL 使用 `BuildTaskArtifactContentURL` 生成的 HMAC capability。`middleware/task_artifact_access.go` 支持 Token 或 capability，并对无效访问限速。
- Google、Hailuo、Jimeng、Kling、Sora、Vertex、Vidu、Xai 等任务插件也有 Responses 或 OpenAI Video 声明，但它们的实际可用模型、计费事实和上游兼容性仍需逐个实测。

### 视频缺口与产品冲突

- `plugins/tasks/realyu-video/plugin.js` 的 `renderFinal` 返回 `metadata: { vendor: "sora" }`。这既可能是错误的供应商标签，也没有必要向下游暴露。其他插件也发现同类字段，例如 Alibaba、Doubao、Google、Hailuo、Jimeng、Kling、Sora、SunoAPI、Vertex、Vidu 和 Xai 的渲染结果存在 `metadata.vendor`。该问题不是单个视频插件的局部 bug。
- 团队成员 Key 已通过 `middleware/auth.go` 的统一鉴权并可调用任务插件、`/v1/tasks/`、`/v1/videos` 和 Responses 查询。`model.Task.WorkspaceUserId` 记录实际成员，读取路径按该字段隔离，前端 `web/src/features/docs/components/video-docs-guide.tsx` 的个人或团队 Key 文案与行为一致。历史零值任务和 capability URL 的边界仍需按完整上线矩阵复验。
- `realyu-video` 在提交阶段根据秒数、分辨率和尺寸估算用量，完成阶段尝试用响应事实覆盖。上游若不返回完整事实，候选代码无法证明一定得到精确结算。Google 等插件的完成事实覆盖更少，不能统一宣称所有视频模型精确计费。
- 未完成真实长任务、超时、取消、重复查询和下载中断的端到端验证。进度 SSE、最终事件、任务查询和内容下载必须作为一个用户流程验收。

## 公开视图、媒体下载与元数据边界

### 当前安全基础

`BuildTaskPluginView` 只在固定字段中替换已知任务 ID，`VideoProxy` 对自环、无效重定向、带凭据的跨域重定向和受保护 HTTP 请求有检查。工件能力由 HMAC 和任务、工件、路径绑定，响应默认 `no-store`。这些是有价值的基础，但它们不能替代字段级的供应商信息清洗。

### 已确认的泄露阻塞

| 位置 | 证据 | 风险 |
| --- | --- | --- |
| `plugins/tasks/alibaba/plugin.js` | `openai_image.render` 返回 `metadata: artifactData(task)` | 原始上游响应可能进入图片 JSON、任务视图或 Responses 事件 |
| `plugins/alibaba_responses_test.go` | 测试断言 `rendered["metadata"]` 保留上游 body | 测试把泄露行为固定成了预期，需要改成公开字段白名单测试 |
| `plugins/tasks/doubao/plugin.js` | `renderFinal` 返回 `metadata: { vendor: "doubao" }` | 供应商标签直接出现在公开 Responses 结果 |
| `plugins/tasks/realyu-video/plugin.js` | `renderFinal` 返回 `metadata: { vendor: "sora" }` | 标签错误且暴露内部路由信息 |
| 其他 task plugin `renderFinal` | 多个插件返回 `metadata.vendor` | 仅修一个插件不能关闭全局泄露 |
| `controller/plugin_protocol_image.go` | 宿主没有统一清洗插件 `metadata`，下载失败时回退 URL | 公开响应可能包含上游地址或不符合 `b64_json` 的格式 |

### 建议的公开白名单

统一在宿主响应层、流事件层、`GET /v1/responses/:id`、任务视图和媒体工件视图应用同一清洗函数。允许字段只保留产品需要且与供应商无关的内容。

- `id`、`created`、公开 `model`、公开 `status`、公开 `progress`。
- 公开工件的 `type`、`mime_type`、`width`、`height`、`duration`，这些字段必须来自宿主校验后的完成事实。
- 经产品确认的 `usage` 或 `usage_facts`，只允许公开 token、图片数量、时长和分辨率，不允许携带供应商原始对象。
- 图片 URL 只能是宿主工件 URL。上游 URL、签名参数、渠道地址、内部 SKU、节点、供应商名、成本字段和原始错误 body 一律丢弃。
- `metadata` 默认为空对象。若确实需要兼容客户端，新增固定公开字段并逐一测试，不接受任意 map 透传。

对 `b64_json` 采用失败闭合。下载失败应返回可识别的服务错误，并退款或按预扣规则结算，不要把上游 URL 作为未声明的替代格式返回。

## 计费与价卡核对

| 环节 | 当前代码 | 结论 |
| --- | --- | --- |
| 图片预扣 | `service/image_billing.go` 的 `PrepareImageBillingForRequest`，读取 `n`、`tiered_expr`、图片前置额度 | 代码具备，需要真实余额和并发请求验证 |
| 图片完成结算 | `relay/image_handler.go`、Alibaba/Doubao `extractUsage` | 有图片数量和尺寸事实路径，无法仅凭静态代码证明价卡一致 |
| 任务预扣和结算 | `service/task_billing.go` 的 `LogTaskConsumption`、`RecalculateTaskQuota` | 有用量事实、阶梯和资金来源字段，需要失败、取消、重复回调验证 |
| 退款 | `RefundTaskQuota` | 有钱包、订阅、用户和渠道额度回退路径，需要断电和重试场景验证 |
| 视频事实 | `realyu-video` 及各插件的 `extractUsageOnComplete` | 插件覆盖不一致，不能宣称所有模型精确结算 |
| 公开价卡 | `lab/realyu-pricing-20260924.json` 及迁移说明 | 旧快照为文字模型和旧实验数据，缺当前图片、视频与折扣的实测闭环 |

用户要求的 Claude 2.4 折、GPT 1.25 折、Gemini 1 或 1.6 折、DeepSeek 0.8 折以及视频模型约 0.5 至 0.8 折，需要对齐当前 [Sub2API](https://github.com/Wei-Shaw/sub2api) 价卡、[New API](https://github.com/QuantumNous/new-api) 数据库中的公开模型和一次真实账单。当前候选材料不足以确认三者完全一致，故不把这些数值写成已验收结论。

## 可以宣称与不能宣称

### 现阶段可以宣称

- [New API](https://github.com/QuantumNous/new-api) 候选分支有统一的 Images、Responses、Video、Task 和工件路由骨架。
- Alibaba、Doubao 以及多个视频任务插件有静态协议声明和实现代码。
- 任务工件 URL、媒体代理、HMAC capability、Range/HEAD 和失败错误包装有代码实现。
- 图片和任务计费代码有预扣、完成结算、退款及用量事实结构。
- 旧图片桥接实验有本地单元测试，能作为回归样例来源。

### 现阶段不能宣称

- 不能宣称 [RealYu API](https://api.realyu.fun/v1) 用户体验已经与 [Sub2API](https://github.com/Wei-Shaw/sub2api) 完全不变。
- 不能宣称所有公开模型、分辨率、时长、编辑参数和响应格式均已经真实可用。
- 不能宣称图片和视频价卡、折扣、余额扣减、退款和历史账单完全一致。
- 不能宣称供应商信息已经全部脱敏。当前 metadata 泄露仍是上线阻塞。
- 不能宣称团队成员 Key 与个人 Key 的视频和任务权限已经与旧站一致。
- 不能宣称长任务、取消、重试、重复回调、下载中断和高并发下不会重复扣费或丢工件。

## 后端严格冒烟矩阵

以下用例需要在隔离候选环境执行。每个用例都应保存请求模型、HTTP 状态、响应字段、用量日志、余额前后值和任务最终状态，日志中不得保存 Key、签名 URL 或供应商明文。

| 编号 | 场景 | 关键断言 |
| --- | --- | --- |
| A1 | `/v1/models` 与公开价卡 | 只出现预期公开模型。不得出现私有 SKU、供应商名、内部渠道和过期模型。模型列表与价卡、前端模型广场一致。 |
| A2 | Images 生成 `n=1`，`url` | 返回公开模型和宿主工件 URL。URL 可在权限范围内读取，不含上游签名参数。日志记一笔请求和一笔图像事实。 |
| A3 | Images 生成 `n=1`，`b64_json` | 返回真实 base64 和正确 MIME。下载失败时请求失败闭合，不得返回 URL 作为替代。 |
| A4 | Images `n=2`、部分上游失败 | 明确部分成功策略。余额、日志和图片数量与策略一致，不能重复预扣。 |
| A5 | Images 编辑 | multipart、参考图、mask、尺寸和不支持组合分别验证。原图不得出现在公开错误或 metadata。 |
| A6 | Images `stream` 与非流 | 支持的模型按协议输出完成事件和 `[DONE]`。不支持时返回稳定错误，不把整图 JSON 伪装成未声明的流。 |
| A7 | Responses 图片工具 | 输入图片、图片生成、图片编辑、流式和非流式分别验证。`response_id` 查询与初始结果一致，metadata 只有白名单字段。 |
| A8 | Video 文生视频 | 提交、进度、完成事件、任务查询、工件列表和内容下载连贯。只返回宿主内容地址。 |
| A9 | Video 图生视频和 remix | 输入图下载、权限、尺寸、时长、remix 关系和最终工件一致。上游 URL 不进入响应。 |
| A10 | Video 下载 | `GET`、`HEAD`、Range、过期 capability、错误任务、重复内容请求、跨域重定向分别验证。响应带 `no-store`，不会代理到自身或带凭据的跨域地址。 |
| A11 | Task 重复提交与重复回调 | 相同请求 ID 或重复轮询不会重复创建任务或重复扣费。取消、超时和上游失败都走确定性退款或结算。 |
| A12 | 个人 Key 与团队成员 Key | 按产品决定验证。若团队 Key 应支持视频，修复 `middleware/auth.go` 并更新文档。若不支持，前端文档、错误码和模型展示必须同步收窄。 |
| A13 | 余额、钱包、订阅与组倍率 | 图片数量、视频秒数、分辨率阶梯、文本 token、退款和渠道用量四者一致。并发下不出现负余额或重复退款。 |
| A14 | 脱敏回归 | 对成功 JSON、SSE、错误 JSON、`GET /v1/responses/:id`、任务视图、工件清单、图片 `b64_json` 和视频内容响应扫描供应商名、内部 SKU、上游 URL、签名参数和原始错误 body。 |
| A15 | 进程重启与回滚 | 任务在宿主重启后可以继续查询或进入确定性失败。插件版本回滚不会破坏已有工件、账单和 capability。 |
| A16 | 高并发小样本 | 图片 `n=1`、视频短时长和 Responses 并发各跑固定样本，观察 p50、p95、超时、失败率、重复扣费和上游接管，不把一次成功当作稳定性结论。 |

## 上线门禁与建议顺序

1. 先修宿主统一 metadata 白名单、图片 `b64_json` 失败闭合和所有供应商字段测试。任何成功、异常、流式、任务和媒体路径出现供应商明文都阻塞发布。
2. 明确团队成员 Key 的视频和任务策略，修改 `middleware/auth.go` 或同步前端文档、错误码与公开模型展示。
3. 固化当前数据库中的公开模型、价卡和自定义字段快照，并与 [Sub2API](https://github.com/Wei-Shaw/sub2api) 逐项核对。注册站点、昵称、邀请人等字段应由迁移脚本和回读测试证明，不由图片插件推断。
4. 在隔离环境跑完上述冒烟矩阵，至少记录图片、视频和 Responses 各一组成功、失败、重试、取消、退款和下载样本。没有真实账单和余额前后值，不得宣称价卡迁移完成。
5. 发布前从普通客户视角复查 `/v1/models`、首页、价卡、文档、成功响应、异常响应、SSE、任务查询、媒体下载和用量记录。供应商信息、签名 URL、内部 SKU 和凭据一旦出现，立即回滚。

## 给主任务的交付结论

当前候选适合继续推进“统一协议宿主 + 图片/视频任务插件 + 宿主媒体工件”的路线。旧 `image_bridge.py` 可保留为回归样例和应急 fallback，但不应与原生 Images 插件一起作为生产主路径。真正的上线前缺口集中在四处，分别是元数据脱敏、团队 Key 权限口径、图片 `b64_json` 失败语义和真实计费/长任务 E2E。修复并完成冒烟矩阵后，才有足够证据把 [RealYu API](https://api.realyu.fun/v1) 的图片与视频入口宣布为与 [Sub2API](https://github.com/Wei-Shaw/sub2api) 用户体验一致。
