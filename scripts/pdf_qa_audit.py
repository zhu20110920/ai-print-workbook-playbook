#!/usr/bin/env python3
"""
Print-First PDF QA Auditor & Lossless Stream Compressor
=======================================================
Extracted from the AI Print-First Workbook Publishing Playbook.

Features:
  1. `audit`: Runs automated print-readiness gates on a PDF:
     - Page count limit & even-page duplex binding check
     - Page MediaBox uniformity check (A4)
     - Interior monochrome RGB pixel audit (pages 2..N must have 0 color pixels)
     - Page vertical fill-rate check (catches <50% orphan tail pages)
     - Forbidden AI meta-text & ellipsis truncation (`...`) text scan
     - Adjacent duplicate question number check (e.g., `21 21`)
  2. `compress`: Performs 100% lossless PDF content-stream `/FlateDecode`
     re-compression and verifies zero pixel difference across every page.

Dependencies:
  pip install pypdf pypdfium2 pillow
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

try:
    from pypdf import PdfReader, PdfWriter
    import pypdfium2 as pdfium
    from PIL import ImageChops
except ImportError as exc:
    print(f"[ERROR] Missing dependency: {exc}")
    print("Install required packages: pip install pypdf pypdfium2 pillow")
    sys.exit(1)


DEFAULT_FORBIDDEN_WORDS = [
    "质检报告",
    "教研核实",
    "零编造",
    "您指定",
    "二次转录",
    "待人工插入",
    "待补图",
    "Original Companion Passage",
]


def render_page_rgb(pdf_doc: pdfium.PdfDocument, page_index: int, scale: float = 1.5):
    page = pdf_doc[page_index]
    bitmap = page.render(scale=scale)
    pil_img = bitmap.to_pil().convert("RGB")
    page.close()
    return pil_img


def check_monochrome_and_fill(
    pil_img,
    color_threshold: int = 12,
    white_threshold: int = 245,
    header_footer_margin_ratio: float = 0.06,
) -> Tuple[int, float]:
    """
    Returns:
      - color_pixel_count: pixels where max(R,G,B) - min(R,G,B) > color_threshold
      - fill_ratio: fraction of usable vertical height covered by non-white ink
    """
    w, h = pil_img.size
    pixels = pil_img.load()

    y_start = int(h * header_footer_margin_ratio)
    y_end = int(h * (1.0 - header_footer_margin_ratio))

    color_pixels = 0
    first_ink_y = None
    last_ink_y = None

    for y in range(h):
        row_has_ink = False
        for x in range(w):
            r, g, b = pixels[x, y]
            if max(r, g, b) - min(r, g, b) > color_threshold:
                color_pixels += 1
            if y_start <= y < y_end and (r < white_threshold or g < white_threshold or b < white_threshold):
                row_has_ink = True
        if row_has_ink:
            if first_ink_y is None:
                first_ink_y = y
            last_ink_y = y

    if first_ink_y is None or last_ink_y is None:
        return color_pixels, 0.0

    usable_h = max(1, y_end - y_start)
    fill_ratio = (last_ink_y - first_ink_y) / usable_h
    return color_pixels, round(fill_ratio, 4)


def run_audit(pdf_path: Path, max_pages: int, min_fill: float, dpi_scale: float) -> int:
    print(f"=== Print-First PDF QA Audit: {pdf_path.name} ===")
    reader = PdfReader(str(pdf_path))
    num_pages = len(reader.pages)
    failures = 0

    # 1. Page count & duplex check
    page_ok = num_pages <= max_pages
    duplex_ok = (num_pages % 2 == 0)
    print(f"[{'PASS' if page_ok else 'FAIL'}] Page count: {num_pages} (limit <= {max_pages})")
    print(f"[{'PASS' if duplex_ok else 'WARN'}] Duplex even-page check: {'Even' if duplex_ok else 'Odd'} ({num_pages} pages)")
    if not page_ok:
        failures += 1

    # 2. MediaBox uniformity
    boxes = set()
    for i, page in enumerate(reader.pages):
        mb = page.mediabox
        boxes.add((round(float(mb.width), 1), round(float(mb.height), 1)))
    box_ok = len(boxes) == 1
    print(f"[{'PASS' if box_ok else 'FAIL'}] MediaBox uniformity: {sorted(boxes)}")
    if not box_ok:
        failures += 1

    # 3. Text audits (forbidden words, ellipsis truncation, double numbering)
    forbidden_hits: List[str] = []
    ellipsis_hits: List[int] = []
    double_num_hits: List[str] = []
    dup_num_pattern = re.compile(r"(?m)^\s*(\d{1,2})\s+\1\b")

    for i, page in enumerate(reader.pages):
        pno = i + 1
        text = page.extract_text() or ""
        for kw in DEFAULT_FORBIDDEN_WORDS:
            if kw in text:
                forbidden_hits.append(f"P.{pno}: '{kw}'")
        if pno >= 2 and ("..." in text or "…" in text):
            # Flag potential table truncation for manual inspection
            ellipsis_hits.append(pno)
        for m in dup_num_pattern.finditer(text):
            double_num_hits.append(f"P.{pno}: '{m.group(0).strip()}'")

    print(f"[{'PASS' if not forbidden_hits else 'FAIL'}] Forbidden AI meta-text: {len(forbidden_hits)} hits")
    for h in forbidden_hits[:10]:
        print(f"    - {h}")
    if forbidden_hits:
        failures += 1

    print(f"[{'PASS' if not double_num_hits else 'WARN'}] Potential duplicate question numbers: {len(double_num_hits)} hits")
    for h in double_num_hits[:10]:
        print(f"    - {h}")

    if ellipsis_hits:
        print(f"[INFO] Pages containing '...' (verify no table truncation): {ellipsis_hits}")

    # 4. Pixel-level Monochrome & Fill-Rate Audit (Pages 2..N)
    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    color_violations = []
    low_fill_pages = []
    fill_rates = []

    for i in range(1, num_pages):
        pno = i + 1
        img = render_page_rgb(pdf_doc, i, scale=dpi_scale)
        color_px, fill_ratio = check_monochrome_and_fill(img)
        fill_rates.append((pno, fill_ratio))
        if color_px > 0:
            color_violations.append((pno, color_px))
        if fill_ratio < min_fill:
            low_fill_pages.append((pno, fill_ratio))

    pdf_doc.close()

    print(f"[{'PASS' if not color_violations else 'FAIL'}] Interior monochrome audit (P.2-{num_pages}): {len(color_violations)} pages with color pixels")
    for pno, cnt in color_violations[:10]:
        print(f"    - P.{pno}: {cnt} color pixels")
    if color_violations:
        failures += 1

    if fill_rates:
        min_p = min(fill_rates, key=lambda x: x[1])
        max_p = max(fill_rates, key=lambda x: x[1])
        print(f"[{'PASS' if not low_fill_pages else 'FAIL'}] Interior fill-rate audit (min >= {min_fill*100:.0f}%): range {min_p[1]*100:.1f}% (P.{min_p[0]}) .. {max_p[1]*100:.1f}% (P.{max_p[0]})")
        for pno, ratio in low_fill_pages:
            print(f"    - Orphan/low-fill page P.{pno}: {ratio*100:.1f}%")
        if low_fill_pages:
            failures += 1

    print("=== Audit Complete:", "ALL PASSED ===" if failures == 0 else f"{failures} GATE(S) FAILED ===")
    return 1 if failures > 0 else 0


def run_lossless_compress(input_pdf: Path, output_pdf: Path, verify_pixels: bool) -> int:
    orig_size = input_pdf.stat().st_size
    print(f"=== Lossless Stream Compression: {input_pdf.name} ({orig_size / 1048576:.2f} MB) ===")

    writer = PdfWriter(clone_from=str(input_pdf))
    for page in writer.pages:
        page.compress_content_streams(level=9)
    writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)

    with open(output_pdf, "wb") as f:
        writer.write(f)

    new_size = output_pdf.stat().st_size
    saved_pct = (1.0 - new_size / orig_size) * 100.0 if orig_size > 0 else 0.0
    print(f"[DONE] Saved {output_pdf.name}: {orig_size / 1048576:.2f} MB -> {new_size / 1048576:.2f} MB ({saved_pct:+.1f}%)")

    if verify_pixels:
        print("Verifying page-by-page pixel identity (max diff must be 0)...")
        doc_a = pdfium.PdfDocument(str(input_pdf))
        doc_b = pdfium.PdfDocument(str(output_pdf))
        if len(doc_a) != len(doc_b):
            print("[FAIL] Page count mismatch after compression!")
            return 1
        max_global_diff = 0
        for i in range(len(doc_a)):
            img_a = render_page_rgb(doc_a, i, scale=1.5)
            img_b = render_page_rgb(doc_b, i, scale=1.5)
            diff = ImageChops.difference(img_a, img_b)
            extrema = diff.getextrema()
            page_max = max(hi for _, hi in extrema)
            if page_max > max_global_diff:
                max_global_diff = page_max
            if page_max > 0:
                print(f"[FAIL] Pixel diff detected on P.{i+1}: max_diff={page_max}")
        doc_a.close()
        doc_b.close()
        print(f"[{'PASS' if max_global_diff == 0 else 'FAIL'}] Lossless pixel verification: max_pixel_diff = {max_global_diff}")
        return 0 if max_global_diff == 0 else 1

    return 0


def main():
    parser = argparse.ArgumentParser(description="Print-First PDF QA Auditor & Lossless Compressor")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_audit = subparsers.add_parser("audit", help="Run automated print-readiness checks on a PDF")
    p_audit.add_argument("pdf", type=Path, help="Input PDF file")
    p_audit.add_argument("--max-pages", type=int, default=55, help="Maximum allowed page count (default: 55)")
    p_audit.add_argument("--min-fill", type=float, default=0.50, help="Minimum vertical fill ratio for interior pages (default: 0.50)")
    p_audit.add_argument("--scale", type=float, default=1.2, help="Render scale for pixel scan (default: 1.2)")

    p_comp = subparsers.add_parser("compress", help="Losslessly re-compress PDF streams & deduplicate objects")
    p_comp.add_argument("input_pdf", type=Path, help="Source PDF")
    p_comp.add_argument("output_pdf", type=Path, help="Output compressed PDF")
    p_comp.add_argument("--no-verify", action="store_true", help="Skip pixel-by-pixel zero-diff verification")

    args = parser.parse_args()
    if args.command == "audit":
        sys.exit(run_audit(args.pdf, args.max_pages, args.min_fill, args.scale))
    elif args.command == "compress":
        sys.exit(run_lossless_compress(args.input_pdf, args.output_pdf, verify_pixels=not args.no_verify))


if __name__ == "__main__":
    main()
