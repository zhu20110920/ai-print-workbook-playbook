#!/usr/bin/env python3
"""
Print-First PDF QA Auditor & Lossless Stream Compressor
=======================================================
Extracted from the AI Print-First Workbook Publishing Playbook (v1.1.0).

Features:
  1. `audit`: Runs automated print-readiness gates on a PDF:
     - Page count limit & even-page duplex binding check
     - Page MediaBox uniformity check (A4)
     - Metadata & body text forbidden-word scan (built-in + external .txt/.json)
     - Adjacent & inline duplicate question number detection
     - Ellipsis truncation (`...` / `…`) check (optional hard gate & page scope)
     - Same-page self-spoiling answer-word check (`--spoilers-config`)
     - TOC target-page heading verification (`--toc-config`)
     - Interior monochrome RGB pixel audit (default tolerance=12 for anti-aliasing;
       use `--strict-gray` to force threshold=0 for absolute zero-chroma gating)
     - Page vertical fill-rate check (catches <50% orphan tail pages)
  2. `compress`: Performs 100% lossless PDF optimization:
     - Strips redundant `/ASCII85Decode` wrappers from content streams and XObjects
       (preserving underlying `/DCTDecode` JPEG bytes with zero re-encoding)
     - Re-compresses uncompressed content streams with `/FlateDecode` (level 9)
     - Deduplicates identical objects and removes orphans
     - Verifies page-by-page pixel identity (`max_pixel_diff == 0`)

Dependencies:
  pip install -r requirements.txt
"""

import argparse
import base64
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, IndirectObject, NameObject, NullObject, NumberObject, StreamObject
    import pypdfium2 as pdfium
    from PIL import ImageChops
except ImportError as exc:
    print(f"[ERROR] Missing dependency: {exc}")
    print("Install required packages: pip install -r requirements.txt")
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

# Default RGB channel-spread tolerance for anti-aliasing / subpixel smoothing.
# Set to 0 via `--strict-gray` when enforcing absolute zero-chroma interiors.
DEFAULT_COLOR_THRESHOLD = 12

# Matches adjacent duplicate 1-2 digit question numbers both at start-of-line and
# mid-line / across columns (e.g., "21 21 ____", "5 5. Question", "Col  12 12)").
# Guards against false positives on:
#   - 3+ digit numbers and 4-digit years (e.g., "2026 2026")
#   - dates/ratios/decimals (e.g., "12/12", "3.3", "10:10", "02-02")
#   - percentages and measurement units (e.g., "50 50%", "8 8 mm")
#   - space-separated day/month followed by a year (e.g., "12 12 2026")
ADJACENT_DUP_NUM_PATTERN = re.compile(
    r"(?<![\d./:-])(\d{1,2})[ \t]+\1"
    r"(?!(?:\d|[./:-]\d)|[ \t]*(?:%|°C|(?:mm|cm|km|pt|px|kg|g|m|s|min|mins|hr|hrs|h)\b)|[ \t]+(?:19|20)\d{2}\b)"
)

# Matches a question number echoed inline immediately before a fill-in-the-blank
# underline on the same line (e.g., "11 The museum closes at 11 ____").
# Bounded to 100 characters on the same line so unrelated numbers do not match.
INLINE_DUP_NUM_PATTERN = re.compile(
    r"(?<![\d./:-])(\d{1,2})(?=[.)]?[ \t]+[A-Za-z][^\n]{1,100}?[ \t]+\1[ \t]*_{2,})"
)


def _resolve(obj: Any) -> Any:
    return obj.get_object() if isinstance(obj, IndirectObject) else obj


def load_forbidden_words(
    forbidden_file: Optional[Path] = None,
    replace_default: bool = False,
) -> List[str]:
    """Load and merge (or replace) forbidden words from a .txt or .json file."""
    base = [] if (forbidden_file is not None and replace_default) else list(DEFAULT_FORBIDDEN_WORDS)
    extras: List[str] = []

    if forbidden_file is not None:
        if not forbidden_file.exists():
            raise FileNotFoundError(f"Forbidden words file not found: {forbidden_file}")
        if forbidden_file.suffix.lower() == ".json":
            data = json.loads(forbidden_file.read_text(encoding="utf-8-sig"))
            if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
                raise ValueError(f"JSON forbidden words file must be a list of strings: {forbidden_file}")
            extras = [item.strip() for item in data if item.strip()]
        else:
            for raw_line in forbidden_file.read_text(encoding="utf-8-sig").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                extras.append(line)

    merged: List[str] = []
    seen: Set[str] = set()
    for term in base + extras:
        key = term.casefold()
        if key not in seen:
            seen.add(key)
            merged.append(term)
    return merged


def parse_page_list(spec: Optional[str]) -> Optional[Set[int]]:
    """Parse a comma-separated list of 1-indexed page numbers (e.g., '3,6,10')."""
    if spec is None:
        return None
    pages: Set[int] = set()
    for token in spec.split(","):
        token = token.strip()
        if not token:
            continue
        pno = int(token)
        if pno < 1:
            raise ValueError(f"Page numbers must be >= 1, got: {pno}")
        pages.add(pno)
    if not pages:
        raise ValueError(f"No valid page numbers found in: '{spec}'")
    return pages


def load_json_config(path: Path, expected_label: str) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"{expected_label} config not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{expected_label} config must be a JSON object: {path}")
    return data


def check_metadata_forbidden(metadata: Any, forbidden_words: Sequence[str]) -> List[str]:
    """Scan all PDF metadata fields (/Title, /Author, /Subject, /Creator, etc.)."""
    if not metadata:
        return []
    hits: List[str] = []
    for key, val in metadata.items():
        if val is None:
            continue
        text = str(val)
        lowered = text.casefold()
        for kw in forbidden_words:
            if kw.casefold() in lowered:
                hits.append(f"Metadata {key}: '{kw}'")
    return hits


def find_duplicate_question_numbers(text: str) -> List[str]:
    """Detect adjacent and inline repeated 1-2 digit question numbers."""
    hits: List[str] = []
    seen: Set[str] = set()

    for line in text.splitlines():
        for m in ADJACENT_DUP_NUM_PATTERN.finditer(line):
            snippet = m.group(0).strip()
            if snippet not in seen:
                seen.add(snippet)
                hits.append(snippet)
        for m in INLINE_DUP_NUM_PATTERN.finditer(line):
            # Capture from the first number through the blank underline for readable logs.
            qnum = m.group(1)
            start = m.start(1)
            tail_match = re.search(rf"[ \t]+{re.escape(qnum)}[ \t]*_{{2,}}", line[start:])
            snippet = line[start : start + tail_match.end()].strip() if tail_match else m.group(0).strip()
            if snippet not in seen:
                seen.add(snippet)
                hits.append(snippet)

    return hits


def _build_term_pattern(term: str) -> re.Pattern:
    """Case-insensitive matcher using ASCII word boundaries where applicable."""
    left = r"(?<![A-Za-z0-9_])" if term and term[0].isascii() and (term[0].isalnum() or term[0] == "_") else ""
    right = r"(?![A-Za-z0-9_])" if term and term[-1].isascii() and (term[-1].isalnum() or term[-1] == "_") else ""
    return re.compile(f"{left}{re.escape(term)}{right}", re.IGNORECASE)


def check_spoilers(page_texts: Sequence[str], spoilers_config: Dict[str, Any]) -> List[str]:
    """Verify configured answer terms do NOT appear verbatim on their target pages."""
    hits: List[str] = []
    num_pages = len(page_texts)

    for page_key, words in spoilers_config.items():
        try:
            pno = int(page_key)
        except (TypeError, ValueError):
            hits.append(f"Invalid page key in spoilers config: '{page_key}'")
            continue
        if pno < 1 or pno > num_pages:
            hits.append(f"P.{pno}: page out of range (1..{num_pages})")
            continue
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            hits.append(f"P.{pno}: spoilers entry must be a list of strings")
            continue

        normalized = re.sub(r"\s+", " ", page_texts[pno - 1])
        for raw_word in words:
            word = raw_word.strip()
            if not word:
                continue
            pattern = _build_term_pattern(word)
            if pattern.search(normalized):
                hits.append(f"P.{pno}: answer spoiler '{word}'")
    return hits


def check_toc(page_texts: Sequence[str], toc_config: Dict[str, Any]) -> List[str]:
    """Verify every TOC-mapped page contains its expected heading or marker."""
    mismatches: List[str] = []
    num_pages = len(page_texts)

    for page_key, expected in toc_config.items():
        try:
            pno = int(page_key)
        except (TypeError, ValueError):
            mismatches.append(f"Invalid page key in TOC config: '{page_key}'")
            continue
        if pno < 1 or pno > num_pages:
            mismatches.append(f"P.{pno}: page out of range (1..{num_pages})")
            continue
        if not isinstance(expected, str) or not expected.strip():
            mismatches.append(f"P.{pno}: expected TOC marker must be a non-empty string")
            continue

        norm_text = re.sub(r"\s+", " ", page_texts[pno - 1]).casefold()
        norm_expected = re.sub(r"\s+", " ", expected).strip().casefold()
        if norm_expected not in norm_text:
            mismatches.append(f"P.{pno}: missing marker '{expected}'")
    return mismatches


def render_page_rgb(pdf_doc: pdfium.PdfDocument, page_index: int, scale: float = 1.5):
    page = pdf_doc[page_index]
    bitmap = page.render(scale=scale)
    pil_img = bitmap.to_pil().convert("RGB")
    page.close()
    return pil_img


def check_monochrome_and_fill(
    pil_img,
    color_threshold: int = DEFAULT_COLOR_THRESHOLD,
    white_threshold: int = 245,
    header_footer_margin_ratio: float = 0.06,
) -> Tuple[int, float]:
    """
    Returns:
      - color_pixel_count: pixels where max(R,G,B) - min(R,G,B) > color_threshold.
        Default color_threshold=12 tolerates minor anti-aliasing RGB fringing;
        pass 0 (--strict-gray) to enforce absolute zero-chroma grayscale output.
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


def run_audit(
    pdf_path: Path,
    max_pages: int,
    min_fill: float,
    dpi_scale: float,
    color_threshold: int = DEFAULT_COLOR_THRESHOLD,
    strict_gray: bool = False,
    forbidden_words_file: Optional[Path] = None,
    replace_default_forbidden: bool = False,
    fail_on_ellipsis: bool = False,
    ellipsis_pages: Optional[Set[int]] = None,
    spoilers_config_path: Optional[Path] = None,
    toc_config_path: Optional[Path] = None,
) -> int:
    print(f"=== Print-First PDF QA Audit: {pdf_path.name} ===")
    reader = PdfReader(str(pdf_path))
    num_pages = len(reader.pages)
    failures = 0

    forbidden_words = load_forbidden_words(forbidden_words_file, replace_default=replace_default_forbidden)
    effective_threshold = 0 if strict_gray else color_threshold

    # 1. Page count & duplex check
    page_ok = num_pages <= max_pages
    duplex_ok = (num_pages % 2 == 0)
    print(f"[{'PASS' if page_ok else 'FAIL'}] Page count: {num_pages} (limit <= {max_pages})")
    print(f"[{'PASS' if duplex_ok else 'WARN'}] Duplex even-page check: {'Even' if duplex_ok else 'Odd'} ({num_pages} pages)")
    if not page_ok:
        failures += 1

    # 2. MediaBox uniformity
    boxes = set()
    for page in reader.pages:
        mb = page.mediabox
        boxes.add((round(float(mb.width), 1), round(float(mb.height), 1)))
    box_ok = len(boxes) == 1
    print(f"[{'PASS' if box_ok else 'FAIL'}] MediaBox uniformity: {sorted(boxes)}")
    if not box_ok:
        failures += 1

    # 3. Metadata forbidden-words audit
    metadata_hits = check_metadata_forbidden(reader.metadata, forbidden_words)
    print(f"[{'PASS' if not metadata_hits else 'FAIL'}] Metadata forbidden-words check: {len(metadata_hits)} hits")
    for h in metadata_hits[:10]:
        print(f"    - {h}")
    if metadata_hits:
        failures += 1

    # 4. Text extraction & text audits (forbidden words, ellipsis, double numbering)
    page_texts: List[str] = []
    forbidden_hits: List[str] = []
    ellipsis_hits_all: List[int] = []
    double_num_hits: List[str] = []

    for i, page in enumerate(reader.pages):
        pno = i + 1
        text = page.extract_text() or ""
        page_texts.append(text)
        lowered = text.casefold()
        for kw in forbidden_words:
            if kw.casefold() in lowered:
                forbidden_hits.append(f"P.{pno}: '{kw}'")
        if ("..." in text or "…" in text) and (pno >= 2 or (ellipsis_pages is not None and pno in ellipsis_pages)):
            ellipsis_hits_all.append(pno)
        for dup in find_duplicate_question_numbers(text):
            double_num_hits.append(f"P.{pno}: '{dup}'")

    print(f"[{'PASS' if not forbidden_hits else 'FAIL'}] Body forbidden-words ({len(forbidden_words)} terms): {len(forbidden_hits)} hits")
    for h in forbidden_hits[:10]:
        print(f"    - {h}")
    if forbidden_hits:
        failures += 1

    print(f"[{'PASS' if not double_num_hits else 'WARN'}] Potential duplicate question numbers: {len(double_num_hits)} hits")
    for h in double_num_hits[:10]:
        print(f"    - {h}")

    # Ellipsis truncation check (INFO by default; FAIL when --fail-on-ellipsis or --ellipsis-pages matches)
    if ellipsis_pages is not None:
        scoped_hits = [p for p in ellipsis_hits_all if p in ellipsis_pages]
        other_hits = [p for p in ellipsis_hits_all if p not in ellipsis_pages]
        print(
            f"[{'PASS' if not scoped_hits else 'FAIL'}] Ellipsis truncation check "
            f"(strict pages {sorted(ellipsis_pages)}): {len(scoped_hits)} page(s)"
        )
        if scoped_hits:
            print(f"    - Strict-gate hit pages: {scoped_hits}")
            failures += 1
        if other_hits:
            print(f"[INFO] Other interior pages containing '...' / '…': {other_hits}")
    elif fail_on_ellipsis:
        print(f"[{'PASS' if not ellipsis_hits_all else 'FAIL'}] Ellipsis truncation check (strict all interior): {len(ellipsis_hits_all)} page(s)")
        if ellipsis_hits_all:
            print(f"    - Pages: {ellipsis_hits_all}")
            failures += 1
    elif ellipsis_hits_all:
        print(f"[INFO] Pages containing '...' / '…' (verify no table truncation): {ellipsis_hits_all}")
    else:
        print("[PASS] Ellipsis truncation check: 0 interior pages with '...' / '…'")

    # 5. Optional self-spoiling answer-word check
    if spoilers_config_path is not None:
        spoilers_cfg = load_json_config(spoilers_config_path, "Spoilers")
        spoiler_hits = check_spoilers(page_texts, spoilers_cfg)
        print(f"[{'PASS' if not spoiler_hits else 'FAIL'}] Same-page self-spoiling check: {len(spoiler_hits)} hits")
        for h in spoiler_hits[:10]:
            print(f"    - {h}")
        if spoiler_hits:
            failures += 1

    # 6. Optional TOC target-page verification
    if toc_config_path is not None:
        toc_cfg = load_json_config(toc_config_path, "TOC")
        toc_mismatches = check_toc(page_texts, toc_cfg)
        print(f"[{'PASS' if not toc_mismatches else 'FAIL'}] TOC target-page verification: {len(toc_mismatches)} mismatches")
        for m in toc_mismatches[:10]:
            print(f"    - {m}")
        if toc_mismatches:
            failures += 1

    # 7. Pixel-level Monochrome & Fill-Rate Audit (Pages 2..N)
    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    color_violations = []
    low_fill_pages = []
    fill_rates = []

    for i in range(1, num_pages):
        pno = i + 1
        img = render_page_rgb(pdf_doc, i, scale=dpi_scale)
        color_px, fill_ratio = check_monochrome_and_fill(img, color_threshold=effective_threshold)
        fill_rates.append((pno, fill_ratio))
        if color_px > 0:
            color_violations.append((pno, color_px))
        if fill_ratio < min_fill:
            low_fill_pages.append((pno, fill_ratio))

    pdf_doc.close()

    mode_label = "strict zero-chroma" if strict_gray else "anti-aliasing tolerance"
    print(
        f"[{'PASS' if not color_violations else 'FAIL'}] Interior monochrome audit "
        f"(P.2-{num_pages}, threshold={effective_threshold}, {mode_label}): "
        f"{len(color_violations)} pages with color pixels"
    )
    for pno, cnt in color_violations[:10]:
        print(f"    - P.{pno}: {cnt} color pixels")
    if color_violations:
        failures += 1

    if fill_rates:
        min_p = min(fill_rates, key=lambda x: x[1])
        max_p = max(fill_rates, key=lambda x: x[1])
        print(
            f"[{'PASS' if not low_fill_pages else 'FAIL'}] Interior fill-rate audit "
            f"(min >= {min_fill*100:.0f}%): range {min_p[1]*100:.1f}% (P.{min_p[0]}) .. {max_p[1]*100:.1f}% (P.{max_p[0]})"
        )
        for pno, ratio in low_fill_pages:
            print(f"    - Orphan/low-fill page P.{pno}: {ratio*100:.1f}%")
        if low_fill_pages:
            failures += 1

    print("=== Audit Complete:", "ALL PASSED ===" if failures == 0 else f"{failures} GATE(S) FAILED ===")
    return 1 if failures > 0 else 0


def decode_ascii85_payload(raw_bytes: bytes) -> bytes:
    """
    Decode an Adobe ASCII85Decode PDF stream payload without touching any inner filter.
    Handles whitespace, standard `<~ ... ~>`, and ReportLab's `... ~>` (no leading `<~`).
    """
    stripped = raw_bytes.strip()
    if stripped.endswith(b"~>"):
        if not stripped.startswith(b"<~"):
            stripped = b"<~" + stripped
        return base64.a85decode(stripped, adobe=True)
    return base64.a85decode(stripped, adobe=False)


def _strip_ascii85_from_stream(stream_obj: StreamObject) -> Tuple[bool, int]:
    """
    Remove a leading `/ASCII85Decode` filter from a PDF StreamObject in place.
    Leaves inner filters (e.g. `/DCTDecode` JPEG bytes) untouched and lossless.
    """
    flt = _resolve(stream_obj.get("/Filter"))
    if flt is None:
        return False, 0

    raw_bytes = stream_obj._data
    if not isinstance(raw_bytes, (bytes, bytearray)):
        return False, 0
    raw_bytes = bytes(raw_bytes)

    if isinstance(flt, NameObject) and str(flt) == "/ASCII85Decode":
        decoded = decode_ascii85_payload(raw_bytes)
        stream_obj._data = decoded
        del stream_obj["/Filter"]
        if "/DecodeParms" in stream_obj:
            del stream_obj["/DecodeParms"]
        stream_obj[NameObject("/Length")] = NumberObject(len(decoded))
        return True, len(raw_bytes) - len(decoded)

    if isinstance(flt, ArrayObject) and len(flt) >= 1:
        first_flt = _resolve(flt[0])
        if str(first_flt) == "/ASCII85Decode":
            decoded = decode_ascii85_payload(raw_bytes)
            stream_obj._data = decoded
            remaining = [f for f in flt[1:]]
            if len(remaining) == 1:
                stream_obj[NameObject("/Filter")] = remaining[0]
            elif len(remaining) > 1:
                stream_obj[NameObject("/Filter")] = ArrayObject(remaining)
            else:
                del stream_obj["/Filter"]

            # Keep /DecodeParms aligned if it was an array matching /Filter.
            dp = _resolve(stream_obj.get("/DecodeParms"))
            if isinstance(dp, ArrayObject) and len(dp) >= 1:
                rem_dp = [p for p in dp[1:]]
                if len(rem_dp) == 0 or all(isinstance(_resolve(p), NullObject) for p in rem_dp):
                    del stream_obj["/DecodeParms"]
                elif len(rem_dp) == 1:
                    stream_obj[NameObject("/DecodeParms")] = rem_dp[0]
                else:
                    stream_obj[NameObject("/DecodeParms")] = ArrayObject(rem_dp)
            elif len(remaining) == 0 and "/DecodeParms" in stream_obj:
                del stream_obj["/DecodeParms"]

            stream_obj[NameObject("/Length")] = NumberObject(len(decoded))
            return True, len(raw_bytes) - len(decoded)

    return False, 0


def _visit_stream_and_nested(obj: Any, visited: Set[Any]) -> Tuple[int, int]:
    """Recursively strip `/ASCII85Decode` from a stream and any nested Form XObjects."""
    if isinstance(obj, IndirectObject):
        key: Any = ("ref", obj.idnum, obj.generation)
    else:
        key = ("id", id(obj))
    if key in visited:
        return 0, 0
    visited.add(key)

    resolved = _resolve(obj)
    count = 0
    saved = 0

    if isinstance(resolved, StreamObject):
        changed, delta = _strip_ascii85_from_stream(resolved)
        if changed:
            count += 1
            saved += delta
        # Nested Form XObjects may contain their own /Resources -> /XObject streams.
        sub_res = _resolve(resolved.get("/Resources"))
        if sub_res is not None and hasattr(sub_res, "get"):
            c2, s2 = _visit_resources(sub_res, visited)
            count += c2
            saved += s2

    return count, saved


def _visit_resources(resources: Any, visited: Set[Any]) -> Tuple[int, int]:
    if not hasattr(resources, "get"):
        return 0, 0
    xobjects = _resolve(resources.get("/XObject"))
    if not xobjects or not hasattr(xobjects, "values"):
        return 0, 0

    count = 0
    saved = 0
    for xobj in xobjects.values():
        c, s = _visit_stream_and_nested(xobj, visited)
        count += c
        saved += s
    return count, saved


def strip_ascii85_filters(writer: PdfWriter) -> Tuple[int, int]:
    """
    Traverse every page's content streams and XObject resources, stripping leading
    `/ASCII85Decode` wrappers losslessly (never re-encoding embedded image streams).
    """
    visited: Set[Any] = set()
    total_count = 0
    total_saved = 0

    for page in writer.pages:
        contents = page.get("/Contents")
        if contents is not None:
            resolved_contents = _resolve(contents)
            if isinstance(resolved_contents, ArrayObject):
                for item in resolved_contents:
                    c, s = _visit_stream_and_nested(item, visited)
                    total_count += c
                    total_saved += s
            else:
                c, s = _visit_stream_and_nested(contents, visited)
                total_count += c
                total_saved += s

        resources = _resolve(page.get("/Resources"))
        if resources is not None:
            c, s = _visit_resources(resources, visited)
            total_count += c
            total_saved += s

    return total_count, total_saved


def run_lossless_compress(input_pdf: Path, output_pdf: Path, verify_pixels: bool) -> int:
    orig_size = input_pdf.stat().st_size
    print(f"=== Lossless Stream Compression: {input_pdf.name} ({orig_size / 1048576:.2f} MB) ===")

    writer = PdfWriter(clone_from=str(input_pdf))

    stripped_count, stripped_bytes = strip_ascii85_filters(writer)
    print(f"[INFO] Stripped /ASCII85Decode wrapper from {stripped_count} stream(s) ({stripped_bytes} bytes saved before Flate)")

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
            doc_a.close()
            doc_b.close()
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Print-First PDF QA Auditor & Lossless Compressor")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_audit = subparsers.add_parser("audit", help="Run automated print-readiness checks on a PDF")
    p_audit.add_argument("pdf", type=Path, help="Input PDF file")
    p_audit.add_argument("--max-pages", type=int, default=55, help="Maximum allowed page count (default: 55)")
    p_audit.add_argument("--min-fill", type=float, default=0.50, help="Minimum vertical fill ratio for interior pages (default: 0.50)")
    p_audit.add_argument("--scale", type=float, default=1.2, help="Render scale for pixel scan (default: 1.2)")
    p_audit.add_argument(
        "--color-threshold",
        type=int,
        default=DEFAULT_COLOR_THRESHOLD,
        help=f"Max allowed RGB spread per pixel to tolerate anti-aliasing fringing (default: {DEFAULT_COLOR_THRESHOLD})",
    )
    p_audit.add_argument(
        "--strict-gray",
        action="store_true",
        help="Force color threshold to 0 for absolute zero-chroma monochrome verification",
    )
    p_audit.add_argument(
        "--forbidden-words-file",
        type=Path,
        default=None,
        help="Optional .txt (one term per line, # comments) or .json (string array) blacklist file",
    )
    p_audit.add_argument(
        "--replace-default-forbidden",
        action="store_true",
        help="Replace built-in default forbidden words instead of merging with --forbidden-words-file",
    )
    p_audit.add_argument(
        "--fail-on-ellipsis",
        action="store_true",
        help="Fail the audit if any interior page contains '...' or '…' (default: INFO only)",
    )
    p_audit.add_argument(
        "--ellipsis-pages",
        type=str,
        default=None,
        help="Comma-separated 1-indexed page numbers (e.g., '3,6,10') to strictly reject '...' / '…'",
    )
    p_audit.add_argument(
        "--spoilers-config",
        type=Path,
        default=None,
        help="Optional JSON mapping {'page_number': ['answer_word_1', ...]} for same-page self-spoiling checks",
    )
    p_audit.add_argument(
        "--toc-config",
        type=Path,
        default=None,
        help="Optional JSON mapping {'expected_page_number': 'heading_marker'} for TOC verification",
    )

    p_comp = subparsers.add_parser("compress", help="Losslessly strip /ASCII85Decode, re-compress streams & deduplicate objects")
    p_comp.add_argument("input_pdf", type=Path, help="Source PDF")
    p_comp.add_argument("output_pdf", type=Path, help="Output compressed PDF")
    p_comp.add_argument("--no-verify", action="store_true", help="Skip pixel-by-pixel zero-diff verification")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "audit":
        if args.color_threshold < 0:
            parser.error("--color-threshold must be >= 0")
        if args.replace_default_forbidden and args.forbidden_words_file is None:
            parser.error("--replace-default-forbidden requires --forbidden-words-file")
        ellipsis_page_set = parse_page_list(args.ellipsis_pages) if args.ellipsis_pages is not None else None
        sys.exit(
            run_audit(
                args.pdf,
                args.max_pages,
                args.min_fill,
                args.scale,
                color_threshold=args.color_threshold,
                strict_gray=args.strict_gray,
                forbidden_words_file=args.forbidden_words_file,
                replace_default_forbidden=args.replace_default_forbidden,
                fail_on_ellipsis=args.fail_on_ellipsis,
                ellipsis_pages=ellipsis_page_set,
                spoilers_config_path=args.spoilers_config,
                toc_config_path=args.toc_config,
            )
        )
    elif args.command == "compress":
        sys.exit(run_lossless_compress(args.input_pdf, args.output_pdf, verify_pixels=not args.no_verify))


if __name__ == "__main__":
    main()
