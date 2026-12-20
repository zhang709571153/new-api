# RealYu / New API 无扣费阻塞修复记录

日期：2026-12-19

本轮没有新增真实供应商、支付或媒体调用。修复依据此前已保存的冒烟结果，范围限定为可以在本地 fixture 验证的桥接问题。

## 已修复

### 视频成品代理

- `TaskContentRequest` 增加 `TrustedCredentialless` 内部标记。
- 仅当任务插件运行在 type-60 New API 渠道、插件声明支持 `new_api` 且成品请求明确 `credentialless` 时启用。
- 成品仍经过任务归属检查，普通 credentialless URL 仍经过 SSRF 校验。
- 代理请求不携带调用方或供应商 Authorization。type-60 插件成品在部署出口 DNS 将外部地址解析为保留地址时，改走渠道 transport，避免已完成任务返回 502。

### Kling 视频参数

- `realyu-video` 对 `kling-v4.0` 的 `seconds`/`duration` 统一执行整数 3–30 校验。
- 校验覆盖 `openai_video` JSON、multipart、`openai_responses` 以及提交构造，避免额度预留后才被上游拒绝。
- `model_mapping` 的分辨率桶映射保持数据库配置驱动。fixture 验证 720 桶、resolution 和 seconds 一致。

### 图片协议兼容

- 仅对 `gpt-image-2*` 别名过滤旧 `response_format` 字段。
- 旧模型仍保留该字段，避免扩大兼容性变更。

## 验证

以下测试均通过：

```text
go test ./plugins -count=1
go test ./relay/channel/openai -run 'TestConvertImageRequest(Filter|Preserves)' -count=1
go test ./relay/channel/task/jsplugin -run 'TestTaskAdaptor(BuildContentRequestHookAndMissingFallback|AllowsExplicitCredentiallessCDNRequest|MarksCredentiallessArtifactTrustedForNewAPIUpstream)' -count=1
go test ./controller -run 'TestPrivateChannelMedia(UsesTrustedCredentiallessNewAPITransport|DoesNotTrustOtherURLs|DownloadEndpoints|RejectsCrossOriginRedirect)' -count=1
```

完整 `go test ./controller -count=1` 在本机运行超过一分钟无输出，已中止，未将其计入通过项。相关视频代理定向测试已通过。

新增或更新的测试文件包括 `plugins/realyu_video_test.go`、`relay/channel/openai/image_generation_test.go`、`controller/video_proxy_channel_test.go` 和 `plugins/hailuo_responses_test.go`。

## 未覆盖

- 没有宣称真实媒体重新调用成功，后续仍需在充值与数据桥接放行后，由主线按预算执行一次完整任务状态、取消、工件权限和账单验证。
- type-60 credentialless 成品只有在初始 URL 被部署侧 SSRF 解析拒绝时才跳过重定向 SSRF 校验。配置渠道代理本身不会扩大重定向信任范围，仍应由主线做最终安全复核。
