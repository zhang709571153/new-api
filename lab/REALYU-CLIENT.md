# 在 Codex 使用 Realyu

先在 Realyu 网站登录。文字和图片使用同一个 Key：个人用户从自己的美元余额扣除；团队成员在分配额度内使用，费用从团队所有者的共享余额扣除。模型在 Codex 中切换，不需要回网站换 Key。

电脑需要已安装 Codex 0.155 或更新版本。Windows 接入包自带运行环境，不需要安装 Python；macOS/Linux 的现有安装器仍使用 Python 3.11 或更新版本。接入脚本不需要管理员权限。

## 首次配置

在工作台的“一键配置”中直接选择 Windows 或 macOS / Linux，点击“复制命令”。命令会自动带上当前密钥；页面预览仍遮罩显示。关闭 Codex，将命令粘贴到对应终端执行，完成后重新打开 Codex。无需打开指南，也无需再次输入 Key。尚未创建密钥时，先点“创建我的 API 密钥”。

安装会自动设置 Realyu 地址、API Key 登录和图片工具。原来的配置和登录文件保存在 Codex 目录的 `realyu-backups`；其它项目、权限和工具配置会保留。若安装登录失败，配置会自动恢复。默认模型为 `gpt-6-luna`，高推理、Standard。

## 开始使用

在 Codex 中直接提问，例如“生成一张小猫咪和比熊开烧烤店的图片”，或附上图片说“把围裙改成绿色”。不需要切换到 Image 模型。首次使用图片工具时，Codex 可能请求允许调用。图片保存在 Codex 目录的 `generated_images/realyu`，编辑会另存文件。

在 Codex 的模型菜单（CLI 输入 `/model`）选择 GPT-6 Astra、GPT-6 Sol、GPT-6 Luna、GPT-5.6 Sol、GPT-5.6 Terra、GPT-5.6 Luna 或 GPT-5.5。接入包会自动提供这七个模型的目录。网站负责 Key、余额和用量。

## 更换密钥

同一台电脑、同一个 Codex 配置目录只需接入一次。以后在 Codex 退出后用新的 Realyu Key 登录即可；CLI 可以通过 stdin 向 `codex login --with-api-key` 提供新 Key。地址、模型和图片工具配置不需要重装。图片工具每次调用读取当前登录凭据，没有把旧 Key 写死。已运行的客户端更换登录后应重启或新开会话。

新的电脑、删除/重置配置，或者从其他供应商切回 Realyu 时，需要重新做一次接入配置。`sk-` 前缀本身不包含服务器地址。

## 当前兼容边界

- Key 本身不包含服务器地址，因此首次仍需完成一次接入设置。无需填写上游 Google / ChatGPT 账号。
- 本机 Codex CLI `0.145.0-alpha.18` 和 `0.155.0-alpha.16` 的 API Key 配置中，原生 `image_gen` / Responses `image_generation` 工具均未暴露。安装包自动接入已验收的图片兼容工具；对话中可以生图，但不能把它描述成与 ChatGPT 登录完全相同的原生实现。
- 当前图片工具支持 `gpt-image-2` 单图生成、单张 PNG/JPEG/WebP 编辑，上传上限 20 MB，默认尺寸和质量由上游自动选择。无需再单独配置图片工具。
- Windows 已验证复制命令带 Key、公开下载安装、隔离 Codex 登录和仅更换 Key；全过程不需要第二次输入。macOS/Linux 短命令完成 Git Bash 下的凭据传递、下载失败与安装失败分支检查，尚无对应机器上的完整端到端验收。桌面客户端的模型选择界面由其版本决定。

详细的计费口径、压缩、上下文、并发及兼容边界见 [能力与计费验收](REALYU-CAPABILITIES.md)。Windows 1.3.0 使用 Responses 流生成/编辑图片，避免旧 Images 兼容接口长时间等待导致的边缘超时；同时保留 1.2.1 的 PowerShell 编码及 CDN 安装包缓存修复。已经安装旧版本的用户需要重新运行一次网页命令更新工具。

官方依据：[自定义供应商和地址](https://learn.chatgpt.com/docs/config-file/config-advanced#custom-model-providers)、[Codex 配置参考](https://learn.chatgpt.com/docs/config-file/config-reference)、[Responses 图片工具](https://developers.openai.com/api/docs/guides/tools-image-generation)。API 支持图片工具，并不表示每个 Codex 登录方式都会向模型暴露该工具。
