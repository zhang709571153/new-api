# Realyu API 发布基线迁移验收

核对日期：2026-09-23。当前为隔离候选，不是生产发布。原站 `https://api.realyu.fun` 仍运行旧试点版本；候选预览为 `http://127.0.0.1:19301`。

## 基线与稳定性结论

候选直接从 QuantumNous/New API 官方 `v1.0.0-rc.40`（`0aec08fee811ec6136828fda790551b49e410301`）建立，分支 `codex/realyu-release-migration`。没有重放旧 fork 的品牌替换或整个前端框架，也没有引入未发布 main 的最后 7 个提交。官方名称、版权、许可与署名保留。

必须区分“已发布”和“官方推荐生产稳定”：

- [rc.27](https://github.com/QuantumNous/new-api/releases/tag/v1.0.0-rc.27) 引入实验性插件架构，明确不推荐生产使用。
- [rc.38](https://github.com/QuantumNous/new-api/releases/tag/v1.0.0-rc.38) 仍明确不推荐生产使用。
- [rc.40](https://github.com/QuantumNous/new-api/releases/tag/v1.0.0-rc.40) 是最新发布，GitHub `prerelease=false`，但没有明确宣布解除上述状态。不能把省略警告当作生产稳定保证。
- [rc.26](https://github.com/QuantumNous/new-api/releases/tag/v1.0.0-rc.26) 在插件架构之前，也没有明确“推荐生产稳定”的背书，并有额度字段迁移说明。
- 最新不含 RC 的标签 [v0.13.2](https://github.com/QuantumNous/new-api/releases/tag/v0.13.2) 发布于 2026-04-27，早于当前 fork 基线，退回它会增加适配与补丁负担。

因此本次先完成候选验证，生产基线策略等待用户选择。没有自动更新、生产数据库替换、账号回收或正式员工开户。

## 749 个提交的审查范围

共同祖先为 `dac55f0fdeb16bbbc2bdc472bda14e60431f3845`，核对的 main 为 `c76452d22412be45eb708f2618748f7aac46703d`。以下是按提交标题关键词分类的全量清单统计，不代表逐行审计了全部提交。

| 分类 | 至 rc.26 | 至 rc.40 | 至 main |
| --- | ---: | ---: | ---: |
| 安全认证 | 33 | 48 | 48 |
| 计费额度 | 85 | 130 | 133 |
| 图片音视频 | 15 | 26 | 26 |
| Codex | 5 | 5 | 5 |
| 数据库缓存 | 5 | 12 | 12 |
| 插件任务 | 5 | 28 | 29 |
| 协议渠道 | 131 | 184 | 185 |
| 前端 | 135 | 161 | 162 |
| 运维、文档、测试 | 54 | 63 | 64 |
| 其他 | 73 | 85 | 85 |
| 合计 | 541 | 742 | 749 |

已重点检查实际实现与依赖：

- `1751f43e`：SQLite WAL、busy timeout、BEGIN IMMEDIATE。
- `ccd535ef`：原子钱包/Key 预留和并发状态修复。每人并发限制不能替代原子余额检查。
- `9978ee1e`：原生免预扣门槛和输入预扣倍率。候选设置 `quota_setting.trust_quota_usd=0`，删除旧自定义环境变量逻辑，不改官方预扣算法。
- `e2bb05f7`、`55a6cd2a`：图片输出用量、图片载荷计数、Responses 缺终态 usage 的处理。
- `57746fc9`、`d6b5ce99`、`986d90ae`：Codex 渠道、HTTP 重试与服务退出相关改进。
- `45c3fbe8`、`2906e4f7`、`043ff99a`：会话和操作绑定的单次安全证明、旧 OAuth 绑定迁移验证、授权 scope 默认拒绝。
- `31d70fca`：认证重构及前端合并为 `web/src`。因此不能直接把旧 `web/default` 覆盖过去。

## 最小定制边界

1. 前端精简工作台、Codex 指引、团队页。复用新版组件和权限；原生高级概览保留为 `/dashboard/service`，七语言文案完整。
2. 团队页复用原生 User、Token、钱包和 Log；仅增加事务开户、只读聚合、`team.read/write` 权限和原生审计。没有另建团队账本或组织表。新成员只获得 API Key，不分发永久初始密码；现有账号不变。
3. 每个用户跨 Key 的单进程并发上限，覆盖普通请求、任务入口与每条 WebSocket `response.create`。既有图片用户豁免保持。
4. 保留 loopback 监听和 Codex `system → developer` 输入适配。
5. 保留 Images→Responses 薄桥和员工本地 MCP 图片工具。桥不持有上游 OAuth，转发员工自己的 Key；数量参数按网关上限校验。

旧自定义图片计费补丁、旧 SQLite 补丁和旧免预扣阈值补丁均没有重复带回；使用官方实现。

## 实际图片端到端验收

链路：隔离 Codex HOME → 个人 API Key 登录 → Realyu MCP → 候选 Images 接口 → 原生 Responses/Codex 渠道 → 当前账号的 `gpt-image-2` 图片工具。

生成主题：赛博朋克雨夜，小橘猫和白色比熊共同经营烧烤店。随后以生成文件为输入，将猫咪围裙改为绿色、比熊围裙改为橙色，保持场景。

- 两个 MCP 调用成功，生成 PNG 2,755,322 字节，编辑 PNG 2,549,097 字节；已视觉检查两只动物、烧烤场景和围裙编辑。
- 请求传入 high/1536x1024，实际上游返回两张均为 1672×941；未缩放或伪造指定尺寸。精确尺寸不是本次通过项。
- 两条图片消费记录均归属 `pilot_alice` 的同一 Key，各含一次 `image_generation` 工具收费，钱包扣减与累计消耗一致。
- 图片合计扣除 157,189 原始额度（0.314378 内部点）；包含 Codex 调度文本的总消耗为 209,344（0.418688 点）。内部点数不代表订阅池实际成本。
- 新版原生图片工具默认按 150 USD/1000 次配置量纲计价，再乘分组倍率；这与旧质量/尺寸计价不同。生产迁移前必须明确图片内部价格，不能假设金额不变。
- 自动化最初仅因模型成功标记中的同形 Unicode 字符判错。保留初始报告，改为验证实际 MCP 成功事件、编辑输入路径、PNG、账单和余额；没有为了通过标记检查重复生成图片。

证据：[最终图片报告](results/codex-image-verification.json)、[初始报告](results/codex-image-verification.initial.json)、[生成图片](results/cyberpunk-bbq-generation.png)、[编辑图片](results/cyberpunk-bbq-edit.png)。原始执行记录和凭据只存于忽略的 `.lab/`。

## 验证记录

- 旧生产 SQLite 在线备份升级：4 个用户、3 个 Key、1 个渠道、44 条历史日志，以及各用户余额/已用额度/调用次数原样保留；`quick_check=ok`。候选之后产生的测试用量仅写入副本。
- 管理员登录、越权访问、Key/日志隔离、空余额、停用用户、吊销 Key、模型限制、拒绝请求不扣费、倍率和三方账目核对共 26 项通过：[团队报告](results/team-verification.json)。
- 前端 53 项相关测试、类型检查、涉及文件 lint/格式检查、生产构建通过。浏览器实测桌面和 375px 宽度的工作台、团队表格及两个弹窗；页面宽度保持 375px，表格内部横向滚动：[页面报告](results/frontend-verification.json)。
- Codex/OpenAI relay 包完整测试、共享 Responses usage 回归通过；relaykit 可独立构建。
- 团队/并发/路由/权限/WebSocket 定向回归通过。三库完整服务迁移矩阵和整仓测试的最终结果另见 [数据库报告](results/database-matrix.json) 及本次交付说明，不能以构建成功替代数据库验证。
- 最终二进制 SHA256 `7bc9b15fe4109f04143ce8273c391b978a0661125772411f4d8589fc3636acda`：SQLite 3.50.4 / MySQL 8.4.11 / PostgreSQL 18.6 共 12/12 场景和 3/3 引擎团队测试通过。每个引擎包含 fresh 一次及三份独立官方发行版数据升级，每份重复启动两次，覆盖独立日志库及 5,000,000,123 额度。执行命令为 `python lab/verify_database_matrix.py --candidate .lab/staging/new-api-rc40-candidate-r2.exe --upgrade-repeats 3`。测试进程已清理；未覆盖 MySQL 5.7 / PostgreSQL 9.6 最低版本。
- 保留验证限制：最早一轮 SQLite 数据比较曾失败，初版验证器未保存前后快照，无法确认差异列，**没有宣称已修复**；原始数据和日志保留于 `.lab/matrix/meb541a72`。随后源码基线矩阵、官方原版二进制矩阵和最终重复矩阵均通过，但不以复测通过替代早期异常的原因分析。
- 根模块 `go vet ./...` 通过；relaykit 独立 `go test ./...` / `go vet ./...` 通过。根模块全量测试首轮 39 包通过、4 包失败；新增团队权限导致的两处权限目录期待值已修复，完整 `service/authz` 包重跑通过。
- 其余三个包的失败在干净官方 `0aec08fe` 同样复现：controller 有 237 条 Windows 删除未关闭 `audit.db` 的清理错误；service 用 `UnixNano` 构造测试标识发生碰撞；relay/channel 两个 HTTP/2 断连/GOAWAY 用例发生 Windows socket 错误。没有改业务代码掩盖这些失败，**不宣称整仓全绿或生产稳定**。详见 [后端报告](results/backend-verification.json)。

## 后续范围

- 正式员工名单、初始额度与发放流程仍是 TODO。
- 后续增加账号池、部门管理员、周期预算/预警、公司成本换算和图片内部价格另行配置；不重新实现上游已有账本。
- 当前并发限制是单进程范围；多节点部署需使用共享限流方案。
- 若最终切换生产，必须重新从当时生产数据库做一致性备份并迁移，不能用此测试副本覆盖生产（会丢失候选测试期间的真实记录）。
