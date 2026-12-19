"""
Export a compiled .docx to PDF via Microsoft Word COM (or LibreOffice headless fallback)
and rasterize every page to 180-DPI PNG images for visual layout inspection.

Usage:
    python render_docx_previews.py <input.docx> <output.pdf> <preview_dir>
"""
import shutil
import subprocess
import sys
from pathlib import Path
import pymupdf


def render_previews(docx_path: Path, pdf_path: Path, preview_dir: Path, dpi: int = 180):
    docx_path = docx_path.resolve()
    pdf_path = pdf_path.resolve()
    preview_dir = preview_dir.resolve()
    preview_dir.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if any(preview_dir.glob("page_*.png")) or pdf_path.exists():
        raise FileExistsError("Choose a new PDF name and a fresh preview folder")

    try:
        import win32com.client
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        try:
            doc = word.Documents.Open(str(docx_path), ReadOnly=True)
            doc.Repaginate()
            doc.ExportAsFixedFormat(str(pdf_path), 17)
            doc.Close(False)
            print(f"Exported PDF via Microsoft Word COM: {pdf_path}")
        finally:
            word.Quit()
    except Exception as exc:
        print(f"Word COM unavailable ({exc}); falling back to LibreOffice headless...")
        soffice = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
        auto_pdf = pdf_path.parent / (docx_path.stem + ".pdf")
        if auto_pdf.exists():
            raise FileExistsError(auto_pdf)
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(pdf_path.parent), str(docx_path)],
            check=True,
        )
        if auto_pdf != pdf_path and auto_pdf.exists():
            auto_pdf.replace(pdf_path)

    pdf_doc = pymupdf.open(str(pdf_path))
    print(f"Total PDF pages: {len(pdf_doc)}")
    for idx, page in enumerate(pdf_doc):
        pix = page.get_pixmap(dpi=dpi)
        out_png = preview_dir / f"page_{idx + 1:02d}.png"
        pix.save(str(out_png))
        print(f"  Saved {out_png.name} ({pix.width}x{pix.height})")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python render_docx_previews.py <input.docx> <output.pdf> <preview_dir>")
        sys.exit(0)
    if len(sys.argv) != 4:
        print("Usage: python render_docx_previews.py <input.docx> <output.pdf> <preview_dir>")
        sys.exit(2)
    render_previews(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
