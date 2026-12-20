# `frozen_balance` 迁移审计

本记录对照 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的批量图片资金保留实现与当前候选 [New API](https://github.com/QuantumNous/new-api) 内核。结论用于生产切换门禁，不代表已读取或修改生产数据。

## 旧语义

旧站的 `frozen_balance` 不是普通余额的展示字段。批量图片作业建立 hold 后，在同一事务中执行以下状态变化。

- hold 将 `balance` 减少预留金额，并将 `frozen_balance` 增加同额。
- capture 要求实际金额不高于 hold。它从 `frozen_balance` 扣除 hold，并把未使用部分退回 `balance`。
- release 用于失败、取消、超时和无法提交上游的作业。它把整笔 hold 从 `frozen_balance` 退回 `balance`。
- hold、capture、release 都使用 `request_id`、API Key 和请求指纹去重。重复回调不能重复移动余额。
- release 还要确认原始 hold 已成功 claim。没有成功 hold 的 phantom release 必须跳过，不能凭空增加余额。

旧实现位置如下。

- `internal/repository/usage_billing_repo.go`
- `internal/service/batch_image_billing_hold.go`
- `internal/service/usage_billing.go`
- `internal/service/batch_image_public.go`

## 当前候选状态

当前候选 [New API](https://github.com/QuantumNous/new-api) 只迁移了 `users.frozen_balance` 兼容字段。现有普通图片请求通过 `service.BillingSession` 和 `WalletFunding` 预扣 `users.quota`，没有创建批量图片 hold，也没有 capture 或 release 入口。候选中没有旧站对应的 `batch_image_jobs`、批量图片计费仓储、hold ledger 或作业状态回调链。

这意味着当前代码不会主动覆盖已有 `frozen_balance`，但也不能对非零冻结额执行旧站等价的占用、结算、失败退款和超时回收。

## 发布判定

当前缺口不能通过新增一个孤立的余额函数安全解决。必须在以下两条路径中选择一条并完成验收。

1. 迁移批量图片作业模型、任务生命周期、hold ledger、状态回调和上述三类事务，再以真实冻结额逐笔对账。
2. 明确批量图片能力在 [New API](https://github.com/QuantumNous/new-api) 原生任务中淘汰，冻结快照中所有非零 `frozen_balance` 先按旧规则结算或释放，并保留审计记录。迁移后禁止继续写入该字段。

在做出选择并完成对应真实对账前，若源快照存在非零 `frozen_balance`，生产切换必须保持阻断。当前未修改代码，避免留下无法绑定任务生命周期的半成品实现。

## 验收用例

- 并发 hold 不能超过可用余额，余额与冻结额之和保持不变。
- capture 的实际金额低于 hold 时只退还差额，重复 capture 不重复退款。
- 失败、取消、超时和重启恢复只 release 一次，phantom release 不改变余额。
- hold、capture、release 的指纹冲突 fail closed。
- 普通用户和团队成员的 funding owner、actor 和任务 scope 不能混用。
- 迁移前后逐笔核对 `balance`、`frozen_balance`、作业状态、交易号和 operation ID。
