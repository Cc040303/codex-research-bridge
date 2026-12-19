"""Render a numeric CSV series at its intended physical size. No data transformations."""
import argparse
import csv
import json
from math import isfinite
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import findfont
from PIL import Image


def plot(table, profile, out):
    cfg = json.loads(Path(profile).read_text(encoding="utf-8-sig"))
    w, h, dpi = (float(cfg[k]) for k in ("width_mm", "height_mm", "dpi"))
    if not all(isfinite(v) and v > 0 for v in (w, h, dpi)) or w*h*dpi**2/25.4**2 > 100_000_000:
        raise ValueError("Check export size")
    with Path(table).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Missing or duplicate headers")
        rows = list(reader)
    x, y = [[float(r[cfg[key]]) for r in rows] for key in ("x", "y")]
    if not x or not all(map(isfinite, x+y)):
        raise ValueError("Provide finite numeric rows, document missingness before plotting")
    kind = cfg.get("kind", "scatter")
    if kind not in ("scatter", "line") or (kind == "line" and x != sorted(x)):
        raise ValueError("Choose scatter or provide an ordered line series")
    formats = cfg["formats"]
    if not formats or not set(formats) <= {"pdf","svg","eps","png","tif"}:
        raise ValueError("Unsupported export format")
    dest = Path(out)
    findfont(cfg["font"], fallback_to_default=False)
    dest.mkdir(exist_ok=False)
    report = dict(rows=len(x), requested=cfg, files={})
    with plt.rc_context({"font.family":cfg["font"], "font.size":cfg["pt"],
                         "pdf.fonttype":42, "ps.fonttype":42, "svg.fonttype":"none"}):
        fig, ax = plt.subplots(figsize=(w/25.4,h/25.4), layout="constrained")
        ax.plot(x, y, "o" if kind == "scatter" else "-", color="#145681", markersize=3)
        ax.set(xlabel=cfg["xlabel"], ylabel=cfg["ylabel"])
        ax.spines[["top","right"]].set_visible(False)
        for ext in formats:
            path = dest / ("Fig1."+ext)
            options = {"pil_kwargs":{"compression":"tiff_lzw"}} if ext=="tif" else {}
            fig.savefig(path, dpi=dpi, format="tiff" if ext=="tif" else ext, **options)
            m = {"bytes":path.stat().st_size}
            if ext in ("png","tif"):
                with Image.open(path) as im:
                    m.update(pixels=im.size, color=im.mode,
                             effective_ppi=[round(im.width*25.4/w,2), round(im.height*25.4/h,2)])
            report["files"][path.name] = m
        plt.close(fig)
    (dest/"measurements.json").write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("table","profile","out"):
        parser.add_argument(arg)
    plot(**vars(parser.parse_args()))
