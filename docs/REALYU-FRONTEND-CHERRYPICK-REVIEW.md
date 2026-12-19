# RealYu 迁移前端基线与 cherry-pick 审查

## 审查范围

本审查以 [New API](https://github.com/QuantumNous/new-api) 上游 `main` 的原生前端为基线，和当前候选 RealYu 前端逐项对照。候选工作树仍有主线开发改动，因此本报告只记录文件范围、接口依赖和集成建议，不把候选工作树当作可直接发布的提交。

- 原生基线 worktree `C:\srv\newapi-native-ui-review-20261219`
- 分支 `codex/native-newapi-ui-review`
- 基线提交 `0143253591179419b6a1a374ee8e350018dd6c66`
- 候选工作树 `C:\srv\realyu-newapi-rebased-20261218`
- 对照来源 [Sub2API](https://github.com/Wei-Shaw/sub2api)
- 下游站点入口 [RealYu API](https://api.realyu.fun)

没有读取或写入生产凭据。

## 原生基线验证

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 依赖安装 | `bun@1.4.4 install` | 1,223 个包安装成功 |
| 类型检查 | `bun run typecheck` | 通过，1,512 个文件、2 个项目 |
| 公开前端构建 | `bun run build` | 通过，Rsbuild 在 8.13 秒完成 |
| 价卡与钱包测试 | `bun run test -- src/features/pricing src/features/wallet` | 通过，15 个文件、319 个用例 |

原生前端可以作为可运行的 New API 基线。它已经包含公开价卡、钱包、订阅、返利卡、系统公告编辑、用户管理和系统设置页面。

## 逐项差异与集成建议

### 1. 模型价卡页

| 项目 | 原生 New API | 候选 RealYu | 建议 |
| --- | --- | --- | --- |
| 数据与详情 | `web/src/features/pricing/index.tsx` 使用 `PricingSidebar`、`PricingToolbar`、`PricingTable`、`ModelCardGrid`、`ModelDetailsDrawer` | 同一页面增加品牌与模态筛选，并改动大量表格、详情和价格展示 | 保留原生数据加载、过滤、详情抽屉和表格骨架，分段移植展示逻辑 |
| 三类媒体入口 | 原生只有通用的 endpoint、vendor、quota、group、tag 过滤 | `web/src/features/pricing/components/pricing-brand-header.tsx` 定义 `image`、`video`、`audio`，中文分别来自 `Image`、`Video`、`Audio & Music`，当前会显示“图片”“视频”“语音与音乐” | 复用三类图标和筛选回调，先统一公共价卡的词汇。候选首页另有 `Images & Video` 分类，和价卡页的三类入口口径不同，必须在测试中固定最终导航口径 |
| 文本入口 | 候选头部同时显示 `all`、`text`、`image`、`video`、`audio` 五个 tab | 用户截图只要求三类媒体入口，是否保留“全部”和“文本”需要产品最终口径 | 不要直接 cherry-pick 整个头部。把三个媒体入口做成独立配置，并补充空结果、组合筛选和移动端布局测试 |
| 品牌卡 | `PricingBrandHeader` 内置 ChatGPT、Claude、Gemini、DeepSeek、Other | 候选固定显示 1.25 折、2.4 折、1.6 折和 0.125x、0.24x、0.16x | 视觉标签可以复用，倍率必须从模型倍率数据库或已确认的站点价卡读取。固定文案不能成为真实账单来源 |
| 模型识别 | 原生没有 RealYu 模态识别 | `web/src/features/pricing/lib/realyu-pricing-catalog.ts` 通过模型名、`output_modalities` 和正则识别图片、视频、音频 | 适配到后端明确的 modality 字段。模型名正则只作为兼容兜底，避免把未知模型误分到媒体类 |
| 价格展示 | 原生已经支持 token、任务和动态计费 | 候选加入长上下文、缓存读写、任务 tier 和 CNY 展示 | 保留 `dynamic-price`、`plugin-pricing` 和原生计费表达式解析。移植 `extractInlineContextPriceTiers` 前必须保证表格展示值和真实扣费使用同一倍率 |

可复用文件范围如下。

- `web/src/features/pricing/components/pricing-brand-header.tsx`
- `web/src/features/pricing/lib/realyu-pricing-catalog.ts`
- `web/src/features/pricing/index.tsx`
- `web/src/features/pricing/components/pricing-table.tsx`
- `web/src/features/pricing/components/model-price-cell.tsx`
- `web/src/features/pricing/components/model-card.tsx`
- `web/src/features/pricing/components/model-details.tsx`
- `web/src/features/pricing/__tests__/realyu-pricing-alignment.test.tsx`
- `web/src/components/realyu-brand-icons.tsx`
- `web/src/lib/realyu-brand.ts`
- `web/src/features/home/components/home-models.tsx`
- `web/src/features/home/components/home-model-rates.ts`

`pricing-brand-header.tsx` 和 `realyu-pricing-catalog.ts` 可以作为适配模块。`pricing/index.tsx`、`pricing-table.tsx` 和整套首页模型卡不适合一次性覆盖原生文件，改动面大，容易把原生筛选、路由和详情能力一并带走。

### 2. 钱包、订单和订阅

| 项目 | 原生 New API | 候选 RealYu | 建议 |
| --- | --- | --- | --- |
| 钱包骨架 | `web/src/features/wallet/index.tsx` 包含余额统计、充值、订阅、返利和账单弹窗 | 候选改为更宽的充值布局，增加支付回调状态、订单 tab、深链接和刷新状态 | 以原生钱包为父版本，逐项移植支付状态 banner、`initialTab` 和订单 tab |
| 充值 | 原生 `RechargeFormCard` 支持系统配置中的支付方法 | 候选强化支付方法选择、金额预览和确认按钮，并扩展 epay、Waffo、Pancake、Creem 文案 | UI 只有在后端支付方法枚举、金额计算和回调状态已对齐后才可接入。微信支付仍要以 ZPay 实际回调冒烟结果为准 |
| 账单历史 | 原生只覆盖充值订单 | 候选 `BillingHistoryDialog` 增加订阅订单、状态归一化和完成订单操作 | 可复用订阅订单 tab，但必须绑定 `features/subscriptions/api.ts`、`types.ts`、`lib`，并验证订单归因、重复回调和管理员手工完成权限 |
| 订阅 | 原生已有 `SubscriptionPlansCard` | 候选增加个人和团队 scope、余额优先级、周额度和刷新触发器 | 适配候选字段时保留原生无订阅时的空状态，不能只移植 UI |
| 返利 | 原生已有 `AffiliateRewardsCard`、`useAffiliate` 和 `/api/user/aff` | 候选仅调整展示位置和空额度隐藏逻辑 | 返利 ledger、冻结额度、订单归因必须由后端返回可审计字段，前端只展示，不计算历史返利 |

候选钱包改动文件如下。

- `web/src/features/wallet/index.tsx`
- `web/src/features/wallet/components/dialogs/billing-history-dialog.tsx`
- `web/src/features/wallet/components/recharge-form-card.tsx`
- `web/src/features/wallet/components/subscription-plans-card.tsx`
- `web/src/features/wallet/components/wallet-stats-card.tsx`
- `web/src/features/wallet/lib/billing.ts`
- `web/src/features/wallet/__tests__/subscription-orders-and-plans.test.tsx`

这些文件依赖 `/api/user/self`、`/api/user/topup/info`、`/api/user/topup/self`、`/api/user/aff`、`/api/subscription/plans`、`/api/subscription/self`、`/api/subscription/self/orders`、`/api/subscription/epay/pay` 和 `/api/subscription/balance/pay`。接入前需要用真实数据库倍率和订单数据做一次成功、失败、待确认、重复回调和刷新后的端到端测试。

### 3. 历史公告

原生公告能力分成两部分。

- 管理员编辑器 `web/src/features/system-settings/content/announcements-section.tsx`
- 公告配置存储 `console_setting.announcements`，通过 `/api/status` 给公开头部和 `web/src/hooks/use-notifications.ts` 使用

[Sub2API](https://github.com/Wei-Shaw/sub2api) 的历史公告是独立数据模型，包含 `announcements` 和 `announcement_reads` 表，字段包括 `title`、`content`、`status`、`notify_mode`、`targeting`、`starts_at`、`ends_at` 及用户已读时间。它和 New API 的 `console_setting.announcements` 不是同一个结构。

候选工作树新增了以下兼容改动。

- `web/src/components/notification-popover.tsx` 支持标题、旧内容和结束时间
- `web/src/hooks/use-notifications.ts` 过滤过期公告
- `web/src/lib/announcements.ts` 将 `legacyContent` 作为完整正文优先展示

`web/src/lib/announcements.ts` 在候选工作树当前仍是未跟踪文件，因此没有可直接 cherry-pick 的提交。即使提交该文件，前端也不能代替历史数据迁移。上线前必须先完成后端转换并验收以下内容。

1. 历史公告的标题、正文、发布时间和结束时间保持不变。
2. `active`、`draft`、`archived` 和时间窗口语义保持不变。
3. 订阅和余额 targeting 规则有明确的迁移策略。
4. 已读状态不会因为迁移而全部丢失，至少要保留公告级别的已读兼容规则。
5. 管理后台编辑后，公开 `/api/status` 和通知弹窗使用同一份数据。

因此公告前端建议复用原生设置页和通知弹窗，候选兼容 helper 只在后端已经返回规范化字段后接入。不要把历史公告硬编码进前端。

### 4. 管理员后台、注册站点和昵称

原生管理员能力可以直接作为主框架。

- 用户管理 `web/src/features/users`
- 站点设置 `web/src/features/system-settings/site`
- 内容和公告 `web/src/features/system-settings/content`
- 模型和倍率 `web/src/features/system-settings/models`
- 账单和支付 `web/src/features/system-settings/billing`
- 权限和后台导航 `web/src/lib/admin-permissions.ts`、`web/src/components/layout`

候选只对用户页增加注册站点筛选和展示，主要文件如下。

- `web/src/features/users/api.ts`
- `web/src/features/users/types.ts`
- `web/src/features/users/components/users-columns.tsx`
- `web/src/features/users/components/users-table.tsx`
- `web/src/features/users/components/users-mutate-drawer.tsx`

`display_name` 已经是原生用户字段，可以直接作为昵称展示。`username` 应继续单独展示并作为登录标识。`registration_site` 需要后端列表、搜索、详情接口都稳定返回，前端目前按不可变字段只读展示。站点集合按现网非空注册入口原样保留，至少覆盖 main、iplk 和现有镜像入口，不能把它缩成单一默认值。

### 5. 团队 Key、图片、视频和任务能力

原生有通用 Key 管理，但没有候选工作区和团队成员页面。候选新增模块如下。

- `web/src/features/team/api.ts`
- `web/src/features/team/index.tsx`
- `web/src/features/team/member-dialog.tsx`
- `web/src/features/team/allowance-dialog.tsx`
- `web/src/features/team/quota.ts`
- `web/src/features/workspace/api.ts`
- `web/src/features/workspace/my-team.tsx`
- `web/src/features/workspace/quick-setup-card.tsx`
- `web/src/features/workspace/member-key.tsx`
- `web/src/features/workspace/member-settings.tsx`
- `web/src/features/workspace/personal-key.tsx`
- `web/src/features/workspace/team-setup.tsx`
- `web/src/features/workspace/subscription-balance.tsx`
- `web/src/features/workspace/usage.tsx`
- `web/src/features/workspace/supplier-teams.tsx`

这些页面依赖 `/api/workspace`、`/api/workspace/key`、`/api/workspace/team`、`/api/workspace/team/join`、`/api/workspace/team/invites`、`/api/workspace/team/members/:id`、`/api/workspace/usage`、`/api/team/workspaces` 和 `/api/team/overview`。它们还依赖订阅接口、管理员权限和安全验证接口。

团队 UI 不能单独 cherry-pick。后端必须保证团队成员 Key 与个人 Key 使用同一套模型暴露规则，并覆盖图片、视频、音频和异步任务。`supplier-teams.tsx` 只能留在管理员受保护的路由中，普通用户和公开页面不能看到供应商信息。

## 推荐的 cherry-pick 分层

| 层级 | 可复用模块 | 处理方式 | 前置条件 |
| --- | --- | --- | --- |
| P0 | 原生 `web/src/features/pricing`、`wallet`、`users`、`system-settings` | 直接以原生基线作为父版本 | 原生构建与 API 状态接口通过 |
| P1 | `pricing-brand-header.tsx`、`realyu-pricing-catalog.ts`、品牌图标、价格展示测试 | 适配后移植 | 模态分类、公开模型集合和倍率数据库已冻结 |
| P1 | 公告兼容 helper、通知弹窗字段扩展 | 适配后移植 | 历史公告已完成数据转换和已读策略 |
| P1 | 钱包支付状态、订阅订单 tab、深链接 | 适配后移植 | 支付回调、订单归因和真实账单通过冒烟测试 |
| P1 | 用户注册站点列、搜索和只读详情 | 小范围移植 | `/api/user` 返回 `registration_site`，站点集合已导入 |
| P2 | `features/team` 和 `features/workspace` | 成套移植 | 团队 Key、订阅、权限和媒体任务能力后端已验收 |
| 暂缓 | 整个候选 `pricing/index.tsx`、`home-models.tsx`、`home-model-rates.ts` 和整套钱包组件覆盖 | 不建议整目录覆盖 | 改动面大，易丢失原生路由、筛选和账单能力 |

## 上线前冒烟测试清单

### 价卡

- 图片、视频、语音与音乐三个入口各自只展示目标模型。
- 同一模型从列表、卡片和详情抽屉看到的倍率一致。
- 默认分组、团队分组和无权限分组的价格一致遵循后端返回。
- token、缓存读写、长上下文、任务按量计费都和真实账单逐项对账。
- 未知模型不会因为名称正则被错误归类。
- 公共页不显示供应商名称、渠道凭据或内部路由信息。

### 钱包和账单

- 充值成功、失败、待确认和重复回调各执行一次，余额只增加一次。
- 微信支付和其他支付方法的金额、订单号、回调状态和刷新结果一致。
- 充值订单和订阅订单都能从钱包页打开，订单归因保持原用户和原团队。
- 返利 ledger、冻结额度、可转额度和后台视图与数据库逐项相等。
- 个人 Key、团队成员 Key、图片、视频、音频和任务请求各至少成功一次，并核对唯一结算。

### 公告与后台

- 迁移后的历史公告内容、发布时间、结束时间、状态、targeting 和已读状态保持不变。
- 管理员修改公告后，公开状态接口、通知弹窗和新会话都看到同一版本。
- 用户列表能按注册站点筛选，昵称展示 `display_name`，登录名仍展示 `username`。
- 团队成员的 Key 只能由授权用户查看或轮换，公开页面不出现团队或供应商内部信息。

## 当前结论

原生 New API 前端基线可直接使用，构建和价卡、钱包定向测试均通过。可以优先 cherry-pick 小范围的价卡头部、公告兼容展示、钱包支付状态和注册站点列。模型倍率、历史公告、真实订单和团队媒体任务能力都依赖后端数据契约，前端模块不能单独视为上线完成。团队工作区应等后端接口和权限验收通过后成套接入。
