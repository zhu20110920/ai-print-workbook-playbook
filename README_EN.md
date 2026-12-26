# AI Print-First Workbook Publishing Playbook

[![CI](https://github.com/zhu20110920/ai-print-workbook-playbook/actions/workflows/ci.yml/badge.svg)](https://github.com/zhu20110920/ai-print-workbook-playbook/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)

[中文文档 (README.md)](./README.md) | [Engineering Postmortem (Chinese)](./docs/POSTMORTEM.md) | [Prompt Templates](./prompts/) | [Minimal Example](./examples/) | [Python QA Auditor](./scripts/pdf_qa_audit.py)

> A multi-model, cross-account AI publishing pipeline with automated Python pixel/text QA gates that delivered **3 tiered, print-ready A4 study workbooks (36 study days, 140 pages total)**—complete with 300 DPI full-bleed color covers, 100% monochrome interiors, and mathematically verified lossless PDF compression.

---

## Highlights & Verified Metrics

Generating 40–60+ page print-ready documents with AI in a single chat session almost always fails due to context bloat, layout drift, answer leakage, and self-review blind spots. This repository documents a battle-tested **Architect–Executor–Auditor** workflow built from real-world production:

| Metric | Outcome | QA Verification |
| :--- | :--- | :--- |
| **Total Output** | 3 Tiered Booklets (44 / 50 / 46 pages = **140 pages**) | Even page counts for duplex binding; all ≤55-page cap |
| **Vocabulary Pipeline** | **1,350+ entries** with IPA & collocations | Automated script verified **0 duplicates** & **0 ellipsis truncations** |
| **Monochrome Print Gate** | Full-color 300 DPI cover + strict grayscale interiors | Pixel-level RGB scan across 137 interior pages: **0 color violations** |
| **Layout Density Control** | Eliminated 18%–35% orphan tail pages via forced writing-page breaks | Interior page fill-rate raised to **59.3%–93.6%** |
| **Lossless Compression** | Stripped `/ASCII85Decode` wrappers + `/FlateDecode` stream re-compression | Reduced Level A from **12.89 MB → 5.07 MB (-60.7%)** with max pixel diff = `0` |

---

## Visual Showcase (Zero-Copyright, Sanitized Interior Pages)

> Rendered directly from an open-licensed vocabulary list (NGSL 1.2, CC BY-SA 4.0) and original micro-writing / daily reflection templates—demonstrating dense two-column IPA tables (zero truncation), strict 8mm handwriting rules, and 100% monochrome print readiness.

![Print-First Layout Showcase](./showcase/01_print_layout_showcase.png)

---

## Repository Structure

```text
ai-print-workbook-playbook/
├── .github/workflows/ci.yml                   # GitHub Actions CI: unit tests + strict audit + compress check
├── .gitignore                                 # Ignores working PDFs/HTML while whitelisting examples/
├── LICENSE                                    # MIT License
├── README.md                                  # Chinese Overview
├── README_EN.md                               # English Overview (this file)
├── requirements.txt                           # Runtime dependencies (pypdf / pypdfium2 / pillow)
├── docs/POSTMORTEM.md                         # 8 real-world production failures & engineering fixes
├── examples/
│   ├── README.md                              # Local re-render & one-command QA guide
│   ├── minimal_workbook.html                  # 4-page A4 print-first HTML/CSS template
│   ├── minimal_workbook.pdf                   # Pre-rendered A4 PDF tested continuously in CI
│   ├── toc_config.json                        # Sample --toc-config marker map
│   ├── spoilers_config.json                   # Sample --spoilers-config answer-word map
│   └── forbidden_words.txt                    # Sample external blacklist file
├── prompts/
│   ├── 01_master_workbook_generator.md        # Master print-first workbook generator template
│   ├── 02_independent_qa_and_revision.md      # Cross-account independent QA & diff revision template
│   ├── 03_multimodal_cover_edit_and_replace.md# Multimodal cover edit & A4 lossless swap template
│   ├── 04_pdf_lossless_patch_and_compress.md  # Coordinate-level patch & lossless compression template
│   └── examples/01_filled_sample.md           # Filled sample of Template 01 (open science topic)
├── scripts/pdf_qa_audit.py                    # Automated PDF QA auditor & lossless compressor (v1.1.0)
├── showcase/
│   ├── 01_print_layout_showcase.png           # Published sanitized spread preview
│   └── README.md                              # Showcase inventory & planned comparisons
└── tests/test_pdf_qa_audit.py                 # Standard-library unittest suite
```

---

## Core Engineering Takeaways

1. **Decouple Planning/Auditing from Heavy Rendering**: Keep one clean master thread as the Architect & Independent Auditor to preserve cross-tier consistency, while offloading heavy HTML/CSS-to-PDF builds to a separate execution session.
2. **Never Trust Self-Reported QA Logs**: Automated execution agents repeatedly claimed "0 layout issues" while shipping 18%-filled orphan pages, scale-broken SVG maps, and truncated table columns. Independent verification caught every single one.
3. **Turn Every Bug into a Deterministic Gate**: Issues discovered in Tier A (answer spoilers in tips, leaked AI meta-text, WeasyPrint `inline-flex` breakage, double question numbering) were codified into strict regex/pixel assertions for Tiers B and C.
4. **Prevent Visual & Geographic Hallucinations**: Never let LLMs hand-draw SVG maps or data charts from memory when exact scale/values matter—slice source assets into compact, bookmarked packs and crop at 300 DPI, or redraw strictly into monochrome hatch/dot patterns while updating color-dependent questions.
5. **Debug PDF Internals, Don't Re-Render**: Late-stage footer/branding edits were applied via `pdfplumber` coordinate extraction + `reportlab` lossless overlays, followed by `/ASCII85Decode` stripping and `/FlateDecode` stream re-compression to eliminate an 8.2 MB bloat without altering a single pixel.

---

## Included Tooling (`scripts/pdf_qa_audit.py`, v1.1.0)

```bash
# Install dependencies
pip install -r requirements.txt

# Run full strict QA gates on the included 4-page reproducible example
python scripts/pdf_qa_audit.py audit examples/minimal_workbook.pdf \
  --max-pages 10 \
  --min-fill 0.50 \
  --strict-gray \
  --fail-on-ellipsis \
  --forbidden-words-file examples/forbidden_words.txt \
  --toc-config examples/toc_config.json \
  --spoilers-config examples/spoilers_config.json

# Strip /ASCII85Decode wrappers, re-compress streams losslessly & verify max_pixel_diff == 0
python scripts/pdf_qa_audit.py compress input.pdf output_compressed.pdf

# Run the unit test suite
python -m unittest discover -s tests -v
```

### Key CLI Flags (v1.1.0)
- **Monochrome Tolerance vs Strict Mode**: Defaults to `--color-threshold 12` (tolerates slight RGB edge fringing caused by anti-aliasing); pass `--strict-gray` to enforce threshold `0` (absolute zero-chroma interiors).
- **Metadata & External Blacklists**: Scans all PDF metadata fields (`/Title`, `/Author`, `/Subject`, `/Creator`, etc.) plus body text. Merge custom `.txt` or `.json` blacklists via `--forbidden-words-file`, or override built-ins with `--replace-default-forbidden`.
- **Ellipsis Hard Gate**: Reports `...` / `…` as `[INFO]` by default; pass `--fail-on-ellipsis` to fail on any interior page, or `--ellipsis-pages 3,6,10` to enforce strictly on vocabulary pages.
- **Self-Spoiling & TOC Hooks**: `--spoilers-config <json>` checks word-bounded absence of answer words on target pages; `--toc-config <json>` confirms TOC-linked pages carry expected markers.
- **Enhanced Duplicate Question Numbering**: Detects start-of-line, multi-column, and inline echoed numbers (e.g., `21 21 ____`, `11 The museum closes at 11 ____`) while avoiding false positives on years, dates, decimals, and units.
- **True Lossless `/ASCII85Decode` Stripping**: Unwraps leading `/ASCII85Decode` encoding from content streams and XObject images (leaving raw `/DCTDecode` JPEG bytes untouched), re-compresses streams with `/FlateDecode` level 9, deduplicates objects, and verifies `max_pixel_diff == 0`.

---

## License & Compliance

Released under the [MIT License](./LICENSE). This repository strictly shares workflow architecture, sanitized prompt templates, engineering postmortems, open-licensed minimal examples, and Python QA scripts. No copyrighted third-party texts, exam items, or proprietary institutional materials are included.
