"""Local Codex adapter. Python 3.10+, standard library."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time
import uuid

from evidence import Evidence
from outcome import collect, safe_error
from runtime_check import environment, inspect_runtime

WIN = os.name == "nt"


class MissingCLI(ValueError):
    pass


def locate():
    pinned = os.getenv("CODEX_BIN")
    if pinned:
        path = Path(pinned)
        if not path.is_absolute() or not path.is_file():
            raise ValueError("CODEX_BIN must be an existing absolute path")
    else:
        paths = [p for p in os.get_exec_path() if Path(p).is_absolute()
                 and Path(p).resolve() != Path.cwd().resolve()]
        found = shutil.which("codex", path=os.pathsep.join(paths))
        if found:
            path = Path(found).absolute()
            if path.parent.resolve() == Path.cwd().resolve():
                raise ValueError("Set CODEX_BIN outside current directory")
        elif WIN and os.getenv("LOCALAPPDATA"):
            root = Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin"
            path = max(root.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, default=None)
        else:
            path = None
        if not path:
            raise MissingCLI("Codex unavailable. Set CODEX_BIN to its absolute path.")
    if WIN and path.suffix.lower() != ".exe":
        js = path.parent / "node_modules/@openai/codex/bin/codex.js"
        node = shutil.which("node.exe")
        if not js.is_file() or not node or Path(node).resolve().parent == Path.cwd().resolve():
            raise ValueError("Use CODEX_BIN pointing to codex.exe or install npm Codex with Node")
        return [node, str(js)]
    return [str(path)]


def stop(proc):
    if WIN:
        try:
            sp.run([str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"),
                    "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=5)
        except (OSError, sp.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=5)


def dispatch(mode, workspace=".", prompt="", write=False, timeout=900,
             session=None, commit=None, base=None, model=None, effort=None,
             tier=None, non_git=False, ephemeral=False, output=None, profile=None, journal="", article_type="", stage="initial", offline=False,
             confirmed=False, interactive=False, inputs=(), expect=(), require=(), files=False):
    start = time.monotonic()
    launched = False
    try:
        try:
            root = Path(workspace).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError("Workspace unavailable. Check the mount in this worker.") from exc
        inputs, expect, require = inputs or (), expect or (), require or ()
        file_job = bool(files or inputs or expect or write or mode == "review")
        if mode in ("options", "review") and (inputs or expect):
            raise ValueError("Use exec, resume or check for file contracts.")
        if expect and mode != "check" and not write:
            raise ValueError("Expected workspace outputs require authorized --write.")
        if mode == "options" and (files or require):
            raise ValueError("Use check to inspect the worker.")
        if not root.is_dir() or timeout <= 0 or mode not in ("check", "options", "exec", "review", "resume"):
            raise ValueError("Invalid workspace, timeout or mode")
        if (article_type or stage != "initial" or offline) and not journal.strip():
            raise ValueError("Provide a journal for journal options")
        if journal:
            if not journal.strip() or mode not in ("exec", "resume") or not stage.strip():
                raise ValueError("Journal mode requires exec/resume, title and stage")
            if not prompt.strip():
                raise ValueError("Supply a nonempty task")
            if prompt.strip():
                from journal import prepare
                prompt = prepare(journal, article_type, stage, offline, prompt, write)
        if os.getenv("CODEX_BRIDGE_CHILD") and mode != "check":
            raise ValueError("Nested bridge calls disabled")
        runtime = environment()
        allow_repair = (os.getenv("CODEX_BRIDGE_REPAIR", "auto") in ("auto", "local")
                        and not os.getenv("CODEX_BRIDGE_CHILD"))
        action = None
        try:
            try:
                cmd = locate()
            except MissingCLI:
                if not allow_repair:
                    raise
                from repair import recover
                cmd, action = recover(root, offline)
            # Keep the model selection gate ahead of subprocesses for custom launchers.
            native = Path(cmd[-1]).name.lower() in ("codex", "codex.exe")
            if mode == "check" or native or action:
                runtime = inspect_runtime(cmd, root, profile, require, file_job, bool(write or expect))
                if (allow_repair and not action and native and not runtime["launcher"]
                        and runtime["host_feature"] == "true" and runtime["host_status"] != "present"):
                    from repair import recover
                    previous = runtime["entry"]
                    cmd, action = recover(root, offline)
                    runtime = inspect_runtime(cmd, root, profile, require, file_job, bool(write or expect))
                    runtime.update(original_entry=previous, pinned=False)
                if action:
                    runtime["repair"] = action
                    if runtime["host_status"] != "present":
                        raise ValueError("Replacement Codex failed host preflight")
        except (ValueError, OSError, RuntimeError) as exc:
            return dict(ok=False, status="blocked", runtime=runtime, error=safe_error(exc))
        if mode == "check":
            version = sp.run(cmd + ["--version"], cwd=root, capture_output=True, timeout=10, stdin=sp.DEVNULL)
            problems = runtime["blockers"]
            if version.returncode:
                problems.append("Cannot run CLI version check. Verify CODEX_BIN.")
            try:
                Evidence(root, inputs, expect)
            except (ValueError, OSError, RuntimeError) as exc:
                problems.append(safe_error(exc))
            return dict(ok=not problems, status="blocked" if problems else "preflight",
                        cli=cmd, version=version.stdout.decode(errors="replace").strip()[:160],
                        runtime=runtime, error=" ".join(problems) or None)
        from selection import discover, choose
        if mode == "options":
            return dict(ok=True, status="options", models=discover(cmd, root, profile), repair=action)
        if mode == "review":
            if write or prompt or non_git or (commit and base):
                raise ValueError("Review is read-only and requires one Git target")
        elif not prompt.strip() or commit or base:
            raise ValueError("Supply a nonempty task without review flags")
        if bool(session) != (mode == "resume") or (ephemeral and session):
            raise ValueError("Resume requires a persistent session UUID")
        if session:
            session = str(uuid.UUID(session))
        target = Path(output).absolute() if output else None
        if target and (target.exists() or target.is_symlink()):
            raise ValueError("Output exists. Choose a fresh report path.")
        if target and any(target.resolve() == (root / name).resolve() for name in expect):
            raise ValueError("Use a separate path for --output and --expect.")
        evidence = Evidence(root, inputs, expect)
        selected = choose(discover(cmd, root, profile), model, effort, tier, confirmed, interactive)
        if not selected["ok"]:
            return dict(selected, status="selection_required")
        choice = selected["selection"]
        model, effort, tier = choice["model"], choice["effort"], choice["tier"]
        if "blockers" not in runtime:
            runtime = inspect_runtime(cmd, root, profile, require, file_job, write)
        if runtime["blockers"]:
            return dict(ok=False, status="blocked", runtime=runtime, error=" ".join(runtime["blockers"]))
        if files and mode != "review":
            prompt += "\n\nUse local project tools. If unable to access the workspace, report the failure."
        prompt += evidence.instructions()
        if target:
            target.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["exec", "-C", str(root), "-s", "workspace-write" if write else "read-only", "--json"]
        for flag, value in (("-m", model), ("-p", profile)):
            if value:
                cmd += [flag, value]
        for name, value in (("model_reasoning_effort", effort), ("service_tier", tier)):
            if value:
                cmd += ["-c", name + "=" + json.dumps(value)]
        if journal:
            cmd += ["-c", 'web_search="disabled"' if offline else 'web_search="live"']
        if non_git:
            cmd.append("--skip-git-repo-check")
        if ephemeral:
            cmd.append("--ephemeral")
        if mode == "review":
            cmd += ["review"]
            cmd += ["--commit", commit] if commit else ["--base", base] if base else ["--uncommitted"]
        elif session:
            cmd += ["resume", session, "-"]
        else:
            cmd += ["-"]
        env = dict(os.environ, CODEX_BRIDGE_CHILD="1")
        with tempfile.TemporaryFile() as events, tempfile.TemporaryFile() as err:
            proc = sp.Popen(cmd, cwd=root, env=env, stdin=sp.PIPE, stdout=events, stderr=err,
                            start_new_session=not WIN)
            launched = True
            try:
                proc.communicate(prompt.encode("utf-8"), timeout=timeout)
            except BaseException:
                stop(proc)
                raise
            result = collect(events, err, proc.returncode, session, ephemeral, evidence,
                             require_tools=file_job and not (inputs or expect))
            result.update(selection=choice, runtime=runtime, seconds=round(time.monotonic()-start, 3))
            if inputs:
                runtime["model_file_access"] = result["model_file_access"]
            if result["ok"] and target:
                try:
                    if not result.get("message"):
                        raise OSError("No report text received")
                    with target.open("x", encoding="utf-8") as out:
                        out.write(result.get("message", ""))
                    result["output"] = str(target)
                except OSError as exc:
                    result.update(ok=False, status="partial", error=f"Task returned, report save failed: {exc}")
            return result
    except sp.TimeoutExpired:
        return dict(ok=False, status="failed", error="Timeout. Inspect partial changes before retrying.", timeout=True)
    except (ValueError, OSError, RuntimeError) as exc:
        return dict(ok=False, status="failed" if launched else "blocked", error=safe_error(exc))


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=(
        "Missing CLI or required host triggers private installation. "
        "Set CODEX_BRIDGE_REPAIR=local for local lookup only, off to disable."))
    p.add_argument("mode", choices=["check", "options", "exec", "review", "resume"])
    p.add_argument("--workspace", default=".")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--brief", type=Path)
    source.add_argument("--prompt")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--base")
    group.add_argument("--commit")
    for flag in ("model", "effort", "tier", "session", "profile", "output"):
        p.add_argument("--" + flag)
    for flag in ("write", "non-git", "ephemeral"):
        p.add_argument("--" + flag, action="store_true")
    p.add_argument("--files", action="store_true", help="Require local tool evidence for file-oriented work")
    p.add_argument("--input", dest="inputs", action="append", help="Relative input to verify in this turn, repeatable")
    p.add_argument("--expect", action="append", help="New or changed workspace output, repeatable")
    p.add_argument("--require", action="append", help="Required worker capability, repeatable")
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--confirmed", action="store_true",
                   help="Only after user selected all three current account options for this invocation")
    p.add_argument("--journal", default="")
    p.add_argument("--article-type", default="unspecified")
    p.add_argument("--stage", default="initial")
    p.add_argument("--offline", action="store_true", help="Disable native web search in journal mode")
    a = vars(p.parse_args())
    if not a["journal"] and a["article_type"] == "unspecified":
        a["article_type"] = ""
    brief = a.pop("brief")
    try:
        if brief:
            a["prompt"] = brief.read_text(encoding="utf-8-sig")
        elif a["prompt"] is None:
            if a["mode"] in ("exec", "resume"):
                if sys.stdin.isatty():
                    raise ValueError("Pass --brief, --prompt or closed stdin")
                a["prompt"] = sys.stdin.buffer.read().decode("utf-8-sig")
            else:
                a["prompt"] = ""
        result = dispatch(**a, interactive=sys.stdin.isatty() and sys.stderr.isatty())
    except (ValueError, OSError) as e:
        result = dict(ok=False, status="blocked", error=safe_error(e))
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode())
    if result["ok"]:
        return 0
    if result.get("timeout"):
        return 124
    if result.get("selection_required"):
        return 3
    return 4 if result.get("status") == "partial" else 1


if __name__ == "__main__":
    sys.exit(main())
