"""
Convert an md-to-word single-column .docx into strict IEEE Transactions US Letter Two-Column format:
1. Preserves native OMML equations, CSL IEEE [1] references, three-line tables, and styles from md-to-word.
2. Formats Page 1 Title + Author + Affiliation header as a 1-column spanned block across 7.25 in.
3. Formats Abstract, Index Terms, Roman-numeral body sections, References, and Biographies in balanced 2-column layout
   (column width = 3.54 in, column spacing = 0.17 in = 240 twips, US Letter 8.5 x 11 in, margins L/R = 0.625 in,
   Top = 0.75 in, Bottom = 1.00 in).
4. Enforces two-English-character first-line indentation (11pt = 220 twips on 10pt body; 10pt = 200 twips on 9pt Abstract/Keywords)
   on all formal paragraphs while keeping post-equation lowercase continuations ('where', 'with', 'subject to') and Author Biography flush-left.
5. Automatically spans wide multi-column tables (>= 5 cols) and double-column figures (> 3.65 in) together with their captions
   and table notes in clean 1-column continuous bands while maintaining continuous page numbering (1..N).
6. Splits '::' inside Table Caption into a two-line IEEE caption (<w:br/>), compacts wide table cell padding (7.5pt),
   sets 8.5pt math + (2550, 5100)-twip tab stops ONLY on standalone display equations so (1)..(N) sit flush-right on a single line,
   balances the two columns on the final page, and runs an automatic zero-leak text audit.
"""
import copy
import re
import sys
from pathlib import Path
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

PAGE_W = "12240"      # 8.50 in
PAGE_H = "15840"      # 11.00 in
MAR_TOP = "1080"      # 0.75 in
MAR_BOT = "1440"      # 1.00 in
MAR_LEFT = "900"      # 0.625 in
MAR_RIGHT = "900"     # 0.625 in -> text width = 7.25 in = 10440 twips
MAR_HDR = "540"       # 0.375 in
MAR_FTR = "720"       # 0.50 in
COL_SPACE = "240"     # 0.167 in gutter -> each column = 5100 twips = 3.54 in
COL_CENTER_TAB = "2550"
COL_RIGHT_TAB = "5100"


def norm_style(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def make_sectPr(template_sectPr, num_cols: int, continuous: bool = True, is_first_section: bool = False):
    sp = copy.deepcopy(template_sectPr)
    for tag in ("w:type", "w:pgSz", "w:pgMar", "w:cols", "w:docGrid"):
        for el in sp.findall(qn(tag)):
            sp.remove(el)

    for pg_num in sp.findall(qn("w:pgNumType")):
        if is_first_section:
            pg_num.set(qn("w:start"), "1")
        elif qn("w:start") in pg_num.attrib:
            del pg_num.attrib[qn("w:start")]

    if continuous:
        t_el = OxmlElement("w:type")
        t_el.set(qn("w:val"), "continuous")
        type_idx = 0
        for idx, child in enumerate(list(sp)):
            if child.tag in (qn("w:headerReference"), qn("w:footerReference"), qn("w:footnotePr"), qn("w:endnotePr")):
                type_idx = idx + 1
        sp.insert(type_idx, t_el)

    pgSz = OxmlElement("w:pgSz")
    pgSz.set(qn("w:w"), PAGE_W)
    pgSz.set(qn("w:h"), PAGE_H)

    pgMar = OxmlElement("w:pgMar")
    pgMar.set(qn("w:top"), MAR_TOP)
    pgMar.set(qn("w:right"), MAR_RIGHT)
    pgMar.set(qn("w:bottom"), MAR_BOT)
    pgMar.set(qn("w:left"), MAR_LEFT)
    pgMar.set(qn("w:header"), MAR_HDR)
    pgMar.set(qn("w:footer"), MAR_FTR)
    pgMar.set(qn("w:gutter"), "0")

    cols = OxmlElement("w:cols")
    if num_cols == 2:
        cols.set(qn("w:num"), "2")
        cols.set(qn("w:space"), COL_SPACE)
        cols.set(qn("w:equalWidth"), "1")
    else:
        cols.set(qn("w:num"), "1")
        cols.set(qn("w:space"), "720")

    insert_idx = len(sp)
    for idx, child in enumerate(list(sp)):
        if child.tag in (qn("w:pgNumType"), qn("w:formProt"), qn("w:vAlign"), qn("w:noEndnote"), qn("w:titlePg")):
            insert_idx = idx
            break
    sp.insert(insert_idx, pgSz)
    sp.insert(insert_idx + 1, pgMar)
    sp.append(cols)
    return sp


def attach_sectPr_to_paragraph(p_el, sectPr_el):
    pPr = p_el.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        p_el.insert(0, pPr)
    for old in pPr.findall(qn("w:sectPr")):
        pPr.remove(old)
    pPr.append(sectPr_el)


def build_style_map(doc) -> dict:
    return {st.style_id: norm_style(st.name) for st in doc.styles}


def get_p_style_norm(p_el, smap: dict) -> str:
    pPr = p_el.find(qn("w:pPr"))
    if pPr is not None:
        pStyle = pPr.find(qn("w:pStyle"))
        if pStyle is not None:
            sid = pStyle.get(qn("w:val"), "")
            return smap.get(sid, norm_style(sid))
    return ""


def get_drawing_width_inches(p_el) -> float:
    max_in = 0.0
    for ext in p_el.iter(qn("wp:extent")):
        cx = ext.get("cx")
        if cx and cx.isdigit():
            max_in = max(max_in, int(cx) / 914400.0)
    return max_in


def is_equation_paragraph(p_el) -> bool:
    """True ONLY for standalone display equations (oMathPara or tab-centered numbered equations), NOT inline math in prose."""
    if any(True for _ in p_el.iter(qn("m:oMathPara"))):
        return True
    if not any(True for _ in p_el.iter(qn("m:oMath"))):
        return False
    pPr = p_el.find(qn("w:pPr"))
    if pPr is None:
        return False
    tabs = pPr.find(qn("w:tabs"))
    if tabs is None:
        return False
    vals = {tb.get(qn("w:val"), "") for tb in tabs.findall(qn("w:tab"))}
    return "center" in vals and "right" in vals


def enforce_paragraph_first_line_indent(children, smap):
    body_styles = {"firstparagraph", "bodytext", "normal"}
    abstract_styles = {"abstract", "keywords"}
    for idx, ch in enumerate(children):
        if ch.tag != qn("w:p"):
            continue
        if is_equation_paragraph(ch) or get_drawing_width_inches(ch) > 0:
            continue
        st = get_p_style_norm(ch, smap)
        if st not in body_styles and st not in abstract_styles:
            continue
        pPr = ch.find(qn("w:pPr"))
        if pPr is None:
            pPr = OxmlElement("w:pPr")
            ch.insert(0, pPr)
        if pPr.find(qn("w:numPr")) is not None:
            continue

        raw_text = "".join((t.text or "") for t in ch.iter(qn("w:t"))).lstrip()
        prev_txt = (
            "".join((t.text or "") for t in children[idx - 1].iter(qn("w:t"))).strip().upper()
            if idx > 0 and children[idx - 1].tag == qn("w:p")
            else ""
        )
        is_bio = "BIOGRAPHY" in prev_txt
        prev_is_eq = idx > 0 and children[idx - 1].tag == qn("w:p") and is_equation_paragraph(children[idx - 1])
        is_eq_continuation = prev_is_eq and bool(raw_text) and raw_text[0].islower()

        ind = pPr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            pPr.append(ind)
        for attr in ("w:firstLineChars", "w:hanging", "w:hangingChars"):
            if qn(attr) in ind.attrib:
                del ind.attrib[qn(attr)]

        if is_eq_continuation or is_bio:
            ind.set(qn("w:firstLine"), "0")
        elif st in abstract_styles:
            ind.set(qn("w:firstLine"), "200")
        else:
            ind.set(qn("w:firstLine"), "220")


def set_run_size_half_pts(r_el, half_pts: str):
    rPr = r_el.find(qn("w:rPr"))
    if rPr is None:
        rPr = OxmlElement("w:rPr")
        m_rPr = r_el.find(qn("m:rPr"))
        if m_rPr is not None:
            m_rPr.addnext(rPr)
        else:
            r_el.insert(0, rPr)
    for sz_tag in ("w:sz", "w:szCs"):
        sz_el = rPr.find(qn(sz_tag))
        if sz_el is None:
            sz_el = OxmlElement(sz_tag)
            rPr.append(sz_el)
        sz_el.set(qn("w:val"), half_pts)


def fix_two_col_equation_tabs(p_el):
    pPr = p_el.find(qn("w:pPr"))
    if pPr is not None:
        tabs = pPr.find(qn("w:tabs"))
        if tabs is not None:
            for tb in tabs.findall(qn("w:tab")):
                val = tb.get(qn("w:val"), "")
                pos = tb.get(qn("w:pos"), "0")
                if val == "center":
                    tb.set(qn("w:pos"), COL_CENTER_TAB)
                elif val == "right" and pos.isdigit() and int(pos) > 6000:
                    tb.set(qn("w:pos"), COL_RIGHT_TAB)
    for tag_r in (qn("w:r"), qn("m:r")):
        for r_el in p_el.iter(tag_r):
            set_run_size_half_pts(r_el, "17")


def format_ieee_two_line_table_caption(p_el):
    for t_el in list(p_el.iter(qn("w:t"))):
        txt = t_el.text or ""
        if "::" in txt:
            left, right = txt.split("::", 1)
            t_el.text = left.rstrip()
            parent_r = t_el.getparent()
            br_r = OxmlElement("w:r")
            br_r.append(OxmlElement("w:br"))
            new_r = OxmlElement("w:r")
            rPr = parent_r.find(qn("w:rPr"))
            if rPr is not None:
                new_rPr = copy.deepcopy(rPr)
                for b_tag in ("w:b", "w:bCs"):
                    for b_el in new_rPr.findall(qn(b_tag)):
                        new_rPr.remove(b_el)
                new_r.append(new_rPr)
            new_t = OxmlElement("w:t")
            new_t.text = right.lstrip()
            new_r.append(new_t)
            parent_r.addnext(new_r)
            parent_r.addnext(br_r)
            break


def fix_table_full_width(tbl_el, ncols: int, full_width_twips: int = 10440):
    tblPr = tbl_el.find(qn("w:tblPr"))
    if tblPr is None:
        tblPr = OxmlElement("w:tblPr")
        tbl_el.insert(0, tblPr)
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(full_width_twips))
    tblW.set(qn("w:type"), "dxa")

    for old_mar in tblPr.findall(qn("w:tblCellMar")):
        tblPr.remove(old_mar)
    cellMar = OxmlElement("w:tblCellMar")
    for side, w_val in (("top", "36"), ("left", "45"), ("bottom", "36"), ("right", "45")):
        m_el = OxmlElement(f"w:{side}")
        m_el.set(qn("w:w"), w_val)
        m_el.set(qn("w:type"), "dxa")
        cellMar.append(m_el)
    tblPr.append(cellMar)

    if ncols >= 6:
        for tag_r in (qn("w:r"), qn("m:r")):
            for r_el in tbl_el.iter(tag_r):
                set_run_size_half_pts(r_el, "15")


def audit_clean_text(doc):
    leaks = []
    for i, p in enumerate(doc.paragraphs):
        t = p.text
        if "$" in t or "\\" in t or "::" in t:
            leaks.append(f"Paragraph {i}: {t[:120]}")
    for ti, tbl in enumerate(doc.tables):
        for ri, row in enumerate(tbl.rows):
            for ci, cell in enumerate(row.cells):
                t = cell.text.strip()
                if "$" in t or "\\" in t or "::" in t:
                    leaks.append(f"Table {ti} R{ri}C{ci}: {t[:80]}")
    if leaks:
        print(f"WARNING: Found {len(leaks)} unrendered token leak(s):")
        for item in leaks[:20]:
            print("  ->", item)
    else:
        print("AUDIT PASS: Zero unrendered '$', '\\', or '::' tokens anywhere in DOCX!")
    return leaks


def convert_to_ieee_twocolumn(input_docx: Path, output_docx: Path):
    doc = Document(str(input_docx))
    smap = build_style_map(doc)
    body = doc.element.body
    base_sectPr = body.find(qn("w:sectPr"))
    if base_sectPr is None:
        raise RuntimeError("Missing final w:sectPr in base docx.")

    children = [ch for ch in list(body) if ch.tag in (qn("w:p"), qn("w:tbl"))]
    n = len(children)
    roles = ["col2"] * n

    front_styles = {"title", "subtitle", "author", "date"}
    i = 0
    while i < n and children[i].tag == qn("w:p"):
        if get_p_style_norm(children[i], smap) in front_styles:
            roles[i] = "front"
            i += 1
        else:
            break

    for idx, ch in enumerate(children):
        if roles[idx] == "front":
            continue
        if ch.tag == qn("w:p"):
            if get_drawing_width_inches(ch) > 3.65:
                roles[idx] = "wide"
                if idx + 1 < n and children[idx + 1].tag == qn("w:p"):
                    if get_p_style_norm(children[idx + 1], smap) in {"imagecaption", "figurecaption", "caption"}:
                        roles[idx + 1] = "wide"
                if idx - 1 >= 0 and children[idx - 1].tag == qn("w:p"):
                    if get_p_style_norm(children[idx - 1], smap) in {"imagecaption", "figurecaption", "caption"}:
                        roles[idx - 1] = "wide"
        elif ch.tag == qn("w:tbl"):
            first_tr = ch.find(qn("w:tr"))
            ncols = len(first_tr.findall(qn("w:tc"))) if first_tr is not None else 0
            if ncols >= 5:
                roles[idx] = "wide"
                fix_table_full_width(ch, ncols, 10440)
                if idx - 1 >= 0 and children[idx - 1].tag == qn("w:p"):
                    if get_p_style_norm(children[idx - 1], smap) == "tablecaption":
                        roles[idx - 1] = "wide"
                if idx + 1 < n and children[idx + 1].tag == qn("w:p"):
                    if get_p_style_norm(children[idx + 1], smap) == "tablenote":
                        roles[idx + 1] = "wide"

    enforce_paragraph_first_line_indent(children, smap)
    for idx, ch in enumerate(children):
        if ch.tag == qn("w:p") and get_p_style_norm(ch, smap) == "tablecaption":
            format_ieee_two_line_table_caption(ch)
        if roles[idx] == "col2" and ch.tag == qn("w:p") and is_equation_paragraph(ch):
            fix_two_col_equation_tabs(ch)

    runs = []
    idx = 0
    while idx < n:
        r = roles[idx]
        j = idx
        while j + 1 < n and roles[j + 1] == r:
            j += 1
        runs.append((r, idx, j))
        idx = j + 1

    for run_i, (r, start_i, end_i) in enumerate(runs):
        num_cols = 2 if r == "col2" else 1
        sect_el = make_sectPr(
            base_sectPr,
            num_cols=num_cols,
            continuous=(run_i > 0),
            is_first_section=(run_i == 0),
        )
        last_el = children[end_i]
        if last_el.tag == qn("w:p"):
            attach_sectPr_to_paragraph(last_el, sect_el)
        else:
            carrier = OxmlElement("w:p")
            pPr = OxmlElement("w:pPr")
            spacing = OxmlElement("w:spacing")
            spacing.set(qn("w:before"), "0")
            spacing.set(qn("w:after"), "0")
            spacing.set(qn("w:line"), "20")
            spacing.set(qn("w:lineRule"), "exact")
            pPr.append(spacing)
            pPr.append(sect_el)
            carrier.append(pPr)
            last_el.addnext(carrier)

    trailing_sectPr = make_sectPr(base_sectPr, num_cols=1, continuous=True, is_first_section=False)
    body.replace(base_sectPr, trailing_sectPr)

    doc.save(str(output_docx))
    print(f"Saved IEEE two-column DOCX: {output_docx} (sections={len(runs)} + balance anchor)")
    audit_clean_text(Document(str(output_docx)))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python apply_ieee_twocolumn.py <base.docx> <ieee_twocol.docx>")
        sys.exit(0)
    if len(sys.argv) != 3:
        print("Usage: python apply_ieee_twocolumn.py <base.docx> <ieee_twocol.docx>")
        sys.exit(2)
    convert_to_ieee_twocolumn(Path(sys.argv[1]), Path(sys.argv[2]))
