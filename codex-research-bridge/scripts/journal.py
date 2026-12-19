"""Shared CLI and MCP task preparation. No external dependencies."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def prepare(title, kind, stage, offline, task, write):
    context = dict(journal=title, article_type=kind or "unspecified", stage=stage,
                   workspace_write=write, skill_path=str(ROOT))
    mode = ("LOCAL ONLY. No external lookups by any tool. Use supplied guidance and flag currency unverified."
            if offline else "LIVE. Search official public sources now. Never send unpublished content as queries.")
    refs = ROOT / "references"
    return "\n".join([mode, json.dumps(context, ensure_ascii=False),
                      (refs / "workflow.md").read_text(encoding="utf8"),
                      (refs / "venues.md").read_text(encoding="utf8"),
                      "Caller task follows. Respect its scope and output language.", task])
