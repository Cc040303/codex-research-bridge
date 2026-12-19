# Word and LaTeX layout

For simple single-section manuscripts with python-docx 1.2 use

```text
python "<skill>/scripts/layout.py" draft.docx verified.json fresh.docx
```

Copy a profile from resources into the project and revise it after reading the source. Each sample applies selected settings only. The JAMA example chooses 12 pt from allowed values. Frontiers continuous numbering is a local choice. A blank footer is assumed for adding page numbers. Omit page_numbers if already present. Unspecified settings remain unchanged, including old line numbers. Start from the original on transfer.

Available JSON additions below illustrate syntax only. page_mm is width and height, margins_mm run clockwise from top, gutter_mm sets space between columns with columns set. spacing is a multiplier. all_text covers direct body and top-level table paragraphs. styles overrides it by exact paragraph style, including custom caption styles.

```json
{"journal":"Example","stage":"initial","source":"local example only",
 "page_mm":[210,297],"margins_mm":[25,20,25,20],"columns":2,"gutter_mm":6,
 "styles":{"Normal":{"font":"Times New Roman","east_asia":"宋体","size_pt":11,"spacing":1.5,"align":"left","first_pt":11},
 "Heading 1":{"bold":true,"before_pt":12,"after_pt":6},"Caption":{"size_pt":9,"spacing":1.0}}}
```

Inspect styles and existing section breaks first. The helper formats direct paragraphs and runs only. Handle text boxes, fields, hyperlinks, revisions, nested tables, math, notes, image placement, heading hierarchy and numbering separately. Check for suppressed line numbering. Use a clean source, refresh fields in Word and inspect all pages using scripts/render_docx_previews.py on Windows with Word and its dependencies or a local PDF renderer. Never pass an unrelated journal through apply_ieee_twocolumn.py.

For LaTeX work in a separate copy of the official sample. Map front matter, affiliations, correspondence, anonymization, abstract, declarations and bibliography to class commands. Measure actual column and text widths when placing figures. Validate both single and spanning floats and the supplementary file. Use the documented engine, inspect the PDF and log, package permitted source files only.


## Transfer from IEEE or another multi-section manuscript

Prefer the original semantic Markdown or Base_SingleCol.docx before IEEE conversion, incorporating later edits from the final manuscript. Compare text, figure IDs, tables, equations, citations and supplement links before proceeding. If only a multi-section document exists, make a new copy. Inspect each section, floating object, header and footer link. Change column counts and continuous numbering per applicable section using the target template or Word section controls, retaining valid page fields. Reflow spanning objects, remove stale running heads, remap title block, headings, captions, bibliography and equations. Re-render every page. Never remove all section breaks blindly or apply the single-section script to it.
