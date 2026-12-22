"""Local preflight. Inspect only the current worker. No model call or configuration change."""
import importlib.util
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess as sp
import sys


def environment():
    system = platform.system()
    hints = []
    if system == "Linux":
        if "microsoft" in platform.release().lower() or os.getenv("WSL_DISTRO_NAME"):
            hints.append("wsl")
        if any(Path(x).exists() for x in ("/.dockerenv", "/run/.containerenv")) or os.getenv("container"):
            hints.append("container")
    if os.getenv("SSH_CONNECTION") or os.getenv("SSH_TTY"):
        hints.append("ssh")
    return dict(system=system, architecture=platform.machine(), environment_hints=hints,
                python=sys.version.split()[0], model_file_access="not_tested")


def capability(name):
    modules = {"word": ["docx"], "plot": ["matplotlib", "PIL"], "pdf": ["pymupdf"]}
    commands = {"latex": ["latexmk", "pdflatex", "xelatex", "lualatex"], "git": ["git"],
                "matlab": ["matlab"], "origin": ["Origin64", "Origin"]}
    if name in modules:
        return all(importlib.util.find_spec(m) is not None for m in modules[name])
    if name in commands:
        return any(shutil.which(c) for c in commands[name])
    raise ValueError(f"Unknown dependency {name}. Choose word, plot, pdf, latex, git, matlab or origin.")


def host_candidates(entry, host, root):
    """Mirror openai/codex install-context (rust-v0.164.0-alpha.9)."""
    folder = entry.parent
    metadata = "codex-package.json"
    package = None
    if os.name == "nt" and (folder / metadata).is_file():
        try:
            data = json.loads((folder / metadata).read_bytes())
            if (isinstance(data, dict) and type(data.get("layoutVersion")) is int
                    and data["layoutVersion"] == 1 and data.get("entrypoint") == entry.name):
                package = folder
        except (OSError, ValueError, RecursionError):
            pass
    binary = folder
    if package is None:
        outer = None
        if folder.name in ("bin", "codex-resources"):
            outer = folder.parent
        elif folder.parts[-3:] == ("CodexCLI.app", "Contents", "MacOS"):
            outer = folder.parents[2]
        if outer and (outer / "bin").is_dir() and (outer / metadata).is_file():
            package = outer
            binary = outer / "bin"
    if package is None:
        home = os.getenv("CODEX_HOME")
        base = (root / home if home else Path.home() / ".codex").resolve()
        if (base / "packages" / "standalone" / "releases") in folder.parents:
            package = folder
    paths = [package / "codex-resources" / host] if package else []
    return list(dict.fromkeys(paths + [binary / host, folder / host]))


def host_status(path):
    if not path.is_file():
        return "not_found"
    return "present" if os.access(path, os.X_OK) else "not_executable"


def inspect_runtime(cmd, root, profile, requires, file_job, writing):
    report = environment()
    issues, hints = [], []
    entry = Path(cmd[-1]).resolve()
    host = "codex-code-mode-host" + (".exe" if os.name == "nt" else "")
    sibling = entry.with_name(host)
    launcher = entry.suffix.lower() in {".js", ".cmd", ".ps1", ".bat", ".sh"}
    if not launcher:
        try:
            with entry.open("rb") as stream:
                launcher = stream.read(2) == b"#!"
        except OSError:
            launcher = True
    candidates = [] if launcher else host_candidates(entry, host, root)
    selected = next((path for path in candidates if path.is_file()), None)
    status = host_status(selected) if selected else "not_found"
    path_host = shutil.which(host)
    report.update(entry=str(entry), pinned=bool(os.getenv("CODEX_BIN")), launcher=launcher,
                  workspace=str(root), host_on_path=path_host, host_sibling=host_status(sibling),
                  host_candidates=[str(path) for path in candidates],
                  host_selected=str(selected) if selected else None,
                  host_status="unknown" if launcher else status,
                  caller_can_list=False, caller_write_hint=os.access(root, os.W_OK),
                  dependencies={key: capability(key) for key in requires}, hints=hints, blockers=issues)
    try:
        with os.scandir(root) as entries:
            next(entries, None)
        report["caller_can_list"] = True
    except OSError:
        issues.append("Worker cannot list the workspace. Check the project path and mount in this worker.")
    if writing and not report["caller_write_hint"]:
        issues.append("Workspace appears read-only. Choose a writable project for authorized edits.")
    for key, available in report["dependencies"].items():
        if not available:
            issues.append(f"Requested dependency unavailable to this worker: {key}. Check Python or PATH.")
    args = cmd + (["-p", profile] if profile else [])
    report["host_feature"] = "unknown"
    try:
        flags = sp.run(args + ["features", "list"], cwd=root, capture_output=True,
                       stdin=sp.DEVNULL, timeout=8)
        if not flags.returncode:
            for line in flags.stdout.decode(errors="replace").splitlines():
                row = line.split()
                if row[:1] == ["code_mode_host"] and row[-1] in ("true", "false"):
                    report["host_feature"] = row[-1]
    except (OSError, sp.TimeoutExpired):
        pass
    if launcher:
        hints.append("CLI launcher detected. Check its native package in this worker, not the launcher directory.")
    if status != "present" and report["host_feature"] != "false":
        advice = ("Cannot confirm an executable codex-code-mode-host in the CLI installation. "
                  "Check host_candidates in this worker or pin CODEX_BIN to a complete trusted CLI.")
        if (file_job and not launcher and report["host_feature"] == "true"
                and entry.name.lower() in ("codex", "codex.exe")):
            issues.append(advice)
        else:
            hints.append(advice)
    if report["host_feature"] == "unknown":
        hints.append("Feature list unavailable. Model file tools remain unverified.")
    if not launcher and path_host and (not selected or Path(path_host).resolve() != selected.resolve()):
        hints.append("PATH points to a different host directory. Verify the CLI and host belong together.")
    if report["environment_hints"]:
        hints.append("Verify project mounts and executable paths inside this worker.")
    return report
