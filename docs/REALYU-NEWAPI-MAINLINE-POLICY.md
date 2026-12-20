# RealYu New API 主线开发规则

## 长期规则

- New API 相关开发默认只在 `mainline` 分支进行。
- 除非存在独立发布窗口、上游隔离验证或用户明确要求，开新分支前先与用户确认。
- 需要并行验证时可以创建临时 worktree，但临时 worktree 不能直接充当发布入口。
- 合并前必须登记来源分支、提交范围、文件范围、构建结果、测试结果和未完成项。
- 不把未提交工作树当作正式 build。先形成可回滚提交，再进行 cherry-pick。
- cherry-pick 后重新运行后端包测试、前端定向测试、前端构建和关键 API 冒烟。失败项必须保留在主线记录中。

## 当前主线

- 仓库为 [New API](https://github.com/QuantumNous/new-api) 的 RealYu 集成仓库。
- 主线分支为 `mainline`。
- 主线基线从 `codex/realyu-newapi-rebased-20261218` 的 `d59e6685b` 建立。
- 原分支保留作为回滚参照。当前工作树中原先积累的未提交改动先做集成检查点，不直接宣称可发布。

## 本轮合并原则

- `upstream/main` 的新能力需要在当前迁移代码上单独验证后再合入。
- `codex/native-newapi-ui-review` 的前端审查文档可以合入，页面实现以主线已有的 RealYu 适配为准。
- `codex/realyu-newapi-kernel-20261218` 的旧迁移提交不能整段回放。它包含已经被主线替代的页面版本和历史基线，逐提交审查后再取需要的内容。
- `codex/realyu-upstream-review` 的 SQLite 并发修复具备独立测试，作为可回滚单提交合入。
- [Sub2API](https://github.com/Wei-Shaw/sub2api) 的历史价卡分支只作为兼容参考，不能覆盖 New API 主线。Claude `0.24x`、Gemini `0.16x` 和 GPT `0.125x` 必须同时由前端测试、后端价卡和公网构建回读确认。

## 发布门禁

- 当前主线的功能和报告证据分为 `SYNTHETIC`、`DC9_ISOLATED` 和 `REAL_E2E`。不同证据不能互相替代。
- 真实普通 Key、团队 owner Key 和团队 member Key 的文本、Responses、图片、视频、任务、轮询、下载和唯一结算仍需完整回归。
- `user_platform_quotas` 的运行时准入、窗口重置和 usage flusher 以及 `frozen_balance` 的 hold、capture、release 仍是切换阻塞项。
- 真实 ZPay 小额支付、重复回调幂等、长媒体任务恢复、Responses WebSocket 和公网供应商脱敏仍需独立证据。
- 生产入口只允许从已经通过门禁的不可变 build 切换。未通过门禁的分支可以保留，但不能覆盖主线或生产槽位。
