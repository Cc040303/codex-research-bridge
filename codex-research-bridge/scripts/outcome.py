"""Interpret the event stream without forwarding command output or raw logs."""
import json
import re


def safe_error(value):
    s = str(value)
    s = re.sub(r"(?i)(bearer\s+|sk-|gh[pousr]_|github_pat_)[\w./+=-]+", "[redacted]", s)
    s = re.sub(r"""(?i)(token|secret|password|api[_-]?key)["']*[\s:=]+["']*[^,;\s"']+""",
               r"\1=[redacted]", s)
    return s[-1000:]


def hint(text):
    text = str(text).lower()
    if "codex-code-mode-host" in text or "code_mode_host" in text:
        return "Check the matching codex-code-mode-host installation and PATH in this worker."
    if "permission denied" in text or "access is denied" in text:
        return "Check project permissions and sandbox scope. Do not escalate automatically."
    if "no such file" in text or "cannot find the path" in text:
        return "Check the path and workspace mount inside the worker."
    return "Inspect the tool failure locally before retrying."


def collect(events, err, code, session, ephemeral, evidence, require_tools=False):
    events.seek(0)
    reply, failure, usage, finished = "", None, None, False
    issues, tool_count, failed_count, local_count = [], 0, 0, 0
    for line in events:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            issues.append("Malformed CLI event.")
            continue
        if not isinstance(event, dict):
            issues.append("Malformed CLI event.")
            continue
        kind = event.get("type")
        if kind == "thread.started":
            session = event.get("thread_id")
        elif kind == "turn.completed":
            finished = True
            usage = event.get("usage")
        elif kind == "turn.failed":
            failure = event.get("error") or "turn.failed"
        elif kind == "error":
            issues.append("CLI error event. " + hint(event.get("message", "")))
        elif kind in ("item.completed", "item.failed"):
            item = event.get("item")
            if not isinstance(item, dict):
                issues.append("Malformed CLI item.")
                continue
            typ = str(item.get("type", "unknown"))
            if typ == "agent_message" and isinstance(item.get("text"), str):
                reply = item["text"]
            if typ in ("command_execution", "mcp_tool_call", "file_change", "dynamic_tool_call", "code_mode"):
                tool_count += 1
            result = item.get("result")
            failed = (typ == "error" or kind == "item.failed" or item.get("status") in
                      ("failed", "error", "cancelled", "canceled", "declined", "denied", "aborted")
                      or item.get("exit_code") not in (0, None) or bool(item.get("error"))
                      or item.get("success") is False or item.get("isError") is True
                      or (isinstance(result, dict) and (result.get("isError") or result.get("is_error"))))
            if not failed and typ in ("command_execution", "file_change") and (
                    item.get("status") in ("completed", "succeeded") or item.get("exit_code") == 0):
                local_count += 1
            if failed:
                failed_count += 1
                name = typ if re.fullmatch("[a-z_]{1,50}", typ) else "tool"
                detail = hint(item.get("error") or item.get("aggregated_output") or item.get("message") or result)
                issues.append(f"{name} failed. {detail}")
    err.seek(max(0, err.tell()-8192))
    stderr = err.read().decode(errors="replace")
    if any("codex-code-mode-host" in line and any(s in line for s in
           ("failed", "not found", "missing", "cannot", "no such", "unavailable"))
           for line in stderr.lower().splitlines()):
        issues.append(hint("codex-code-mode-host"))
    if require_tools and not local_count:
        issues.append("No local tool event observed. Verify project access before accepting the result.")
    has_reply = bool(reply.strip())
    reply, access, artifacts, checks = evidence.verify(reply)
    issues.extend(checks)
    if has_reply and not reply.strip():
        issues.append("Read proof returned without a task response.")
    fatal = bool(code or failure or not has_reply or not finished)
    if fatal:
        reason = failure or (hint(stderr) if stderr.strip() else "") or (
            f"CLI exit {code}" if code else "Incomplete CLI turn or missing final reply.")
        issues.insert(0, safe_error(reason))
    issues = list(dict.fromkeys(issues))
    status = ("failed" if fatal else "partial" if issues else
              "checked" if evidence.inputs or evidence.expected else "replied")
    out = dict(ok=not issues, status=status, exit_code=code, session_id=None if ephemeral else session,
               usage=usage, tool_events=tool_count, local_events=local_count, failed_tools=failed_count, artifacts=artifacts,
               model_file_access=access, issues=issues[:20])
    if reply:
        out["message"] = reply
    if issues:
        out["error"] = " ".join(issues[:4])
    return out
