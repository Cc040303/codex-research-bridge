# Codex Research Bridge

[English](README.md) · [接入指南](codex-research-bridge/references/integration.md) · [期刊索引](codex-research-bridge/references/venues.md) · [排版工具](codex-research-bridge/references/layout.md)

让支持本地命令或 MCP 的 AI 助手通过你自己的 Codex CLI 查找投稿指南、协助写作、制作科研图和检查稿件。每次运行前由你选择模型、思考强度和速率。

## 从一个投稿问题开始

缺少 CLI 或已启用的 code-mode host 组件时，桥接器会先查找能通过校验的本地版本，找不到时单独安装 OpenAI 官方 Codex 0.179.0。支持 Windows、Linux 和 macOS 的 x64、ARM64 平台。安装使用 Python 标准库，无需 npm 或管理员权限。设置 `CODEX_BRIDGE_REPAIR=local` 可禁止下载，设为 `off` 可关闭修复。详见[预检与存储说明](codex-research-bridge/references/verification.md)。

安装 Python 3.10+ 和 [Codex CLI](https://developers.openai.com/codex/cli/)，在本机完成登录。把仓库内的 [codex-research-bridge](codex-research-bridge) 文件夹复制到宿主的技能目录，或直接在仓库根目录运行以下命令。

```sh
python codex-research-bridge/scripts/bridge.py check
python codex-research-bridge/scripts/bridge.py options
python codex-research-bridge/scripts/bridge.py exec --journal "Science Robotics" --article-type "Research Article" --stage initial --prompt "核对初投稿的章节顺序、字数口径、图表和视频数量限制。逐条附上官方链接。"
```

在终端依次选择三个选项并确认，输入 `q` 可取消。聊天助手应先展示当前账号的可选组合，等用户选定后再传入三个参数和 `--confirmed`。快速模式可能增加额度消耗。未确认时，非交互调用返回 `selection_required` 和退出码 3。

## 跨 Agent 文件核验

请在实际调用 Codex 的环境中执行。以下示例从仓库根目录运行。

```sh
python codex-research-bridge/scripts/bridge.py check --input README.zh-CN.md
python codex-research-bridge/scripts/bridge.py exec --input README.zh-CN.md --prompt "读取这份说明，概括安装步骤。"
```

第一条只做本地预检。第二条等你选定模型、思考强度和速率后，在同一次任务中核对文件读取结果。生成新文件时加上 `--expect` 和目标相对路径，并按需授权写入。工具报错、文件缺失或内容未变均会返回非零退出码。详见[跨 Agent 核查和排障](codex-research-bridge/references/verification.md)。

## 让助手处理实际稿件

> 使用 codex-research-bridge，把现有双栏稿转投 PLOS ONE。按官网区分初投要求和出版要求，保留全部原图和参考文献。输出新稿、可编辑图源文件及附有出处的核查表。

| 工作 | 使用方式 |
| --- | --- |
| 查询和转投 | 按刊名、文章类型及投稿阶段查找官网。索引之外的期刊也可以指定。 |
| 稿件排版 | 优先使用期刊模板。单节 Word 稿可使用 layout.py，多节文档及 LaTeX 按模板单独处理。 |
| 科研制图 | plot_csv.py 从数值表生成折线图或散点图，输出文件尺寸和有效分辨率。复杂图需编写专用脚本。 |
| 其他任务 | 支持续接、Git 审查与 MCP 后台任务。详见[集成说明](codex-research-bridge/references/integration.md)。 |

默认只读。用 `--workspace` 指定项目，确认可信的非 Git 目录可加 `--non-git`。仅在授权修改时使用 `--write`。旧版 PowerShell 兼容入口执行模式默认可写。请勿上传凭据或未经许可的研究数据。`--offline` 关闭期刊检索，模型调用仍需连接后端。期刊示例需按最新指南复核，工具不会自动投稿。

## 测试和依赖

核心桥接仅依赖 Python 标准库和本地 Codex CLI。可选依赖包括 MCP 1.x、python-docx 1.2、Matplotlib 3.8+ 和 Pillow。模型列表依赖 CLI 的 app-server 接口。

```sh
python tests/test_evidence.py
python tests/test_bridge.py
python tests/test_jobs.py
python tests/test_mcp.py
```

前两项在本地离线运行。Windows 下可另用 Node.js、PowerShell 7 和 MCP SDK 运行 `python tests/test_routes_windows.py` 测试三种入口。上述命令中的后两项需要 MCP SDK，最后一项还需要已登录的本机 CLI，仅读取可用选项并测试未确认请求。

基于 [Codex Bridge](https://github.com/Cc040303/antigravity-codex-work-skill) 开发，沿用 [MIT 许可证](LICENSE)。
