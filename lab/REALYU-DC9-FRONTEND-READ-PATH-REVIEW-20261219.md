# RealYu DC9 前端与读路径审查

审查基线是冻结的 DC9 导出快照。文件位于 `C:\\srv\\realyu-dc9-snapshots\\dc9-postgres-20261219T074100Z\\sub2api_snapshot.json`。本轮没有读取 live DC9，没有向预览库写入测试数据，也没有执行真实支付或真实模型调用。

项目目标是以用户无感为约束，把 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的可见能力迁到 [New API](https://github.com/QuantumNous/new-api) 的原生读写路径。前端只消费后端事实，历史数据缺口由迁移和聚合层解决。

## 本轮已修复

### 模型价卡分类

`web/src/features/pricing/lib/realyu-pricing-catalog.ts` 现在优先读取 `output_modalities`，再读取 `billing_plugin_variants` 的插件键、插件名和 usage schema。视频插件的 `resolution + seconds` 组合会进入视频分类，因此 DC9 中名称不带媒体后缀的 `happywan`、`MiniMax-H3` 和 `gemini-omni-1.2-flash` 不会再落入文本分类。音频识别补充了转录、Suno、Yue2、ASR、speech 和 music 等命名。

这条规则只使用后端返回的插件元数据和模型名称。没有为缺少后端事实的模型生成虚假能力。

### 模型品牌图标

`web/src/components/realyu-brand-icons.tsx` 补充了 happywan/Wan 别名和音频模型的可见图标。Suno、Yue2、ASR、Speech 和 SenseVoice 进入音频图标回退。`PixVerse`、Midjourney、Vidu 和 Suno 在模型及调用记录中使用对应的品牌图标。现有 OpenAI、Claude、Gemini、DeepSeek、Seedance、Kling、MiniMax、Wan、Grok 和其他品牌图标保持不变。

模型名回退也覆盖了无插件元数据的 `minimax-h3`，并明确把 GPT Image 型号保持在图片分类，避免视频页出现 GPT 图片卡。

后端如果返回 `model.icon` 或 vendor icon，价卡仍优先使用后端字段。插件 variant 的 icon 只作为未知模型的最后回退，因为 DC9 当前若干视频插件会返回通用的 Sora icon，不能把它当成模型品牌。已知模型先使用模型名品牌映射，避免 happywan、Seedance、MiniMax 等被误显示为 Sora 或 GPT。前端回退图标用于 DC9 快照中缺少 vendor metadata 的模型，不能替代一次性导入 `models` 和 `vendors` 字段。

价卡卡片和详情头部也使用同一优先级，依次读取模型、供应商、插件 variant 的图标，最后才按模型名选择品牌回退。这样插件模型缺少 vendor metadata 时不会出现空白头部，也不会把视频或音频模型误显示为 GPT 图标。

### 调用记录中的团队成员

`web/src/features/usage-logs/data/schema.ts` 和 `web/src/features/usage-logs/components/columns/common-logs-columns.tsx` 已支持以下字段

- `workspace_user_id`
- `workspace_username`
- `workspace_display_name`
- `funding_user_id`
- `funding_team_id`

调用记录优先显示实际提交请求的团队成员，账单 owner 只在管理员 tooltip 中保留。`user_id` 继续作为资金 owner，前端没有改变结算归属。

这项修复依赖后端在新日志中写入 actor 字段，并依赖历史日志迁移时根据 token、workspace member 和团队快照补齐字段。历史行没有 actor 字段时只能回退到旧的 `username`。

## 读路径核对

### 用户管理与注销用户

后端 `GetAllUsersByRegistrationSite` 和 `SearchUsersByRegistrationSite` 已经使用 `Unscoped`，状态 `-1` 也会查询 `deleted_at IS NOT NULL`。前端用户类型保留 `DeletedAt`，表格会显示注销状态并使用禁用行样式。

因此目标库没有注销用户时，根因是 DC9 soft-delete 用户尚未导入，而不是前端过滤。导入时必须保留用户 ID、用户名、昵称、registration_site、inviter_id、额度字段、status 和 `deleted_at`，不能用硬删除重建。

### 团队管理与分账

`/api/workspace/team` 的团队成员读路径会读取成员、用户快照和成员 token。用户快照使用 `Unscoped`，可以在历史成员已注销后显示已删除用户占位。成员真实显示仍依赖以下快照表已经迁入

- `realyu_teams` 或等价的 `workspace_teams`
- `realyu_team_members` 或等价的 `workspace_members`
- `users`
- `tokens`
- `workspace_usage_attributions`

平台 `/api/team/overview` 已按 `COALESCE(NULLIF(workspace_user_id, 0), user_id)` 聚合团队成员用量，历史零值行回退资金 owner。团队请求的 `logs.user_id` 仍是资金 owner，前端不应从 owner 名称猜成员。上线前仍需确认历史导入为每个可还原的团队请求补齐 `workspace_user_id`，并保留 funding owner/team 字段用于账单对账。

管理员团队表和供应商团队表现在同时展示昵称、登录名和用户 ID，避免同名成员或昵称覆盖造成误认。这个展示修复不改变权限或资金归属。

### 模型可用性

模型可用性页读取 `/api/perf-metrics/summary` 和 `/api/perf-metrics`，再与 `/api/pricing` 合并。没有 `perf_metrics` 历史时，页面显示未验证或空态是正确行为。前端不能把空指标改成正常、成功率或延迟的假数据。

### 工作台与运营概况

工作台的趋势读取 `/api/data/self`，团队与个人汇总读取 `/api/workspace`，管理员运营图表还会读取 `/api/data`、`/api/data/users` 和 `/api/data/flow`。这些接口的数据事实来自 `quota_data`、`logs`、`workspace_usage_attributions` 和团队 token 归属。

当前历史表为空时出现 0 或空图是迁移缺口。至少需要迁移以下字段并做对账

- `quota_data` 的 user、username、model、created_at、token、channel、group、node、count、quota 和 cache 字段
- `logs` 的 token、channel、model、group、quota、tokens、request_id 和 actor/funding 字段
- `workspace_usage_attributions` 的 request、token、actor、funding user、funding team、group、source、quota 和 created_at
- `perf_metrics` 的模型、时间桶、成功率、延迟和吞吐统计

迁移完成后要用相同时间范围分别核对 logs、quota_data 和 workspace attribution 的请求数与额度总和，避免只迁一张表导致工作台和运营概况仍然为零。

### 充值页面

充值页面保持后端 readiness fail-closed。没有已验证的 [ZPay](https://zpayz.cn) 配置、金额绑定和回调幂等验证时，前端不能启用支付按钮，也不能模拟成功订单。本轮没有真实支付调用。

## 验证结果

在 `C:\\srv\\realyu-newapi-rebased-20261218\\web` 执行了以下命令

```text
pnpm exec vitest run src/features/usage-logs/components/__tests__/model-badge.test.tsx src/features/pricing/__tests__/model-cards.test.tsx src/features/pricing/__tests__/realyu-pricing-catalog.test.ts src/features/pricing/__tests__/realyu-pricing-alignment.test.tsx
```

核心前端回归集（usage badge、pricing cards/catalog/alignment、dashboard statistics/workspace、team workflow、users quota）为 8 个测试文件、312 个测试全部通过。完整仓库 typecheck 未运行，当前环境没有可用的 `tsc` 二进制。

工作台统计失败态测试也已同步为按实际配置卡片数验证，`dashboard/components/models/__tests__/statistics.test.tsx` 为 3/3。这样新增缓存和平均速率卡不会被旧的固定数量断言误报。

```text
pnpm exec rsbuild build
```

结果是 Rsbuild 构建通过。

针对本轮文件执行 oxlint，没有阻断错误。`pnpm exec rsbuild build` 通过。

## 上线前阻塞

1. DC9 用户、团队、token、日志、quota_data、归因和 perf_metrics 尚未完成逐表导入和对账。
2. `/api/team/overview` 已具备 actor 聚合和历史零值回退，仍需用导入后的 DC9 日志验证真实成员 actor、资金 owner 和团队分账三者一致。
3. 历史日志需要补齐 `workspace_user_id` 等 actor 字段，否则旧调用记录仍可能显示资金 owner。
4. 供应商和模型 vendor metadata 未完整迁入时，精确 logo 只能依赖前端回退，不能视为字段迁移完成。
5. 充值 readiness 和 [ZPay](https://zpayz.cn) 小额支付闭环仍需主线后端按真实配置验收。

这份审查不宣布上线放行。前端分类和显示问题已缩小，剩余问题集中在 DC9 历史字段、actor 归属和聚合数据迁移。

## 2026-12-19 数据回放修正

本文件前面的“尚未完成逐表导入”是前端复核时的历史状态。当前 3310 已完成 DC9 权威回放，历史 logs、quota_data、workspace attribution、扣费幂等、资金请求、订单、返利和兼容 envelope 已进入目标库。前端工作台、运营概况和使用记录现在具备真实历史数据来源。公告已读、removed member 和敏感 provider 字段仍按兼容存档边界处理。品牌、媒体分类、团队成员身份展示的最新结果以 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md) 为准。

## 2026-12-19 读路径终检修订

- 管理员全部调用记录此前会无条件按当前 `channels.id` 回填 `channel_name`。DC9 的渠道 ID 是源安装内的局部编号，因此历史 `channel_id=5` 可能被错误显示为当前运行中的 `happywan`。`model/log.go` 现保留日志行已有的历史 `channel_name`，仅在空值时回退 runtime channel。`model/log_channel_name_test.go` 锁定了 ID 冲突场景。
- 前端价卡和使用记录定向回归已通过。pricing catalog/alignment 为 2 个文件 38 个测试，usage actor/model/mobile 为 3 个文件 214 个测试。Rsbuild build 通过，Go 日志回归通过。
- 当前 preview target 的字段审计仍发现 `realyu_dc9_subscription_state`、`realyu_dc9_team_state`、`realyu_dc9_redemption_history`、`realyu_dc9_affiliate_state` 四张 typed source archive 缺失。历史回放 rehearsal artifact 已能写入这四张表，必须用当前迁移脚本重做 authoritative replace 后再验 target，不能只引用旧 rehearsal report。
- 当前 frozen snapshot 的 `users.username` 和 `realyu_teams.name` 部分值本身包含 `U+FFFD` mojibake。目标库复核中团队名和昵称仍出现乱码。不能在前端猜测替换，需从同一冻结 `pg_dump` 以 UTF-8 正确提取，或使用可审计的 DC9 导出补齐名称列。
- `perf_metrics` 当前仅有 4 行运行样本，冻结 `logs`、`quota_data` 不会自动变成历史性能指标。模型可用性和运营概况的历史窗口可能为空，需由后端决定是否执行确定性的 metrics backfill。

## 2026-12-19 最新回放复核

以上三项是本文件生成时的中间状态。最新 authoritative replace 已补齐四张 source archive 表和 25 条订阅投影，并将历史 logs 聚合为 7,455 个原生 `perf_metrics` 小时桶。字段审计 30/30 通过，目标数据库不再缺少这些归档表。

中文名称问题经 UTF-8 字节和 SQLite 字符码点复核后确认是 PowerShell 终端渲染假象。目标中的 `display_name`、团队 `name` 与冻结 dump 的对应字段一致，迁移没有做未经授权的名称猜测替换。

渠道历史名称修复仍有效。日志行有源 `channel_name` 时优先使用源值，只有空值才回退当前 runtime channel，避免源安装内局部 `channel_id` 被重新解释。
