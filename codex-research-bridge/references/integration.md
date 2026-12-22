# 接入 Codex Bridge

## 选择一种方式

- 支持 SKILL.md 的宿主可把整个 codex-research-bridge 文件夹放入其技能目录，再按宿主要求刷新。脚本路径相对于技能目录。
- 能执行进程的 Agent 或 CI 可以直接调用 bridge.py。需要 Python 3.10+，通过预检定位或安装 Codex CLI。核心仅使用标准库。
- 支持 MCP stdio 的宿主可以运行 server.py。每个项目启动一个服务，使用对应的操作系统账户。仅有网页对话功能的客户端需要额外的本地执行端。

每个用户在自己的终端完成 Codex 登录。默认继承启动进程的 PATH、CODEX_HOME、代理、模型和其他环境设置。可在各宿主独立设置 CODEX_BIN 为可信可执行文件绝对路径，CODEX_HOME 指向各自已配置的目录。共用同一环境会共用身份。隔离不同用户时使用不同系统账户，避免传入不需要的密钥。不要将登录文件打包或提交。若使用 npm 的 Windows 启动器，需要 node.exe 能从 PATH 找到。

## 自动查找与安装

在实际运行 Agent 的环境执行 `python scripts/bridge.py check --files`。若 CLI 缺失或原生 codex 已启用 code_mode_host 但找不到可执行组件，程序会优先复用通过校验的本地版本，否则从官方 npm 源下载固定版本并安装到用户目录下的 `.codex-research-bridge`。不会替换系统 CLI 或修改 PATH。首次安装请预留约 1 GB 空间。多个 Agent 同时安装时，遇到安装锁的 Agent 稍后只需重新预检。

`runtime.repair` 的值为 `reused` 时表示复用，为 `installed` 时表示新安装。查看 `runtime.entry` 确认实际使用的路径。若需要登录，请用户使用该路径在当前环境完成登录。禁止搬运登录文件。宿主限制下载时，在启动 CLI 或 MCP 前设置 `CODEX_BRIDGE_REPAIR=local`。设为 `off` 可完全禁用自动修复。

## 每次运行前选择模型、思考强度和速率

在当前账号登录后运行 `python scripts/bridge.py options --workspace "PROJECT"`，或使用新版 MCP 的 `codex_options()`。若使用 profile，查询和运行必须使用相同的 --profile。只显示当前 CLI 返回的模型与对应档位，不保存登录信息或选择历史。菜单不代表实时额度或服务端最终路由。

- 终端直接执行下方任务示例。按提示输入三个编号，核对后确认，任意一步输入 q 取消。
- 聊天 Agent 先展示可选模型，再展示该模型的思考强度和速率，并提示快速模式的额度说明。等待用户选定本次组合后追加 `--model MODEL --effort EFFORT --tier TIER --confirmed`。MCP 传同名字段 model、effort、tier 和 confirmed=true。确认标志代表宿主已取得用户选择，宿主不得自行代选。
- 标准速率使用 default，快速速率按当前列表的 id 传递。速率指服务档位，无法指定每秒令牌数。缺少选择或未确认会返回 selection_required 和选项，命令行退出码为 3。账号未登录或无法查询时先处理错误。每次续接和审查重新选择，轮询已有任务不用再选。
- PowerShell 兼容入口支持 -Mode options、-Model、-ReasoningEffort、-ServiceTier 和 -Confirmed。

## 命令行

以下示例从技能目录执行。把 PROJECT 替换为绝对路径。命令行的简报与报告路径相对于调用者当前目录。

```sh
python scripts/bridge.py check
python scripts/bridge.py exec --workspace "PROJECT" --prompt "只读检查测试覆盖缺口，给出三条建议" --ephemeral
python scripts/bridge.py exec --workspace "PROJECT" --brief "task.md" --write --timeout 1800 --output "report-01.md"
python scripts/bridge.py resume --workspace "PROJECT" --session "UUID" --write --prompt "仅补跑刚才失败的测试"
python scripts/bridge.py review --workspace "PROJECT"
python scripts/bridge.py review --workspace "PROJECT" --commit HEAD
python scripts/bridge.py review --workspace "PROJECT" --base main
```

程序调用时使用参数数组，关闭 stdin。没有 --brief 或 --prompt 时 exec 和 resume 读取 UTF-8 stdin 到 EOF。长文本避免放入命令行。超时从启动 Codex 子进程开始算，默认 900 秒。非 Git 项目确定可信后可显式加 --non-git。三项选择按本次调用传给 CLI，不修改全局配置。若要减少无关工具上下文，可自行配置专用 profile。

正常调用的 stdout 是一行 UTF-8 JSON。成功含 ok、message、session_id、seconds、usage（若 CLI 提供）。check 预检运行环境、组件和指定的项目文件，不发起模型推理。文件任务请先阅读[跨 Agent 文件核验](verification.md)。收到 partial（退出码 4）时应检查 issues 和已有成果，禁止自动重试。--ephemeral 不提供续接 ID。失败看 error 与进程退出码，超时返回 124，参数语法错误返回 2 并输出到 stderr。报告路径由宿主写入，即使 Codex 只读也会按指定路径创建新文件。指定未占用路径，并避免让子任务写入同一个报告。不要将诊断日志直接发布。超时会尝试结束进程树，已写文件和外部作业可能仍存在。

## MCP stdio

用独立虚拟环境，避免影响其他项目。Windows 示例，macOS/Linux 将 .venv/Scripts/python.exe 换为 .venv/bin/python。

```sh
python -m venv .venv
.venv/Scripts/python.exe -m pip install "mcp>=1.20,<2"
```

将示例路径替换为本机绝对路径，按宿主的配置格式填写 command 和 args。勿覆盖其他已配置的服务。

```json
{
  "mcpServers": {
    "codex-research-bridge": {
      "command": "D:/tools/codex-research-bridge/.venv/Scripts/python.exe",
      "args": ["-B", "D:/tools/codex-research-bridge/scripts/server.py", "--workspace", "D:/projects/demo"]
    }
  }
}
```

先调用 codex_check 和 codex_options，用户选定后再调用 codex_run，参数示例为 `{"task":"列出测试入口","files":true}`。只有启动时添加 --allow-write 且单次请求传 write=true 才可请求工作区写入。--non-git 可用于明确指定的非 Git 项目。审查通过 codex_review，默认查看尚未提交的改动，可选 commit 或 base。

运行超过约 5 秒返回 pending 和 job_id。继续用 codex_status 查询，可传 wait_seconds（0 至 25）。单服务同一时刻接收一个运行任务，忙时拒绝新任务。完成后最多保留最近 32 条结果，服务重启会清空任务记录与允许续接的会话列表。不要在任务运行期间重启。跨服务或直接命令行没有共享锁。只读模式控制 Codex shell，不能替代操作系统隔离或宿主对外部工具的限制。只连接可信客户端。

## 从旧版迁移

保留 scripts/find_and_run_codex.ps1 的 check、exec、review 模式，需要 python 在 PATH 中。旧入口 exec 仍默认 workspace-write，可传 -Sandbox read-only。旧 review 仍默认 HEAD。新入口默认只读。旧脚本的固定模型、自动信任和无限权限已移除。已有报告不会被覆盖。将原调用路径改到新目录，避免同时启用两份相同用途的技能。

参考 [Codex 非交互模式](https://developers.openai.com/codex/noninteractive/) 和 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)。


## 期刊模式

命令行 exec 与 resume 加 --journal、--article-type 和 --stage。MCP 使用本目录 server.py 的 codex_run，字段为 journal、article_type、stage。只装旧服务时请用新版脚本或单独注册新版服务。不要同时发起两次任务。没有本地执行端的聊天界面需要接入可访问本机的客户端。

例如让 Agent 执行“用 codex-research-bridge 查 Science Robotics 研究论文初投要求。保留原图，按官网模板排版，并核对正文、图表、视频和补充材料。只写新目录。”写入权限按调用端和服务端原有规则控制。默认实时检索仅在期刊模式启用。--offline 关闭原生网页搜索，仍需访问 Codex 模型服务。
