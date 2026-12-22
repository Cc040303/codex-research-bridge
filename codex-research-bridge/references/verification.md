# Cross-agent verification

Use paths on the machine running the bridge. A Windows desktop, an SSH session, a container and a local MCP server may see different CLIs and mounts even when the account is the same. Device-code sign-in alone says nothing about local tools. Do not copy credentials or disable isolation to solve a missing mount.

## Automatic CLI recovery

The default policy is `CODEX_BRIDGE_REPAIR=auto`. An absent CLI or a native codex with code_mode_host enabled and no executable helper triggers recovery before inference. The bridge checks its private installation, PATH, known npm layouts, OpenAI desktop and standalone locations. Only matching CLI and host SHA-256 pairs from the pinned release and a successful version check qualify for automatic reuse. A functioning current CLI keeps its version. An invalid explicit CODEX_BIN path, ambiguous launcher or unknown feature flag does not trigger a download by itself.

If needed, the bridge downloads the [official npm package](https://www.npmjs.com/package/@openai/codex) for Codex 0.179.0 from registry.npmjs.org over HTTPS. It checks the pinned SHA-512 in scripts/official.json, extracts regular files in a temporary directory, verifies both executables and installs under `~/.codex-research-bridge/`. Allow about 1 GB of free space and a few minutes for the first run. The existing CLI, PATH and account settings stay intact. A damaged private copy is preserved. Set CODEX_BRIDGE_REPAIR=local to forbid downloads or off to disable recovery before starting the CLI or MCP server. Journal --offline also suppresses downloads for that invocation.

Check runtime.repair for installed or reused and runtime.entry for the chosen executable. Use that exact path for login if required. Each worker must have its own access to the account and project. If a host blocks software installation, report that restriction. Do not bypass it. A successful check does not establish model file access.

## Before spending tokens

From the skill directory, run the following in the same worker and profile as the task.

```sh
python scripts/bridge.py check --workspace PROJECT --input data.csv --require plot --expect figures/Fig1.pdf
```

No model inference. The worker checks version, OS, architecture, WSL/container/SSH hints, CLI location, feature flags, sidecar visibility, directory listing, selected dependencies, input readability and output paths. A hostname or remote boundary cannot always be detected. The caller's access and the model's sandbox differ. Redact personal paths before sharing diagnostics.

- Use `CODEX_BIN` only to select a trusted absolute CLI path in the worker. Keep the same profile, OS account, and CODEX_HOME throughout. A launcher such as npm may resolve a separate native package. Missing files beside the launcher alone do not establish a broken installation.
- For file jobs with native codex and code_mode_host enabled, inspect host_candidates in order. The first existing file (host_selected) must be executable. The [0.164.0-alpha.9 lookup](https://github.com/openai/codex/blob/rust-v0.164.0-alpha.9/codex-rs/install-context/src/lib.rs#L175-L334) prefers recognized package or standalone codex-resources, then the package binary directory and CLI sibling. A PATH match alone cannot establish availability. Launchers and other versions may use different layouts. Check the worker's actual installation before recommending a reinstall. If available, pin CODEX_BIN to a complete trusted CLI in that worker and repeat check. Never copy credentials or mix helpers across builds.
- Repeat `--require` for the actual method. word checks python-docx, plot checks matplotlib and Pillow, pdf checks PyMuPDF. git, latex, matlab and origin check CLI names on PATH. These are presence checks in the bridge environment. A separate interpreter, licensed GUI, COM service or host plugin needs its own check. Do not require a CLI if using another route.
- If the project is inaccessible, confirm worker paths and project mounts with the user. Never silently switch CLI, account, model, speed, sandbox or permission. Use a text-only task only when the user allows it.

## In the actual turn

Use the same arguments on exec or resume. For example, after the user authorizes writing, run in an interactive terminal

```sh
python scripts/bridge.py exec --workspace PROJECT --input data.csv --require plot --expect figures/Fig1.pdf --write --prompt "Plot the measured series with units. Save figures/Fig1.pdf and report the observations."
```

For a read-only test, use an existing small nonsensitive file under the target project. From this skill folder you can test the skill itself with the command below. Select the model, effort and speed before the turn. Use --non-git only for a known trusted non-Git folder.

```sh
python scripts/bridge.py exec --workspace . --input scripts/bridge.py --prompt "Read the specified script and name the supported modes."
```

- Repeat `--input` for essential regular files. The bridge computes a fresh challenge over the exact bytes and asks the worker to compute the same result using its local tools. The expected value is withheld. One turn, no automatic paid probe. This checks access to those bytes, not comprehension or the identity of the underlying mount. If the file changes mid-run, verify it again.
- Directory-only tasks use `--files`. Without explicit paths this requires a successful command or file-change event. It cannot establish which path was read. Treat `model_file_access=not_tested` as unknown. Do not use a search or a plain reply to attest access.
- Repeat `--expect` for required outputs, each distinct from inputs. Use fresh relative paths. Existing files must change in content. A bridge report (`--output`) is separate. Check basic Office ZIP/XML structure, PDF markers, raster signature (plus Pillow verification when available), SVG root or nonzero size. Never treat these checks as validation of scientific correctness, rendering quality, source provenance or journal compliance.
- The worker does not automatically retry. Avoid sending confidential material to an unapproved model backend.

## Integration and status

MCP uses the same arrays on codex_check and codex_run. Example arguments for codex_check

```json
{"inputs":["data.csv"],"expect":["figures/Fig1.pdf"],"require":["plot"]}
```

For codex_run add task, authorized write, and the user-selected model, effort, tier and confirmed flag. Server writes also need --allow-write. Poll pending jobs using codex_status. For review use codex_review or review with a Git target. Review checks tool events. Use exec for per-file proof. PowerShell mappings are -InputFile, -Expect, -Require and -Files. Use -Sandbox read-only for read-only exec in the legacy wrapper.

| Status | How to interpret it |
| --- | --- |
| preflight / options | Worker inspection or model catalog only. No model task. |
| selection_required / pending | Wait for the user's choice or poll the existing job. |
| blocked | Precondition failed before launch or a request was rejected. Read error and runtime.blockers. |
| failed | Process or turn failed or no complete reply. Inspect possible partial changes. |
| partial | Reply received but a tool failed, a diagnostic occurred, or evidence is incomplete. Inspect issues, artifacts and the reply. Even recovered errors are flagged conservatively. |
| replied | Response received without a failed check. No explicit path contract was verified. |
| checked | All declared file checks passed with no observed failure. Verify the substance independently. |

CLI exit codes are 0 for positive results, 1 for blocked or failed requests, 2 for syntax, 3 for selection, 4 for partial, and 124 for timeout. Never parse the reply alone as completion. For partial results the bridge does not save a successful --output report. Check the returned session and workspace before deciding whether to ask for a follow-up.

## 中文速查

在执行任务的 Agent 或 MCP 服务所在环境运行 check。路径均相对于项目目录。缺少挂载、找不到 CLI 或本地工具时先处理环境问题。不得复制登录文件、擅自切换账号或放宽沙箱。命令行的 --input、--expect、--require 均可重复，MCP 对应 inputs、expect、require 数组。仅列目录可传 --files 或 files=true。

check 只验证调用端。指定 --input 后，同一轮任务会核对真实文件的字节内容，无须另开一次付费测试。--expect 会核对交付物是否新增或发生内容变化，以及基础格式。partial 表示有异常或证据不足，即使已收到文字回复也要核查。replied 只表示收到答复。checked 只表示指定的文件核查通过，仍需复核论文证据、图表与排版。
