# RealYu new-api 前端对齐与团队分账套餐开发计划

配套能力核对表：`lab/REALYU-NEWAPI-CAPABILITY-LUT.md`（下称 LUT）。

## 1. 目标与边界（用户 2026-12-18 确认）

- **基线**：以 new-api 标准能力为准，不重复造 new-api 已有的能力（渠道、重试、优先级、多 Key、支付网关、订阅、兑换码、插件、日志等）。
- **自定义开发只保留一项**：维护并实现现在的**团队分账套餐**能力（团队套餐购买、席位、共享额度、成员额度、资金归属）。
- **前端基本对齐当前 sub2api 站点**：模型价卡、使用文档、使用记录、充值套餐等页面和交互。
- **后端多渠道并行先不管**：new-api 本身就是中转桥接，有自己的渠道选择/重试/优先级逻辑；实在不行用 new-api 的渠道能力（类型 57 Codex / 59 Sub2API / 60 NewAPI / 61 TaskPlugin 等）接入现有上游。
- 按“先搜罗信息 → 写计划文档 → 再开动”的顺序推进；未确认的问题集中列出，不阻塞可确定的工作。

## 2. 现状基线（已完成）

| 项 | 状态 |
|---|---|
| 上游合入 | `fb8896be` 合入 upstream/main `01432535`（2026-12-17），冲突已解决 |
| 回归修复 | `ef45bd7b` 恢复 RealYu 路由命名空间、workspace 测试夹具、日志导出测试 |
| 毛利门回退 | `815094ea` 回退 `386e9f6d`（RealYu 生产未使用 sub2api 成本/毛利门） |
| 构建/测试 | `go build ./...` 通过；`service/model/setting/operation_setting/dto` 测试通过；前端 `rsbuild build` 通过；channels 前端测试 471 通过（1 个既有 codex-usage 环境失败） |
| 本地验收 | SQLite 实例 + 17 页无头浏览器走查通过（截图在 `work/accept-data/shots/`） |
| 已有 RealYu 定制 | 工作区/团队/管理员月度周额度（`workspace`、`team`、`SetWorkspaceSubscription`）、CNY=7 显示、0.1x 官方价表达式与测试、RealYu 首页/品牌、客户端下载安装、供应商客户用量页 |

未提交改动说明：工作树里有其他并行会话的未提交文件（i18n、team 安全验证、date-picker 等），本任务只提交自己新增/修改的文件，不碰它们。

## 3. 阶段 1：前端对齐（P0）

对照 LUT §14，逐页对齐 sub2api 站点（参考 `C:\srv\realyu-video-detox-20261209\repo\frontend\src\views`）。

### 1.1 使用文档页 `/docs`（缺口）

- 参考：`RealYuDocsView.vue`、`realyu-docs.zh.json` / `realyu-docs.en.json`、`RealYuVideoDocsGuide.vue`、`RealYuSetupClientLabel.vue`
- 内容：Codex / Claude / Antigravity / WorkBuddy 客户端安装引导（Windows/macOS/Linux）、API 地址、视频接入文档、常见问题、复制命令
- new-api 实现：新增 `web/src/features/docs` + 路由 `/docs`（公开可访问，登录后套 AppLayout）、公共导航入口；安装脚本复用 `web/public/downloads/realyu/` 与 `router/web-router.go` 的 `/downloads/realyu/*`；文案走 i18n（`add-missing-keys.mjs` + `sync-i18n.mjs`）
- 验收：未登录/已登录都能打开 `/docs`；各客户端/系统切换正常；复制按钮可用；无控制台错误

### 1.2 模型价卡 / 模型广场

- 参考：`RealYuHomeModels.vue`、`ModelPlazaView.vue`、`RealYuDiscounts.vue`、`RealYuClaudeRates.vue`、`RealYuAvailabilityBoard/Timeline/Trend.vue`
- 对齐点：首页模型价卡（0.1x 实际单价、缓存价、长上下文、service tier）、`/pricing` 模型广场（分组/供应商/标签/计费类型筛选、动态计费拆解、任务/视频价格矩阵、模型详情）、可用性展示
- new-api 已有：`features/pricing`、`features/home/components/home-models.tsx`、`home-model-rates.ts`；缺的字段按实际数据源补（模型元数据/可用性），不造假数据
- 验收：价卡数值与 `lab/realyu-pricing-20260924.json` 及 `/api/pricing` 一致；分组倍率显示正确

### 1.3 使用记录

- 参考：`RealYuUsageView.vue` + `RealYuUsageOverview/Analytics/Details/Timing/Upstream.vue`、`MobileUsageFilters.vue`
- 对齐点：请求明细字段（模型、上游/渠道、输入/输出/缓存 token、费用、实际服务等级、耗时、估算标记）、筛选（时间/模型/分组/范围）、趋势、导出、移动端筛选
- new-api 已有：`features/usage-logs`（common/drawing/task/audit）、`features/dashboard`、`/api/log/*`、`/api/data/*`
- 验收：普通用户只看自己（工作区作用域），管理员看全站；费用按 CNY 显示且与账单一致；空/失败态正常

### 1.4 充值套餐 / 钱包 / 订单

- 参考：`PaymentView.vue`（`/purchase`，个人/团队 scope）、`UserOrdersView.vue`、`PaymentResultView.vue`、`RealYuPlanValue.vue`、`RealYuCurrentSubscription.vue`
- 对齐点：PAYGO 充值（金额、支付方式、二维码/结果）、个人套餐卡（28 天、周额度、总额度、残值升级）、订单记录、当前订阅
- new-api 已有：`features/wallet`（充值表单、支付方式、订阅套餐卡、账单历史）、`features/subscriptions`（套餐管理/购买对话框）
- 需补：独立的“套餐与充值”页/订单页（或扩展 `/wallet`），以及阶段 2 的团队套餐
- 支付：zpay 等易支付协议直接配置 new-api 支付网关 Epay 页签（`PayAddress`、`EpayId`、`EpayKey`、MD5/RSA、`Price`、`MinTopUp`、付款方式）。充值页复用原生网关配置状态，不增加迁移专用合规门控
- 验收：本地用测试支付参数验证下单→回调→到账（真实商户不写入仓库）

### 1.5 团队页与首页/导航

- 参考：`RealYuTeamsView.vue`、`RealYuAdminTeams`（`/admin/teams`）、`RealYuDashboardSetup.vue`、`RealYuKeySetup.vue`
- 对齐点：`/team` 我的团队（成员、额度、共享余额、订阅、邀请码）、`/supplier` 客户用量、工作台一键配置、首页/顶部导航/公告
- 验收：见阶段 2 的团队流程

## 4. 阶段 2：团队分账套餐（自定义，P0）

参考文档（sub2api fork）：`docs/realyu-team-purchase.md`、`docs/REALYU_TEAM_PERSONAL_FUNDING.md`、`lab/BILLING-SUBSCRIPTIONS-20260927.md`。

### 4.1 需求规格（按 sub2api 口径，待确认项见 §7）

1. **团队套餐**：与个人套餐同价同额（现网档位以生产目录为准），28 天，周额度 × 4 = 总额度；`seat_limit` 5/10/30（含 owner）。
2. **购买**：`/purchase?tab=subscription&scope=team`；只有钱包扣款成功或商户订单成功才创建团队；技术账号持有团队订阅；团队创建 + 计费主体 + owner key + 订单绑定 + 订阅分配同事务；失败回滚；重试幂等。
3. **席位**：owner 占 1 席；活跃/停用成员占席位，移除/离队释放；加入时锁团队计数，满员 409 `TEAM_SEATS_FULL`；已是成员的重试幂等。
4. **成员**：邀请码加入；成员初始周上限为 0，由 owner 设置；成员停用/移除只停团队付款；个人余额/订阅/密钥不受影响。
5. **资金顺序**：同一把团队 Key 每条新请求按 **团队套餐 → 本人个人套餐 → 本人钱包**；团队资助恢复后下条回到团队；个人消费使用个人分组价格，只进个人明细；一条请求不拆账，重试/结算回调不重选付款人。
6. **归属**：`usage_attribution`（request_id、api_key_id、actor_user_id、funding_user_id、funding_team_id、funding_group_id、funding_source），在结算事务写入；历史查询按真实归属分类。
7. **邀请码**：可持久查看/轮换，加密存储（AES-GCM），仅 owner 可读；轮换即失效旧码。
8. **展示**：团队总/周额度、已用/剩余、下次刷新、到期；成员用量排行；管理员可查看所有团队。

### 4.2 与当前 new-api 实现的映射

| 需求 | 可复用 | 需新增/修改 |
|---|---|---|
| 团队/成员/邀请 | `WorkspaceTeam`、`WorkspaceMember`、`WorkspaceInvite`、`WorkspacePersonalKey`、`Token.WorkspaceUserID` | `WorkspaceTeam.SeatLimit`；邀请码密文存储与 reveal；加入锁席位 |
| 订阅/周额度 | `SubscriptionPlan`、`UserSubscription{AmountTotal,AmountUsed,WeeklyAmount,WeeklyUsed,WeeklyResetAt}`、`SetWorkspaceSubscription`、`BillingPreference=subscription_first` | 计划元数据（`funding_scope`、`seat_limit`、周额度）；团队套餐购买事务；成员周上限 |
| 计费/资金 | 现有计费引擎（预扣/结算/退款）、`WorkspaceFunding` | 资金顺序选择（团队→个人→钱包）、归属表与结算写入、成员个人分组 |
| 支付 | `/api/subscription/epay/pay`、`/balance/pay`、`/stripe/pay` 等、订单/回调 | 团队 scope 订单快照、团队创建与履约事务、幂等 |
| 前端 | `/team`、`/supplier`、`/wallet`、`/subscriptions`、`AllowanceDialog`、`SubscriptionBalance` | 团队套餐购买、席位显示、成员周上限、邀请码展示/轮换、团队订阅展示 |

数据模型变更要求：只做加法（新列/新表），兼容 SQLite/MySQL/PostgreSQL，按 AGENTS.md 做三库验证与幂等启动；改动计费路径前完整阅读 `.agents/rules/billing.md`。

### 4.3 任务拆分

1. 数据模型与迁移：`WorkspaceTeam.SeatLimit`；计划元数据（`funding_scope`、`seat_limit`、`weekly_amount`）；团队订单/归属表；邀请码密文字段
2. 购买与履约：团队套餐列表/下单/支付回调/钱包支付；团队创建 + owner key + 订阅分配事务；幂等与回滚测试
3. 席位与成员：加入锁席位/满员 409；成员周上限设置；停用/移除/离队释放
4. 资金顺序与归属：鉴权阶段确定 funding 来源（团队订阅 → 个人订阅 → 钱包）；结算写入归属；查询按归属分类
5. 邀请码：加密持久化、owner reveal、轮换
6. 前端：团队页（购买入口、席位、成员上限、邀请码、订阅进度）、管理员团队页、购买/套餐卡
7. 测试：`controller/team_test.go`、`workspace_subscription_test.go` 扩展；新增团队购买/席位/资金顺序/归属回归；三库验证

### 4.4 验收（外部视角）

- 用户 A 购买团队套餐（钱包/支付）→ 团队创建、席位正确、订阅归属正确、订单可查
- A 邀请 B 加入 → B 的 Key 请求按 团队套餐 → 个人套餐 → 钱包 扣费，归属正确
- 满员再邀请 → 409 明确提示；移除成员释放席位
- 失败支付不建团队；重复回调幂等
- 管理员 `/supplier` 能看到团队与成员用量；`/team` 展示周/月额度与刷新时间

## 5. 阶段 3：支付与订单（P1）

- 系统设置 → 计费与支付 → 支付网关：Epay（zpay）配置、付款方式、金额选项/折扣
- 用户侧：充值/套餐/订单/支付结果页面与 sub2api 对齐（见 §3.1.4）
- 测试：本地 mock 易支付回调；真实商户凭据只由管理员在后台填写，不进入仓库/报告
- 视需要补：邀请 20% CNY 返利（sub2api 口径，按实付 CNY，汇率快照）

## 6. 阶段 4：后端/上游（暂缓）

- 用 new-api 渠道接入现有上游（57 Codex / 59 Sub2API / 60 NewAPI / 61 TaskPlugin），按模型/分组配置优先级与权重
- 配置 `RetryTimes` + `AutomaticRetryStatusCodes`（429/5xx）、自动禁用/恢复（按需）
- 渠道级并发/短冷却、监控大盘、双站（iplk）等按后续实际需要再排期

## 7. 待确认问题

1. 团队套餐现网档位/价格/周额度/席位（sub2api 文档出现过两套历史档位：98/198/398/698/1398/2598 与 99/199/399/899/1799/2599，需以生产目录为准）
2. 是否保留“团队套餐→个人套餐→钱包”三级资金顺序（sub2api 已确认规则，默认保留）
3. 是否要邀请 20% CNY 返利、双站（main/iplk）
4. 是否需要独立 `/purchase`、`/orders` 页面，还是并入 `/wallet`
5. 使用文档内容是否直接从 sub2api 的 `realyu-docs.{zh,en}.json` 迁移
6. 价卡/使用记录与 sub2api 现网逐字段核对时的取舍（以 new-api 数据模型为准）

## 8. 协作与提交约定

- 只提交本任务相关文件；不碰其他并行会话的未提交改动
- 文档改动放 `lab/`（与已有 REALYU-* 文档一致）；不新增 `docs/` 下文件（AGENTS.md 约束，除非用户明确要求）
- 每完成一个阶段：更新 LUT 勾选项、跑构建/测试/走查、再汇报
