"""Apply explicit paragraph and page settings to a simple Word manuscript."""
import argparse
import json
from pathlib import Path
from docx import Document
from docx.shared import Mm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align


def apply(source, profile, output):
    cfg = json.loads(Path(profile).read_text(encoding="utf-8-sig"))
    unknown = set(cfg) - {"journal", "stage", "source", "page_mm", "margins_mm", "columns",
                          "gutter_mm", "continuous_lines", "page_numbers", "styles", "all_text"}
    if unknown or not all(cfg.get(k) for k in ("journal", "stage", "source")):
        raise ValueError(f"Check profile attribution and unknown keys {unknown}")
    doc = Document(source)
    if len(doc.sections) != 1:
        raise ValueError("Preserve multi-section templates. Format each section separately.")
    sec = doc.sections[0]
    if "page_mm" in cfg:
        sec.page_width, sec.page_height = map(Mm, cfg["page_mm"])
    if "margins_mm" in cfg:
        sec.top_margin, sec.right_margin, sec.bottom_margin, sec.left_margin = map(Mm, cfg["margins_mm"])
    xml = sec._sectPr
    if "columns" in cfg:
        if cfg["columns"] not in (1, 2):
            raise ValueError("Use 1 or 2 columns")
        col = xml.find(qn("w:cols"))
        if col is None:
            col = OxmlElement("w:cols")
            xml.insert_element_before(col, "w:formProt", "w:vAlign", "w:docGrid", "w:printerSettings")
        for child in list(col):
            col.remove(child)
        col.set(qn("w:num"), str(cfg["columns"]))
        col.set(qn("w:equalWidth"), "1")
        if "gutter_mm" in cfg:
            col.set(qn("w:space"), str(Mm(cfg["gutter_mm"]).twips))
    if cfg.get("continuous_lines"):
        lines = xml.find(qn("w:lnNumType"))
        if lines is None:
            lines = OxmlElement("w:lnNumType")
            xml.insert_element_before(lines, "w:pgNumType", "w:cols", "w:docGrid")
        lines.set(qn("w:restart"), "continuous")
        lines.set(qn("w:countBy"), "1")
    if cfg.get("page_numbers"):
        if sec.different_first_page_header_footer or doc.settings.odd_and_even_pages_header_footer:
            raise ValueError("Check special footers manually")
        if any("PAGE" in part.xml for part in (sec.header._element, sec.footer._element)):
            raise ValueError("Inspect existing page fields before adding numbering")
        para = sec.footer.paragraphs[-1]
        if len(sec.footer._element.xpath(".//w:r|.//w:tbl")):
            raise ValueError("Preserve existing footer and place page field manually")
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        para._p.append(field)
    matches = dict.fromkeys(cfg.get("styles", {}), 0)
    paragraphs = list(doc.paragraphs)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)
    for para in paragraphs:
        name = para.style.name
        opts = dict(cfg.get("all_text", {}))
        if name in matches:
            matches[name] += 1
            opts.update(cfg["styles"][name])
        pf = para.paragraph_format
        for key, value in opts.items():
            if key == "spacing":
                pf.line_spacing = float(value)
            elif key == "align":
                para.alignment = getattr(Align, value.upper())
            elif key in ("before_pt", "after_pt", "first_pt"):
                setattr(pf, {"before_pt":"space_before","after_pt":"space_after",
                             "first_pt":"first_line_indent"}[key], Pt(value))
            elif key in ("font", "size_pt", "east_asia", "bold"):
                for run in para.runs:
                    if key == "font":
                        run.font.name = value
                    elif key == "size_pt":
                        run.font.size = Pt(value)
                    elif key == "bold":
                        run.bold = value
                    else:
                        run._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), value)
            else:
                raise ValueError(f"Unknown text setting {key}")
    if 0 in matches.values():
        raise ValueError(f"Unmatched paragraph styles {matches}")
    if Path(output).suffix.lower() != ".docx":
        raise ValueError("Use a new .docx path")
    with Path(output).open("xb") as dest:
        doc.save(dest)
    print(json.dumps(dict(output=str(output), paragraphs=len(paragraphs), styles=matches)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "profile", "output"):
        parser.add_argument(arg)
    apply(**vars(parser.parse_args()))
