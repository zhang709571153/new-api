# RealYu New API 插件验收矩阵（2026-12-19）

本表来自隔离数据库副本和本地候选二进制。源码哈希是 SHA-256，`served_sha256` 是运行时实际服务的版本，`factory_sha256` 是当前工作树文件版本。报告不包含 API Key、渠道密钥、上游地址或签名 URL。

## 运行指纹

- 候选二进制 SHA-256 `441A5FA7335AE3BBFC96142B538243E314FC869205E20410DEDDBC3015BC6343`
- Task Plugin runtime generation `20`，重建状态 `success`，插件错误数 `0`
- 请求插件已配置实例 `0`

## 总验收表

| 插件 | 版本 | 服务层 | served SHA-256 | 协议/请求钩子 | 上游类型 | 声明模型数 | 匹配渠道 / 活跃 | dry-run | 真实冒烟 | 缺口 |
|---|---:|---|---|---|---|---:|---:|---|---|---|
| alibaba | 1.5.1 | factory | `1e39d02db8363cb7e2306d30016e58235d7e8dd4ba7322161dc256e01b082bc0` | openai_responses(stream,sync,background), openai_video, openai_image | vendor,new_api | 56 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| auto-reasoning | 1.0.0 | factory | `9cdcd8c5a89670172d155c53c4135b48d5848c4b83683ba017f7434de2d44b1a` | request | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| content-moderation | 1.0.0 | factory | `898ccc77ca26668d9a8eb970894ab9ddbb32ec17aa5721becab67f39f890df0e` | ingress/reply | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| doubao | 1.5.1 | factory | `8db924578e2b6d9b36e22880d64b59fa74ab6652da65f24a763b6695698edbaf` | openai_responses(stream,sync,background), openai_video, openai_image | vendor,new_api | 15 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| google | 1.2.0 | factory | `deb68290adbda09cf98314260df661439e35d8bd912ec42cd475dab714d00179` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 4 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| hailuo | 1.5.0 | factory | `e19ca34b2382f41f289adb7ffa70dba40aae7af8688a24615f27014f54ea80b8` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 11 | 2 / 2 | PASS | PARTIAL | 真实任务完成但 artifact 内容下载返回 502 artifact_request_rejected |
| image-compress | 1.0.0 | factory | `c3ad30dbcb9676cbce6aaa20a5bb24c372e918525db33adb037f707ec7cd5f77` | outbound | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| jimeng | 1.2.0 | factory | `ca30e406dcfeea7af6d3cb3e17b9ee7fb1b6d24164ab657489435902d5909682` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 1 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| kling | 1.2.1 | factory | `050cb857bea1b03141ab2053e7d963a679217f5b32af5032604f2d3ec6c72097` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 4 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| param-override | 1.0.0 | factory | `eebca4cd4863597ad0646d3d56f82c7d96a0d9cf92d98363eec2188e1662f20f` | outbound | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| realyu-video | 1.4.0 | override | `e675fa55c8643a625bf6b505ca068f1c3512ba54194ed7430d2238d55c55affd` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 15 | 48 / 26 | PASS | PASS | DB override hash 与当前工作树文件不一致; 需补测 responses stream/background、取消/重试与 remix 计费 |
| request-filter | 1.0.0 | factory | `db47c87a60f813cdeb2d4fbf7b933fc1424fa5b62ff6a85fcdfa58323b0bdb17` | ingress/egress/reply/validateConfig | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| request-redact | 1.0.0 | factory | `4edd19826e51b19a612d749d9d8ff116e902174f8d47b4ee10c5696d39410d0a` | ingress/egress/reply/validateConfig | request-host | 0 | 0 / 0 | PASS | SKIP | 无已配置实例，真实请求未覆盖 |
| sora | 1.1.0 | factory | `0ffd66fdf389c7eff407dede145da9409b185c248e89e93e686c97ac3ba15c4e` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 2 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| sunoapi | 1.1.0 | factory | `a4679364a8a8f119ab993ae5064b727d9e0af91e4075f6d0bb32d9297ef5285a` | openai_responses(stream,sync,background) | vendor,new_api | 2 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| vertex-ai | 1.3.1 | factory | `6efae5949e8f5ab8225c9a900c24d8daae34688c45505290a1d3dae3d7bb9257` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 7 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| vidu | 1.2.0 | factory | `45201341cf8b5788ef4eabf931805e8dafec646556eb0b8f727598631eaea39f` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 16 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |
| xai | 1.2.0 | factory | `74aa8a13b63f6a9130372bcd6b26aa3cf20e2b01019973315d454666ed915ce4` | openai_responses(stream,sync,background), openai_video | vendor,new_api | 3 | 0 / 0 | PASS | SKIP | 当前基线无匹配活动渠道 |

## Hash 漂移

- `realyu-video` served `e675fa55c8643a625bf6b505ca068f1c3512ba54194ed7430d2238d55c55affd`，工作树 factory `401d0d1152516944a6bb655ccc31f9610bd879b26bf66e64c1929c979a680e8e`

## 模型绑定表

| 插件 | 声明模型数 | 活跃路由模型 | 非活跃匹配模型 | 活跃渠道数 |
|---|---:|---|---|---:|
| alibaba | 56 | — | — | 0 |
| auto-reasoning | 0 | — | — | 0 |
| content-moderation | 0 | — | — | 0 |
| doubao | 15 | — | — | 0 |
| google | 4 | — | — | 0 |
| hailuo | 11 | MiniMax-H3 | — | 2 |
| image-compress | 0 | — | — | 0 |
| jimeng | 1 | — | — | 0 |
| kling | 4 | — | — | 0 |
| param-override | 0 | — | — | 0 |
| realyu-video | 15 | MiniMax-H3, gemini-omni-1.2-flash, grok-imagine-video-1.5, happywan, happywan-prime, kling-v4.0, magi-2, pixverse-v7, seedance-2.0, seedance-2.0-fast, seedance-2.0-mini, seedance-2.5, seedance-2.5-flash, wan3.0-video, wan3.0-video-prime | MiniMax-H3, grok-imagine-video-1.5, kling-v4.0, magi-2, seedance-2.0, seedance-2.0-fast, seedance-2.0-mini, seedance-2.5, seedance-2.5-flash, wan3.0-video, wan3.0-video-prime | 26 |
| request-filter | 0 | — | — | 0 |
| request-redact | 0 | — | — | 0 |
| sora | 2 | — | — | 0 |
| sunoapi | 2 | — | — | 0 |
| vertex-ai | 7 | — | — | 0 |
| vidu | 16 | — | — | 0 |
| xai | 3 | — | — | 0 |

## dry-run 结果

- 18/18 插件的可调用钩子通过。任务插件调用 `extractUsage`，请求插件调用 `/api/request_plugin/dry_run`。`meta` 是 manifest 对象而非函数，因此不把它作为失败项。
- Hailuo 首次夹具使用 480p，被插件自身约束拒绝，改为 768p 后通过。这属于测试夹具修正，不是运行时失败。

## 真实冒烟结果

- `realyu-video / pixverse-v7` 通过。提交、轮询、完成态和 `video/mp4` 内容下载均为 200，任务状态 SUCCESS，usage facts 为 4 秒，结算状态 settled。首次带 `size=720x1280` 的请求因与 480p 冲突返回 400，未计入通过样本，随后省略 size 重跑成功。
- `hailuo / MiniMax-H3` 部分通过。提交、轮询、完成态和结算均成功，5 秒 768P 任务进入 SUCCESS，但内容下载返回通用 `502 artifact_request_rejected`。这是当前明确的发布阻塞项。
- 其他任务插件没有匹配活动渠道，未发送真实请求。请求插件没有配置实例，未发送真实请求。
- 下游 JSON、任务状态和媒体响应的脱敏扫描未发现密钥、签名 URL 或供应商地址。Hailuo 的 artifact 错误也只返回通用错误码。

## 当前缺口
- Task Plugin API v1 仍处于官方文档标注的 unreleased 状态，不能只凭 apiVersion=1 判定兼容
- 本次真实请求只覆盖了当前有活动路由的 RealYu Video 与 Hailuo，其余插件保留为未联通状态
- Host 当前显式协议为 openai_responses、openai_video、openai_image，Files、Batches、Fine-tunes 等能力未纳入这套 task host 验收
- 真实冒烟使用隔离数据库副本与本地候选二进制，不能替代公网入口和正式生产节点回归
- `realyu-video` 当前运行的是数据库 override，服务哈希与工作树 `plugin.js` 哈希不同。发布前必须决定是回读 override 作为正式源码，还是重新发布工作树版本，并重新跑一轮验收。
- Hailuo 的 H3 artifact 下载链路需要修复或明确网关代理策略，修复后要复测成功、失败、流式事件和文件下载。

## 验收判定

**当前不能判定为全量安全可发布。** New API 原生插件 Host、dry-run、RealYu Video 的 Type-60 真实链路和结算链路已被实测。Hailuo artifact 下载失败、工作树与数据库 override 漂移、其他插件缺少活动路由、请求插件缺少实例，以及 Files/Batches/Fine-tunes 等协议空白仍需处理。

## 参考

- [New API](https://github.com/QuantumNous/new-api)
- [New API official plugins](https://github.com/QuantumNous/new-api-plugins)
- [Task Plugin API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md)
- [Task Plugin API README](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/README.md)
