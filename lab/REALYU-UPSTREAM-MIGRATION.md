# RealYu Sub2API -> NewAPI 全量上游迁移拓扑与自动化同步规范

## 1. 核心架构与安全红线

- **供应商拓扑零公开原则**：所有第三方供应商域名、渠道备注名与上游私有 SKU 仅在受控运维环境运行时写入目标数据库（`channels.base_url` / `channels.model_mapping`），严禁写入 Git 分支、插件源码或前端静态产物。
- **优先级方向精确反转**：核实 `model/channel_cache.go`（`sort.Reverse(sort.IntSlice(sortedUniquePriorities))`），NewAPI 为**数值越大优先级越高**，Sub2API 为数值越小优先级越高。转换公式固定为：`newapi_priority = 1000 - effective_sub2api_priority`（例如 Sub2API `p=-4 -> 1004`、`p=0 -> 1000`、`p=1 -> 999`、`p=5 -> 995`、`p=25 -> 975`、`p=50 -> 950`）。
- **BaseURL 根路径归一化**：NewAPI 各渠道适配器（OpenAI `1`、Anthropic `14`、Gemini `24`、MiniMax `35`、DeepSeek `43`、Codex `57`、Sub2API `59`、NewAPI `60`）均自行拼接 `/v1/...` 或 `/v1beta/...`，转换器自动剥离 Sub2API 存量的 `/v1` 与 `/v1beta` 后缀，杜绝 `/v1/v1/...` 404。
- **GPT Responses 自动协议升级（对齐 `openai_responses_mode: force_responses`）**：通过 NewAPI 原生全局选项 `global.chat_completions_to_responses_policy` 对 OpenAI (`1`) 与 Codex (`57`) 渠道上的 `^gpt-(?:5\.6|6)(?:[.-]|$)` 模型开启 `/v1/chat/completions -> /v1/responses` 自动协议转换，同时将 `403` 纳入 `AutomaticRetryStatusCodes` 故障自动降档。
- **Gemini 型号完整性铁律**：强制拦截任何 `gemini-4-carbon*` / `gemini-4-neon*` 向 `hydrogen` 的跨档降级映射；保留 `gemini-4-hydrogen-xhigh -> gemini-4-hydrogen-high` 与同族 `-low` 基名映射；对外统一标准 `/v1beta`；严禁在 Gemini / Antigravity 桥接渠道暴露 Claude 模型。
- **视频双插件零冲突协同与内网跳板解包**：
  - 内置 `plugins/tasks/realyu-video/plugin.js`（v1.4.0）仅在 `meta.models` 声明 15 个纯净对客型号（使用 `MiniMax-H3` 标准大小写与内置 `hailuo` 零冲突共存，渠道侧同时挂载 `minimax-h3,MiniMax-H3`）。按分辨率分发的上游 SKU 与字符串时长序列化全部通过数据库渠道级 `model_mapping` 表达式（如 `480=<sku480>|720=<sku720>|default=<sku720>;duration=string`）驱动，插件源码与 `/v1/models`、`/api/pricing` **零供应商域名、零私有别名泄露**。
  - 原 Sub2API 内部 7 个视频容器跳板（`realyu-h3-a/b`、`realyu-media-67/68/70/71/101`）在同步时自动解包直连目标上游（原生 `/api/minimax` 路径自动识别为 `Type 35 MiniMax + hailuo`；标准 `/v1/videos` 网关识别为 `Type 60 NewAPI + realyu-video`），彻底脱离旧内网桥接容器依赖。
- **分组紧凑映射（兼容 MySQL/PostgreSQL `varchar(64)` 约束）**：将 Sub2API 28 个同路由套餐组收敛为 4 个核心计费组：`default`（主站 `0.125`）、`core`（GPT 核心 1 折 `0.1`）、`picture`（图像专线 `0.14`）、`iplk`（IPLK 站 `0.2`），同时在 `GroupRatio` 完整保留 `g_<id>` 映射。

## 2. 现网盘点与转换规模汇总（已脱敏）

- Sub2API 盘点非删除上游账号总数：**114**
- 转换生成 NewAPI 渠道总数：**105**（启用调度 `status=1`：**64**；热备待命 `status=2`：**41**）
- 内网跳板合并 / 内部占位跳过数：**9**
- 启用对客公开模型数：**73**；`tiered_expr` 定价覆盖模型数：**76**；视频插件专属定价条目：**16**

## 3. 渠道类型分布（不含任何第三方供应商域名）

| NewAPI 渠道类型 | 类型代号 | 用途说明 |
| --- | --- | --- |
| `OpenAI` | `1` | GPT-5.6 / GPT-6 系列（自动升级 `/v1/responses`）、GPT Image 生图与语音转写 |
| `Anthropic` | `14` | Claude 5 系列 `/v1/messages` 原生协议调度 |
| `Gemini` | `24` | Gemini 4 Carbon / Neon / Hydrogen 与 Nano Banana 图像 `/v1beta` 标准端口调度 |
| `MiniMax / Hailuo` | `35` | 原生 MiniMax `/api/minimax` 海螺视频异步任务（配合内置 `hailuo` 插件） |
| `DeepSeek` | `43` | DeepSeek 系列模型与工具搜索/抓取调度 |
| `Codex OAuth` | `57` | Codex OAuth 凭证自动刷新与 Responses 调度 |
| `Sub2API Bridge` | `59` | 过渡期自营 Antigravity OAuth 主号池桥接模板（仅开放 Gemini-4，高优先级 `999`） |
| `NewAPI / Task Gateway` | `60` | 多模型视频异步网关（绑定 `realyu-video` 插件，承载 `/v1/videos` 与 `/v1/video/generations`） |

## 4. 受控环境运维同步命令

> 注意：导出文件仅限在受控服务器 `0700` 临时目录使用，`--export-redacted` 与 `--export-doc` 默认对第三方上游域名和密钥同时脱敏；切勿将含真实供应商域名的运行时文件提交至公开仓库。

```powershell
# 1. Dry-run 预检全量 NewAPI 写入计划（不落盘、不改库）
python lab/sync_sub2api_upstreams.py --from-dc9-ssh --apply-newapi --newapi-url http://127.0.0.1:19510 --dry-run

# 2. 幂等实装同步到目标 NewAPI 实例（按 tag upsert，支持可选非入库供应商规则 JSON）
$env:NEWAPI_ADMIN_PASS = '<ephemeral-admin-password>'
python lab/sync_sub2api_upstreams.py --from-dc9-ssh --vendor-profile-json /opt/realyu-dc9-production/vendor-video-profiles.json --apply-newapi --newapi-url http://127.0.0.1:19510 --admin-user root
```
