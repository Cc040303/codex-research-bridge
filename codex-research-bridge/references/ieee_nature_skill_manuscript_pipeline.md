# IEEE Transactions + `nature-*` Skill Manuscript & Two-Column Word Pipeline

## 1. Harmonizing `nature-*` Skills With IEEE Transactions User Directives
- Load `nature-writing`, `nature-polishing`, `nature-statistics`, `nature-academic-search`, `nature-ref-verifier`, `nature-figure`, and `nature-paper2word` for their rigorous evidence discipline:
  - Exact paired multi-seed statistics (`mean ± SD`, `median` + `IQR` when skewed, paired $t$-tests, Holm step-down multiplicity adjustment, exact Wilcoxon signed-rank notes such as minimum attainable two-sided $p = 0.0625$ at $n = 5$).
  - Claim calibration bounded strictly to archived experimental outputs (`results/*.csv`, `statistical_summary.json`) with explicit discussion of failure modes and identifiability limits.
  - Multi-source BibTeX verification via Crossref Polite Pool (`?mailto=...`, prioritizing `published-print` volume year over `published-online` early-access year to prevent 1-year BibTeX drift!) and arXiv Atom API.
- **Apply User Overrides Explicitly**:
  - Structure sections in IEEE Transactions style: `Abstract` (`*Abstract*—...`), `Index Terms` (`*Index Terms*—...`), Roman-numeral Level-1 headings (`# I. INTRODUCTION` .. `# VI. CONCLUSION`), lettered Level-2 (`## A. ...`), numbered Level-3 (`### 1) ...`), unnumbered `# ACKNOWLEDGMENT {.unlisted}`, and `%% References Title REFERENCES` with `csl: ieee.csl` (`[1]`–`[N]`). Omit `AUTHOR BIOGRAPHY` at the end unless the user explicitly asks for author biographies.

---

## 2. Critical `md-to-word` Markdown Authoring Rules (Zero Token Leaks!)
1. **Never Put `\%` or Unwrapped `\{ ... \}` Set Braces Inside Inline `$ ... $` Math**:
   - `md-to-word`'s inline-math tokenizer skips `$ ... $` spans containing `%` or raw `{...}` set braces, leaking literal `$100.47\% \pm 0.42\%$` or `$\{9, 16, 36, 64\}$` into Word!
   - **Rule**: Write percentages, `±`, en-dashes `–`, `≈`, and literal set braces in clean prose outside `$ ... $` (e.g., `100.47% ± 0.42%`, `$N_s$ ∈ {9, 16, 36, 64}`, `1%–5%`), reserving `$ ... $` strictly for clean mathematical symbols (`$\alpha_y/\alpha_x = 2.5 \times 10^5$`, `$\text{Rel-}L_2(u)$`, `$p = 9.14 \times 10^{-8}$`).
2. **Single-Line `%% Table Caption` With `::` Two-Line IEEE Separator**:
   - Do not split `%% Table Caption` across two Markdown lines with `\`, which triggers `[caption adjacency]` orphan warnings in `md-to-word` and detaches `TABLE I` from its spanned section.
   - Write `%% Table Caption **TABLE I** :: UPPERCASE TABLE TITLE ($n = 5$ SEEDS)` on a single line directly above the Markdown pipe table; `scripts/apply_ieee_twocolumn.py` automatically converts `::` into a native OOXML `<w:br/>` inside the single `TableCaption` paragraph!
3. **Compact Display Equations for `3.54 in` Column Width**:
   - Keep numbered display equations `$$ ... $$ {#eq-label}` concise (~120–175 LaTeX chars; move domain/parameter definitions like `where $\mathbf{s}_z = \sin(\pi\mathbf{b}_z z)$` into the sentence immediately following) so every formula + flush-right number `(1)` fits on **one single line** inside a `3.54 in` IEEE column.
4. **Image Width Within US Letter Text Block**:
   - With US Letter (`21.59 cm`) and `1.59 cm` left/right margins (`18.41 cm` text block), specify `{width=18.0cm}` on double-column figures (`![](../figures/fig1_framework.png){width=18.0cm}`) so `md-to-word` never clamps image widths.

---

## 3. Compiling & Auditing the Two-Column IEEE `.docx`
1. **Pre-Flight Check & Base Export**:
   ```powershell
   md-to-word manuscript\manuscript.md -f manuscript\format.txt -o manuscript\Base_SingleCol.docx --json
   ```
2. **Two-Column OOXML Conversion**:
   ```powershell
   python scripts\apply_ieee_twocolumn.py manuscript\Base_SingleCol.docx IEEE_Transactions_Final.docx
   ```
   Verify console output reports:
   `AUDIT PASS: Zero unrendered '$', '\', or '::' tokens anywhere in DOCX!`
3. **Word COM PDF Export & Visual Page-by-Page Inspection**:
   ```powershell
   python scripts\render_docx_previews.py IEEE_Transactions_Final.docx IEEE_Transactions_Final.pdf manuscript\page_previews
   ```
   Inspect rendered PNG pages (`page_01.png` .. `page_N.png`) via `read_file` to verify:
   - Continuous monotonic page numbering (`1, 2, ..., N`) in footers;
   - Two-English-character first-line indentation (`11 pt`) on every formal paragraph (including section-opening paragraphs and capitalized paragraphs after equations/tables/figures), with flush-left lowercase equation continuations (`where`, `with`, `subject to`);
   - Single-line numbered OMML equations `(1)`–`(N)` aligned at the right edge of each `3.54 in` column, while body prose with inline math stays `10 pt`;
   - Full-width spanned figures and three-line tables (`7.5 pt` cells, repeating headers across page breaks) with attached captions and notes;
   - Evenly balanced left and right columns on the final page.
