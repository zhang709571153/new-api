> **重验证说明（2026-12-19）** 文档中早期“3310 仍未装载 DC9”段落是被纠正的历史记录。当前隔离目标已装载 DC9 主数据和供应商拓扑，3310 已指向该目标。现状以 [`REALYU-DC9-AUTHORITY-MANIFEST-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITY-MANIFEST-20261219.md)、[`REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md) 和本文后续“当前真实阻塞”章节为准。
# RealYu New API DC9 事实漂移审计

日期为 2026-12-19。本文以 DC9 上正在运行的 [Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL `realyu_production` 只读快照为唯一事实源，审查此前 [New API](https://github.com/QuantumNous/new-api) 迁移任务、报告和放行结论。报告不包含密码、Key、邮箱、供应商凭据或原始支付 payload。

## 结论

此前将本机 `preview.db` 的合成演练和旧 Windows SQLite 发布库混入主线验收口径，造成了真实数据迁移状态的偏差。当前 3310 预览仍不能代表 DC9 用户数据。此前代码级结论和合成测试结果可以保留为代码证据，不能继续当作生产数据证据。

本次已完成了一个隔离目标的真实 DC9 用户资产导入、供应商拓扑应用和对账。它证明用户、Key、团队、订单、返利、站点字段以及 105 个候选渠道可以从当前冻结输入落入空的 New API SQLite 目标。真实上游、真实扣款、支付和长媒体任务仍未验收，因此不能放行切换。

## 唯一数据源与快照

| 项目 | 事实 | 结论 |
| --- | --- | --- |
| DC9 源 | 远端 PostgreSQL `realyu_production` | 唯一生产数据源 |
| 全库快照 | [`realyu_production.dump`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump) | 只读导出，未写 DC9 |
| 适配器输入 | [`dc9-sub2api.snapshot.json`](C:/srv/realyu-dc9-snapshots/20261219T0745Z/dc9-sub2api.snapshot.json) | 用于隔离 ETL，不能替代冻结窗口的单事务快照 |
| 隔离目标 | [`dc9-preview.db`](C:/srv/realyu-dc9-preview-1219/dc9-preview.db) | 已初始化为空库并完成一次真实源导入 |
| 3310 预览 | [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) | 已切换为 DC9 隔离目标，供登录、模型列表和只读回读；仍不能作为真实扣款或公网放行证据 |

适配器 JSON 的逐表查询与完整 pg_dump 不在同一个 PostgreSQL 事务。正式割接必须从同一冻结窗口生成单事务快照，或者从 pg_dump 恢复后再导出适配 JSON。当前 JSON 只用于发现缺口和隔离回放，不能作为最终切换凭据。

## DC9 真实清单与隔离对账

| 领域 | DC9 快照 | 隔离目标 | 当前状态 |
| --- | ---: | ---: | --- |
| 用户 | 500 行 | 493 行 | 7 行是带 `!workspace-team:` 或明确 team identity 的技术分账主体，映射到团队 owner 后不作为可登录用户。映射已写入迁移审计 |
| API Key | 667 | 667 | Key ID、活动 Key 原串、状态和归属已对账 |
| 团队 | 7 | 7 | 团队 owner 和团队关系已落入目标 |
| 团队成员 | 61 | 46 | 15 行是 removed 成员，当前目标保留 active/disabled 成员 |
| registration_site | 现存非空入口覆盖 main、iplk 和镜像入口 | 逐用户相等 | 已通过隔离目标回读 |
| pricing_site | main、iplk | 逐用户相等 | 已通过隔离目标回读 |
| 返利用户 | 259 | 目标字段已对账 | `aff_quota`、`aff_frozen_quota`、`aff_history` 和返利率已逐用户核对 |
| 返利账本 | 82 | 82 | ID、订单归因、交易号、金额、冻结时间、operation ID 和余额快照相等 |
| 支付订单 | 127 | 112 top-ups + 15 subscription orders | 计数和字段对账通过，真实支付回调尚未跑 |
| 兑换码 | 363 | 363 | 已对账 |
| 套餐 | 39 源套餐 + 1 管理员内部计划 | 40 | 个人六档和独立团队计划均保留，团队旧价不能被个人六档预检误判 |
| 平台额度 | 0 | 0 | 以当前快照为准，冻结时需要再次双读并与快照计数相等 |
| frozen_balance | 合计 0 | 0 | 当前没有冻结余额历史 |
| 图片批处理 | jobs/items/events 均 0 | 0 | 当前没有历史批处理记录 |
| 公告 | 8 | 仅 active 公告进入 options | 521 条已读状态没有等价目标表，仍是历史视图缺口 |
| 使用日志 | 约 350,000 行 | 未导入 | 不能宣称历史 usage、成本和管理员明细全量迁净 |
| usage attribution | 约 144,000 行 | 未导入 | 团队归因历史仍需归档或兼容 API |
| 插件安装记录 | 0 | 未导入 | 当前没有安装记录，不代表插件已经真实验收 |

隔离目标的 ETL 回读结果为 `all_passed=true`。用户数 493、Token 667、团队 7、有效成员 46、返利账本 82、充值订单 112、订阅订单 15、兑换码 363。registration_site、pricing_site、用户兼容字段、允许分组、订阅、团队限额、订单、返利用户余额和返利账本均逐项通过。钱包金额由于目标 quota 使用整数单位，残余误差为约 `0.00001166 USD`，低于当前 `0.0001 USD` 阈值，需要在生产数据库精度策略中保留记录。

## 事实漂移逐项复核

| 任务或报告 | 原证据与原结论 | DC9 事实 | 是否失真 | 正确状态与重做边界 |
| --- | --- | --- | --- | --- |
| synthetic 数据库演练 | [`current-db-rehearsal-rerun.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-rerun.json) 显示 3 用户、4 Key、1 团队并通过 reconcile | DC9 有 500 用户、667 Key、7 团队 | 是，数据规模与身份不代表生产 | 保留为 ETL 逻辑测试。必须以 DC9 快照导入报告作为数据证据 |
| 3310 五类后端冒烟 | [`current-backend-five-capability-smoke.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-backend-five-capability-smoke.json) 明确 `synthetic_preview=true` | 3310 仍未装载 DC9 数据 | 是，不能代表普通或团队真实用户 | 迁移真实目标并接入渠道后，重跑普通、owner、member 的文本、图片、视频、任务、音频和账单矩阵 |
| 旧 Windows SQLite 发布库 | 本机发布目录有 65 用户、111 Token | DC9 是远端 PostgreSQL，500 用户、667 Key | 是，旧 SQLite 只能做历史参考 | 所有源库清单和对账改用 DC9 pg_dump |
| 用户与 Key ETL | 早期报告使用 492/499 用户和 666 Key 的旧样本 | 最新 DC9 快照为 493 个可登录用户和 667 Key，另外 7 个技术主体有明确 team 映射；重复用户名形成 690 条兼容别名 | 是，旧数字过时且忽略了登录别名 | 当前隔离 ETL 已改为 493/667，并已逐条对账 alias。正式割接需冻结时重跑 |
| registration_site、pricing_site | 代码和 synthetic 回读已通过 | DC9 真实字段已导出并在隔离目标逐用户相等 | 旧报告证据不足，当前隔离结果已补证 | 保留为已完成的隔离回读。生产切换前做同一快照哈希的目标回读 |
| 返利 ledger | synthetic 1 条账本通过 | DC9 有 82 条，41 accrue + 41 transfer，冻结期配置为 0 小时 | 旧报告不足 | 当前隔离目标 82 条已对账。真实支付回调、重复回调和线上余额仍是 P0 |
| 订单与余额 | synthetic 订单和钱包通过 | DC9 有 127 订单，余额与 quota 转换存在约 1.17e-5 USD 量化误差 | 旧报告不足 | 真实订单逐笔回读，锁定 quota 精度和回滚策略 |
| 供应商桥接 | 只完成代码、测试或 DC9 topology dry-run | DC9 114 个非删除账号已转换并 apply 为 105 个渠道，67 启用、38 待命；普通、owner、member Key 的 `/v1/models` 均返回 73 个模型 | 原结论失真，已纠正 | 仍需真实模型、倍率、失败退款和供应商脱敏闭环 |
| 视频桥统一 | 原生插件和兼容桥代码存在 | DC9 实际视频账号和 7 个内部媒体容器尚未形成真实长任务证据 | 代码结论被过度外推 | 真实长任务、取消、重试、重启恢复、工件权限和账单通过后才可停用旧桥 |
| 图片插件 | 原生 Images 路由、插件和单元测试通过 | DC9 当前 batch image 历史为空，真实生图、失败退款和普通/团队 Key 仍未执行 | 代码完成不等于生产完成 | 使用 DC9 渠道做一成功一失败、一普通一 owner 一 member 的账单冒烟 |
| Type 59 OAuth | 停用守卫和测试通过 | 当前 DC9 快照 `platform=antigravity` 为 0，Type 59 为 0；另有 3 个 `openai/oauth` Type 57 账号，均转换为 disabled，未进入公开模型 | 原报告把可能的 OAuth 场景写成了当前源事实 | 保留 Type 59 强制停用规则，并同时守住 Type 57 OAuth disabled guard |
| 历史公告 | ETL 把 active 内容写入 `console_setting.announcements` | DC9 有 8 条公告和 521 条已读记录，正文、targeting、时间和已读状态没有完整等价表 | 是，不能宣称公告全量迁移 | 先保存完整公告扩展数据和已读关系，再复用原生 UI |
| 平台额度 | 合成 fixture 曾有 1 条并通过字段对账，旧文档列为 P0 | 当前 DC9 冻结输入为 0 条，runtime 仍未实现 | 旧样本不能代表 DC9，P0 级别需按冻结计数决定 | 当前可降为 P1。冻结时若出现非空行立即升为 P0，保留旧内核承接或完成 runtime |
| frozen_balance 与图片批处理 | synthetic fixture 曾有冻结余额 | DC9 `frozen_balance` 合计 0，batch jobs/items/events 均 0 | 是，synthetic 不能作为现网阻塞量 | 当前数据可降为 P2。继续开放批处理前仍需 hold、capture、release |
| 账号并发、等待队列、冷却、倍率 | 代码层讨论和合成测试 | DC9 账号池有 149 个账号，存在不可调度账号、限流/临时不可调度字段和 3 个非 1.0 `rate_multiplier` 账号，且倍率已影响历史使用 | 不能用 Channel priority/weight 替代 | 账号池调度和 rate_multiplier 是 P0。必须在真实 provider smoke 与账单中验收 |
| ZPay 微信支付 | 配置、查单、回调幂等代码测试通过 | DC9 当前已完成微信订单，但本轮没有真实小额查单、金额绑定、重复回调 | 代码结论被过度外推 | 用户完成支付后再做隔离小额订单，不写真实生产订单 |
| 原生插件全量 | 插件目录和静态矩阵齐全 | DC9 没有插件安装记录，且没有真实渠道绑定和任务 E2E | 是，目录不等于上线 | 按公开模型唯一绑定、真实任务、结算、工件权限和供应商脱敏逐插件验收 |

## 登录兼容补充

源用户名重复已通过 `legacy_login_aliases` 保留 690 条 `(alias,user_id)` 关系，登录按密码择一，歧义时拒绝登录。旧浏览器 cookie 依赖源 session secret，不能直接迁入 New API，密码和 API Key 保持连续，网页首次访问可能需要重新登录。公开注册、邮箱验证、入口地址、最低充值和微信支付可见性已写入目标 options，订阅、模型广场和插件管理仍需运行时 gate。

## 当前真实阻塞

### P0

1. 将 DC9 供应商拓扑 apply 到同一隔离目标。该项已经完成，目标从空库开始，3310 已切换到该目标。
2. 对 493 个可登录用户、667 个 Key、7 个团队和技术分账主体映射做冻结快照回读。原始 technical principal 只作为分账关系，不允许登录。
3. 完成模型倍率数据库、账号 `rate_multiplier`、渠道优先级和真实账单对账。账号倍率不能被 group ratio 覆盖。
4. 用真实普通 Key、团队 owner Key、团队 member Key 完成文本、图片、视频、任务、音频五类请求。每类记录 usage、预扣、最终扣款、失败退款和 Key scope。
5. 完成媒体长任务、取消、重试、重启恢复、工件权限、成员跨 scope 404 和公网供应商脱敏。
6. 完成 [RealYu API](https://api.realyu.fun) 现网与候选的逐笔账单对照。没有现网实单只能标记 `NOT_RUN`。
7. 迁移或建立只读兼容访问路径，覆盖历史 usage、usage attribution、公告已读和管理员历史视图。若决定冷存档，必须记录查询边界并取得上线口径确认。
8. 完成真实 [ZPay](https://zpayz.cn) 小额微信支付、查单、金额绑定、订单状态和重复回调验收。用户支付动作前不执行真实扣款。

### P1

1. 当前 DC9 平台额度为空，冻结窗口双读一致后可保持 P1。重新出现非空记录时升级为 P0。
2. 历史公告正文和已读状态需要扩展表或兼容 API，不能只保留截断的 active options。
3. 旧异步图片别名、批量图片 ZIP、Codex 图片状态头、Files、Batches、Fine-tunes 和 Images variations 按真实调用日志决定是否升为 P0。

### P2

1. OAuth 按用户决定继续停用。
2. frozen_balance 和批量图片 hold/capture/release 在当前 DC9 快照为空时可延后，但继续开放新批量能力前必须补齐。

## 重新对齐后的主线任务顺序

1. 在冻结窗口重新生成单事务 pg_dump，保存源哈希、表计数、关键字段摘要和 provider 拓扑哈希。
2. 以空的 New API 目标初始化 schema，执行真实用户资产 ETL，输出 technical principal 到 team owner 映射，完成逐列 reconcile。
3. 在同一目标执行 DC9 provider topology apply，验证 105 个候选渠道、Type 59 停用、Type 57 OAuth disabled 和公开模型唯一绑定。该项已经完成静态与模型列表检查。
4. 迁移或挂接历史 usage、公告已读和管理员历史数据，并把未迁移表列入切换前签字清单。
5. 部署隔离服务，先做原账号登录、原 Key 模型列表和团队页面回读，再做五类真实请求与账单。
6. 完成长媒体任务、支付和公网脱敏验收。所有真实供应商与支付测试保留脱敏审计记录。
7. 冻结快照切换。冻结后的 Sub2API 增量只允许通过高水位批次导入，不得直接手工覆盖目标表。

## 放行结论

当前结论为 **BLOCKED**。事实漂移已经被定位并修正到隔离 ETL 与 3310 运行时，但不能把它称为生产切换完成。OAuth 暂不启用不构成阻塞，历史 usage/幂等/公告已读、账号级倍率与调度、真实 Key 五类请求、媒体长任务、真实支付和切换前冻结回读仍需完成。
