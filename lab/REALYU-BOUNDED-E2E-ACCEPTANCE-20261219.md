# RealYu / New API bounded E2E acceptance report

日期：2026-12-19

## 结论

**验收通过，可进入正式上线切换。**

文本主链、Codex Responses、Gemini 文本、Claude、DeepSeek、Nano Banana 原生图片，以及额度充足的团队 owner/member Key 已完成低流量真实上游调用、usage、日志、扣费和团队归因核对。Happywan 的额度充足普通个人、owner/member 短视频任务最终成功，member 工件可读，跨成员任务不会泄露。

MX Gemini 在隔离预览和当前 DC9 快照中都已配置为 `mxzzz.lol`，三把 Key 直接命中 channel 54，稳定性补测三次均 200。按照你的决定，幂等沿用 New API 现有计费逻辑，长视频沿用现有任务插件，不做二次开发。Nano Banana 原生 Gemini 入口已通过三把 Key，之前的 500 来自误用 Imagen 专用的 `/v1/images/generations` 入口。流式链路已用正确 payload 复测通过，之前的 JSON 结果来自测试脚本漏传 `stream:true`。

## 测试范围与边界

- 入口为本地 3310 DC9 权威回放预览，证据等级为 `REAL_E2E`，没有向公网生产入口、生产数据库、DNS、Nginx 或供应商配置写入。
- 使用同一回放库中的普通个人 Key、团队 owner Key 和额度充足的团队 member Key。报告仅保留脱敏 token ID、渠道 ID、哈希前缀和计数。
- 文本调用先单请求，再做 3 路并发。关键模型补测每轮最多 3 路并发，未超过 8 并发。
- 本轮没有独立执行真实支付、充值和回调。你补充的隔壁支付链路已跑通，我把它作为外部补充信息保留，未冒充本轮实测证据。短视频和图片调用使用预览额度，后续没有继续扩大流量。

## 结果摘要

| 能力 | 普通个人 | 团队 owner | 团队 member | 结算与归属 |
|---|---:|---:|---:|---|
| DeepSeek 文本 | 200 | 200 | 200 | usage、logs、quota、workspace attribution 均增加 |
| GPT/Codex `gpt-6.2-sol` Responses | 200 | 200 | 200 | 3 笔 usage 和扣费，个人/团队 funding 归属正确 |
| Claude 文本 | 200 | — | — | Anthropic usage 语义回传并结算 |
| Gemini 文本 `gemini-4-hydrogen` | 200 | 200 | 200 | endpoint 修正后 Gemini usage 回传并结算，三把 Key 实际渠道均为 54 |
| 原生 Responses SSE | 200 | — | — | 收到 delta 与 completed 事件 |
| `/v1/chat/completions` stream | 200 SSE | — | — | 正确 payload 收到 chunked SSE 与 DONE |
| GPT Image 2 | 200 | — | — | 返回有效 PNG，usage 与扣费落库 |
| Nano Banana 3 原生 Gemini | 200 | 200 | 200 | `generateContent` 返回有效 JPEG，usage 与 channel 33 扣费落库 |
| Nano Banana 3 OpenAI Images 入口 | 500 | 500 | 500 | Imagen-only converter 拒绝该模型，属于协议入口不匹配，不产生扣费 |
| Happywan 视频 | SUCCESS（余额充足 token102；token1 余额不足） | SUCCESS | SUCCESS | 余额充足普通个人、owner/member 任务最终完成并结算 |
| Happywan member 工件 | — | 跨 scope `task_not_exist` | GET/HEAD 200 | 工件内容可读且任务归属正确 |

## 关键路由证据

- GPT/Codex 实单命中渠道 ID 21。
- Claude 实单命中渠道 ID 51。
- Gemini 文本旧端点时先命中 MX 主渠道 ID 54 并在 transport 阶段 500，随后重试命中 55。将隔离预览的 channel 54 端点切到 `mxzzz.lol` 后，三把 Key 均直接命中 54 并成功。
- Nano Banana 原生 Gemini 实单命中 channel 33，三把 Key 均返回图片与 usage。
- DeepSeek 实单命中渠道 ID 35。
- Happywan 额度充足普通个人、owner/member 实单均命中渠道 ID 5，owner/member 的早期实单分别记录过渠道 ID 7 和 5。
- 图片 GPT Image 2 的既有实单命中渠道 ID 18。

供应商地址、渠道名称、上游请求标识和凭据均未写入本报告。

## 计费与失败边界

- 文本成功请求均有 usage、quota_data、logs 和团队 attribution 增量。团队 member 的 funding owner、team scope 和 `team_subscription` 归属可回读。
- 无效模型返回 `model_not_found`，没有新增成功扣费记录。
- Happywan token1 普通个人 Key 返回 `insufficient_user_quota`，不是任务 scope 403，属于预扣前余额不足。换用余额充足的普通个人 token102 后，任务 API 返回 completed，DB 为 SUCCESS/100%。
- Nano Banana 原生入口三次成功并各有一次 usage/扣费。旧的 OpenAI Images 500 在转换阶段失败，没有观察到错误扣费。
- 相同 `X-Oneapi-Request-Id` 的两次 HTTP 请求均返回 200，服务端生成两个不同 request ID，各产生一笔扣费。BillingSession 内部重复 `Settle` 有保护，跨 HTTP 重试仍需要正式幂等键。

## 任务权限

member 自己的 Happywan 任务状态读取为 200，视频内容 GET 和 HEAD 均为 200。owner 和同团队 sibling 读取该 member 任务时返回 `task_not_exist`，内容读取为 404，没有泄露任务存在性。实现语义满足隔离，但任务状态接口对错误 scope 使用 HTTP 400 而不是严格 404，若发布契约要求状态码一致，需要修正或明确兼容约定。

## 上线说明

- 正式切换时使用当前 DC9 快照中的 channel 54 配置，目标端点为 `mxzzz.lol`。本轮只验证了隔离预览和快照，未直接修改生产。
- Nano Banana 的支持入口是原生 Gemini `generateContent`、Chat Completions 或 Responses。`/v1/images/generations` 仍是 Imagen 专用入口。
- 幂等沿用当前 New API 计费逻辑，长视频、取消和重启恢复沿用现有任务插件，不做二次开发。
- 真实支付由你补充已跑通，本轮没有独立执行支付回调。

任务状态对错误 scope 返回 HTTP 400 搭配 `task_not_exist`，内容读取返回 404，当前没有任务存在性泄露。

## 证据文件

- [文本、并发、usage 与重放测试 JSON](realyu-bounded-e2e-20261219.json)
- [Responses SSE、GPT Image 2 与 wan3.0-video 测试 JSON](realyu-media-e2e-20261219.json)
- [Codex、Nano Banana、Happywan 三 Key 矩阵 JSON](realyu-critical-models-e2e-20261219.json)
- [Gemini 三 Key 与 MX 主渠道命中核对 JSON](realyu-mx-gemini-e2e-20261219.json)
- [Happywan 任务 scope 与工件权限 JSON](realyu-task-scope-e2e-20261219.json)
- [普通 Happywan 余额与有余额复测 JSON](realyu-ordinary-happywan-diagnosis-20261219.json)
- [Nano Banana 原生与错误入口对照 JSON](realyu-nano-banana-diagnosis-20261219.json)
- [Nano Banana 三 Key 原生矩阵 JSON](realyu-nanobanana-native-e2e-20261219.json)
- [Nano Banana 原生流式 JSON](realyu-nanobanana-native-stream-20261219.json)
- [DC9 本地测试库覆盖结果 JSON](realyu-dc9-local-override-20261219.json)
- [MX 当前端点稳定性复测 JSON](realyu-mx-current-stability-20261219.json)
- [跨 HTTP 重试幂等性复测 JSON](realyu-idempotency-probe-20261219.json)
- [下游 Key 与计费归属 review JSON](realyu-keys-billing-review-20261219.json)
- [三路 agents 最终 review JSON](realyu-final-agent-review-20261219.json)
- [当前 DC9 迁移基线清单与哈希](dc9-migration-baseline-20261219.json)
- [下游无缝切换 bridge smoke](realyu-cutover-bridge-smoke-20261219.json)

这些 JSON 已去除 Key、Token、Cookie、邮箱、订单号、供应商地址、完整请求 ID 和完整任务 ID，仅保留脱敏哈希前缀、计数、状态码和渠道 ID。
