# Codex Research Bridge

[简体中文](README.zh-CN.md) · [Skill](codex-research-bridge/SKILL.md) · [Journal sources](codex-research-bridge/references/venues.md) · [Layout](codex-research-bridge/references/layout.md)

Codex Research Bridge lets AI agents use your own Codex CLI to prepare a manuscript for a target journal. Choose the model, reasoning effort, and speed before each run.

## What you can do

- **Check journal requirements.** Specify a journal, article type, and submission stage. Ask for links to the official instructions and a list of requirements that still need verification.
- **Draft and reformat manuscripts.** Adapt a paper to a new journal, check claims against the evidence, and follow the journal’s Word or LaTeX template.
- **Prepare scientific figures.** Plot numeric CSV data, export vector or raster files, and check dimensions and effective resolution at the intended print size.
- **Review before submission.** Compare the manuscript and figures against the journal’s requirements, flag missing items, and review changes in Git.

## Quick start

Use Python 3.10+ and a signed-in [Codex CLI](https://developers.openai.com/codex/cli/). Copy the inner `codex-research-bridge` directory into your agent's skills folder or run these commands from the repository root.

```sh
python codex-research-bridge/scripts/bridge.py check
python codex-research-bridge/scripts/bridge.py options
python codex-research-bridge/scripts/bridge.py exec --journal "Science Robotics" --article-type "Research Article" --stage initial --prompt "Check manuscript order and combined limits on figures, tables and movies. Cite the official guidelines."
```

Choose by number in the terminal and confirm, or enter `q` to cancel. Noninteractive hosts must present the account catalog and pass the user's choices with `--model`, `--effort`, `--tier` and `--confirmed`. Missing confirmation returns exit code 3. Fast service may consume extra usage. The CLI must support the app-server model catalog.

## Integration

For MCP stdio install `mcp>=1.20,<2` and run `python codex-research-bridge/scripts/server.py --workspace PROJECT`. Call codex_options before codex_run or codex_review. Poll pending jobs with codex_status. Writes require server and request opt-in. The legacy PowerShell exec wrapper defaults to workspace write.

See the [workflow](codex-research-bridge/references/workflow.md) for sourcing, evidence and figure checks. The optional helpers support simple single-section DOCX files with python-docx 1.2 and numeric CSV plots with Matplotlib 3.8+ and Pillow. Recheck current official guidance for each journal. Offline mode disables journal search but still uses the configured model backend. Keep credentials and restricted research material out of prompts and commits.

## Tests

Run `python tests/test_bridge.py` for mocked CLI checks. With the MCP SDK installed, run `python tests/test_jobs.py` and `python tests/test_mcp.py`. The latter needs a signed-in CLI for account discovery and checks that unconfirmed jobs stop before inference.

Derived from [Codex Bridge](https://github.com/Cc040303/antigravity-codex-work-skill). [MIT license](LICENSE).
