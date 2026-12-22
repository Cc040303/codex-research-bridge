"""Offline cross-agent regression tests, no login or model required."""
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile

scripts = Path(__file__).resolve().parents[1] / "codex-research-bridge/scripts"
sys.path.insert(0, str(scripts))
import bridge
import runtime_check
from evidence import Evidence
from outcome import collect


class Checks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        self.source = self.root/'data.csv'
        self.source.write_bytes(b"x,y\n0,2")
        self.plan = Evidence(self.root, [], [])

    def result(self, item=None, message="reply", files=False, stderr=b"", end=True):
        rows = [] if not item else [dict(type="item.completed", item=item)]
        rows.append(dict(type="item.completed", item=dict(type="agent_message", text=message)))
        if end:
            rows.append(dict(type="turn.completed"))
        events = BytesIO(b"\n".join(json.dumps(row).encode() for row in rows))
        return collect(events, BytesIO(stderr), 0, None, False, self.plan, files)

    def test_tools(self):
        for item in [dict(type="error", message="codex-code-mode-host missing"),
                     dict(type="command_execution", exit_code=1),
                     dict(type="mcp_tool_call", result={"isError": True}),
                     dict(type="file_change", status="failed")]:
            r = self.result(item)
            self.assertFalse(r["ok"])
            self.assertEqual(r["status"], "partial")
            self.assertEqual(r["failed_tools"], 1)
        self.assertFalse(self.result(stderr=b"failed to launch codex-code-mode-host")["ok"])
        self.assertEqual(self.result(end=False)["status"], "failed")

    def test_local_events(self):
        self.assertFalse(self.result(dict(type="mcp_tool_call", status="completed"),files=True)["ok"])
        self.assertFalse(self.result(files=True)["ok"])
        self.assertTrue(self.result(dict(type="command_execution",exit_code=0),files=True)["ok"])
        self.assertEqual(self.result()["status"],"replied")

    def test_read(self):
        self.plan = Evidence(self.root, ["data.csv"], [])
        proof = "BRIDGE_READ " + hashlib.sha256(self.plan.nonce.encode()+self.source.read_bytes()).hexdigest()
        self.assertNotIn(proof, self.plan.instructions())
        self.assertFalse(self.result(message=proof)["ok"])
        self.assertFalse(self.result(message="done")["ok"])
        result = self.result(message="done\n"+proof)
        self.assertEqual(result["model_file_access"],"verified")
        self.assertEqual(result["message"],"done")
        self.assertTrue(result["ok"])
        self.plan = Evidence(self.root, ["data.csv"], [])
        self.assertFalse(self.result(message="done\n"+proof)["ok"])

    def test_deliverables(self):
        dest = self.root/"out.docx"
        self.plan = Evidence(self.root, [], [dest.name])
        self.assertFalse(self.result()["ok"])
        for data in (b"", b"not a word document"):
            dest.write_bytes(data)
            self.assertFalse(self.result()["ok"])
        with zipfile.ZipFile(dest,"w") as z:
            z.writestr("word/document.xml","<document/>")
            z.writestr("[Content_Types].xml","<Types/>")
        self.assertEqual(self.result()["status"],"checked")
        self.plan = Evidence(self.root, [], [dest.name])
        self.assertFalse(self.result()["ok"])

    def test_formats(self):
        for name in ("Fig1.tif","a.svg","out.pdf","b.png"):
            self.plan = Evidence(self.root, [], [name])
            (self.root/name).write_bytes(b"not valid")
            self.assertFalse(self.result()["ok"])

    def test_paths(self):
        for value in ["../bad",str(self.source),".","folder/../../bad"]:
            with self.assertRaises(ValueError):
                Evidence(self.root, [], [value])
        with self.assertRaises(ValueError):
            Evidence(self.root, ["data.csv"], ["data.csv"])

    def test_block_before_model(self):
        with patch.object(bridge, "locate",return_value=[sys.executable]), patch("selection.discover") as lookup:
            for args in [dict(inputs=["missing"]),dict(expect=["out.docx"]),dict(inputs=["../outside"])]:
                self.assertEqual(bridge.dispatch("exec", self.root, prompt="test",**args)["status"], "blocked")
            lookup.assert_not_called()

    def test_worker(self):
        entry = self.root/("codex.exe" if os.name=="nt" else "codex")
        entry.write_bytes(b"test")
        with patch("runtime_check.sp.run") as proc, patch("runtime_check.shutil.which",return_value=None):
            proc.return_value.stdout = b"code_mode_host stable true"
            proc.return_value.returncode = 0
            def inspect(files, cmd=entry, require=()):
                return runtime_check.inspect_runtime([str(cmd)],self.root,None,require,files,False)
            self.assertTrue(inspect(True)["blockers"])
            self.assertFalse(inspect(False)["blockers"])
            self.assertTrue(inspect(False,require=["matlab"])["blockers"])
            self.assertFalse(inspect(True,self.root/"codex.js")["blockers"])
            proc.return_value.stdout = b"code_mode_host stable false"
            self.assertFalse(inspect(True)["blockers"])

    def test_host_lookup(self):
        root = self.root.resolve()
        ext = ".exe" if os.name == "nt" else ""
        host = "codex-code-mode-host" + ext
        cli = "codex" + ext

        def make(path):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"mock")
            path.chmod(0o755)
            return path

        entry = make(root / "bin" / cli)
        extra = make(root / "other" / host)
        resource = make(root / "codex-resources" / host)
        with patch("runtime_check.sp.run") as proc, patch.dict(os.environ, CODEX_HOME=str(root)), \
                patch("runtime_check.shutil.which", return_value=str(extra)):
            proc.return_value.stdout = b"code_mode_host stable true"
            proc.return_value.returncode = 0

            def check(path=entry):
                return runtime_check.inspect_runtime([str(path)], root, None, (), True, False)

            self.assertTrue(check()["blockers"])
            meta = root / "codex-package.json"
            meta.write_text("{}")
            self.assertFalse(check()["blockers"])
            self.assertEqual(check()["host_selected"], str(resource))
            sibling = make(entry.with_name(host))
            self.assertEqual(check()["host_selected"], str(resource))
            app = make(root / "CodexCLI.app/Contents/MacOS" / cli)
            self.assertEqual(check(app)["host_selected"], str(resource))
            with patch("runtime_check.os.access", side_effect=lambda path, mode: path != resource):
                self.assertTrue(check()["blockers"])
            standalone = make(root / "packages/standalone/releases/version" / cli)
            helper = make(standalone.parent / "codex-resources" / host)
            self.assertEqual(check(standalone)["host_selected"], str(helper))
            if os.name == "nt":
                win = make(root / cli)
                self.assertTrue(check(win)["blockers"])
                meta.write_text(json.dumps(dict(layoutVersion=1, entrypoint=cli)))
                self.assertEqual(check(win)["host_selected"], str(resource))
            resource.unlink()
            self.assertEqual(check(app)["host_selected"], str(sibling))
            self.assertFalse(check()["blockers"])

    def test_environment(self):
        with patch("runtime_check.platform.system",return_value="Linux"), \
             patch.dict(os.environ,WSL_DISTRO_NAME="sample",container="sample",SSH_TTY="sample"):
            self.assertEqual(runtime_check.environment()["environment_hints"],["wsl","container","ssh"])
        with patch("runtime_check.platform.system",return_value="Darwin"):
            self.assertEqual(runtime_check.environment()["system"],"Darwin")


if __name__ == "__main__":
    unittest.main()
