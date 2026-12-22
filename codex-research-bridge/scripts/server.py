"""One local MCP server per project. No network listener."""
import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from threading import Lock
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from bridge import dispatch

server = FastMCP("codex-research-bridge")
pool = ThreadPoolExecutor(max_workers=1)
lock = Lock()
jobs = {}
sessions = {}


@server.tool()
def codex_check(inputs: list[str] | None = None, expect: list[str] | None = None,
                require: list[str] | None = None, files: bool = False) -> dict[str, object]:
    """Check project paths without a model. May install a verified private Codex CLI unless repair is disabled."""
    report = dispatch("check", root, inputs=inputs, expect=expect, require=require, files=files)
    if expect and not args.allow_write:
        report.update(ok=False, status="blocked", error="This server is read-only.")
    return dict(report, workspace=str(root), allow_write=args.allow_write)


@server.tool()
def codex_options() -> dict[str, object]:
    """May repair the CLI. List account models, efforts and speeds. Present them and wait for the user's choice."""
    return dispatch("options", root)


@server.tool()
def codex_run(task: str, write: bool = False, session_id: str = "",
              journal: str = "", article_type: str = "", stage: str = "initial", offline: bool = False,
              model: str = "", effort: str = "", tier: str = "", confirmed: bool = False,
              inputs: list[str] | None = None, expect: list[str] | None = None,
              require: list[str] | None = None, files: bool = False) -> dict[str, object]:
    """Run a task, optionally continuing a session from this server with unchanged permission.
    First call codex_options and ask the user. Set confirmed=true only for this user's explicit selection.
    Specify relative inputs for same-turn read verification and expect for required workspace outputs.
    Use files=true for directory tasks. Partial results must be inspected before retrying.
    Set journal for author instructions, writing, figures or layout. Uses live public search unless offline.
    If pending, use codex_status with the job_id. Never resubmit to poll."""
    if not task.strip():
        return {"ok": False, "status": "blocked", "error": "Empty task"}
    if write and not args.allow_write:
        return {"ok": False, "status": "blocked", "error": "Server is read-only"}
    with lock:
        if session_id and sessions.get(session_id) != write:
            return {"ok": False, "status": "blocked", "error": "Unknown session or permission change"}
    return submit("resume" if session_id else "exec", write, prompt=task, session=session_id or None,
                  journal=journal, article_type=article_type or ("unspecified" if journal else ""),
                  stage=stage, offline=offline, inputs=inputs, expect=expect, require=require, files=files,
                  model=model, effort=effort, tier=tier, confirmed=confirmed)


@server.tool()
def codex_review(commit: str = "", base: str = "", model: str = "", effort: str = "",
                 tier: str = "", confirmed: bool = False) -> dict[str, object]:
    """Read-only Git review. Ask via codex_options first. Pass confirmed=true after the user selects all three."""
    if commit and base:
        return {"ok": False, "status": "blocked", "error": "Choose commit or base"}
    return submit("review", False, commit=commit, base=base, model=model, effort=effort, tier=tier, confirmed=confirmed)


def submit(mode, write, **kwargs):
    with lock:
        if any(not f.done() for f, _ in jobs.values()):
            return {"ok": False, "status": "blocked", "error": "Busy. Wait for current job."}
        if len(jobs) >= 32:
            del jobs[next(iter(jobs))]
        key = uuid4().hex
        jobs[key] = (pool.submit(dispatch, mode, root, write=write, timeout=args.timeout,
                                 non_git=args.non_git and mode != "review", **kwargs), write)
    return codex_status(key, 5)


@server.tool()
def codex_status(job_id: str, wait_seconds: int = 15) -> dict[str, object]:
    """Get current or completed result. Wait 0-25 seconds. Jobs live in this server only."""
    with lock:
        if job_id not in jobs:
            return {"ok": False, "status": "blocked", "error": "Unknown or expired job"}
        future, write = jobs[job_id]
    try:
        result = future.result(timeout=max(0, min(25, wait_seconds)))
    except TimeoutError:
        return {"pending": True, "status": "pending", "job_id": job_id}
    if (result.get("ok") or result.get("status") == "partial") and result.get("session_id"):
        with lock:
            sessions[result["session_id"]] = write
    return dict(result, pending=False, job_id=job_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--allow-write", action="store_true")
    parser.add_argument("--non-git", action="store_true")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    root = args.workspace.resolve(strict=True)
    if not root.is_dir() or args.timeout <= 0:
        parser.error("Invalid workspace or timeout")
    server.run(transport="stdio")
