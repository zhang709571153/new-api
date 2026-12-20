# RealYu DC9 数据权威与运行快照清单

更新日期：2026-12-19

## 权威边界

- 唯一生产数据源：DC9 上的 Sub2API PostgreSQL 只读快照。
- 快照目录：`C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\`
- dump：`realyu_production.dump`
- dump SHA-256：`70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`
- 适配清单：`dc9-sub2api.snapshot.json`
- 隔离目标：`C:\srv\realyu-newapi-preview-1218\preview.db`
- 隔离入口：[`http://127.0.0.1:3310/`](http://127.0.0.1:3310/)
- 运行版本：`new-api-rebased-current.exe`
- 当前目标证据：`DC9_ISOLATED`

## 禁用的证据源

- `preview.synthetic-before-dc9.db` 仅保留为审计备份，不再被 3310 引用。
- 旧 Windows [New API](https://github.com/QuantumNous/new-api) SQLite 发布库仅作历史行为参考，不参与 DC9 数据对账。
- 旧的 synthetic 报告不得用于证明用户、Key、余额、团队、订单、用量或供应商已经迁入。

## 已确认的隔离目标主数据

| 领域 | 目标数量或状态 |
| --- | --- |
| 可登录用户 | 493，另有 7 个技术分账主体映射到团队 owner |
| API Key | 667 |
| 登录兼容别名 | 690，逐条 exact |
| 团队 | 7 |
| 运行成员 | 46，源端 15 个 removed 成员待归档 |
| 团队邀请 | 5，源端 1 条关闭或过期邀请待归档 |
| 供应商通道 | 105，67 启用，38 待命 |
| 原生视频插件 | `realyu-video` active |
| 返利账本 | 82，逐笔 exact |
| 订单 | 112 top-ups + 15 subscription orders |
| 公开模型 | 73 |
| Type 59 | 0，强制停用规则保留 |
| Type 57 OAuth | 3 条，全部停用，不进入公开模型 |

## 证据等级

- `DC9_ISOLATED` 只证明源快照到隔离目标的导入、回读和非付费 API 冒烟。
- `REAL_E2E` 才能证明真实上游请求、真实计费、真实媒体任务或真实支付。
- 未产生 `REAL_E2E` 证据前，禁止切换生产入口。

## 当前明确缺口

- `usage_logs`、`usage_billing_dedup`、`realyu_usage_attribution`、`realyu_funding_requests` 未进入目标运行库。
- 公告正文已能通过公开设置读到，`announcement_reads` 521 条未迁移。
- 账号级并发、冷却、临时不可调度、毛利倍率和失败释放没有等价运行时证据。
- 真实普通 Key、团队 owner Key、团队 member Key 的五类调用、账单和跨成员任务 404 未完成。
- 真实图片、视频、音频长任务，取消、重试、重启恢复、工件权限、公网脱敏未完成。
- 真实 [ZPay](https://zpayz.cn) 微信支付、查单、金额绑定和重复回调未完成。

## 操作规则

1. 新的迁移和验收只能引用 DC9 快照目录与本清单中的隔离目标。
2. 清理本地旧数据前必须保留 dump、哈希、ETL 报告、对账报告和脱敏冒烟结果。
3. 旧合成库可以退出运行路径，但暂不删除审计副本。
4. 正式切换必须重新生成同一冻结窗口的单事务快照，并记录冻结后的增量高水位。

- 2026-12-19 最新本地构建：`C:\srv\realyu-newapi-preview-1218\new-api-rebased-current.exe` SHA-256 `8499B3589F81D19AE9161771966053B1CEA804AAF37204E8A25F721C537740AA`。3310 重启后 `/api/status=200`、公开价卡=73，普通/owner/member `/v1/models` 均为 200/73。支付页面已移除迁移专用合规门控，真实支付仍由原生商户配置决定。

## 注册兼容补充

- 3310 运行选项已按 RealYu 产品要求设置 `EmailVerificationEnabled=false`。注册表单收集邮箱但不等待验证码，邀请码和昵称可空，昵称为空回退 `username`，有效邀请码继续写入 `inviter_id`。
- 后端仍接受旧客户端携带的 `verification_code`，只在旧开关开启且客户端主动提交时执行单次验证，不改变当前免验证注册路径。
- 3310 最新探针：`/api/status=200`，`version=dc9-rebased-20261219`，`email_verification=false`；普通、团队 owner、团队 member `/v1/models` 均为 `200/73`，公开脱敏扫描为 0。

## 2026-12-19 运行库回放状态

本清单早期缺口段落记录的是历史回放前状态。当前 3310 已绑定权威回放后的 `preview.db`。直接历史表已写入 350,597 条 logs、143,969 条团队归因、350,679 条扣费幂等、23,765 条资金请求、31,291 条旧明细、485 条支付审计和 17,835 条管理员审计。快照兼容层有 383,991 行，覆盖公告已读、价卡区间、团队成员、设置和全部非敏感业务快照字段。原有 105 条渠道和 944 条能力记录被保留。`/api/pricing` 与 `/v1/models` 均返回 73 个模型。生产切换仍受真实 E2E 门禁约束，详见 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。
