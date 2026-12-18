# Codex 简化接入验证 — 2026-09-24

## 原生图片能力

先检查本机 CLI、帮助和可用本地资源，再检索并打开 OpenAI 官方文档。本机 CLI 为 `0.145.0-alpha.18`，`features list` 显示 `image_generation` 为 stable / true。没有找到对应完整 Rust 源码。

使用独立 `CODEX_HOME`、占位测试 Key、纯回环 HTTP 服务捕获真实 Codex 请求。两次均未调用真实上游、未消耗图片额度：

1. `model_provider = "realyu"`、`wire_api = "responses"`、`requires_openai_auth = true`。
2. 内置 OpenAI provider，仅通过 `openai_base_url` 改为同一回环服务。

两种模式的请求均包含 shell / plan / question / view_image / collaboration / web_search 工具，均没有 `image_gen` 或 `image_generation`。第二种先尝试 WebSocket，再回落 HTTP。保留的私有捕获文件为 `.lab/native-image-discovery/request-summary.json` 和 `.lab/native-image-builtin-discovery/request-summary.json`。模型为用户指定的 `gpt-6-luna`；该旧 CLI 对它提示采用 fallback metadata，因此此结论限定于实测版本和配置，不能推广为所有未来版本必然不支持。

随后发现桌面随附 CLI `0.155.0-alpha.16` 和当日刷新（`client_version=0.155.0`）的真实 GPT-6 模型缓存。使用新 CLI、该目录与独立 API Key 重验：工具定义放在 `input[type=additional_tools]`，其中存在 functions / clock / collaboration 命名空间，仍没有原生图片工具。不能仅凭顶层 `tools` 缺失判断没有工具。私有完整本地假服务捕获在 `.lab/native-image-155-discovery/code-mode-capture.json`。

因此继续使用已通过真实生成和编辑验收的 `lab/realyu_images.py`，由接入脚本自动完成配置，不要求用户手动配置 MCP。文字和图片读取同一个 Realyu API Key，图片底层仍经现有网关转换为携带 `gpt-image-2` 工具的 Responses 请求。没有改动网关、模型收费或图片转换链路。

## 接入包

静态下载目录 `web/public/downloads/realyu/`，将随前端构建嵌入发布：

- `setup.ps1` / `setup.sh`：检查本机 Python 3.11+，下载共用安装器及图片 helper。
- `setup.py`：隐藏读取 Key；只向固定 HTTPS 网关验证 Key；拒绝重定向；通过 `codex login --with-api-key` 的 stdin 登录，Key 不写入命令、配置或输出。
- `realyu_images.py`：与现有已验收 helper 字节一致。
- `models.json`：只过滤官方缓存的 GPT-6-Luna / Sol / Astra 三个模型条目，剔除顶层账号 identity、etag 等字段；保留真实模型元数据，没有伪造窗口或推理能力。旧 CLI 0.145 的 schema 无法解析新目录，因此安装器选本机较新版本，最低要求 0.155，不做错误的旧版字段填充。

配置只修改 Realyu 接入所需项目并清除原默认 profile 选择。TOML 合并前后会比对全部非管理字段；不支持的特殊 TOML 排版会停止，不猜测或丢弃原配置。原 `config.toml`、文件型 `auth.json`、图片 helper 和 Realyu 模型目录都会备份，失败时恢复原文件。采用 Codex 原生 file credential store，让图片工具可以读取同一 Key；旧系统 keyring 不被删除。Unix 新文件权限为 0600，备份目录为 0700；Windows 使用用户 Codex 目录继承的访问控制。

默认保留图片工具首次使用的许可提示。没有放宽 Codex 的全局审批/沙箱，也没有自动安装 Python 或 Codex。准备 Python 是当前明确前置条件，不宣传完全零安装。

## 验证

- `python -m unittest test_setup_client test_realyu_images`：8 项通过，涵盖幂等合并、无关配置保留、特殊 TOML 拒绝、失败恢复、Key 仅经 stdin、重定向拒绝、图片协议和不读取上游 OAuth。
- 独立 `.lab/client-setup-acceptance` 使用真实 Codex CLI 0.155 写入占位 API Key，通过 `codex mcp list --json` 确认图片服务启用，`codex debug models` 确认可见目录恰好为 GPT-6 三者；未改实际用户 `~/.codex`。结果：`lab/results/client-setup-verification.json`。
- PowerShell 解析及 `sh -n setup.sh` 通过。macOS/Linux 的原生执行尚未验收；不得把 Windows 共用逻辑检查写成跨系统 E2E。
- 图片 helper 本身未修改；初步接入包检查未调用收费模型，后续真实图片验收记录见下文。

## 后续真实图片验收

2026-09-24 通过隔离服务 `127.0.0.1:20301` 对真实上游进行两次有界尝试。第一轮文字请求即收到原池 OAuth 已撤销的 HTTP 401，虽然 JWT 的 exp 尚未到期；图片调用 0 次、收费 0，失败保留于 `lab/results/provider-codex-images-first-attempt.json`。主任务随后依据用户“使用当前账号”的授权，在隔离库新增当前桌面账号通道 5，并只停用旧通道；本验收未改桌面 auth 或线上数据库。

第二轮使用接入安装器生成独立 Codex 0.155 配置，只在验收副本将公网 BASE 改为上述回环地址，并为生成/编辑两个工具设定已授权的测试许可。provider 请求和流重试设为 0。Codex 在同一对话中恰好调用一次 `generate_image` 和一次 `edit_image`，没有 shell、错误或重试，170.42 秒完成。

- 生成：`lab/results/provider-codex-images-generation.png`，2,744,137 字节，1536×1024；目视确认小猫咪和比熊共同经营赛博朋克雨夜烧烤店。
- 编辑：`lab/results/provider-codex-images-edit.png`，2,618,607 字节，1536×1024；猫咪围裙变绿、比熊围裙变橙，原构图保留。
- 图片账单 69 / 72，均经通道 5，每条只有一次 `image_generation` 附加费。
- 同一成员 18 的 Key 12 扣量与团队 owner 17 的钱包扣减、消费日志总和均为 315,256（含 Codex 文字调度，USD 0.630512）；成员个人钱包原始额度 500,000 完全未动。仅图片调用为 156,837 原始额度。
- 15 项调用、图片、归账和目视检查通过：`lab/results/provider-codex-images-verification.json`。这是真实上游的隔离环境 E2E，不称为本轮公网发布后验收。

安全依据已阅读 [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) 和 [Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)，本变更关注凭据传输、非日志化、用户目录存储与失败恢复，不声称完成全系统 ASVS 合规认证。

OpenAI 依据：[自定义供应商](https://learn.chatgpt.com/docs/config-file/config-advanced#custom-model-providers)、[credential store 配置](https://learn.chatgpt.com/docs/config-file/config-reference)、[Responses 图片工具](https://developers.openai.com/api/docs/guides/tools-image-generation)。

## 公网接入 User-Agent 修复

公网检查发现默认 Python urllib User-Agent 会被 Cloudflare 拒绝，而 Codex User-Agent 可正常访问。安装器的 Key 验证请求现显式使用 `Realyu-Setup/1.0`，PowerShell / shell 下载子文件时也使用同一标识；Python 安装器本身不下载文件。没有关闭或调整 Cloudflare 防护。

新增回归测试先复现缺失标识，再修复通过；接入与图片 helper 单测合计 9 项通过，PowerShell / shell 语法通过。修改后的本地 `validate_key` 已用既有生产 tenant Key 对公网 `/v1/models` 零费用验证成功；同一 User-Agent 对公开的 5 个安装文件均获 HTTP 200。检查没有调用模型、没有打印 Key、没有修改生产配置。报告为 `lab/results/client-setup-public-http-verification.json`；公开文件响应检查发生在主任务重新构建嵌入修复前，不将旧文件 HTTP 200 混同于修复已发布。
