"""No network, login or model needed."""
from pathlib import Path
import io
import json
import base64
import os
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codex-research-bridge/scripts"))
import bridge
import repair


class Repairs(unittest.TestCase):
    def setUp(self):
        bridge.environment()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for context in (patch.object(Path, "home", return_value=self.root),
                        patch.dict(os.environ, CODEX_BRIDGE_REPAIR="auto", CODEX_BRIDGE_CHILD="")):
            context.start()
            self.addCleanup(context.stop)

    def test_manifest(self):
        specs = json.loads((Path(repair.__file__).parent / "official.json").read_text())
        self.assertEqual(set(specs), {osname + "-" + arch for osname in ("linux", "win32", "darwin")
                                      for arch in ("x64", "arm64")})
        for key, spec in specs.items():
            self.assertTrue(spec["integrity"].startswith("sha512-"))
            self.assertEqual(len(base64.b64decode(spec["integrity"][7:], validate=True)), 64)
            ext = ".exe" if key.startswith("win32") else ""
            self.assertEqual({Path(path).name for path in spec["files"]},
                             {"codex" + ext, "codex-code-mode-host" + ext})
            for digest in spec["files"].values():
                self.assertEqual(len(bytes.fromhex(digest)), 32)

    def test_check_repair(self):
        missing = dict(launcher=False, host_feature="true", host_status="not_found",
                       entry="broken", blockers=["missing"])
        healthy = dict(host_status="present", blockers=[])
        with patch("bridge.locate", return_value=[repair.CLI]), \
             patch("bridge.inspect_runtime", side_effect=[missing, healthy]) as inspect, \
             patch("repair.recover", return_value=(["replacement"], "reused")) as recover, \
             patch("bridge.sp.run", return_value=Mock(returncode=0, stdout=b"codex")), \
             patch("selection.discover") as discover:
            result = bridge.dispatch("check", self.root, files=True)
            self.assertTrue(result["ok"])
            self.assertEqual(result["runtime"]["repair"], "reused")
            self.assertEqual(inspect.call_count, 2)
            recover.assert_called_once_with(self.root, False)
            discover.assert_not_called()

    def test_options_and_selection(self):
        with patch("bridge.locate", side_effect=bridge.MissingCLI()), \
             patch("bridge.inspect_runtime", return_value=dict(host_status="present", blockers=[])), \
             patch("repair.recover", return_value=(["complete"], "installed")), \
             patch("selection.discover", return_value=[]) as discover:
            self.assertTrue(bridge.dispatch("options", self.root)["ok"])
            discover.assert_called_once_with(["complete"], self.root, None)
            result = bridge.dispatch("exec", self.root, prompt="task")
            self.assertEqual(result["status"], "selection_required")

    def test_off(self):
        with patch.dict(os.environ, CODEX_BRIDGE_REPAIR="off"), \
             patch("bridge.locate", side_effect=bridge.MissingCLI()), patch("repair.recover") as recover:
            self.assertEqual(bridge.dispatch("check", self.root)["status"], "blocked")
            recover.assert_not_called()

    def test_ambiguous_or_disabled(self):
        for feature, launcher in [("unknown", False), ("false", False), ("true", True)]:
            runtime = dict(launcher=launcher, host_feature=feature, host_status="not_found", blockers=[])
            with patch("bridge.locate", return_value=[repair.CLI]), \
                 patch("bridge.inspect_runtime", return_value=runtime), patch("repair.recover") as recover, \
                 patch("bridge.sp.run", return_value=Mock(returncode=0, stdout=b"codex")):
                bridge.dispatch("check", self.root)
                recover.assert_not_called()

    def test_offline(self):
        with patch("repair.candidates", return_value=[]), patch("repair.download") as download:
            with self.assertRaisesRegex(ValueError, "disabled"):
                repair.recover(self.root, True)
            with patch.dict(os.environ, CODEX_BRIDGE_REPAIR="local"):
                with self.assertRaisesRegex(ValueError, "disabled"):
                    repair.recover(self.root)
            download.assert_not_called()

    def test_bad_hash(self):
        response = io.BytesIO(b"invalid")
        response.geturl = lambda: "https://registry.npmjs.org/@openai/codex/-/codex-0.179.0-linux-x64.tgz"
        with patch("repair.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = response
            with self.assertRaisesRegex(ValueError, "integrity"):
                repair.download("linux-x64", self.root / "archive", "bad")

    def test_unsafe_tar(self):
        archive = self.root / "archive"
        for name, kind in [("package/../outside", tarfile.REGTYPE), ("package/link", tarfile.SYMTYPE)]:
            with tarfile.open(archive, "w:gz") as tar:
                info = tarfile.TarInfo(name)
                info.type = kind
                tar.addfile(info)
            with self.assertRaises(ValueError):
                repair.extract(archive, self.root / "dest")

    def test_concurrent_install(self):
        lock = self.root / "test.lock"
        with repair.install_lock(lock):
            with self.assertRaisesRegex(ValueError, "busy"):
                with repair.install_lock(lock):
                    self.fail("Duplicate lock")
        with repair.install_lock(lock):
            pass

    def test_failed_download_cleanup(self):
        with patch("repair.candidates", return_value=[]), \
             patch("repair.download", side_effect=OSError("network unavailable")), \
             patch("repair.extract") as extract:
            with self.assertRaisesRegex(ValueError, "installation failed"):
                repair.recover(self.root)
            extract.assert_not_called()
            self.assertFalse(any(p.is_dir() for p in (self.root / ".codex-research-bridge").iterdir()))

    def test_no_execution_before_hash(self):
        entry = self.root / repair.CLI
        for path in (entry, self.root / repair.HOST):
            path.write_bytes(b"invalid")
            path.chmod(0o755)
        with patch("repair.sp.run") as run:
            self.assertFalse(repair.valid(entry, self.root, {repair.CLI: "", repair.HOST: ""}))
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
