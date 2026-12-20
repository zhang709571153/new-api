# RealYu 音频、语音与音乐能力调研

## 调研范围

本次审计比较了 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的旧音频入口、当前 [New API](https://github.com/QuantumNous/new-api) 的频道适配器、原生 task plugin 和同步脚本。调研不使用生产凭据，也没有发起供应商请求。

## 关键发现

| 能力 | 当前入口 | 结论 |
|---|---|---|
| OpenAI 兼容 TTS | `/v1/audio/speech` | [New API](https://github.com/QuantumNous/new-api) 原生路由和 OpenAI 适配器支持 JSON 请求。Type 60 频道已改为复用该适配器 |
| OpenAI 兼容 STT | `/v1/audio/transcriptions` | 原生路由支持 multipart 文件。Type 60 频道已复用同一转换逻辑 |
| OpenAI 兼容翻译 | `/v1/audio/translations` | 与 STT 共用 multipart 转换逻辑。Type 60 频道不再在转发前拒绝 |
| Suno 音乐与歌词 | `sunoapi` task plugin | 插件声明 `suno_music` 和 `suno_lyrics`，使用任务提交、轮询和音频工件下载。当前已有 Type 60 上游链路测试 |
| 视频原生音轨 | 视频 task plugin 的 `audio` 或 `generate_audio` 事实 | 由视频插件计费和任务协议处理，不依赖 `/v1/audio/*` |
| Type 60 音频转发 | `relay/channel/newapi.Adaptor` | 原实现直接返回 `endpoint not supported`，已经改为委托 `openaiAdaptor.ConvertAudioRequest` |

## 代码修复

`relay/channel/newapi/adaptor.go` 现在把音频请求交给 OpenAI 适配器。这保留了语音合成的 JSON body，也保留了转录和翻译的 multipart 文件、模型字段和表单字段。

`relay/channel/newapi/adaptor_test.go` 覆盖以下回归场景

- TTS 请求保留模型、输入、声音和输出格式
- STT multipart 请求保留模型、文件名、文件内容和语言字段

## 频道映射口径

同步脚本只为视频账户写入 `task_plugin_key=realyu-video`。专用音频占位账户会继续被过滤，避免把无可用公共模型的占位行发布出去。普通音频账户沿用兼容频道自身的 OpenAI、Gemini 或其他专用适配器。

Suno 音乐使用 `sunoapi` task plugin。它可以通过 Type 60 上游网关提交和轮询，音频结果以宿主工件形式返回。它不依赖 Type 60 的 `/v1/audio/*` 转换器。

## 验证命令

```powershell
$env:GOWORK='off'
go test -p 1 ./relay/channel/newapi -count=1
go test -p 1 ./relay/channel/newapi ./relay ./router -run 'Test(ConvertAudioRequestDelegates|TaskAdaptorChainsSunoBatchFetchThroughNewAPIUpstream|PinOriginTaskPluginContext|GetTaskAdaptor)' -count=1
git diff --check
```

以上定向测试通过。真实 TTS、STT、音乐生成、团队 owner/member Key、上游扣款和公网脱敏仍属于主线发布门禁，不能由本地适配器测试替代。

## 放行结论

Type 60 音频转换器的代码缺口已修复，静态契约和定向测试通过。是否有音频模型必须使用 Type 60 频道，以及真实音频价格和上游余额，仍需在冻结源快照和普通、团队 Key 五类冒烟中回读。
