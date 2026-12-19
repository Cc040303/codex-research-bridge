import sys
from pathlib import Path
from threading import Event
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"codex-research-bridge/scripts"))
import server

server.root = Path.cwd()
server.args = SimpleNamespace(allow_write=True, non_git=False, timeout=30)
calls = []
gate = Event()

def fake(mode, root, **kw):
    calls.append(mode)
    assert gate.wait(12)
    return dict(ok=True, session_id="s", message="done")

server.dispatch = fake
first = server.codex_run("test")
assert first["pending"]
assert not server.codex_run("duplicate")["ok"]
gate.set()
assert server.codex_status(first["job_id"])["message"] == "done"
assert not server.codex_run("edit", True, "s")["ok"]
assert server.codex_run("continue", False, "s")["ok"]
assert calls == ["exec", "resume"]
print("Job polling, busy rejection and session continuity passed")
