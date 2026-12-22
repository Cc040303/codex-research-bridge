"""Recover a missing Codex host without modifying the calling agent or its credentials."""
import base64
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import urllib.request

from runtime_check import host_candidates, host_status

VERSION = "0.179.0"
EXE = ".exe" if os.name == "nt" else ""
CLI = "codex" + EXE
HOST = "codex-code-mode-host" + EXE


def target():
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    if not arch or sys.platform not in ("linux", "darwin", "win32"):
        raise ValueError("Unsupported Codex platform. Set CODEX_BIN to a complete trusted CLI.")
    return sys.platform + "-" + arch


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Refusing redirected Codex download")


def download(key, archive, integrity):
    url = f"https://registry.npmjs.org/@openai/codex/-/codex-{VERSION}-{key}.tgz"
    digest = hashlib.sha512()
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(url, timeout=60) as response, archive.open("xb") as out:
        if response.geturl() != url:
            raise ValueError("Unexpected Codex download origin")
        while chunk := response.read(1024 * 1024):
            if out.tell() + len(chunk) > 512 * 1024**2:
                raise ValueError("Codex download too large")
            digest.update(chunk)
            out.write(chunk)
    if "sha512-" + base64.b64encode(digest.digest()).decode() != integrity:
        raise ValueError("Official Codex archive integrity check failed")


def extract(archive, dest):
    total = 0
    with tarfile.open(archive, "r:gz") as package:
        for member in package:
            names = member.name.split("/")
            if (names[0] != "package" or any(n in ("", ".", "..") or ":" in n or chr(92) in n
                                            for n in names) or not (member.isfile() or member.isdir())):
                raise ValueError("Unsafe Codex archive member")
            if member.isdir():
                continue
            total += member.size
            if total > 1024**3:
                raise ValueError("Codex package too large")
            path = dest.joinpath(*names)
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as source, path.open("xb") as out:
                shutil.copyfileobj(source, out)
            path.chmod(0o755 if member.mode & 0o111 or path.name in (CLI, HOST) else 0o644)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def candidates(base, relative, root):
    yield base / relative
    for sibling in base.parent.glob(base.name + "-recovery-*"):
        yield sibling / relative
    npm = relative.relative_to("package")
    alias = "@openai/codex-" + target()
    home = Path.home()
    for folder in os.get_exec_path():
        path = Path(folder)
        if path.is_absolute() and path.resolve() not in (root, Path.cwd().resolve()):
            yield path / CLI
            for modules in (path / "node_modules", path.parent / "lib/node_modules"):
                yield modules / "@openai/codex" / npm
                yield modules / alias / npm
                yield modules / "@openai/codex/node_modules" / alias / npm
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        yield from (Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin").glob("*/codex.exe")
    for folder in (home / ".local/bin", home / ".codex/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
        yield folder / CLI
    codex_home = Path(os.getenv("CODEX_HOME") or home / ".codex")
    for pattern in ("*/bin/", "*/"):
        yield from (codex_home / "packages/standalone/releases").glob(pattern + CLI)


def valid(entry, root, hashes):
    try:
        if host_status(entry) != "present":
            return False
        host = next((p for p in host_candidates(entry, HOST, root) if p.is_file()), None)
        if not host or host_status(host) != "present":
            return False
        pair = (sha256(entry), sha256(host))
        # Also accept the Authenticode-verified OpenAI Windows desktop build.
        desktop = ("d16db4bf23e2cb0bac36c326dbb3d36a391157c22d8f2fe4e078da11613570ce",
                   "22b03d267af5a4f1113181e1b850e4117eed3e03a74be2bd25a3fcb6cac2af67")
        if pair != (hashes[CLI], hashes[HOST]) and not (target() == "win32-x64" and pair == desktop):
            return False
        result = sp.run([str(entry), "--version"], cwd=entry.parent, capture_output=True,
                        timeout=10, stdin=sp.DEVNULL)
        return result.returncode == 0 and result.stdout.strip().split()[-1:] == [VERSION.encode()]
    except (OSError, sp.TimeoutExpired):
        return False


@contextmanager
def install_lock(path):
    """Keep overlapping agents from downloading the same package concurrently."""
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Codex installation busy or lock unavailable. Run check again later.") from exc
        yield


def recover(root, offline=False):
    key = target()
    manifest = json.loads(Path(__file__).with_name("official.json").read_text(encoding="utf-8"))
    if key not in manifest:
        raise ValueError("No verified Codex package for this platform")
    spec = manifest[key]
    hashes = {Path(name).name: digest for name, digest in spec["files"].items()}
    relative = next(Path(name) for name in spec["files"] if Path(name).name == CLI)
    base = Path.home() / ".codex-research-bridge" / (VERSION + "-" + key)
    seen = set()
    for path in candidates(base, relative, root):
        try:
            entry = path.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if entry in seen or (base.parent not in entry.parents and root in entry.parents):
            continue
        seen.add(entry)
        if valid(entry, root, hashes):
            return [str(entry)], "reused"
    if offline or os.getenv("CODEX_BRIDGE_REPAIR", "auto") == "local":
        raise ValueError("No verified complete Codex found. Downloads disabled.")
    base.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with install_lock(base.parent / (base.name + ".lock")):
        for number in range(5):
            destination = base if not number else base.with_name(base.name + f"-recovery-{number}")
            if not destination.exists() and not destination.is_symlink():
                return install(key, spec, destination, relative, root, hashes)
            if valid(destination / relative, root, hashes):
                return [str(destination / relative)], "reused"
        raise ValueError("Multiple invalid installations. Inspect the private CLI directory.")


def install(key, spec, base, relative, root, hashes):
    try:
        with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
            archive = Path(tmp) / "codex.tgz"
            stage = Path(tmp) / "stage"
            download(key, archive, spec["integrity"])
            extract(archive, stage)
            if not valid(stage / relative, root, hashes):
                raise ValueError("Downloaded Codex failed the CLI and host checks")
            try:
                stage.rename(base)
            except OSError:
                if not valid(base / relative, root, hashes):
                    raise
                return [str(base / relative)], "reused"
    except (tarfile.TarError, EOFError, OSError, http.client.HTTPException) as exc:
        raise ValueError("Private Codex installation failed. Check network, disk and worker permissions. "
                         "Set CODEX_BIN to a complete trusted CLI.") from exc
    return [str(base / relative)], "installed"
