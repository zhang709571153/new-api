# DC9 冻结快照后的真实端到端冒烟回执

## 范围

本回执基于已经完成权威回放的 [New API](https://github.com/QuantumNous/new-api) 预览实例，数据源仍是 [Sub2API](https://github.com/Wei-Shaw/sub2api) DC9 冻结快照。没有读取 live DC9，也没有向生产站点写入数据。调用入口是本地 [RealYu API](https://api.realyu.fun) 预览服务 `http://127.0.0.1:3310/`。

OAuth 沿用延期决定。真实支付没有执行，钱包页面继续 fail-closed。

## 真实请求结果

| 能力 | Key 范围 | 结果 |
| --- | --- | --- |
| Chat Completions | 普通、团队 owner、额度充足的团队 member | `deepseek-flash` 均返回 HTTP 200，均带 usage |
| 跨品牌文本 | 普通 Key | GPT、Claude、Gemini、DeepSeek 各返回 HTTP 200 |
| Responses | 普通 Key | GPT Responses 返回 HTTP 200，返回完整 response 结构和 usage |
| Anthropic Messages | 普通 Key | Claude Messages 返回 HTTP 200，返回 content 和 usage |
| Images | 普通 Key | `gpt-image-2` 以 1024×1024 返回 1 个 base64 图片结果 |
| Audio Transcriptions | 普通 Key | multipart WAV 进入 `realyu-asr`，返回 HTTP 200、duration、text 和 usage |
| Video 文生视频 | 普通 Key | `wan3.0-video` 提交 HTTP 200，轮询进入 completed |
| Video 文生视频 | 团队 member Key | `wan3.0-video` 提交 HTTP 200，轮询进入 completed |
| Video Content | 普通、团队 member | HEAD 返回 HTTP 200 和 `video/mp4`，Range GET 返回 HTTP 206 |
| 成员任务隔离 | 错误 scope 的 Key | 读取另一个 scope 的任务返回 `task_not_exist` |

团队 member 另有一把对应 DC9 已耗尽团队额度的 Key 返回 `insufficient_user_quota`。这与冻结快照中该团队订阅已用尽的状态一致，不是成员鉴权或任务路由断链。冒烟使用了同一冻结快照里仍有可用团队额度的成员 Key 完成媒体闭环。

## 本轮修复

真实媒体验证发现某些签名内容源拒绝 HEAD。网关原先会把这个结果返回为 502。现在 [New API](https://github.com/QuantumNous/new-api) 的媒体代理在上游对 HEAD 返回 400、403、405 或 501 时，使用同一已校验的请求上下文发起 `GET bytes=0-0`，从 Content-Range 投影总长度，向下游仍返回无正文的 HEAD。调用方 Authorization 不会被转发到跨域内容源。

新增回归测试覆盖了 HEAD 拒绝、Range 回退、Content-Length 投影和空响应体。`go test ./...` 已全量通过。

## 回放后的真实运行增量

权威回放基线仍是 350,597 条日志、15,905 条 quota 聚合、143,969 条团队归因和 7,455 个性能小时桶。真实冒烟在此基线之上产生了少量受控运行数据，当前预览库读数为：

- `logs` 350,610
- `quota_data` 15,910
- `workspace_usage_attributions` 143,972
- `perf_metrics` 7,456
- `tasks` 2，均为本轮短视频冒烟任务
- `system_tasks` 11，均为服务启动和调度产生的运行时记录

这些增量没有回写 DC9 冻结快照。需要再次生成纯快照切换库时，重新执行 authoritative replace 即可清除运行时任务并恢复基线，然后在切换后的受控窗口执行最终冒烟。

## 未完成的放行证据

1. [ZPay](https://zpayz.cn) 微信支付的小额下单、查单、金额绑定和重复回调仍未执行，支付凭据没有恢复到运行配置。
2. 冻结余额当前为 0，reserved funding request 的 hold、capture、release 需要在真实账单和失败重试中继续验证。
3. 本轮视频是短任务，长任务、取消、重试、进程重启恢复、工件过期和公网脱敏仍需专门窗口。
4. DC9 的日、周、月平台额度快照为空，非空窗口与 Redis flusher 尚无真实数据证据。
5. 完整前端测试仍有 3 个旧 UI 夹具的 7 个断言失败，和本次 DC9 数据读路径无关，但发布前应单独清理。

因此，模型、图片、音频、视频和团队成员的核心调用桥已经有真实成功证据，生产切换仍保持 BLOCKED，直到支付、长媒体恢复和计费边界证据补齐。
