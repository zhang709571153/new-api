# Realyu API 个人与团队工作台

本轮继续基于 QuantumNous / New API `v1.0.0-rc.40`，不追随未发布 main。官方名称、许可与版权保留。RC 是候选发布，不将其标称为官方稳定版。

## 使用流程

个人注册并登录后，工作台只显示美元余额、累计费用、Token 用量、一个 API Key 和折叠的 Codex 连接指南。Key 默认遮挡，可以在以后登录时反复查看或复制；只有重置会让旧 Key 失效。

团队是可选的。创建团队后，创建者的钱包作为共享余额。成员注册后使用一次性邀请码加入，创建者设置其剩余可用额度并管理成员 Key。额度是消费上限，不冻结或转移共享钱包中的资金；有效余额取成员剩余上限与共享钱包余额的较小值。停用成员保留账单与归属。第一版每人仅加入一个团队，没有离队、转移负责人或多角色体系。

个人页和成员日志只显示本人分配的额度、消费与 Token。创建者看到团队成员，平台管理员在“供应商管理 → 客户用量”查看所有团队。旧独立钱包和旧 Key 保留，不清除历史数据。团队消费不扣成员自己的独立钱包。

所有金额按原生 `500000 quota = 1 USD` 显示；没有重写历史余额或引入第二套账本。已有模型倍率保留。站内美元额度是供应商配置的记账金额，不等同于订阅账号池的实际采购成本。

## 实现边界

- 原生 owner `User` 钱包 + 原生成员限额 `Token` 完成预扣、结算、退款。四张小型 workspace 表仅管理团队、成员、邀请和个人主 Key 映射。
- `tokens.workspace_user_id` 只记录实际持有人，旧 Token 默认 0。Relay 的计费 `UserId` 保持钱包所有者；并发控制使用实际成员。
- 管理 API 需要原生有效网页登录会话，拒绝 PAT、Relay Key 和跨站管理；响应 `no-store`，审计不记录密码、Key 或邀请码。
- 邀请以密码学随机数生成，只存 SHA256，24 小时有效且单次使用。Key 持久查看复用原生存储策略，并校验所属账号或团队所有者。
- 管理写操作按用户限流 60 次/分钟；不与办公室共享出口 IP 的登录限流共用桶。请求体先有界读取最多 16 KiB，避免 Windows HTTP 提前关闭时丢失成功响应。
- 成员 Key 延续站点承诺，可以调用 Images、视频和任务插件。任务写入 `workspace_user_id` 作为实际提交成员，`user_id` 继续作为钱包所有者；任务查询、列表、工件和 Responses 查询按成员范围隔离，成员不能读取同一团队其他成员的任务。历史 `workspace_user_id=0` 任务不会自动回填到成员范围，个人 Key 仍按原有个人任务范围读取。
- 软删除成员/负责人保留历史报表，但不再允许花费。原生 Token 接口不能绕过团队管理修改或删除团队 Key。

## Codex 与图片

API Key 本身不能告知 Codex 网关地址。连接指南提供一次安装操作，自动设置 endpoint、API Key 登录、真实 GPT-6 三模型目录和图片工具；备份原配置，失败恢复。要求 Codex 0.155+、Python 3.11+。用户在 Codex 内切换模型，在同一对话请求生成/编辑图片。

实测 0.145 和 0.155 的 API Key 登录均没有暴露原生 image_gen 工具，因此当前使用自动配置的 Realyu 图片兼容工具；不宣称与 ChatGPT 原生图片工具完全相同。首次调用可能需要 Codex 许可。安装不更改全局审批策略。

接入和客户端验收详见 [CODEX-CLIENT-VERIFICATION.md](CODEX-CLIENT-VERIFICATION.md)。图片桥接仍把同一成员 Key 转发给 New API 原生 Responses 计费，不持有上游 OAuth 凭据。

## 验证与后续

- 前端交互 39 项、类型检查、改动文件 lint/格式与构建通过；新文案覆盖七种语言。包括退出登录后停止五处新增查询的回归用例。
- HTTP 验收 18 项：公开注册、持久 Key、组队、分配额度、扣共享钱包、个人钱包不变、额度耗尽、停用和旋转旧 Key 拒绝、成员归属，见 [provider-workspace-verification.json](results/provider-workspace-verification.json)。使用隔离库与本地模型 fixture，未向正式库写入模拟数据。
- SQLite 3.50.4、MySQL 8.4.11、PostgreSQL 18.6 的真实工作流测试通过；新库和官方 rc.40 升级共 6 个场景，各重复启动两次，见 [provider-final-database-matrix.json](results/provider-final-database-matrix.json)。未测试数据库最低支持版本，不作相应额外保证。
- 额外验证原生 Token cache/fence、预扣、身份验证与并发中间件，相关包 `go vet` 通过。不是全项目所有测试通过的声明；原基线的 Windows 全量测试问题仍见旧发布记录。
- 浏览器验证管理员登录、桌面/窄屏布局、注册入口、供应商团队明细，以及页面刷新后再次显示同一 Key。明文 Key 未输出到验收报告。
- Codex 0.155 真实图片生成和编辑共两次均成功，1536×1024，小猫绿色围裙、比熊橙色围裙；两条图片附加费均为 1 次，扣同一成员 Key 和 owner 钱包，成员个人钱包不变，见 [provider-codex-images-verification.json](results/provider-codex-images-verification.json)。首次旧池 OAuth 失效的零费用失败单独保留，随后才按用户“当前账号”授权接入当前桌面账号重验。
- 参考 OWASP Authentication、Session Management、Authorization、CSRF Prevention，以及 ASVS 5.0.0 的会话和资源授权要求做针对性验证；这不是完整 ASVS 认证。

TODO：正式员工名单与初始额度、多账号池补充、旧账号重新授权和池凭据续期。当前只采用用户授权的已登录账号；原失效通道保留用于对账与重新授权，不删除其历史。
