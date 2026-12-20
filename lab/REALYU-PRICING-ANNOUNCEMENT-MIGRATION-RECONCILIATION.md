# RealYu NewAPI 价卡与历史公告迁移核对

## 核对范围

本记录对应 [NewAPI](https://github.com/QuantumNous/new-api) 内核迁移，输入面按现网 [Sub2API](https://github.com/Wei-Shaw/sub2api) 快照和历史公告归档核对。历史公告公网复核覆盖 [api.realyu.fun](https://api.realyu.fun)、[dian.realyu.fun](https://dian.realyu.fun)、[iplk.realyu.fun](https://iplk.realyu.fun)、[iplk-api.realyu.fun](https://iplk-api.realyu.fun)、[computebolt.realyu.fun](https://computebolt.realyu.fun)。

## 已确认价卡

- 模型折扣元数据写入 `lab/sync_sub2api_upstreams.py` 的 `build_pricing_policy()`。
- 目标有效倍率为 ChatGPT 0.125x（1.25 折）、Claude 0.24x（2.4 折）、Gemini 0.16x（1.6 折）、DeepSeek 0.8x（8 折）。
- `channel_model_pricing` 系数继续按 USD / 百万 Token 解释，NewAPI 结算只乘一次 `GroupRatio`。迁移不会把折扣再次乘进源系数。
- 六档 CNY 套餐为 `98/198/398/698/1398/2598`。`reconcile_subscription_price_catalog()` 是只读、失败即阻断的预检，要求六个价格都存在于 `currency=CNY` 且 `for_sale=true` 的套餐，并拒绝仍在售的历史 `99/199/399/899/1799/2599`。
- `lab/verify_pricing_catalog.py` 可对快照单独回读。它只输出核对结果，不改数据库或套餐金额。

## 三类价卡入口

候选前端已有统一价卡入口和筛选标签，静态回归覆盖 `图片`、`视频`、`语音与音乐`，品牌卡显示 ChatGPT 1.25 折、Claude 2.4 折、Gemini 1.6 折和 DeepSeek 8 折。`resolveModelModality()` 按输出模态优先，其次按模型名识别图片、视频、音频，`resolvePricingBrand()` 保持 OpenAI、Anthropic、Gemini、DeepSeek 及其他品牌分组。单位显示沿用模型级 Token、图片请求、视频秒数以及音频/音乐任务的现有任务计费字段。

已补的静态测试文件为 `web/src/features/pricing/__tests__/realyu-pricing-catalog.test.ts`。视频分辨率、时长的具体金额在现有输入中没有一组最终价卡，本迁移没有臆造金额，价卡上线前仍需补齐按模型、分辨率、时长的价格矩阵。

## 历史公告迁移

历史归档确认六条公告处于 active。#1「问题反馈已上线，采纳有奖励」、#2「新模型上线，欢迎来试试」、#3「Claude 三款模型已灰度上线」、#4「GPT-6.2 Astra 与 Sol 已上线」、#5「Gemini 4 系列模型已上线」、#6「九款 AI 视频生成模型已上线」。#1 至 #4 是 silent 历史公告，#5 与 #6 原记录是 popup 并带 2026-12-16 到期时间。

迁移脚本现在为每条 active 公告保留：

- 原公告 `id`、`title`、`type`、`publishDate`
- 原始 `starts_at`、`ends_at` 和 `notify_mode` 到 `legacyStartsAt`、`endsAt`、`legacyNotifyMode`
- NewAPI 500 字符校验所需的安全预览 `content`
- 超过限制时的完整正文 `legacyContent`

前端总览、通知弹窗和详情窗口使用 `title`，长公告优先渲染 `legacyContent`，过期 `endsAt` 不再显示。NewAPI 没有与 Sub2API popup/read-state 完全对应的原生公告字段，因此 popup 行为和既有已读记录未宣称已经等价迁移。`legacyNotifyMode` 仅用于审计，待产品确认弹窗策略后再接入原生通知能力。

## 验证命令

```powershell
python -m unittest lab.test_sync_sub2api_upstreams lab.test_migrate_sub2api_db
cd web
.\node_modules\.bin\vitest.exe run features/pricing/__tests__/realyu-pricing-catalog.test.ts src/lib/__tests__/announcements.test.ts
.\node_modules\.bin\oxfmt.exe --check src/lib/announcements.ts src/features/dashboard/types.ts src/features/dashboard/hooks/use-status-data.ts src/features/dashboard/components/overview/announcements-panel.tsx src/features/dashboard/components/overview/announcement-detail-dialog.tsx src/components/notification-popover.tsx src/hooks/use-notifications.ts src/features/pricing/__tests__/realyu-pricing-catalog.test.ts
.\node_modules\.bin\oxlint.exe -c .oxlintrc.json src/lib/announcements.ts src/features/dashboard/types.ts src/features/dashboard/hooks/use-status-data.ts src/features/dashboard/components/overview/announcements-panel.tsx src/features/dashboard/components/overview/announcement-detail-dialog.tsx src/components/notification-popover.tsx src/hooks/use-notifications.ts src/features/pricing/__tests__/realyu-pricing-catalog.test.ts
```

当前结果为 Python 17/17、价卡分类 Vitest 13/13、公告兼容辅助 Vitest 4/4、现有 pricing alignment Vitest 11/11，另外前端主线定向集合 5 个文件 40/40，格式检查通过，生产文件 Oxlint 通过。完整五站公网复核引用历史归档，尚未在迁移候选实例上做实际登录后公告弹窗端到端复验。
