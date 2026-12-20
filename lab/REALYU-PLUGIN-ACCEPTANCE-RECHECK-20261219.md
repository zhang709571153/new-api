# RealYu / NewAPI 插件验收复核 2026-12-19

本次复核以 [New API](https://github.com/QuantumNous/new-api) 原生任务与 artifact 协议为准，并对照 [new-api-plugins](https://github.com/QuantumNous/new-api-plugins) 的 [Task Plugin API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md)。

## 结论

- RealYu Video 的 override 已和工作树统一，服务实际加载哈希为 `3dfcf237b7cf03f75837ada065c8747dea8fb67a96a21a2e49f946e1d0a59b24`，基线数据库已回写同一哈希。
- RealYu Video / `pixverse-v7` 真实冒烟通过，提交、轮询、完成、结算与原生 artifact 下载均成功，返回 `video/mp4`。
- Hailuo / `MiniMax-H3` 的生成、轮询和结算通过，内容下载仍被原生 SSRF 策略拒绝。这个拒绝对应解析后的 IANA 基准/保留网段地址，属于安全策略命中，不是把上游成功误判为生成失败。
- 没有保留供应商专用代理绕过。原生 `VideoProxy` 和任务 artifact 路由仍是正式路径。

## 插件清单与验收表

| 插件 | 版本 | 生效层 | 源哈希 | 协议 | 模型数 | 活动渠道 | 最小 hook 冒烟 | 缺口 |
|---|---:|---|---|---|---:|---:|---:|---|
| `alibaba` | 1.5.1 | `factory` | `1e39d02db836…` | openai_responses, openai_video, openai_image | 56 | 0/0 | 56/56 | 当前基线无活动绑定，真实上游未覆盖 |
| `auto-reasoning` | 1.0.0 | `factory` | `9cdcd8c5a896…` | — | 0 | 0/0 | SKIP | 转换插件，非任务模型 |
| `content-moderation` | 1.0.0 | `factory` | `898ccc77ca26…` | — | 0 | 0/0 | SKIP | 转换插件，非任务模型 |
| `doubao` | 1.5.1 | `factory` | `8db924578e2b…` | openai_responses, openai_video, openai_image | 15 | 0/0 | 15/15 | 当前基线无活动绑定，真实上游未覆盖 |
| `google` | 1.2.0 | `factory` | `deb68290adbd…` | openai_responses, openai_video | 4 | 0/0 | 4/4 | 当前基线无活动绑定，真实上游未覆盖 |
| `hailuo` | 1.5.0 | `factory` | `57aa8bb2a638…` | openai_responses, openai_video | 11 | 2/2 | 11/11 | H3 artifact 被 native SSRF 拒绝 |
| `image-compress` | 1.0.0 | `factory` | `c3ad30dbcb96…` | — | 0 | 0/0 | SKIP | 转换插件，非任务模型 |
| `jimeng` | 1.2.0 | `factory` | `ca30e406dcfe…` | openai_responses, openai_video | 1 | 0/0 | 1/1 | 当前基线无活动绑定，真实上游未覆盖 |
| `kling` | 1.2.1 | `factory` | `050cb857bea1…` | openai_responses, openai_video | 4 | 0/0 | 4/4 | 当前基线无活动绑定，真实上游未覆盖 |
| `param-override` | 1.0.0 | `factory` | `eebca4cd4863…` | — | 0 | 0/0 | SKIP | 转换插件，非任务模型 |
| `realyu-video` | 1.4.0 | `override_over_factory` | `3dfcf237b7cf…` | openai_responses, openai_video | 15 | 48/26 | 15/15 | 真实 PixVerse 链通过，其他模型仅做 hook smoke |
| `request-filter` | 1.0.0 | `factory` | `db47c87a60f8…` | — | 0 | 0/0 | SKIP | 无实例，未做真实调用 |
| `request-redact` | 1.0.0 | `factory` | `4edd19826e51…` | — | 0 | 0/0 | SKIP | 无实例，未做真实调用 |
| `sora` | 1.1.0 | `factory` | `0ffd66fdf389…` | openai_responses, openai_video | 2 | 0/0 | 2/2 | 当前基线无活动绑定，真实上游未覆盖 |
| `sunoapi` | 1.1.0 | `factory` | `a4679364a8a8…` | openai_responses | 2 | 0/0 | 2/2 | 当前基线无活动绑定，真实上游未覆盖 |
| `vertex-ai` | 1.3.1 | `factory` | `6efae5949e8f…` | openai_responses, openai_video | 7 | 0/0 | 7/7 | 当前基线无活动绑定，真实上游未覆盖 |
| `vidu` | 1.2.0 | `factory` | `45201341cf8b…` | openai_responses, openai_video | 16 | 0/0 | 16/16 | 当前基线无活动绑定，真实上游未覆盖 |
| `xai` | 1.2.0 | `factory` | `74aa8a13b63f…` | openai_responses, openai_video | 3 | 0/0 | 3/3 | 当前基线无活动绑定，真实上游未覆盖 |

## 模型绑定清单

以下是插件声明的全部模型绑定，136 个模型均用模型文档允许的最小参数通过 `buildSubmitRequest` hook。
- `alibaba`（56）: `wan3.0-video`, `wan3.0-video-prime`, `happywan`, `wan2.7-t2v`, `wan2.7-t2v-2026-04-25`, `wan2.7-t2v-2026-06-12`, `wan2.7-i2v`, `wan2.7-i2v-2026-04-25`, `wan2.6-t2v`, `wan2.6-t2v-us`, `wan2.6-i2v`, `wan2.6-i2v-flash`, `wan2.6-i2v-us`, `wan2.5-t2v-preview`, `wan2.5-i2v-preview`, `wan2.2-t2v-plus`, `wan2.2-i2v-flash`, `wan2.2-i2v-plus`, `wan2.2-kf2v-flash`, `wan2.2-s2v`, `wanx2.1-t2v-plus`, `wanx2.1-t2v-turbo`, `wanx2.1-i2v-plus`, `wanx2.1-i2v-turbo`, `wan2.7-image-pro`, `wan2.7-image`, `wan2.6-image`, `wan2.6-t2i`, `wan2.5-t2i-preview`, `wan2.2-t2i-flash`, `wan2.2-t2i-plus`, `wanx2.1-t2i-turbo`, `wanx2.1-t2i-plus`, `wanx2.0-t2i-turbo`, `wan2.5-i2i-preview`, `wanx2.1-imageedit`, `qwen-image`, `qwen-image-plus`, `qwen-image-max`, `qwen-image-2.0`, `qwen-image-2.0-pro`, `qwen-image-3.0`, `qwen-image-3.0-pro`, `qwen-image-edit`, `qwen-image-edit-plus`, `qwen-image-edit-max`, `z-image-turbo`, `qwen-image-plus-2026-01-09`, `qwen-image-max-2025-12-30`, `qwen-image-2.0-2026-03-03`, `qwen-image-2.0-pro-2026-03-03`, `qwen-image-2.0-pro-2026-04-22`, `qwen-image-2.0-pro-2026-06-22`, `qwen-image-edit-plus-2025-10-30`, `qwen-image-edit-plus-2025-12-15`, `qwen-image-edit-max-2026-01-16`
- `doubao`（15）: `doubao-seedance-1-0-pro-250528`, `doubao-seedance-1-0-lite-t2v`, `doubao-seedance-1-0-lite-i2v`, `doubao-seedance-1-5-pro-251215`, `doubao-seedance-2-0-260128`, `doubao-seedance-2-0-fast-260128`, `doubao-seedance-2-0-mini-260615`, `doubao-seedance-2-5-260628`, `doubao-seedream-5-5-261028`, `doubao-seedream-5-0-pro-260628`, `doubao-seedream-5-0-flash-260915`, `doubao-seedream-5-0-lite-260128`, `doubao-seedream-5-0-260128`, `doubao-seedream-4-5-251128`, `doubao-seedream-4-0-250828`
- `google`（4）: `veo-3.0-generate-001`, `veo-3.0-fast-generate-001`, `veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`
- `hailuo`（11）: `MiniMax-H3`, `MiniMax-H3-Max`, `MiniMax-Hailuo-2.3`, `MiniMax-Hailuo-2.3-Fast`, `MiniMax-Hailuo-02`, `T2V-01-Director`, `T2V-01`, `I2V-01-Director`, `I2V-01-live`, `I2V-01`, `S2V-01`
- `jimeng`（1）: `jimeng_vgfm_t2v_l20`
- `kling`（4）: `kling-v2-5-turbo`, `kling-v2-6`, `kling-v3`, `kling-4.0`
- `realyu-video`（15）: `happywan`, `happywan-prime`, `wan3.0-video`, `wan3.0-video-prime`, `seedance-2.5`, `seedance-2.5-flash`, `seedance-2.0`, `seedance-2.0-fast`, `seedance-2.0-mini`, `MiniMax-H3`, `kling-v4.0`, `grok-imagine-video-1.5`, `magi-2`, `pixverse-v7`, `gemini-omni-1.2-flash`
- `sora`（2）: `sora-2`, `sora-2-pro`
- `sunoapi`（2）: `suno_music`, `suno_lyrics`
- `vertex-ai`（7）: `veo-3.0-generate-001`, `veo-3.0-fast-generate-001`, `veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`, `gemini-omni-1.2-flash`, `gemini-omni-1.1-flash-preview`, `gemini-omni-flash-preview`
- `vidu`（16）: `viduq3-pro`, `viduq3-turbo`, `viduq3-pro-fast`, `viduq3`, `viduq3-mix`, `viduq3-ad`, `viduq3-drama`, `viduq4-preview`, `viduq2-pro`, `viduq2-turbo`, `viduq2-pro-fast`, `viduq2`, `viduq1-classic`, `viduq1`, `vidu2.0`, `vidu1.5`
- `xai`（3）: `grok-imagine-video`, `grok-imagine-video-1.5`, `grok-imagine-video-1.5-lite`

## 基线通道绑定

- `realyu-video` 在基线库有 48 个 type-60 任务通道，其中 26 个启用、22 个停用。插件源哈希已和基线 override 行一致。

## 真实冒烟

- `realyu-video / pixverse-v7`：HTTP 200 提交，最终状态 completed，结算完成，artifact HTTP 200，`video/mp4`，样本 587552 字节。
- `hailuo / MiniMax-H3`：HTTP 200 提交，最终状态 completed，结算完成，artifact HTTP 502 `artifact_request_rejected`。
- request-plugin：验收库没有配置实例，因此记为 SKIP，不把“无实例”当作失败。

## 防护分支审计

- 保留原生 URL、重定向、请求头和 credentialless 约束。credentialless 只允许 GET/HEAD，不能带 body 或凭据头。
- 重定向会重新做 SSRF 检查，跨源 credentialed 重定向会拒绝，credentialless 跨源重定向会清理头部。
- 同源 New API channel 请求继续走 channel transport。没有全局打开 `AllowPrivateIp`，也没有添加供应商专用绕过。
- 现有测试覆盖 URL 解析、代理循环、私网地址、重定向、头部注入、credentialless 约束、Range 和 HEAD。

## 测试与产物

- 候选二进制 SHA256 `0554E7015943146BB2AA060B45277E4F2D7301031AF8CBADF6C94C1900BBB70A`。
- `go test -timeout 120s ./plugins ./relay/channel/task/jsplugin` 通过。
- 原生 artifact 相关 controller 回归测试通过。
- 机器可读报告：`REALYU-PLUGIN-ACCEPTANCE-RECHECK-20261219.json`。
- 详细最小模型结果：`all_models_minimal_smoke_final.json`。

### 仍需处理的发布缺口

Hailuo 仍不能标记为全链路 PASS。要解除阻塞，需要把 Hailuo 绑定到确实提供 Hailuo 路由的 New API 上游，或由运维提供经过审查的安全出网策略。当前不建议改成全局放开私网地址。
