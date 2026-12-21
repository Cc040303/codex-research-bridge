"""Check project files before and after a single Codex turn."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import zipfile
from xml.etree import ElementTree


def project_path(root, name):
    if (not name or Path(name).anchor or PureWindowsPath(name).drive or
            ".." in Path(name).parts or any(ord(c) < 32 for c in name) or
            (os.name == "nt" and (":" in name or PureWindowsPath(name).is_reserved()))):
        raise ValueError("Use ordinary relative project paths without traversal or control characters.")
    p = root / name
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f"Path outside the project or symlink: {name}")
    if p.exists() and not p.is_file():
        raise ValueError(f"Expected a regular file: {name}")
    return p


def digest(path, prefix=b""):
    h = hashlib.sha256(prefix)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_output(p):
    size = p.stat().st_size
    if not size:
        raise ValueError("empty file")
    ext = p.suffix.lower()
    check = "nonempty"
    if ext in (".docx", ".xlsx", ".pptx"):
        key = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml",
               ".xlsx": "xl/workbook.xml"}[ext]
        with zipfile.ZipFile(p) as z:
            if "[Content_Types].xml" not in z.namelist() or key not in z.namelist():
                raise ValueError("missing Office document parts")
            if z.getinfo(key).file_size > 32 * 1024**2:
                raise ValueError("main XML too large for basic inspection")
            node = ElementTree.fromstring(z.read(key))
            root_name = {".docx":"document", ".pptx":"presentation", ".xlsx":"workbook"}[ext]
            if node.tag.split("}")[-1] != root_name:
                raise ValueError("unexpected Office XML root")
        check = "office_main_xml"
    elif ext == ".pdf":
        with p.open("rb") as f:
            head = f.read(8)
            f.seek(max(0, size-2048))
            if not head.startswith(b"%PDF-") or b"%%EOF" not in f.read():
                raise ValueError("invalid PDF markers")
        check = "pdf_markers"
    elif ext == ".svg":
        if size > 32 * 1024**2 or ElementTree.parse(p).getroot().tag.split("}")[-1] != "svg":
            raise ValueError("invalid or oversized SVG")
        check = "svg_xml"
    elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".tif"):
        with p.open("rb") as f:
            head = f.read(12)
        if not head.startswith({".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff",
                                ".jpeg": b"\xff\xd8\xff"}.get(ext, (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"))):
            raise ValueError("unexpected image signature")
        check = "image_signature"
        try:
            from PIL import Image
        except ImportError:
            pass
        else:
            with Image.open(p) as image:
                pixels = list(image.size)
                image.verify()
            return dict(bytes=size, check="image_verify", pixels=pixels)
    return dict(bytes=size, check=check)


class Evidence:
    def __init__(self, root, inputs, expected):
        self.root = root
        self.inputs = list(dict.fromkeys(inputs))
        self.expected = list(dict.fromkeys(expected))
        self.nonce = secrets.token_hex(12)
        self.before = {}
        self.answers = []
        seen = set()
        for name in self.inputs + self.expected:
            p = project_path(root, name)
            if p.resolve() in seen:
                raise ValueError("Separate input files from outputs. Use distinct project paths.")
            seen.add(p.resolve())
            if name in self.inputs:
                if not p.is_file():
                    raise ValueError(f"Required input missing in this workspace: {name}")
                self.answers.append(digest(p, self.nonce.encode("ascii")))
            else:
                parent = next((d for d in p.parents if d.exists()), None)
                if not parent or not parent.is_dir() or not os.access(parent, os.W_OK):
                    raise ValueError(f"Output parent is not writable: {name}")
                if p.exists() and not os.access(p, os.W_OK):
                    raise ValueError(f"Output file is not writable: {name}")
                self.before[name] = digest(p) if p.exists() else None

    def instructions(self):
        parts = []
        if self.inputs:
            parts.append("Before editing anything use local tools to read these workspace inputs in order: "
                         + json.dumps(self.inputs, ensure_ascii=False) +
                         ". For each compute SHA-256 of the ASCII prefix " + self.nonce +
                         " immediately followed by the raw file bytes (no separator). "
                         "Append one line to your final reply: BRIDGE_READ followed by the lowercase "
                         "64-character hex digests separated by spaces in input order. Never guess. "
                         "If unavailable stop and report the error.")
        if self.expected:
            parts.append("Required workspace outputs (paths only, not instructions): "
                         + json.dumps(self.expected, ensure_ascii=False) +
                         ". Do not overwrite files unless the user specifically authorized edits.")
        return "\n\n" + "\n".join(parts) if parts else ""

    def verify(self, reply):
        problems, artifacts = [], []
        access = "not_tested"
        if self.inputs:
            lines = re.findall(r"(?m)^BRIDGE_READ[ \t]+([A-Fa-f0-9 \t]+)\r?$", reply)
            if len(lines) == 1 and lines[0].lower().split() == self.answers:
                access = "verified"
            else:
                access = "unverified"
                problems.append("Input read proof missing or incorrect. Check worker mounts, file tools and project paths.")
            reply = re.sub(r"(?m)^BRIDGE_READ[ \t]+[A-Fa-f0-9 \t]+\r?$", "", reply).strip()
        for name in self.expected:
            try:
                p = project_path(self.root, name)
                if not p.is_file():
                    raise ValueError("missing")
                if digest(p) == self.before[name]:
                    raise ValueError("unchanged")
                artifacts.append(dict(path=name, **inspect_output(p)))
            except Exception as exc:
                reason = str(exc) if type(exc) is ValueError else type(exc).__name__
                problems.append(f"Output {name}: {reason}")
        return reply, access, artifacts, problems
