# [RealYu API](https://api.realyu.fun) 原生 [New API](https://github.com/QuantumNous/new-api) 路径边界复核

复核日期为 2026-12-19。目标是回答一个核心问题。既然当前内核采用 [New API](https://github.com/QuantumNous/new-api)，上游又主要是 [New API](https://github.com/QuantumNous/new-api) 网关，为什么还会出现大量迁移缺口，以及视频是否可以完全改成原生透传。

## 结论

方向正确，但“原生能力存在”与“DC9 用户语义已经等价”是两件事。

当前代码已经把视频请求放进 [New API](https://github.com/QuantumNous/new-api) 原生任务宿主。宿主负责认证、渠道选择、任务持久化、轮询、重试、终态结算、工件 capability 和成员范围检查。旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 视频桥没有作为正常请求主路径运行。

当前仍保留的 `realyu-video` 不是第二套视频引擎。它是一个遵守 Task Plugin API v1 的薄兼容插件，负责 RealYu 对外模型别名、渠道级模型映射、分辨率和时长字段归一化、状态转换以及上游工件请求描述。真正的网络请求、任务生命周期、权限和结算仍由 [New API](https://github.com/QuantumNous/new-api) 宿主完成。

完全删除这个插件并直接逐字节透传，目前不能安全进行。DC9 隔离库有 48 个 Type 60 [New API](https://github.com/QuantumNous/new-api) 渠道，其中 32 个保留渠道级 `model_mapping`，16 个没有映射。只要上游公开模型名、内部模型名、分辨率字段、时长类型、状态枚举或工件路径有一项不一致，纯透传就会出现错误路由、错误计费或无法下载。只有完成模型级真实 E2E 后，才能把满足同一契约的渠道迁到通用透传插件，逐步退出 `realyu-video`。

## 已确认的原生边界

| 能力 | [New API](https://github.com/QuantumNous/new-api) 已负责 | 仍需要 RealYu 业务层或迁移层 |
| --- | --- | --- |
| 文本、Responses、图片、视频请求 | Token 鉴权、渠道选择、协议适配、失败重试和错误封装 | DC9 公开模型集合、模型倍率、旧别名和站点展示 |
| 视频任务 | 任务记录、后台轮询、任务状态、重启后的继续查询、终态结算 | 旧模型到上游模型的映射、供应商特殊字段和现网价格事实 |
| 媒体工件 | `listArtifacts`、宿主 capability URL、权限检查、Range/HEAD 和下载代理 | 源任务是否真的返回可下载工件，以及上游工件路径是否符合协议 |
| 成员权限 | Token、workspace scope、任务 owner 和工件访问边界 | DC9 owner/member 的资金归属、团队分账和历史成员关系 |
| 计费主链路 | 预扣、完成结算、失败退款、重试重新定价和插件 usage facts | DC9 的倍率政策、冻结余额、订单归因、返利账本和历史账单回读 |
| 支付 | 原生支付网关、订单状态和回调框架 | DC9 的 [ZPay](https://zpayz.cn) 商户配置、金额绑定、历史订单迁移和真实回调验收 |
| 管理后台 | 原生渠道、用户、订阅、订单和系统设置页面 | DC9 注册站点、昵称、邀请人、团队分账、历史公告和原站布局 |
| 运营统计 | 原生 logs、usage、任务和性能指标聚合 | DC9 历史 usage、视频聚合、来源站点和旧字段的回放接入 |

## 为什么仍然出现问题

### 1. 迁移数据不是插件能力

原生任务宿主不会自动知道 DC9 的用户登录名、`display_name`、注册站点、邀请人、旧 Key、团队成员资金、返利 ledger、订单归因、历史公告已读或旧 usage 成本字段。这些数据必须由冻结快照 ETL 迁移，并且要被运行时查询路径真正消费。只把字段放进兼容表，前端和统计接口仍然读取原生空表时，页面就会显示零值。这解释了工作台和运营概况的历史消耗缺失。

### 2. 上游是 [New API](https://github.com/QuantumNous/new-api) 不等于所有上游契约完全相同

Type 60 只说明渠道按 [New API](https://github.com/QuantumNous/new-api) 方式接入。不同上游实例仍可能绑定不同官方插件、模型别名和计费表达式。DC9 目前有 32 个 Type 60 渠道带模型映射。映射为空的渠道才接近直接透传，映射非空的渠道至少需要在请求前转换模型名，并在完成后把用量事实统一成宿主账单表达式。

### 3. 视频原生路径已经存在，但静态激活不是运行时通过

`realyu-video` 已作为原生 Task Plugin v1.4.0 激活。它声明 `openai_video` 和 `openai_responses`，宿主注册 `/v1/videos`、任务查询和工件内容路由。当前实测仍有两类运行时缺口。一个上游模型返回 `invalid_request`，一个已完成任务的工件读取返回 502。它们说明上游字段或工件契约尚未形成真实闭环，不能用插件已激活替代长任务验收。

### 4. 旧报告把代码接入和数据等价混成了一个状态

此前多份报告把“路由存在”“插件激活”“快照字段已写入”描述成“能力完成”。这造成了过度乐观判断。应把状态拆成代码路径、冻结数据、运行时读路径、真实请求和真实账单五层。任何一层缺失都只能记为部分接入。

### 5. 前端和支付问题有一部分来自迁移兼容层

钱包曾经加入过源站合规确认开关，这不是 [New API](https://github.com/QuantumNous/new-api) 原生门槛，已经移除。当前按钮是否可用只由原生支付网关配置决定。隔离库的 `PayAddress`、`EpayId` 和 `EpayKey` 为空，因此 `payment_ready=false` 属于原生 fail-closed 配置结果。前端布局已经恢复，真实 [ZPay](https://zpayz.cn) 订单仍需管理员配置商户信息后执行。

## 是否可以完全改为原生视频透传

可以作为最终形态，但必须满足四个不变量。

1. 下游公开模型名与上游 [New API](https://github.com/QuantumNous/new-api) 模型名完全一致。
2. `POST /v1/videos`、任务查询、取消或失败状态以及 `/content` 工件路径完全一致。
3. 上游返回的用量事实足以驱动当前倍率和分辨率、时长价格，不能依赖下游猜测。
4. 上游任务 ID、工件 URL 和错误体经过宿主白名单投影后不会泄露内部信息。

当前 32 个带映射的 Type 60 渠道还没有满足第一条，两个真实媒体失败样本也还没有满足第二条和第四条。因此本轮采取薄兼容插件加原生宿主的过渡形态是合理的。它不应继续扩展成第二套 worker、第二套任务表或第二套账单。能被官方 `alibaba`、`doubao`、`google`、`kling`、`sora`、`vidu` 等插件准确承接的模型，应在模型级验收后迁到官方插件。剩余公共别名才继续由 `realyu-video` 承接。

## 必须保留的非原生业务语义

以下内容不能因为使用 [New API](https://github.com/QuantumNous/new-api) 就删除。

- DC9 冻结快照的用户、Key、团队、订单、返利和公告数据。
- owner/member 的团队资金归属、成员只能读取自己提交任务的权限和历史成员归档。
- `registration_site`、`pricing_site`、昵称、登录名和邀请人字段。
- 邀请返利 ledger、冻结额度、订单归因和后台返利视图。
- DC9 模型倍率、视频按模型/分辨率/时长的价卡以及历史账单成本字段。
- [ZPay](https://zpayz.cn) 微信支付的本地订单金额绑定、查单、回调幂等和充值入账。
- 历史 usage 与运营统计的回读。历史数据不能只放在归档表而让工作台继续读取空的原生日志表。

## 当前上线阻塞不属于“缺少原生视频引擎”

当前阻塞集中在数据和证据层。

| 阻塞 | 性质 | 是否应继续造新视频桥 |
| --- | --- | --- |
| 隔离库被冒烟数据污染 | 回放与发布包问题 | 不应。重新做 authoritative replace 或可审计增量 |
| 真实 [ZPay](https://zpayz.cn) 未配置和未下单 | 支付配置与实单问题 | 不应。使用原生支付页面和回调 |
| 工件 502、Kling 参数错误 | 插件字段和上游契约问题 | 不应。修插件映射、上游配置和宿主工件路径 |
| 五类 Key 真实账单未逐笔对账 | 验收问题 | 不应。补矩阵和账单对账 |
| 历史 usage 未进入工作台读路径 | 数据读模型问题 | 不应。补 native log 或统一历史读模型 |
| 冻结额度和平台配额运行时未接入 | 业务语义问题 | 不应。接入计费会话和窗口逻辑，不改视频引擎 |
| 管理员团队、订单和价卡页面不一致 | 前端适配问题 | 不应。复用原生页面并补 DC9 字段 |

## 复核后的处理决定

1. 保持 [New API](https://github.com/QuantumNous/new-api) 原生 relay、task、artifact、billing 和权限宿主为唯一主路径。
2. 旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 视频桥和旧图片桥不恢复为默认路径，只作为回归样本或显式回滚材料。
3. `realyu-video` 暂时保留为薄兼容插件，不继续增加第二套任务、轮询、下载或扣费实现。
4. 按模型逐项把能由官方插件承接的渠道迁出 `realyu-video`。对 32 个带映射的 Type 60 渠道，先验证映射、状态、工件和实际账单，再决定是否上移映射到上游 [New API](https://github.com/QuantumNous/new-api)。
5. 在真实媒体和真实账单矩阵通过前，不宣布视频桥完全 obsolete，也不切换 DC9。
6. 当前发布判断仍为 BLOCKED。问题的主因是 DC9 数据读写和真实 E2E 证据不足，不能靠继续堆二次视频桥解决。

## 证据

- [`REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md)
- [`REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md)
- [`REALYU-DC9-RELEASE-BLOCKER-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-RELEASE-BLOCKER-REVIEW-20261219.md)
- [`dc9-bridge-smoke-20261219-latest.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-bridge-smoke-20261219-latest.json)
- [`plugins/tasks/realyu-video/plugin.js`](C:/srv/realyu-newapi-rebased-20261218/plugins/tasks/realyu-video/plugin.js)
- [`pluginkit/README.md`](C:/srv/realyu-newapi-rebased-20261218/pluginkit/README.md)
