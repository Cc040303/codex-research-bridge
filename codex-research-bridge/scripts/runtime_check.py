"""Local preflight. Inspect only the current worker. No model call or configuration change."""
import importlib.util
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
    status = "not_found"
    if sibling.is_file():
        status = "present" if os.access(sibling, os.X_OK) else "not_executable"
    path_host = shutil.which(host)
    report.update(entry=str(entry), pinned=bool(os.getenv("CODEX_BIN")), launcher=launcher,
                  workspace=str(root), host_on_path=path_host, host_sibling=status,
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
        advice = ("Cannot confirm codex-code-mode-host beside the CLI. Check the complete matching "
                  "installation and worker PATH or pin CODEX_BIN to the trusted complete CLI.")
        if (file_job and not launcher and report["host_feature"] == "true" and not path_host
                and entry.name.lower() in ("codex", "codex.exe")):
            issues.append(advice)
        else:
            hints.append(advice)
    if report["host_feature"] == "unknown":
        hints.append("Feature list unavailable. Model file tools remain unverified.")
    if not launcher and path_host and Path(path_host).resolve() != sibling:
        hints.append("PATH points to a different host directory. Verify the CLI and host belong together.")
    if report["environment_hints"]:
        hints.append("Verify project mounts and executable paths inside this worker.")
    return report
