# RealYu 跟随 [New API](https://github.com/QuantumNous/new-api) 社区能力的升级方案

## 结论

本次升级的长期目标应当是让 [New API](https://github.com/QuantumNous/new-api) 负责协议、插件运行时、任务持久化、轮询、工件代理、重试和计费结算。RealYu 只保留身份字段、站点归属、团队分账、返利、支付、价卡策略、公开脱敏和产品布局等业务差异。

历史上为了兼容 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的图片和视频入口，候选分支保留了旧图片桥和一套自维护的视频适配。当前候选已经具备原生 task plugin、Images、Responses、Videos、Tasks、工件和媒体代理能力。旧图片桥已经默认关闭，视频任务已经迁移到宿主插件协议。接下来应把所有仍能由宿主原生能力承接的路径收敛到原生能力，避免继续维护第二套协议、任务和计费系统。

本文件是升级策略和门禁文件。它不代表所有插件已经通过真实上游和真实账单验收。

## 当前基线

| 项目 | 当前值 | 说明 |
| --- | --- | --- |
| 工作树 | [`C:/srv/realyu-newapi-rebased-20261218`](C:/srv/realyu-newapi-rebased-20261218) | 当前候选工作区，仍有未提交迁移改动 |
| 共同基线 | `0143253591179419b6a1a374ee8e350018dd6c66` | [New API](https://github.com/QuantumNous/new-api) `v1.0.0-rc.53` |
| RealYu 定制提交 | `7ed1cf06`、`e710150e` | 团队、视频网关、迁移兼容层、Type 59 OAuth 停用和门禁文档 |
| 官方上游检查点 | `bd900c868ca578dbb1316288233fa86cacea929d` | `feat(gemini): support gemini-helium thinking levels` |
| 官方插件仓库 | [`New API 官方插件仓库`](https://github.com/QuantumNous/new-api-plugins) | 本次审计拉取的检查点为 `0d08faaff17b20666c24c2c846456c06cebe5d4e` |
| 插件协议 | [`Task Plugin API v1`](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md) | 官方文档仍标记 v1 为未正式发布的契约，升级必须做版本和字段兼容验证 |

共同基线到官方上游目前只有 Gemini helium thinking levels 的小型增量。该提交已在当前共享工作树以不提交的形式应用，并在独立 `relaykit` 模块运行了 `go test ./relayconvert/reasoning -count=1`。

## 历史债务回放

历史材料包括 [图片视频能力调研](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md)、[New API 能力表](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-CAPABILITY-LUT.md)、[上游评估](C:/srv/realyu-newapi-rebased-20261218/lab/UPSTREAM-REVIEW.md)、[用户面与数据面调研](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md) 和旧版 [发布迁移记录](C:/srv/realyu-newapi-rebased-20261218/lab/RELEASE-MIGRATION.md)。这些材料反复出现以下历史债务。

| 历史债务 | 旧做法 | 当前处理 | 后续决策 |
| --- | --- | --- | --- |
| 图片桥 | [`lab/image_bridge.py`](C:/srv/realyu-newapi-rebased-20261218/lab/image_bridge.py) 把 Images 拆成多次 Responses 请求 | 默认关闭，仅显式 legacy 开关可启动 | P0 保持关闭，原生 Images 插件通过真实账单后移除公网启动路径 |
| 本地图片工具 | [`lab/realyu_images.py`](C:/srv/realyu-newapi-rebased-20261218/lab/realyu_images.py) 只覆盖旧实验入口 | 仅作为历史回归样例 | P1 迁移成协议 fixture，不能作为生产转发器 |
| 自维护视频桥 | 旧桥负责提交、轮询、下载和计费 | `realyu-video` 使用宿主 plugin、task、artifact 和 proxy | P0 继续统一宿主链路，旧桥不再作为默认路径 |
| 供应商原始对象透传 | 插件 `metadata` 或错误 body 可能进入响应 | 已增加脱敏和公开视图收敛，但全量矩阵仍待完成 | P0 所有协议、SSE、任务查询、工件清单使用公开白名单 |
| 图片 `b64_json` 回退 URL | 下载失败时可能把上游 URL 作为替代 | 历史代码已有回退风险 | P0 改成失败闭合，不能改变调用者请求格式 |
| 团队任务范围 | 旧入口只按 token 或 owner 过滤 | 当前保存 actor 和 `workspace_user_id` | P0 成员读取自己的任务返回 200，读取其他成员任务返回 404 |
| 自定义模型与价卡 | 通过分支文件和站点脚本维持 | 价卡策略和迁移 ETL 已独立 | P0 价卡、倍率、usage facts 和真实账单必须同源 |

## 官方插件能力与当前候选的差异

官方插件仓库当前包含 Alibaba、Doubao、Google、Hailuo、Jimeng、Kling、Sora、SunoAPI、Vertex AI、Vidu、xAI、Incho、TypeSafe 以及请求处理插件。当前候选内置插件与官方版本的比对结果如下。

| 插件 | 官方检查点 | 当前候选 | 处理意见 |
| --- | --- | --- | --- |
| `alibaba` | 1.5.0 | 1.5.1 | 当前版本含 `happywan`、映射安全和媒体限制定制。保留为 RealYu 兼容版本，逐项回看官方更新 |
| `doubao` | 1.5.0 | 1.5.1 | 当前版本补充首帧和 draft remix。保留定制，不能直接覆盖 |
| `google`、`hailuo`、`jimeng`、`kling`、`sora`、`sunoapi`、`vertex-ai`、`vidu`、`xai` | 与官方最新版本相同 | 相同 | 以官方版本为基线，生产安装记录源 hash 和版本 |
| `incho` | 1.0.2 | 未内置 | 只有在源快照、上游账号和价卡确认后接入。它是音乐插件，不能因为存在于市场就默认公开 |
| `typesafe` | 1.2.0 | 未内置 | 只有在产品需要该模型并完成供应商、计费和隐私审查后接入 |
| `realyu-video` | 官方无同名插件 | 1.4.0 | 这是当前 RealYu 的模型 alias、remix 和渠道承接层。保留为最小兼容插件，逐步把能由官方插件承接的模型迁出 |
| `auto-reasoning`、`content-moderation`、`image-compress`、`param-override`、`request-filter`、`request-redact` | 官方内置 | 相同 | 优先使用宿主注册、请求插件和 dry-run，不在业务代码重复实现 |

官方插件仓库 `0d08faaff17b20666c24c2c846456c06cebe5d4e` 的 latest 版本和 source hash 如下。发布时应把这张表落入构建产物或发布清单，数据库里的 override 也必须回读相同 hash。

| key | version | source sha256 |
| --- | --- | --- |
| `alibaba` | 1.5.0 | `c5f7397f7fa6a2062f80341a2155d7528e837f4debf1e1acc1783c9d762b41d2` |
| `auto-reasoning` | 1.0.0 | `9cdcd8c5a89670172d155c53c4135b48d5848c4b83683ba017f7434de2d44b1a` |
| `content-moderation` | 1.0.0 | `898ccc77ca26668d9a8eb970894ab9ddbb32ec17aa5721becab67f39f890df0e` |
| `doubao` | 1.5.0 | `8b3c9de6b03dc4ca4aff2e2848f60563aa9f07d020449211903de056c85dbfa6` |
| `google` | 1.2.0 | `deb68290adbda09cf98314260df661439e35d8bd912ec42cd475dab714d00179` |
| `hailuo` | 1.5.0 | `e19ca34b2382f41f289adb7ffa70dba40aae7af8688a24615f27014f54ea80b8` |
| `image-compress` | 1.0.0 | `c3ad30dbcb9676cbce6aaa20a5bb24c372e918525db33adb037f707ec7cd5f77` |
| `incho` | 1.0.2 | `0fcda09aef4aeabc6a6a8449d4742ac887c390d49324b2d3f2083b2ca5ad1479` |
| `jimeng` | 1.2.0 | `ca30e406dcfeea7af6d3cb3e17b9ee7fb1b6d24164ab657489435902d5909682` |
| `kling` | 1.2.1 | `050cb857bea1b03141ab2053e7d963a679217f5b32af5032604f2d3ec6c72097` |
| `param-override` | 1.0.0 | `eebca4cd4863597ad0646d3d56f82c7d96a0d9cf92d98363eec2188e1662f20f` |
| `request-filter` | 1.0.0 | `db47c87a60f813cdeb2d4fbf7b933fc1424fa5b62ff6a85fcdfa58323b0bdb17` |
| `request-redact` | 1.0.0 | `4edd19826e51b19a612d749d9d8ff116e902174f8d47b4ee10c5696d39410d0a` |
| `sora` | 1.1.0 | `0ffd66fdf389c7eff407dede145da9409b185c248e89e93e686c97ac3ba15c4e` |
| `sunoapi` | 1.1.0 | `a4679364a8a8f119ab993ae5064b727d9e0af91e4075f6d0bb32d9297ef5285a` |
| `typesafe` | 1.2.0 | `60828f2fc3c32dab787d7748f4f398838dff84de6dd5da438276fc3f54689310` |
| `vertex-ai` | 1.3.1 | `6efae5949e8f5ab8225c9a900c24d8daae34688c45505290a1d3dae3d7bb9257` |
| `vidu` | 1.2.0 | `102d2d8e8013870f06fd437bc5d6fb7552840344539c465254fbe90496773919` |
| `xai` | 1.2.0 | `74aa8a13b63f6a9130372bcd6b26aa3cf20e2b01019973315d454666ed915ce4` |

官方文档说明插件运行在网关内，宿主负责认证、渠道选择、持久化、重试、轮询、计费和结算。插件只转换请求响应并报告 usage facts。官方也明确提示插件 API v1 尚未正式发布，插件具有管理员级信任，因此每次升级都要做 source hash、编译、路由冲突、allowedHosts、fixture、脱敏和账单回归。

版本号相同也不代表源码相同。当前候选与官方 latest hash 不同的内置插件至少包括 `alibaba`、`doubao` 和 `vidu`。`alibaba` 与 `doubao` 是前述 1.5.1 定制，`vidu` 在结果和工件读取时优先 `watermarked_url`。这些差异必须单独留存 source hash 和测试理由，不能伪装成官方原版，也不能在市场同步时静默覆盖。

## 原生能力接入范围

### P0 必须接入并作为首发主路径

| 能力 | 原生入口 | 首发要求 |
| --- | --- | --- |
| 文本 | OpenAI Chat、Responses、Anthropic Messages、Gemini | 同一普通 Key、团队 owner Key 和成员 Key 都要经过模型列表、请求、流式、usage 和扣款验证 |
| 图片生成与编辑 | `/v1/images/generations`、`/v1/images/edits`、`openai_image` plugin protocol | 覆盖 URL、base64、编辑输入、mask、`n`、流式和失败退款。公开响应不得出现供应商 URL |
| 视频 | `/v1/videos`、Responses、`openai_video`、通用任务 | 文生视频、图生视频、remix、进度、轮询、工件、内容代理、Range、HEAD、取消和超时都走宿主任务链路 |
| 通用任务 | `/v1/tasks/:pluginKey`、任务查询和 artifact content | 任务 ID、actor、workspace scope、工件 capability、重复查询和重复回调保持幂等 |
| 音频 | `/v1/audio/speech`、`/v1/audio/transcriptions`、`/v1/audio/translations` | Type 60 复用 OpenAI adaptor，真实 upstream 和团队 Key 计费需要补验 |
| 音乐 | 原生 `sunoapi` task plugin | 任务状态、歌曲工件、音频下载和价格事实必须完整验收 |
| 供应商脱敏 | 宿主响应投影、SSE、任务视图、artifact 列表和错误 | 只允许公开模型、状态、进度、usage 和宿主 capability URL |

### P1 接入并纳入升级清单

| 能力 | 当前原生状态 | 接入条件 |
| --- | --- | --- |
| Embeddings | `/v1/embeddings` 原生 relay | 对照现网模型、分组和倍率后跑真实 usage smoke |
| Rerank | `/v1/rerank` 原生 relay | 确认下游客户端是否承诺使用，补模型和计价测试 |
| Moderation | `/v1/moderations` 原生 relay，另有 content-moderation task plugin | 明确是公开模型还是内部策略插件，避免重复暴露两个语义 |
| Batch | 原生渠道能力和 task plugin batch hook | 先确认旧站是否有真实 batch 数据。若存在，补 hold/capture/release 和失败重试 |
| Realtime | Responses WebSocket / `/v1/realtime` | 只有真实上游支持且计费语义明确时开放，补断线、重连、usage 和供应商脱敏 |
| Web search | RelayKit 的托管工具转换 | 对照 OpenAI、Claude、Gemini 三种协议工具形态，验证工具调用和公开结果字段 |
| 文件与媒体 | 宿主 multipart、artifact proxy 和下载能力 | 验证大小、Range、过期 capability、私有上游地址和任务 scope |

### P2 保持可用但不作为本次切换条件

`incho`、`typesafe` 和没有现网对应模型的官方插件先保持市场可安装状态。它们不能因为能编译就进入公开模型列表、价卡和用户 Key 的可调用范围。接入前要有上游账号、模型集合、价格、隐私、脱敏和真实请求证据。

## 跟随社区的实现方式

### 版本双锁

每个候选发布必须保存以下信息。

1. [New API](https://github.com/QuantumNous/new-api) 的 commit、tag、Go module 版本和 `relaykit`、`pluginkit`、`tokenkit` 独立模块测试结果。
2. [New API 官方插件仓库](https://github.com/QuantumNous/new-api-plugins) 的 index commit、plugin key、version、source sha256、README 版本和安装来源。
3. RealYu 自定义插件的 source sha256、版本、变更理由、兼容的宿主 commit 和回滚版本。
4. 数据库迁移版本、插件数据库 override 版本、公开模型和价卡快照 ID。

### 三条同步通道

| 同步通道 | 做法 | 禁止事项 |
| --- | --- | --- |
| 上游核心 | 定期 fetch `upstream/main`，以共同基线做 range-diff，先在干净 worktree 合并，再回到 RealYu 工作树做契约测试 | 禁止直接覆盖团队、返利、支付、站点字段和脱敏策略 |
| 官方插件 | 读取 marketplace index，下载固定 source hash，先禁用旧 override，再编译、dry-run、预检路由冲突，最后激活新版本 | 禁止用“最新”浮动 URL 直接覆盖生产插件，禁止跳过 source review |
| RealYu 兼容层 | 保留小而清晰的产品层。优先通过 channel settings、task plugin manifest、request plugin 和 service hook 接入 | 禁止继续复制宿主协议、任务状态机、artifact proxy 和第二套计费引擎 |

### 兼容层的目标形态

后续目录应逐步收敛为以下边界。

- `controller` 和 `service` 只保留 RealYu API、团队、affiliate、支付、注册站点、价卡和脱敏政策。
- `relay` 只保留必要的产品计费和权限 hook，协议转换优先回到 [New API](https://github.com/QuantumNous/new-api) 原生 `relaykit`。
- `plugins/tasks/realyu-video` 只保留模型 alias、供应商请求字段和 RealYu 必需的 usage facts。通用视频模型优先切换到官方插件。
- `lab/image_bridge.py` 和 `lab/realyu_images.py` 只保留测试 fixture 或显式回滚，不再作为生产启动依赖。
- 前端使用 [New API](https://github.com/QuantumNous/new-api) 原生 `web/src` 页面，RealYu 只扩展返利、注册站点、价卡头部和站点文案。

## 升级和回滚流程

1. 建立只读生产源快照并冻结业务表高水位。
2. 创建干净 worktree，更新 [New API](https://github.com/QuantumNous/new-api) 上游和官方插件仓库，不在 dirty 迁移工作树直接 rebase。
3. 运行独立模块构建和测试。命令包含 `GOWORK=off go build ./...`，以及在 `relaykit`、`pluginkit`、`tokenkit` 目录分别运行同样检查。
4. 对每个官方插件运行编译、fixture、manifest schema、路由冲突预检和 pricing issues 检查。需要真实 upstream 的插件先绑定隔离渠道。
5. 对 P0 能力运行普通 Key、团队 owner Key、团队 member Key 的矩阵。成员读取其他成员任务必须返回 404。
6. 对每个插件记录成功、上游失败、超时、取消、重复查询、重复回调、下载、Range、HEAD、失败退款、usage 和公开脱敏结果。
7. 通过数据库逐列 reconcile、真实倍率和账单对账、ZPay 小额支付、普通用户视角回归后才允许切换。
8. 回滚使用上一套已验证的代码 commit、插件版本和数据库只读快照。正在运行的任务先完成或进入确定性失败，不能只替换二进制。

## 升级门禁

| 门禁 | 通过条件 |
| --- | --- |
| 协议 | Chat、Responses、Anthropic、Gemini、Images、Videos、Audio 和 Tasks 的请求与响应字段稳定 |
| 插件 | 版本、hash、manifest、allowedHosts、路由冲突、fixture 和 dry-run 全通过 |
| 任务 | 任务持久化、轮询、重启恢复、artifact、Range、HEAD、超时、取消和重复回调通过 |
| 计费 | usage facts、预扣、完成结算、失败退款、倍率、订阅、团队归因和真实账单一致 |
| 权限 | 普通 Key、owner Key、member Key 的能力边界一致。member 不能读其他 member 任务 |
| 脱敏 | 成功、错误、SSE、任务视图、工件列表、音频和媒体下载均没有供应商凭据、地址、签名、私有 SKU 或原始 body |
| 数据库 | SQLite、MySQL、PostgreSQL 的新库和升级库重复启动、逐列回读和幂等迁移通过 |
| 回滚 | 插件降级、代码回滚和旧任务读取不会破坏账单、任务、工件和 capability |

## 当前建议

可以把 [New API](https://github.com/QuantumNous/new-api) 原生插件作为本次上线的唯一媒体主路径。当前代码已经完成宿主协议和旧 bridge 默认关闭，但还不能宣布“所有插件能力已上线”。首发前应先完成 P0 真实模型、媒体任务、音频和音乐的上游与账单矩阵，再把 P1 原生能力逐项打开。

此策略让后续社区更新集中在上游 commit、官方插件版本和兼容测试上。RealYu 的自定义代码只处理产品业务语义，避免继续维护一个与 [New API](https://github.com/QuantumNous/new-api) 并行的网关内核。

## 调研证据

- [原生插件债务审计](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md)
- [上游能力矩阵](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md)
- [图片视频迁移调研](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md)
- [New API 能力表](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-CAPABILITY-LUT.md)
- [任务插件官方仓库](https://github.com/QuantumNous/new-api-plugins)
- [任务插件 API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md)
- [插件安装和管理说明](https://github.com/QuantumNous/new-api-docs-v1/blob/main/content/docs/en/plugins/installation.mdx)
