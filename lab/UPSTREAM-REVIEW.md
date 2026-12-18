# 团队管理复用与上游升级评估

> 后续已按用户要求建立官方发布标签上的干净候选，并进一步查明 rc.38 官方仍有“不推荐生产”说明。当前迁移成果和稳定性限制请以 [发布迁移验收](RELEASE-MIGRATION.md) 为准；本文保留此前小范围回移植评估的时间背景。

核对日期：2026-09-23。原则：复用 New API 的身份、钱包、Key、结算和日志；图片生成、图片编辑及费用归属优先于界面扩展。

## 团队功能的实际范围

当前 `/team` 是本次新增的员工管理入口和聚合查询，复用原生 User/Token/Log，不存在独立团队钱包、Membership 或 Organization 表，也不是多租户团队系统。原生高级用户管理继续保留。普通用户可以管理自己的 Key；首发 Key 的模型白名单不能代替不可绕过的员工权限上限。

| 参考平台 | 可借鉴的成熟结构 | 本项目处理 |
| --- | --- | --- |
| [OpenAI Projects](https://help.openai.com/en/articles/9186755) | 组织、项目、成员/服务账号和 Key 分层；项目权限及用量归集 | 员工身份与应用 Key 分开；暂不新增组织模型 |
| [LiteLLM Teams / Virtual Keys](https://docs.litellm.ai/docs/proxy/virtual_keys) | 用户、团队、虚拟 Key；团队模型权限、速率及预算 | 复用 New API 用户钱包和 Key；不再串第二层网关与账本 |
| [Portkey Workspaces](https://portkey.ai/docs/api-reference/admin-api/control-plane/workspaces/retrieve-a-workspace) | 工作空间成员、管理角色、Key 与空间预算 | 将来确需部门管理员和多部门隔离时再评估组织范围 |
| [New API 用户](https://docs.newapi.pro/en/docs/guide/feature-guide/admin/user) / [分组](https://docs.newapi.pro/en/docs/guide/feature-guide/admin/group) | 原生用户、Key、钱包、倍率、渠道分组和日志 | 当前团队页只做薄界面和必要汇总，不重复实现核心能力 |

边界：New API 的 Group 是渠道可用范围与计费分组，不等同组织或部门；LiteLLM / Portkey 的一些组织、委派管理及日志权限功能有企业版边界，不能把完整 SaaS 功能等同于开源网关。OpenAI 的最新[预算说明](https://developers.openai.com/api/docs/guides/spend-limits)已包含硬额度，但执行存在短暂延迟，也不能直接套用到 Codex 订阅池。

## 已有能力优先复用

- 个人额度：原生用户钱包作为该用户全部 Key 的共同余额，不另建余额表。
- 周期额度：`model/subscription.go` 已支持日/周/月/自定义重置。正式周期预算先评估原生订阅，不新建重复的周期扣费引擎。
- 余额提醒：`dto/user_settings.go`、`service/quota.go` 已支持 Email/Webhook/Bark/Gotify 与用户阈值。需要新增的是管理员集中接收和团队异常规则；本次没有发出通知。
- 模型权限：复用可用分组/渠道范围，Key 再细分。员工能自建 Key 时，只限制首发 Key 不足以实现组织权限上限。
- 日志/限速：继续复用原生用量日志、用户/分组请求频率限制。本次单进程并发保护仅限制进行中的请求数，不能代替原子预算预留。

## 核实的上游基线

- 当前来源：`zhang709571153/new-api`；运行分支起点 `e6cbb1b4`。
- 与 `QuantumNous/new-api` 的共同祖先：`dac55f0fdeb16bbbc2bdc472bda14e60431f3845`。
- 2026-09-23 拉取后的上游 main：`c76452d22412be45eb708f2618748f7aac46703d`。相对祖先，上游增加 749 个提交，原 fork 增加 5 个提交，另有本次试点改动。
- GitHub 最新发布：[v1.0.0-rc.40](https://github.com/QuantumNous/new-api/releases/tag/v1.0.0-rc.40)，2026-09-21 23:15:58（北京时间）。GitHub API `prerelease=false`，但名称仍是 RC，不能称为正式稳定版。最新不含 RC 的 v0.13.2 是 2026-04-27 版本，不建议倒退。
- rc.40 到 main 只有 7 个提交，主要是展示和构建细节；本次关注的修复已在 rc.40 内，无需追逐未发布 main。

已在独立工作树保存当前试点快照 `7d9d2ab4`（`codex/realyu-upstream-review`），不包含被忽略的运行凭据。真实尝试 rebase 上游时，第 1/6 个本地提交在 `.gitignore` 冲突，随后安全 abort，快照保留。线上并未切到 main 或 rc.40。

整版升级的主要成本不是这一处冲突：上游将 `web/default` 和 `web/classic` 合并为 `web/src`，引入独立 relaykit、细粒度权限和新的缓存/预扣结构。解决文本冲突并不能证明数据迁移与图片链路安全。

## 采用候选与优先级

| 上游来源 | 作用 | 本次处理 |
| --- | --- | --- |
| [#7108 / 8c8c4153](https://github.com/QuantumNous/new-api/pull/7108) | 查询 RPM/TPM 时不覆盖已统计的 quota | 当前 GORM 1.25.2 的临时 SQLite 实测两类场景均保留正确 quota，未复现，排除本次回移 |
| [#7030 / 1751f43e](https://github.com/QuantumNous/new-api/pull/7030)，来自 LinineTy | SQLite 的 WAL、实际生效的 busy timeout 与 BEGIN IMMEDIATE，减少并发写锁失败 | 已回移默认 DSN 和自定义 SQLITE_PATH；旧配置实测只有 5000ms，修复后三个独立连接均为 30000ms/WAL，8 写者完成 96 次增量并有 2 读者并发，无锁错误和丢失增量 |
| [#7410 / e2bb05f7](https://github.com/QuantumNous/new-api/pull/7410)，来自 sxhstc | 图片输出 Token 细分正确进入图片计费变量 | 当前 DTO/图片处理路径不同，列入整版升级回归，不能直接复制新文件 |
| [#6184 / 57746fc9](https://github.com/QuantumNous/new-api/pull/6184)，来自 seefs001 | Codex 模型发现、凭据刷新和客户端版本处理 | 新增账号池前评估；当前单账号供应已经可用 |
| [ccd535ef](https://github.com/QuantumNous/new-api/commit/ccd535ef8e50cf6e5846a59278c40b7ff59d1b7d) | 原子钱包/Key 预扣与状态缓存并发修复 | 正式扩员前的重要门槛；依赖新缓存架构，不孤立抽取一行 |
| [9978ee1e](https://github.com/QuantumNous/new-api/commit/9978ee1e25a647bfe004e96c8719a2cb62c24732) | 可配置免预扣阈值、输入成本预扣倍数 | 同时改变预扣算法及图片/表达式快照，23 个文件，不为一个开关整体回移 |
| [#7427 / 55a6cd2a](https://github.com/QuantumNous/new-api/pull/7427) | Responses 断流缺终态 usage 时估算工具和推理用量 | 依赖共享 usage accumulator，需在升级候选里验证，避免实际消费被全退 |

这些贡献已被官方上游接纳，应从官方发布与提交取用。没有找到足够证据支持为一个团队页面换到另一个 fork；名称中包含 team 不代表具备组织权限模型或更稳定。

本次 #7030 回移记录为隔离分支的 `a6f1e95bdf4cf47fa2c9acf4de334916b282a9b8`，保留上游来源；`go test ./common ./model -count=1` 通过。只采用与当前驱动实际问题相符的修复。它改善 SQLite 事务行为，不代表已经完成上游新的原子钱包预扣架构。

部署采用 `realyu-team-pilot-20260923-r4-sqlite7030`，保留原图片桥与当前账号。上线前使用 SQLite backup API 保存一致快照；确认网关无建立中的连接后替换进程。公网状态返回 200，运行库 `journal_mode=wal`、`quick_check=ok`。图片与个人账本回归记录仍保存在 `lab/results/`。

## 后续升级的验收门槛

1. 固定候选版本与依赖，先备份数据库及配置，在独立数据库上跑迁移；不可让候选版本连接线上库。
2. 以新版原生用户、Key、钱包、日志、预警和订阅为基础，只迁移必要的员工用量入口与图片适配。
3. 验证 Codex 文字流、图片生成、上传编辑、完整/中断图片流、失败退款、模型倍率和个人归属。
4. 验证同人多 Key 并发预扣、余额临界值、禁用/撤销即时生效、SQLite 并发及缓存一致性；每人并发上限 2 不等于硬预算原子性。
5. 核对本次图片桥仍需保留：当前上游 Codex adapter 的 Images 入口仍返回 endpoint not supported，不能因更新上游就删除已验证的兼容层。
6. 完成上述验收再部署与观察；回退代码不得直接恢复旧数据库快照覆盖升级后的真实账本。
