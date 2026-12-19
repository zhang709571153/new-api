# Sub2API → [New API](https://github.com/QuantumNous/new-api) 用户面与数据面迁移调研

> 调研对象是候选 [New API](https://github.com/QuantumNous/new-api) 分支 `codex/realyu-newapi-rebased-20261218`，基线提交 `7ed1cf06`。本文件只记录用户面、字段面和验收要求，不修改业务代码，也不保存凭据。

## 1. 结论摘要

候选 [New API](https://github.com/QuantumNous/new-api) 已具备大部分通用内核能力，包括标准模型路由、动态文本/图片/视频计价表达式、订阅套餐、钱包、团队工作区、个人与团队 token、公共模型价目表、常规使用日志和视频 `/v1/videos` 入口。当前还不能以“用户体验完全不变”作为上线结论，原因是以下差异没有闭环。

- **P0 身份字段缺口**。旧 Sub2API 的 `registration_site` 在候选 User 模型、后台 DTO、管理界面和迁移脚本中均没有目标字段。旧 `pricing_site` 只被折算为 [New API](https://github.com/QuantumNous/new-api) `group`，登录后的站点归属、站点筛选和不可变语义丢失。
- **P0 API Key 体验差异**。旧系统的 key presentation 带 `personal/team`、团队、可配置性和状态等 `RealYuScope` 元数据。候选 token 只保留 `workspace_user_id` 等底层字段，前端没有同等的 scope 展示和筛选。候选鉴权明确禁止非 owner 团队 key 调用 `/v1/videos`、任务和 MJ 路由，而候选视频文档又写明个人或团队 key 可调用视频，存在可见冲突。
- **P0 邀请返利差异**。候选保留 `aff_code`、`aff_count`、`aff_quota`、`aff_history`、`inviter_id` 及余额转移，但旧 Sub2API 的 `user_affiliates` 返利率、冻结额度、订单归因、CNY 20% 返利和审计 ledger 没有迁移目标表或 API。若迁移后继续承诺旧返利规则，历史和新订单均无法仅靠当前字段复现。
- **P0 价卡权威未确定**。旧文档确认六档团队套餐为 ¥98/198/398/698/1398/2598，候选迁移计划同时记录了 ¥99/199/399/899/1799/2599 的另一组历史卡，尚未确认生产权威。用户要求的 Claude 2.4 折、GPT 1.25 折、Gemini 1/6 折、DeepSeek 8 折和视频约 5–8 折，也没有被当前候选数据库实测闭环。
- **P1 使用记录只达到通用日志级别**。候选日志支持 token、缓存、计费表达式、上游模型、图片和任务字段，属于可复用基础能力。旧 RealYu usage 还提供 scope、团队/操作者昵称、注册站点、上游账号/路由、原始请求大小、首 token、视频汇总和专用趋势接口。候选筛选只覆盖 self/admin、时间、模型、token、group、channel、request ID 等，未见等价的注册站点和 scope 语义。
- **P1 首页和公开视频目录仍有显示差异**。候选首页已经按 general/media/other 动态读价，并有品牌筛选和 token/task 起价。旧首页有视频分辨率单价表、官方价与站内价对比、按清晰度和时长的试算器、失败不扣费说明、DeepSeek 峰谷提示和图片用量说明。候选 `/pricing` 的动态价目能力较完整，首页未见上述视频专属交互，需确认是否属于必须保持的用户体验。

因此建议把“字段补齐、key 行为统一、返利策略定稿、价卡校准、usage 兼容层和首页视频价卡”作为上线前阻塞项。OAuth 仍可以按用户要求暂缓，但不能将上述缺口归因于 OAuth。

## 2. 证据范围

- 候选 [New API](https://github.com/QuantumNous/new-api) 分支位于 [`C:/srv/realyu-newapi-rebased-20261218`](C:/srv/realyu-newapi-rebased-20261218)，检查范围包括 `model/user.go`、`model/token.go`、`middleware/auth.go` 和 `web/src/features/*`。
- [候选迁移脚本](C:/srv/realyu-newapi-rebased-20261218/lab/migrate_sub2api_db.py)。
- [候选迁移计划](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MIGRATION-PLAN.md)、[能力 LUT](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-CAPABILITY-LUT.md)、[套餐文档](C:/srv/realyu-newapi-rebased-20261218/docs/realyu-team-purchase.md)、[返利文档](C:/srv/realyu-newapi-rebased-20261218/docs/realyu-affiliate.md)、[站点价卡文档](C:/srv/realyu-newapi-rebased-20261218/docs/realyu-pricing-sites.md)。
- [旧 Sub2API 代码](C:/srv/realyu-video-detox-20261209/repo)，重点是 `backend/ent/schema/user.go`、`backend/internal/handler/dto/types.go`、旧首页、usage 和 affiliate 页面。

候选分支当前没有可供本调研复核的生产迁移数据库快照。`lab/results` 下已有的若干 JSON 是早期小样本或旧 rc 版本，不能替代最终 rehearsal。

## 3. 字段映射矩阵

### 3.1 用户身份和站点

| 旧 Sub2API 字段/语义 | 候选 [New API](https://github.com/QuantumNous/new-api) 目标 | 状态 | 结论 |
|---|---|---|---|
| `users.id` | `users.id` | 已映射 | 迁移脚本保留 ID。需要在完整 rehearsal 检查冲突和外键。 |
| `users.email` | `users.email` | 已映射 | 需要验证大小写、空值和重复账号登录。 |
| 旧登录名/legacy identity | `users.username` | 已映射 | 脚本优先 `realyu_legacy_identities.login_name`，再回退旧 username、email local-part 或 `user_<uid>`。 |
| 旧 `username`、`display_name` | `users.display_name` | 部分映射 | 脚本保留/生成 `display_name`。候选有 `display_name`，但没有独立 `nickname` 字段。需要确认“昵称”就是 display name，还是需要新列。 |
| `registration_site` | 无 | **缺口** | 旧实体和 Admin DTO 有该字段。候选 `model.User`、管理用户类型、接口和迁移 insert 均没有该列。不能做站点筛选、归属审计或按注册站点恢复首页/价卡。 |
| `pricing_site` | `users.group` | 降级映射 | 脚本按 `main`/`iplk` 和 group ID 映射到 `default`、`iplk`、`core`、`picture` 等 canonical group，但不保留原始站点字段，也没有登录后不可变站点语义。 |
| 旧 `notes` | `users.remark` | 已映射 | 长度和后台编辑语义需要回归。 |
| OAuth 绑定、TOTP、sidebar、billing preference | 候选对应字段/setting | 部分映射 | OAuth 能力按要求暂缓。其余设置需逐列核对 JSON 格式和用户可见效果。 |

**直接证据**

- 候选 `model/user.go` 只有 `Username`、`DisplayName`、`Group`、affiliate 字段和 `Remark`，没有 `RegistrationSite` 或 `PricingSite`。
- `migrate_sub2api_db.py` 在用户构造阶段读取 `pricing_site` 选择 group，但不读取 `registration_site`，最终 users insert 列表也没有该列。
- 旧 `backend/ent/schema/user.go` 和 `dto/types.go` 明确定义 `registration_site` 与 `pricing_site`，AdminUser DTO 也暴露了站点字段。

### 3.2 邀请人、返利和钱包

| 旧字段/行为 | 候选目标 | 状态 | 结论 |
|---|---|---|---|
| `user_affiliates.aff_code` | `users.aff_code` | 已映射 | 脚本保留显式 code，冲突时生成 fallback。 |
| `aff_count` | `users.aff_count` | 已映射 | 只保留累计数量。 |
| 可转余额/历史余额 | `aff_quota`、`aff_history` | 已映射 | 候选 wallet card 可以转入余额。单位换算需要核对。 |
| `inviter_id` | `users.inviter_id` | 已映射但有例外 | 迁移脚本把指向 synthetic native team UID 的 inviter 清零，需保留原始归因备份并报告被清零行数。 |
| `aff_frozen_quota`、`aff_rebate_rate_percent` | 无 | **缺口** | 候选 User 没有等价字段。 |
| 每单返利 claim/accrual/transfer ledger | 无 `user_affiliates`/rebate ledger | **缺口** | 迁移脚本只读 affiliate summary，不迁移历史订单归因和审计流水。 |
| 20% CNY 返利 | 通用 quota invite bonus | **语义不一致** | 旧规则按供应商已确认 `pay_amount` 计算，充值、套餐、续费/升级有不同条件，并可显示 CNY。候选逻辑是 `QuotaForInviter`/`QuotaForInvitee` 的通用额度奖励，不能证明等价。 |
| 邀请历史、返利记录、转账记录、管理员改返利率 | 只有 `/api/user/aff` 和 `/api/user/aff_transfer` | **缺口** | 候选前端只有基础 Referral Program 卡，没有旧 AffiliateView 的历史表、订单表和 admin affiliate 工作台。 |

旧文档 [realyu-affiliate.md](C:/srv/realyu-video-detox-20261209/repo/docs/realyu-affiliate.md) 描述了 20% CNY 返利、provider-validated pay amount、单事务 ledger 和客户/管理员页面。当前候选只能复现邀请码、累计数和余额转移，不能复现完整返利产品。

### 3.3 API Key、hybrid key 和团队范围

| 旧字段/行为 | 候选目标 | 状态 | 结论 |
|---|---|---|---|
| old `api_keys.id/key/name/status` | `tokens.id/key/name/status` | 已映射 | 脚本保留 token ID 和 key 内容格式，写入时去除前导 `sk-` 的行为需要按现网客户端做兼容测试。 |
| 旧分组、额度、过期、模型限制、IP allowlist | token 对应字段 | 已映射 | 需要分别验证个人 key、团队 owner key 和成员 key 的扣款归属。 |
| `RealYuScope.Kind` | 无 target column/UI | **缺口** | 旧 presentation 明确区分 personal/team。候选只存底层 `workspace_user_id`，keys 页面类型没有 `RealYuScope`、team name 或 `CanConfigure`。 |
| `RealYuScope.TeamID/TeamName` | `workspace_user_id`、team tables | 部分映射 | 关系可能存在，但用户看不到同等 scope，且迁移后无法仅凭 token API 还原旧展示。 |
| 一把 hybrid key 调用 Claude/GPT/Gemini/图片/视频 | native endpoint + token group | 待实测 | 候选定价/endpoint 模型能力覆盖面较广，但必须以同一 token 做五类真实请求和结算验收。 |
| 团队成员 key 调用视频/任务 | middleware | **冲突** | `middleware/auth.go` 对非 owner `workspace_user_id` 拒绝 `/v1/videos`、`/v1/tasks/`、MJ 和 GET response，并返回“team API key supports GPT Responses and Images”。候选视频文档写“personal or team API key”，两处必须统一。 |
| team member budget、seat 和周限额 | workspace team fields | 部分实现 | 计划和 UI 已有 seat/weekly allowance 设计，仍需要并发、超额、退款和 owner/member 扣款实测。 |

因此不能只验证 token 能生成。至少要验证 token scope 显示、统一模型列表、个人/团队扣款 owner、视频权限、失败退款和日志归属。

### 3.4 套餐、充值订单和价卡

| 旧实体/行为 | 候选目标 | 状态 | 结论 |
|---|---|---|---|
| `subscription_plans` 基本字段 | [New API](https://github.com/QuantumNous/new-api) subscription plans | 已映射 | 脚本保留 title、price、currency、duration、funding scope、seat limit、额度等，并创建 disabled admin grant。 |
| `payment_orders` 充值 | `top_ups` | 已映射 | status、amount、bonus、订单时间需核对单位和幂等。 |
| `payment_orders` 套餐 | `subscription_orders` | 已映射 | status 映射为 success/expired/pending。需要回归续期、升级、退款和团队购买。 |
| 六档团队/个人卡 | [New API](https://github.com/QuantumNous/new-api) plans | **权威未定** | 旧 `realyu-team-purchase.md` 记录 ¥98/198/398/698/1398/2598，迁移计划另记 ¥99/199/399/899/1799/2599。上线前必须指定一份生产权威并以源库导出校验。 |
| Claude/GPT/Gemini/DeepSeek 折扣 | group ratio/model pricing | **未闭环** | 用户目标是 Claude 2.4 折、GPT 1.25 折、Gemini 1/6 折、DeepSeek 8 折，视频约 5–8 折。候选前端会从 `/api/pricing` 动态计算折扣和 token/task 单价，但没有本次目标价卡的数据库验收证据。 |
| 图片按文本/参考图/输出/缓存计价 | billing expression | 能力存在，需验收 | 候选 pricing 类型和详情页支持 image/cache/task expression。需要真实请求核对每个 usage fact、四舍五入和失败不扣费。 |
| 视频按秒/清晰度/时长计价 | billing expression/task plugin | 能力存在，首页体验有差异 | 候选支持 `second`、`resolution` 等 usage schema。旧首页的 per-resolution 卡片和试算器没有在候选首页等价落地。 |

### 3.5 使用记录、账单和审计

候选 `/usage` 路由会重定向到 `/usage-logs/common`，使用 `/api/log` 和 `/api/log/self`。`UsageLog` 具备 `username`、`token_name`、`model_name`、`quota`、token 数、stream、channel、group、request_id、upstream_request_id` 等字段。`other` 结构还支持缓存 token、模型/组倍率、图片/音频、任务、上游模型、billing source、funding source、订阅扣款等。

这部分足以作为通用日志内核，但与旧 RealYu usage 仍是“字段可承载、页面/查询语义未对齐”。旧页面和 API 还提供以下能力，候选没有看到同名等价项。

- `scope` 的 personal/team/legacy_unknown 过滤，team ID 和 actor user/nickname 展示。
- `registration_site`、平台管理员按站点筛选。
- native/legacy/unknown 统计、cache read/cache creation coverage、视频 overview、趋势和按模型聚合接口。
- 上游账号/channel、原始请求体大小、首 token、流状态、请求类型、模型映射/返回模型诊断等可直接筛选或展示。

候选日志详情能显示部分上述信息，前提是后端写入 `other`。迁移脚本目前主要迁移 `used_quota` 和 `request_count` 聚合，不会自动创造旧逐请求日志字段。需要先确认历史日志保留范围，再决定兼容旧接口或做报表映射。

## 4. 页面和公开体验矩阵

| 旧用户链路 | 候选页面/接口 | 判定 |
|---|---|---|
| 首页模型品牌、模型卡、折扣和 token 价格 | `/` 的 `features/home/components/home-models.tsx`，动态读取 pricing | 基础已落地。候选有 general/media/other、品牌 pills、token/task 起价。实际模型集合和目标折扣待数据库核验。 |
| 首页视频分辨率价卡、官方/站内价格对比、秒数试算器 | 候选首页未见同等组件 | **缺口或体验差异**。候选 `/pricing` 能展示动态计价详情，不能证明首页保持旧视频体验。 |
| 完整模型价目表、搜索、品牌/模态筛选 | `/pricing`、`/pricing/:modelId` | 基础已落地。需核对 public model allowlist、host/site 分组和登录前后结果。 |
| 注册时记录站点 | 候选注册流程没有 `registration_site` 字段 | **缺口**。应在 HTTP Host 到用户字段的映射、后台筛选、导出和迁移中闭环。 |
| 昵称、邀请码、邀请人 | 候选 profile/user 有 `display_name`、aff code、inviter id | 部分已落地。缺独立 nickname 语义、邀请历史和管理员返利视图。 |
| 个人钱包、充值、套餐、订单 | `features/wallet`、`subscriptions`，purchase/orders 入口合并到 wallet | 基础已落地。需用旧订单逐笔核对状态、金额、bonus、币种、退款和重复回调。 |
| affiliate dashboard | wallet `affiliate-rewards-card` 只有 pending/earned/invites/link/transfer | **缺口**，除非产品明确降级返利体验。 |
| 使用记录和模型/团队/站点分析 | `usage-logs` common/drawing/task | 通用日志已落地，RealYu 专用筛选和聚合缺口待定。 |
| 视频文档、视频统一 API key | `docs/video-docs-guide.tsx` 和 `/v1/videos` | 文档已落地，但 team member middleware 规则冲突，必须先修正行为或文案。 |
| 管理员用户维护 | [New API](https://github.com/QuantumNous/new-api) users admin | 可复用。当前 schema/API 没有 registration_site、pricing_site、返利率、邀请记录等自定义字段，不能直接替代旧后台。 |

## 5. 上线前验收用例

以下用例建议作为阻塞性 smoke suite。每个用例都应保存请求模型、key scope、用户/团队、扣款前后余额、日志 ID 和返回状态，报告不得写入明文 key。

### A. 数据与身份

1. 建立包含不同 `registration_site`、`pricing_site`、昵称/显示名、邀请码、有效 inviter、已删除用户和 synthetic team 归因的 fixture，执行迁移后逐列比对。`registration_site` 预期不能静默丢失，若目标策略是暂不保留必须明确记录。
2. 使用旧登录名、email、display name 查询后台，确认唯一用户、大小写和删除状态行为。
3. 从两个站点注册新用户，确认 `registration_site` 写入、站点价卡和默认 group 不串站。登录后不可通过普通 profile 更新改变站点归属。

### B. Hybrid key 与模型路由

1. 同一个人 key 依次调用 Claude、GPT、Gemini、图片和视频端点，验证返回格式、模型列表、余额扣除、usage log 和失败退款。
2. 团队 owner key 与成员 key 分别重复上例。确认 billing owner、actor、team weekly allowance、seat limit 和日志 scope。
3. 若产品承诺成员可用视频，成员 key 必须通过 `/v1/videos`，并在文档示例中成功。若产品不承诺，必须修改公开文档和前端提示，不得留下“team key 可用”的错误声明。
4. 模型限制、IP allowlist、过期 token、key 禁用、跨组重试在五类 endpoint 上保持旧行为。

### C. 价卡与计费

1. 用权威套餐快照校验六档个人/团队卡的价格、额度、时长、seat、weekly cap、币种和公开显示。
2. 对 Claude、GPT、Gemini、DeepSeek 各选一个短上下文和缓存样本，按用户目标倍率比对输入、输出、缓存读写和最终扣款。
3. 对至少两个图片模型验证文本输入、参考图输入、图像输出、缓存和失败请求。对至少两个视频模型验证清晰度、秒数、失败、轮询和下载是否收费。
4. 同一订单重复 webhook、回滚、过期和升级，确认钱包、subscription、top-up、返利 ledger 都幂等。

### D. 邀请返利

1. 新用户携带邀请码注册，重复登录和更换邀请码，检查 inviter 不可被覆盖的旧规则。
2. 对充值、直接购买套餐、续费/升级、wallet/redeem/admin credit 各跑一单，按最终政策核对是否返利、返利金额、冻结/可用状态和转账。
3. 迁移历史返利 ledger，核对累计、待结算、可转余额、订单归因和管理员审计。若不迁移，须明确展示“历史返利不可追溯”的产品决策。

### E. Usage 和公开目录

1. 在个人、团队 owner、团队 member、管理员视角查看同一请求，验证 scope、actor/nickname、team、model、token、cache、cost、upstream model、duration 和 request ID。
2. 验证时间、模型、token、group、channel、request ID/upstream request ID、站点和团队筛选，导出结果与数据库日志一致。
3. 未登录首页和 `/pricing` 只展示公开 allowlist。不同 pricing site 的公开价卡必须与用户实际计费 group 一致。
4. 普通用户、异常返回、流式事件、任务状态、媒体下载、账单和公开文档均不得泄漏内部供应商名、账号标识或路由密钥。

## 6. 需要产品确认的问题

1. `registration_site` 是否必须长期保留为不可变字段。站点是否只有 `main` 与 `iplk`，还是还包括图片/视频注册入口。该字段是否用于登录后的价卡、模型目录和后台筛选。
2. “昵称”是否等同于候选 `display_name`。如果要同时保留登录名和昵称，是否新增独立 `nickname` 列及修改规则。
3. 20% CNY 返利是否在迁移后继续有效。是否需要迁移旧 `user_affiliates` 明细、订单 ledger、冻结状态和管理员调整记录。
4. 团队成员是否必须使用同一 hybrid key 调用图片和视频。若是，当前 middleware 的成员限制属于 P0 修复。若不是，应修改文档、首页和 key 管理页的措辞。
5. 六档套餐以 ¥98/198/398/698/1398/2598 还是另一组历史卡为生产权威。套餐额度、28 天时长、seat 数和周限额是否全部保持。
6. 用户目标折扣如何落到每个模型和计费维度。请提供 Claude/GPT/Gemini/DeepSeek/图片/视频的最终输入、输出、缓存、分辨率、时长和峰谷价卡。
7. 旧 usage 明细保留多久。是否要求继续提供 registration site、scope、actor、上游路由、视频 overview 和 legacy/native coverage 查询。
8. 首页是否必须保持旧视频专属价卡、清晰度对比和时长试算器。如果必须，候选首页需要补齐，不能仅以 `/pricing` 替代。

## 7. 调研限制与风险

- 本调研只检查静态代码、迁移脚本和历史文档，没有使用生产账号、管理令牌或明文凭据。
- 候选分支中的 `lab/results` 有早期 rc 版本和小样本结果，尚不足以证明最终 schema、价卡和路由在完整数据上正确。
- 候选 [New API](https://github.com/QuantumNous/new-api) 的通用动态计价实现较完整，文中将“能力存在”和“旧价卡/旧页面已完全等价”分开判断。实际上线仍需按上述 smoke suite 做 API 级和浏览器级验收。
