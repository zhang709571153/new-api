# RealYu new-api 能力 Look-Up Table（核对用）

核对基准：分支 `codex/realyu-newapi-kernel-20261218`，HEAD `815094ea`（回退毛利门之后），
上游合入 `fb8896be`（upstream/main `01432535`，2026-12-17），RealYu 旧定制 `0aec08fe..f5f997ab`。

核对方法（每项都可以按下面四处交叉验证）：

- 后端路由：`router/api-router.go`、`router/channel-router.go`、`router/relay-router.go`、`router/video-router.go`、`router/task-router.go`、`router/task-plugin-protocol-router.go`、`router/plugin-router.go`、`router/authz-router.go`
- 处理器 / 服务 / 模型：`controller/`、`service/`、`model/`、`setting/`
- 配置项：`model/option.go`、`setting/*`（`config.GlobalConfig` 注册的 `*_setting.*` 键）、系统设置页
- 前端：`web/src/routes/**`、`web/src/features/**`、`web/src/features/system-settings/*/section-registry.tsx`

状态图例：

- **原生**：new-api 标准能力，本分支未改动
- **RealYu 已改**：本分支已有 RealYu 定制（来自 `0aec08fe..f5f997ab` 或后续提交）
- **缺口**：当前没有，需要补
- **待核**：有对应能力，但和 sub2api 现网站点是否等价还需逐项比对

---

## 0. 本地运行与验收入口

| 项 | 值 |
|---|---|
| 前端构建 | `cd web && .\node_modules\.bin\rsbuild.exe build`（无 bun 时用 node_modules 里的可执行文件） |
| Go 构建 | `go build -o work\new-api-accept.exe .`（`main.go` 嵌入 `web/dist`） |
| 启动 | `SQLITE_PATH=<dir>\accept.db PORT=3310 HOST=127.0.0.1 GIN_MODE=release`，首次 `POST /api/setup` 初始化 root |
| 验收账号 | 本地临时库 `work/accept-data/accept.db`，使用首次启动生成的临时随机管理员口令（仅本机回环测试，不入库） |
| 页面冒烟 | `work/accept-data/shots/` 下 17 页截图（首页/工作台/钱包/团队/供应商/系统设置等） |

---

## 1. 前端页面地图

### 1.1 公共页面

| 路由 | 组件 / feature | 能力 | 状态 |
|---|---|---|---|
| `/` | `features/home` | RealYu 品牌首页：hero、模型价卡、功能卡、Codex 配置命令、可用性 | RealYu 已改 |
| `/pricing` | `features/pricing` | 模型广场：模型卡片/价卡表、分组/供应商/标签/计费类型筛选、动态计费拆解、缓存价、任务价格矩阵 | 原生（待核对齐） |
| `/pricing/$modelId` | `features/pricing` | 模型详情：价格、API 示例、性能 | 原生 |
| `/about` | `features/about` | 关于页（可配 `about` 内容） | 原生 |
| `/privacy-policy`、`/user-agreement` | `features/legal` | 协议/隐私（后台可配） | 原生 |
| `/rankings` | `features/rankings` | 排行榜 | 原生 |
| `/setup` | `features/setup` | 初始化向导 | 原生 |
| `/sign-in`、`/sign-up`、`/forgot-password`、`/reset`、`/otp`、`/oauth`、`/oauth/$provider` | `features/auth` | 登录/注册/找回/OTP/OAuth | 原生（含 RealYu 安全验证改动） |
| `/docs` | — | 使用文档（sub2api 有 `RealYuDocsView` + `realyu-docs.{zh,en}.json`） | **缺口** |

### 1.2 登录后用户页面

| 路由 | 组件 / feature | 能力 | 状态 |
|---|---|---|---|
| `/dashboard`、`/dashboard/overview`、`/dashboard/$section` | `features/dashboard` | 工作台：`WorkspaceOverview`（账户概览/我的密钥/一键配置/订阅余额）、公告、FAQ、性能健康、Codex 指南 | RealYu 已改 + 原生 |
| `/keys` | `features/keys` | API Key 管理（分组、额度、模型限制、自动分组、cc-switch、astrlink） | 原生 |
| `/wallet` | `features/wallet` | 钱包：余额统计、充值表单、支付方式、订阅套餐卡、邀请奖励卡、兑换码、账单历史、划转 | 原生（RealYu 展示口径） |
| `/subscriptions` | `features/subscriptions` | 订阅管理（管理员套餐 CRUD、用户订阅、购买对话框） | 原生 |
| `/team` | `features/workspace/my-team` | 我的团队（RealYu：创建/加入、成员、额度、共享余额、订阅余额） | RealYu 已改（部分） |
| `/supplier` | `features/team` `SupplierOverview` | 供应商管理/客户用量（管理员 `team` 权限；团队列表、成员用量、额度调整） | RealYu 已改 |
| `/usage` | `features/workspace/usage` | 重定向到 `/usage-logs/common?scope=self&type=["2"]` | RealYu 已改 |
| `/usage-logs/common`、`/drawing`、`/task`、`/audit` | `features/usage-logs` | 请求明细（筛选/趋势/详情/导出/任务产物）、审计日志 | 原生（待核对齐） |
| `/profile` | `features/profile` | 个人资料 | 原生 |
| `/security` | `features/security` | 安全设置（会话、2FA、Passkey、OAuth 绑定等） | 原生 |
| `/redemption-codes` | `features/redemption-codes` | 兑换码 | 原生 |
| `/playground`、`/chat/$chatId`、`/chat2link` | `features/playground`、`features/chat` | 游乐场/对话 | 原生 |
| `/models`、`/models/$section` | `features/models` | 模型元数据管理（管理员） | 原生 |
| `/task-plugins` | `features/task-plugins` | 插件：任务插件、上传、市场、任务 | 原生 |
| `/request-processing` | `features/request-processing` | 请求插件实例管理 | 原生 |
| `/channels` | `features/channels` | 渠道管理（优先级拖拽、多 Key、测试、余额、模型拉取、复制等） | 原生 |
| `/users` | `features/users` | 用户管理（含订阅/额度入口） | 原生 |
| `/system-info` | `features/system-info` | 系统信息 | 原生 |
| `/system-settings/...` | `features/system-settings` | 系统设置（见 §12） | 原生 |

---

## 2. 认证与安全

| 能力 | 后端入口 | 前端/配置 | 状态 |
|---|---|---|---|
| 注册/登录（含密码加密登录）、登录限流 | `/api/user/register`、`/api/user/login`、`/api/user/login/encryption-key`、`/api/user/login/verify` | `features/auth` | 原生 |
| 2FA | `/api/user/login/2fa`、`/api/user/2fa/*` | `features/security` | 原生 |
| Passkey | `/api/user/login/passkey/*`、`/api/user/passkey/*`、`/api/user/self/passkey*` | `features/auth/passkey` | 原生 |
| OAuth / OIDC / 自定义 OAuth | `/api/oauth/:provider`、`/api/user/oauth/bindings`、`/api/custom-oauth-provider/*` | `system-settings/auth` | 原生 |
| 邮箱验证/绑定/找回密码 | `/api/verification`、`/api/user/reset`、`/api/oauth/email/bind*`、`/api/reset_password` | `features/auth` | 原生 |
| 会话管理 | `/api/user/sessions`、`/api/user/auth/refresh`、`/api/user/auth/logout` | `features/security` | 原生 |
| 个人访问令牌（PAT、scopes） | `/api/user/access_tokens*`、`/api/user/access_tokens/catalog` | `features/security` | 原生 |
| 敏感操作二次验证 | `/api/verify/methods`、`/api/verify`、`SecureVerificationDialog` | `features/auth/secure-verification` | 原生（RealYu 前端改动） |
| 签到 | `/api/user/checkin` | `system-settings/billing` | 原生 |
| 限流（登录/IP/搜索/全局 Web/关键操作） | `middleware/rate-limit.go`、`middleware/*rate-limit*.go` | 选项 `ModelRequestRateLimit*`、`security/rate-limit` | 原生 |
| 用户并发上限 | `middleware/user_concurrency.go`（进程内，`RELAY_USER_CONCURRENCY`） | 环境变量 | 原生（非渠道级） |
| SSRF/Token 限制 | `middleware/ssrf*.go`、`system-settings/security` | 选项 | 原生 |

---

## 3. 用户、分组、额度

| 能力 | 后端入口 | 前端 | 状态 |
|---|---|---|---|
| 用户 CRUD、搜索、状态、角色、分组、额度、管理操作 | `/api/user/`、`/api/user/manage`、`/api/user/search`、`/api/user/:id`、`/api/user/:id/bindings/*` | `/users` | 原生 |
| 用户自助资料/偏好/设置 | `/api/user/self`、`/api/user/setting` | `/profile` | 原生 |
| 用户分组、分组倍率、组间倍率矩阵 | `/api/user/self/groups`、`/api/user/groups`、`setting/ratio_setting` | `system-settings/billing/group-pricing` | 原生 |
| 自动分组（auto） | `token.auto_groups`、`/api/token/auto-groups`、`AutoGroups` | `features/keys` | 原生 |
| 预填分组 | `/api/prefill_group/*` | 管理端 | 原生 |
| 邀请/推荐（原生固定额度） | `/api/user/aff`、`/api/user/aff_transfer`、`QuotaForInviter/QuotaForInvitee` | 钱包推荐计划卡 | 原生（口径不同于 sub2api 20% CNY） |
| 人民币/本地货币显示 | `general_setting.quota_display_type`、`USDExchangeRate`、`Price`、`TopupGroupRatio` | `web/src/lib/currency.ts`、`system-settings/billing/currency` | RealYu 已改（CNY=7，见 `lab/realyu-currency.json`） |

---

## 4. 渠道（上游账号）管理

后端路由：`router/channel-router.go`（全部走 `AdminAuth` + Casbin 权限 `authz.Channel*`）。

| 能力 | 路由 / 实现 | 状态 |
|---|---|---|
| 渠道列表/搜索/详情/新增/更新/删除/批量删除 | `GET/POST/PUT/DELETE /api/channel/`、`/search`、`/:id`、`/batch` | 原生 |
| 状态启停、批量、标签启停/编辑/批量 | `POST /:id/status`、`/status/batch`、`/tag/enabled|disabled`、`PUT /tag`、`POST /batch/tag` | 原生 |
| 优先级拖拽排序（快照校验/预览/撤销） | `GET /priority/order`、`POST /priority/reorder`，`model/channel_priority.go` | 原生 |
| 多 Key 渠道（每 Key 状态/原因/时间，轮询/随机） | `POST /multi_key/manage`、`model/channel.go` `GetNextEnabledKey` | 原生 |
| 渠道测试（手动/全部/定时） | `GET /test`、`GET /test/:id`，`controller/channel-test.go`，`monitor_setting.*` | 原生 |
| 余额查询（全部/单个/任务） | `GET /update_balance`、`/update_balance/:id`、`/update_balance/task/:task_id` | 原生 |
| 拉取上游模型、上游模型变更检测/应用 | `GET /fetch_models/:id`、`POST /fetch_models`、`POST /upstream_updates/*` | 原生 |
| 复制渠道、标签模型、默认 base_url、channel ops | `POST /copy/:id`、`GET /tag/models`、`GET /default_base_urls`、`GET /ops` | 原生 |
| Codex 渠道凭证刷新/用量/额度重置 | `POST /:id/codex/refresh`、`GET /:id/codex/usage`、`GET /:id/codex/usage/reset-credits`、`POST /:id/codex/usage/reset` | 原生 |
| 插件登录（provider 插件） | `POST /:id/plugin_login`、`/continue`、`/callback`、`GET /:id/plugin_credentials` | 原生 |
| Ollama 模型拉取/删除/版本 | `POST /ollama/pull`、`/pull/stream`、`DELETE /ollama/delete`、`GET /ollama/version/:id` | 原生 |
| VLLM / SGLang 状态 | `GET /:id/vllm/status`、`GET /:id/sglang/status` | 原生 |
| 渠道 Key 明文读取（root + 安全验证） | `POST /:id/key` | 原生 |
| 渠道设置（`Channel.Setting`） | `relaykit/dto/channel_settings.go`：task_plugin_key、task_extend_plugin_keys、force_format、thinking_to_content、proxy、pass_through_body_enabled、responses_websocket_enabled、system_prompt(_override)、http_protocol、http2_connection_shards、tls_insecure_skip_verify、no_charge_empty_failure、request_plugins | 原生 |
| 渠道其他设置（`Channel.OtherSettings`） | `relaykit/dto/channel_settings.go`：Azure/Vertex/AWS/Claude beta/allow service_tier/inference_geo/speed/safety_identifier、AdvancedCustom、Ollama、tool_loss_policy、plugin_config、plugin_routes 等 | 原生 |
| 渠道字段 | `model/channel.go`：Type、Key、BaseURL、Models、Group、Priority、Weight、AutoBan、Status、ModelMapping、StatusCodeMapping、ParamOverride、HeaderOverride、Setting、OtherSettings、ChannelInfo、Tag、Remark、Balance、ResponseTime、TestTime | 原生 |
| 自动禁用 / 自动启用 | `AutomaticDisableChannelEnabled`、`AutomaticDisableStatusCodes`、`AutomaticDisableKeywords`、`AutoBan`、`AutomaticEnableChannelEnabled`、`ChannelDisableThreshold`、`monitor_setting.channel_test_mode`（scheduled_all / auto_ban_only / passive_recovery） | 原生 |
| 重试/切换 | `RetryTimes`、`AutomaticRetryStatusCodes`、`service/relay_error.go` `DecideRelayRetry`、`controller/relay.go` 重试循环、`model/channel_cache.go` 优先级分档 + 加权随机 | 原生 |
| 渠道亲和性（会话粘性） | `service/channel_affinity.go`、`channel_affinity_setting.*`、`/api/option/channel_affinity_cache` | 原生 |
| 请求策略（路由/健康） | `/api/option/request_policy` GET/PATCH，`system-settings/request-policies/{routing,health}` | 原生 |
| 渠道级在途并发上限、短冷却 | — | **缺口**（仅有用户级并发、模型请求限流、失败重试、自动禁用） |
| 渠道监控大盘（sub2api V2） | — | **缺口**（new-api 有渠道测试 + perf metrics） |

渠道类型（`constant/channel.go`）：1 OpenAI、2 Midjourney、3 Azure、4 Ollama、5 MJ+、6 OpenAIMax、7 OhMyGPT、8 Custom、9 AILS、10 AIProxy、11 PaLM、12 API2GPT、13 AIGC2D、14 Anthropic、15 Baidu、16 Zhipu、17 Ali、18 Xunfei、19 360、20 OpenRouter、21 AIProxyLibrary、22 FastGPT、23 Tencent、24 Gemini、25 Moonshot、26 Zhipu_v4、27 Perplexity、31 LingYiWanWu、33 AWS、34 Cohere、35 MiniMax、36 SunoAPI、37 Dify、38 Jina、40 SiliconFlow、41 VertexAI、42 Mistral、43 DeepSeek、44 MokaAI、45 VolcEngine、46 BaiduV2、47 Xinference、48 Xai、49 Coze、50 Kling、51 Jimeng、52 Vidu、53 Submodel、54 DoubaoVideo、55 Sora、56 Replicate、57 Codex、58 AdvancedCustom、59 Sub2API、60 NewAPI、61 TaskPlugin、62 VLLM、63 SGLang。

---

## 5. 模型与定价

| 能力 | 后端入口 | 前端 | 状态 |
|---|---|---|---|
| 模型元数据 CRUD/搜索/上游同步/缺失/广场用量 | `/api/models/*`、`/api/vendors/*`、`/api/deployments/*` | `/models` | 原生 |
| 对外价卡数据 | `GET /api/pricing`（data、group_ratio、auto_groups、model_order、pricing_version） | `/pricing`、`features/pricing` | 原生 |
| 模型定价配置（读/改/预览/转换/重置） | `/api/option/model_pricing` GET/PATCH、`/issues`、`/preview`、`/convert`、`/api/option/rest_model_ratio` | `system-settings/billing/model-pricing`、`features/model-pricing` | 原生 |
| 定价模式 | `model_ratio`、`completion_ratio`、`cache_ratio`、`create_cache_ratio`、`image_ratio`、`audio_ratio`、`audio_completion_ratio`、`model_price`（按次）、`quota_type`、`billing_mode: tiered_expr` + `billing_expr`、`billing_usage_schema`/`examples`、插件变体价格 | `features/pricing/lib/billing-expression` | 原生 |
| 分组定价 | `group_ratio`、组间倍率、`enable_groups` | `system-settings/billing/group-pricing` | 原生 |
| RealYu 官方价表达式快照（0.1x、长上下文 tier、service_tier 倍率） | `service/realyu_pricing_test.go` + `lab/realyu-pricing-20260924.json` | 价卡同源 | RealYu 已改 |
| 任务/视频插件计费 | `task_pricing_setting`、插件 `usageSchema`/`billing_expr` | `features/pricing/lib/task-*`、插件页 | 原生 |
| 货币显示（USD/CNY/TOKENS） | `general_setting.quota_display_type`、`USDExchangeRate`、`Price` | `lib/currency.ts`、`lib/format.ts` | RealYu 已改（CNY=7） |

---

## 6. 转发与协议

| 能力 | 路由 | 状态 |
|---|---|---|
| OpenAI 兼容 | `/v1/chat/completions`、`/v1/completions`、`/v1/responses`、`/v1/responses/compact`、`/v1/embeddings`、`/v1/images/*`、`/v1/audio/*`、`/v1/rerank`、`/v1/moderations`、`/v1/models` | 原生 |
| Claude Messages | `/v1/messages` | 原生 |
| Gemini | `/v1beta/*`、`/v1beta/models/*` | 原生 |
| Responses WebSocket / Realtime | `/v1/responses`（WS）、`/v1/realtime` | 原生 |
| Midjourney | `/mj/*` | 原生 |
| 视频/任务 | `/v1/video/generations/:task_id`、`/v1/videos/:video_id/remix`、`/v1/tasks/:key`、`/v1/tasks/:key/artifacts`、task-plugin 协议路由 | 原生 |
| 协议转换 | `relaykit/`（独立 Go 模块，需 `GOWORK=off go build ./...`） | 原生 |
| 渠道选择 | `middleware/distributor.go` → `service/channel_select.go` → `model/channel_cache.go`（优先级分档 + 加权随机 + 亲和性 + 约束过滤） | 原生 |
| 失败重试/切换 | `controller/relay.go` 循环、`service/relay_error.go`、`RetryTimes`、`AutomaticRetryStatusCodes`、`auto` 跨组重试 | 原生 |

---

## 7. 计费与结算

| 能力 | 入口 | 状态 |
|---|---|---|
| 预扣 + 完成结算 + 差额 | `service/quota.go`、`service/text_quota.go`、`service/tiered_settle.go`、`relay/common` `Billing` | 原生 |
| 文本/图片/音频/任务结算 | `service/image_billing.go`、`service/task_billing.go`、`service/responses_usage.go` | 原生 |
| 日志计费字段/其他信息 | `service/log_info_generate.go`（`GenerateTextOtherInfo`、`appendBillingInfo`）、`model/log_other.go` | 原生 |
| 订阅计费（月总额度 + 周额度窗口） | `model/subscription.go`、`UserSubscription{AmountTotal,AmountUsed,WeeklyAmount,WeeklyUsed,WeeklyResetAt}`、`BillingPreference` | 原生 + RealYu 扩展（weekly） |
| 工作区/团队资金 | `model/workspace.go`、`model/workspace_subscription.go`、`service/workspace.go`、`middleware/auth.go`（`WorkspaceUserID`） | RealYu 已改 |
| 额度换算/安全运算 | `common/quota_math.go`（禁止裸 cast，规则见 `.agents/rules/billing.md`） | 原生 |

计费规则门禁：改动 `pkg/billingexpr/`、`setting/billing_setting/`、`common/quota_math.go`、`types/price_data.go`、`service/quota.go`、`service/text_quota.go`、`service/tiered_settle.go`、`service/task_billing.go`、`service/image_billing.go`、`service/responses_usage.go`、`service/log_info_generate.go` 计费部分、`model/pricing*.go`、`relay/common/relay_info.go` 的 `PriceData` 等，必须先完整阅读 `.agents/rules/billing.md`。

---

## 8. 钱包、充值、支付、订阅、兑换

| 能力 | 路由 / 实现 | 前端 | 状态 |
|---|---|---|---|
| 充值信息/下单/记录 | `/api/user/topup/info`、`POST /api/user/topup`、`GET /api/user/topup/self`、`GET /api/user/topup`（管理员）、`POST /api/user/topup/complete` | `/wallet` | 原生 |
| 易支付（Epay） | `POST /api/user/pay`、`/api/user/amount`、`/api/user/epay/notify`；配置 `PayAddress`、`EpayId`、`EpayKey`、`Price`、`MinTopUp`、`CustomCallbackAddress`、`TopupGroupRatio`、`payment_setting.epay_sign_type`（MD5/RSA）、`payment_setting.epay_merchant_private_key`、`payment_setting.epay_platform_public_key` | `system-settings/billing/payment` 的 Epay 页签 | 原生（zpay 等兼容易支付协议可直接填这里） |
| 金额选项/折扣/合规确认 | `payment_setting.amount_options`、`amount_discount`、`payment_setting.compliance_confirmed`（v1）、`POST /api/option/payment_compliance` | 支付网关页「确认合规」 | 原生 |
| Stripe | `/api/user/stripe/pay`、`/api/user/stripe/amount`、`/api/stripe/webhook`；`Stripe*` 选项 | 支付网关 | 原生 |
| Creem | `/api/user/creem/pay`、`/api/creem/webhook`；`Creem*` 选项 | 支付网关 | 原生 |
| Waffo / Waffo Pancake | `/api/user/waffo/*`、`/api/user/waffo-pancake/*`、对应 webhook；`Waffo*`/`WaffoPancake*` 选项 | 支付网关 | 原生 |
| 订阅套餐（管理员） | `/api/subscription/admin/plans*`、`/bind`、`/plans/:id/subscriptions/reset`、`/users/:id/subscriptions*`、`/user_subscriptions/:id*` | `/subscriptions` | 原生 |
| 订阅套餐（用户） | `GET /api/subscription/plans`、`/self`、`PUT /self/preference`、`POST /balance/pay`、`/epay/pay`、`/stripe/pay`、`/creem/pay`、`/waffo-pancake/pay` | 钱包订阅套餐卡 + 购买对话框 | 原生 |
| 管理员设月度/周额度 | `PUT /api/subscription/admin/users/:id/allowance`（`monthly_usd`/`weekly_usd`）→ `model.SetWorkspaceSubscription`（`source=workspace_admin`） | 供应商管理/成员额度对话框 | RealYu 已改 |
| 兑换码 | `/api/redemption/*` | `/redemption-codes` | 原生 |
| 订单历史 | 用户充值记录 `/api/user/topup/self`（钱包账单历史弹窗）；无独立订单页 | `/wallet` 账单历史 | 原生（待核对齐） |

---

## 9. 团队 / 工作区（RealYu 定制）

后端：`controller/workspace.go`、`service/workspace.go`、`model/workspace.go`、`model/workspace_subscription.go`、`controller/workspace_subscription.go`、`controller/team.go`、`service/team.go`、`model/team.go`、`middleware/auth.go`（`WorkspaceUserID`）、`controller/billing.go`。

| 能力 | 路由 / 字段 | 状态 |
|---|---|---|
| 工作区概览（个人/负责人/成员模式、余额、用量、订阅） | `GET /api/workspace` | RealYu 已改 |
| 工作区用量 | `GET /api/workspace/usage` | RealYu 已改 |
| 个人/团队 Key 创建、查看、轮换 | `POST /api/workspace/key`、`/key/reveal`、`/key/rotate`、`/team/members/:id/key/reveal|rotate` | RealYu 已改 |
| 创建/加入团队、邀请 | `POST /api/workspace/team`、`/team/invites`、`/team/join`、`GET /api/workspace/team` | RealYu 已改 |
| 成员额度/状态 | `PATCH /api/workspace/team/members/:id`（`allowance_usd`、`status`） | RealYu 已改 |
| 供应商管理：团队总览/团队列表/创建成员 | `GET /api/team/overview`、`GET /api/team/workspaces`、`POST /api/team/members` | RealYu 已改 |
| 数据模型 | `WorkspaceTeam{OwnerUserID unique,Name}`、`WorkspaceMember{UserID,TeamID,TokenID,Status}`、`WorkspaceInvite{Hash,TeamID,ExpiresAt,UsedBy}`、`WorkspacePersonalKey{UserID,TokenID}`；`Token.WorkspaceUserID` | RealYu 已改 |
| 资金归属 | 成员 Key 的 `Token.UserId` 为负责人（计费主体），`WorkspaceUserID` 为成员；`WorkspaceFunding(owner)` = 负责人钱包 + 活动订阅（周额度封顶）；工作区 Key 强制 `subscription_first`；成员上限为 token `RemainQuota` | RealYu 已改 |
| 月度/周额度订阅 | `SetWorkspaceSubscription`：内部计划「Realyu 月度额度（管理员开通）」，`AmountTotal`/`WeeklyAmount`/`WeeklyResetAt`，保留已用与日期 | RealYu 已改 |
| 前端 | `features/workspace/*`（my-team、team-setup、member-settings、member-key、personal-key、subscription-balance、allowance-dialog、usage、supplier-teams）、`features/team/*`（SupplierOverview、AllowanceDialog、api）、路由 `/team`、`/supplier`、`/usage` | RealYu 已改 |

sub2api 已有而当前 new-api 分支还没有的团队能力（自定义开发项）：

- 团队套餐购买（个人/团队 scope、`seat_limit` 5/10/30 含 owner、28 天、周额度×4=总额度、团队与个人同价同额）
- 购买事务：仅钱包扣款/商户订单成功后建团队；技术账号持有订阅；团队创建+计费主体+owner key+订单绑定+订阅分配同事务；失败回滚、幂等
- 席位限制：加入时锁团队计数，满员 409 `TEAM_SEATS_FULL`；停用/移除释放席位
- 资金顺序：团队套餐 → 本人个人套餐 → 本人钱包；个人消费用个人分组价格；归属表 `realyu_usage_attribution`（funding_source/actor/funding_user/team/group）
- 成员周上限由负责人设置（当前只有 token RemainQuota）
- 邀请码持久化查看/轮换（加密存储，`realyu_team_invites.code_encrypted`）

---

## 10. 日志、用量、统计、审计

| 能力 | 路由 | 前端 | 状态 |
|---|---|---|---|
| 请求明细（自己/全部）、搜索、统计、导出 | `/api/log/`、`/api/log/self`、`/api/log/search`、`/api/log/self/search`、`/api/log/stat`、`/api/log/self/stat`、`/api/log/export`、`/api/log/self/export` | `/usage-logs/{common,drawing,task}` | 原生（待核对齐） |
| 按 Key 查询日志 | `/api/log/token` | — | 原生 |
| 用量趋势/额度数据 | `/api/data/`、`/api/data/users`、`/api/data/self`、`/api/data/flow`、`/api/data/flow/self` | 工作台/用量 | 原生（RealYu 工作区作用域改动） |
| Token 用量 | `/api/usage/token/` | — | 原生 |
| 审计日志 | `/api/audit/self` | `/usage-logs/audit` | 原生 |
| 任务记录 | `/api/task`、`/api/task/self`、`/api/task/:task_id/artifacts`、`/api/mj/*` | `usage-logs/task` | 原生 |
| 渠道亲和性用量缓存 | `/api/log/channel_affinity_usage_cache` | — | 原生 |
| 性能指标 | `/api/perf-metrics`、`/api/perf-metrics/summary` | `features/performance-metrics` | 原生 |
| 系统任务（日志清理等） | `/api/system-task/*` | `system-settings/operations` | 原生 |

---

## 11. 插件

| 能力 | 路由 / 实现 | 前端 | 状态 |
|---|---|---|---|
| 任务插件管理（列表/上传/详情/图标/版本/激活/状态/dryrun/删除） | `/api/plugin/task*`，`controller/task_plugin.go`，`pkg/jsplugin/`、`pluginkit/` | `/task-plugins` | 原生 |
| 插件市场 | `/api/plugin/task/marketplace/sources`、`features/task-plugins` | `/task-plugins` | 原生 |
| 插件运行时状态/并发/闲置池 | `/api/plugin/task/runtime/status`，`01432535` 提交的插件并发/停泊上限/闲置池配置 | `/task-plugins` | 原生 |
| 请求插件实例 / dry run | `/api/request_plugin/instances`、`/dry_run` | `/request-processing` | 原生 |
| 渠道绑定插件/请求插件 | `Channel.Setting`：`task_plugin_key`、`task_extend_plugin_keys`、`request_plugins` | 渠道编辑抽屉 | 原生 |
| 内置插件目录 | `plugins/tasks/`：alibaba、auto-reasoning、content-moderation、doubao、google、hailuo、image-compress、jimeng、kling、param-override、request-filter、request-redact、sora、sunoapi、vertex-ai、vidu、xai（UI 分类显示为任务/请求处理/渠道） | `/task-plugins` | 原生 |
| 插件协议路由 | `/v1/tasks/:key`、`/v1/tasks/:key/artifacts`、task-plugin-protocol 路由、`router/plugin-router.go` | — | 原生 |

---

## 12. 系统设置（section 与选项前缀）

路由：`/system-settings/{site,auth,billing,models,request-policies,security,content,operations}/$section`；后端 `/api/option/*`。

| 分组 | section id | 覆盖内容 |
|---|---|---|
| site | system-info、notice、header-navigation、sidebar-modules | 系统名称/Logo/服务器地址/公告/顶部导航/侧边栏模块 |
| auth | basic-auth、oauth、passkey、bot-protection、custom-oauth | 密码登录/注册/邮箱/OAuth/Passkey/Turnstile/自定义 OAuth |
| billing | quota、currency、model-pricing、group-pricing、payment、checkin | 额度/货币/模型定价/分组定价/支付网关/签到 |
| models | global、gemini、claude、grok、model-deployment | 模型全局/供应商设置/部署 |
| request-policies | routing、health | 重试/超时/亲和性/自动禁用与测试 |
| security | rate-limit、ssrf、token-limits | 限流/SSRF/Token 限制 |
| content | dashboard、announcements、api-info、faq、uptime-kuma、chat、drawing | 控制台内容 |
| operations | behavior、alerts、email、worker、logs、performance | 行为/告警/邮件/Worker/日志/性能 |

选项键来源：

- 扁平键：`RetryTimes`、`AutomaticRetryStatusCodes`、`AutomaticDisableChannelEnabled`、`AutomaticDisableStatusCodes`、`AutomaticDisableKeywords`、`AutomaticEnableChannelEnabled`、`ChannelDisableThreshold`、`ModelRequestRateLimit*`、`EpayId`、`EpayKey`、`PayAddress`、`Price`、`MinTopUp`、`USDExchangeRate`、`QuotaForNewUser`、`QuotaForInviter`、`QuotaForInvitee`、`TopupGroupRatio`、`Stripe*`、`Creem*`、`Waffo*` 等（`model/option.go`）
- 前缀键：`general_setting.*`、`payment_setting.*`、`monitor_setting.*`、`channel_affinity_setting.*`、`performance_setting.*`、`model_setting.*`、`console_setting.*`、`billing_setting.*`、`request_plugin_setting.*`、`task_pricing_setting.*`（`setting/*`）
- 只读/专用：`GET/PATCH /api/option/request_policy`、`GET/PATCH /api/option/model_pricing`、`POST /api/option/payment_compliance`、`GET/DELETE /api/option/channel_affinity_cache`、`POST /api/option/rest_model_ratio`

---

## 13. 数据库、缓存与部署

| 项 | 现状 |
|---|---|
| 数据库 | GORM v2，SQLite / MySQL ≥5.7.8 / PostgreSQL ≥9.6；日志库另可 ClickHouse |
| 缓存 | 内存缓存（`MemoryCacheEnabled`）或 Redis（`REDIS_CONN_STRING`）；渠道缓存 `model/channel_cache.go` |
| 节点同步 | 主从节点、`SyncChannelCache`、`/api/system-info/instances`、`/sync` |
| 模块独立构建 | `relaykit/`（Go 1.25.1）、`tokenkit/`、`pluginkit/` 必须 `GOWORK=off go build ./...` |
| 规则 | 三库兼容、`common.Marshal/Unmarshal`、`common/quota_math.go`、不得移除 new-api/QuantumNous 标识 |

---

## 14. 与 sub2api 站点页面/功能对照

| sub2api 站点 | new-api 对应 | 状态 / 说明 |
|---|---|---|
| `/` RealYuHomeView | `/` `features/home` | 已定制；待核对价卡/视频展示/可用性 |
| `/pricing` RealYuHomeView(pricingOnly)、`/model-plaza` | `/pricing` `features/pricing` | 有模型广场；待核对字段与筛选 |
| `/docs` RealYuDocsView（`realyu-docs.{zh,en}.json`、客户端安装、视频文档） | 无 | **缺口** |
| `/login`、`/register`、`/forgot-password`、`/reset-password` | 同名 auth 路由 | 对齐 |
| `/dashboard` | `/dashboard` | RealYu 工作台已改；待核对套餐/邀请/趋势卡 |
| `/keys` | `/keys` | 对齐 |
| `/teams` RealYuTeamsView | `/team` | 部分（缺团队套餐购买/席位/邀请码展示） |
| `/usage` RealYuUsageView（overview/analytics/details/timing/upstream） | `/usage-logs/common` | 待核对字段（上游、耗时、成本来源、估算标记） |
| `/purchase` PaymentView（个人/团队套餐、PAYGO） | `/wallet` + 订阅购买对话框 | 部分（缺独立购买页/团队套餐） |
| `/orders` UserOrdersView | 钱包账单历史（`/api/user/topup/self`） | 待核对/可选独立页 |
| `/subscriptions` | `/subscriptions` | 对齐 |
| `/affiliate` | 钱包推荐计划卡（原生 aff_quota） | 口径不同（sub2api 为实付 CNY 20%） |
| `/redeem` | `/redemption-codes` | 对齐 |
| `/profile` | `/profile` | 对齐 |
| `/available-channels`、`/monitor` | 无（渠道测试/perf metrics） | 可选缺口 |
| `/admin/teams` | `/supplier`（RealYu） | 部分 |
| `/admin/users` | `/users` | 对齐 |
| `/admin/channels`、`/admin/channels/pricing` | `/channels` + `/pricing` | 对齐 |
| `/admin/subscriptions` | `/subscriptions` | 对齐 |
| `/admin/orders`、`/admin/orders/plans`、`/admin/orders/dashboard` | 无独立页（`/api/user/topup` 等） | 待核对/可选 |
| `/admin/usage`、`/admin/audit-logs` | `/usage-logs/*`、`/usage-logs/audit` | 对齐 |
| `/admin/settings` | `/system-settings/*` | 对齐 |
| `/admin/announcements` | `system-settings/content/announcements` | 对齐 |
| `/admin/redeem` | `/redemption-codes` | 对齐 |
| `/admin/plugins` | `/task-plugins` | 对齐 |
| `/batch-image`、`/settings/mcp`、`/tickets`、`/custom/:id` | 无 | 非当前必需 |

---

## 15. 明确缺口 / 待核清单

1. **使用文档页 `/docs`**：sub2api `RealYuDocsView` + `realyu-docs.zh/en.json` + 客户端安装/视频文档，new-api 无。
2. **模型价卡/模型广场对齐**：sub2api `RealYuHomeModels`、折扣/Claude 费率、可用性看板/时间线、视频模型展示与 new-api `/pricing` 字段逐项核对。
3. **使用记录对齐**：sub2api `RealYuUsageView`（overview/analytics/details/timing/upstream）与 new-api `usage-logs`（common/drawing/task）+ dashboard 字段、筛选、成本来源、耗时、上游/渠道展示。
4. **充值套餐/购买/订单**：PAYGO + 套餐 + 团队套餐 + 订单记录；Epay/zpay 配置复用 new-api 支付网关。
5. **团队分账套餐（自定义）**：席位、团队套餐购买、资金顺序（团队套餐→个人套餐→钱包）、用量归属、成员周上限、邀请码持久展示。
6. **邀请返利 20% CNY**（sub2api 口径，按需）。
7. **双站（main/iplk）**（按需，可用分组/组间倍率）。
8. **渠道级并发与短冷却**（new-api 原生没有；后端暂缓）。
9. **渠道监控大盘 / 可用性看板**（按需）。
10. **上游接入**：new-api 渠道类型 57 Codex、59 Sub2API、60 NewAPI、61 TaskPlugin 等可直接接现有上游。

---

## 16. 核对操作清单（后续每完成一项打勾）

- [ ] `cd web && .\node_modules\.bin\rsbuild.exe build` 通过
- [ ] `go build ./...` 通过（改动 relaykit/tokenkit/pluginkit 时各模块 `GOWORK=off go build ./...`）
- [ ] 改动前端时 `.\node_modules\.bin\oxlint.exe` 对改动文件无 error、相关 vitest 通过
- [ ] 改动数据库时 SQLite/MySQL/PostgreSQL 三库验证并记录版本
- [ ] 改动计费时先完整阅读 `.agents/rules/billing.md`
- [ ] 本地实例走查受影响页面（截图 + 接口 200）
- [ ] 团队分账套餐相关回归：`controller/team_test.go`、`controller/workspace_subscription_test.go`、`controller/usedata_flow_test.go` 等
