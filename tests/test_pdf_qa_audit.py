import base64
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    EncodedStreamObject,
    NameObject,
    NumberObject,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pdf_qa_audit as qa  # noqa: E402

A4_W = 595.28
A4_H = 841.89


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _make_text_page_content(
    lines,
    rgb=(0.0, 0.0, 0.0),
    top_y=770,
    bottom_y=90,
) -> bytes:
    """Build a simple Helvetica content stream spanning vertically so fill ratio > 0.70."""
    r, g, b = rgb
    parts = [f"{r:.4f} {g:.4f} {b:.4f} rg"]
    if lines:
        parts.append("BT /F1 11 Tf")
        y = top_y
        for line in lines:
            parts.append(f"1 0 0 1 48 {y:.1f} Tm ({_pdf_escape(line)}) Tj")
            y -= 18
        parts.append("ET")
    # Add two subtle horizontal rules near top & bottom of usable body area so fill ratio is realistic.
    parts.append(f"48 {top_y + 12} m 547 {top_y + 12} l S")
    parts.append(f"48 {bottom_y} m 547 {bottom_y} l S")
    return "\n".join(parts).encode("latin-1", errors="replace")


def _build_pdf(
    path: Path,
    page_specs,
    metadata=None,
    compress_streams: bool = False,
):
    """Create a multi-page A4 PDF purely with pypdf + Pillow."""
    writer = PdfWriter()
    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)

    for spec in page_specs:
        page = writer.add_blank_page(width=A4_W, height=A4_H)
        resources = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
            }
        )
        content_bytes = spec["content"]
        if "xobjects" in spec:
            xobj_dict = DictionaryObject()
            for xname, xobj in spec["xobjects"].items():
                xobj_ref = writer._add_object(xobj)
                xobj_dict[NameObject(xname)] = xobj_ref
            resources[NameObject("/XObject")] = xobj_dict

        page[NameObject("/Resources")] = resources
        stream = DecodedStreamObject()
        stream.set_data(content_bytes)
        if compress_streams:
            stream = stream.flate_encode()
        page[NameObject("/Contents")] = writer._add_object(stream)

    if metadata:
        writer.add_metadata(metadata)

    with open(path, "wb") as fh:
        writer.write(fh)


def _make_jpeg_bytes(size=(240, 320)) -> bytes:
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(size[1]):
        for x in range(size[0]):
            px[x, y] = ((x * 3) % 256, (y * 2) % 256, ((x + y) * 2) % 256)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _make_ascii85_jpeg_xobject(jpeg_bytes: bytes, size=(240, 320), omit_leading_tilde: bool = False) -> EncodedStreamObject:
    a85 = base64.a85encode(jpeg_bytes, adobe=True)
    if omit_leading_tilde and a85.startswith(b"<~"):
        a85 = a85[2:]
    xobj = EncodedStreamObject()
    xobj[NameObject("/Type")] = NameObject("/XObject")
    xobj[NameObject("/Subtype")] = NameObject("/Image")
    xobj[NameObject("/Width")] = NumberObject(size[0])
    xobj[NameObject("/Height")] = NumberObject(size[1])
    xobj[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    xobj[NameObject("/BitsPerComponent")] = NumberObject(8)
    xobj[NameObject("/Filter")] = ArrayObject([NameObject("/ASCII85Decode"), NameObject("/DCTDecode")])
    xobj._data = a85
    xobj[NameObject("/Length")] = NumberObject(len(a85))
    return xobj


class TestPdfQaAudit(unittest.TestCase):
    def test_metadata_forbidden_words(self):
        with tempfile.TemporaryDirectory() as td:
            pdf_bad = Path(td) / "bad_meta.pdf"
            _build_pdf(
                pdf_bad,
                [
                    {"content": _make_text_page_content(["Cover Page"])},
                    {"content": _make_text_page_content(["Clean interior page"])},
                ],
                metadata={
                    "/Title": "Workbook Final DRAFT ONLY",
                    "/Author": "Demo Author",
                },
            )
            bl_file = Path(td) / "bl.txt"
            bl_file.write_text("# comment\nDRAFT ONLY\n", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = qa.run_audit(pdf_bad, max_pages=10, min_fill=0.50, dpi_scale=0.6, forbidden_words_file=bl_file)
            self.assertEqual(rc, 1)
            self.assertIn("Metadata /Title: 'DRAFT ONLY'", buf.getvalue())

            # Built-in default metadata hit without external blacklist
            pdf_default = Path(td) / "default_meta.pdf"
            _build_pdf(
                pdf_default,
                [
                    {"content": _make_text_page_content(["Cover"])},
                    {"content": _make_text_page_content(["Clean page"])},
                ],
                metadata={"/Subject": "Contains Original Companion Passage tag"},
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = qa.run_audit(pdf_default, max_pages=10, min_fill=0.50, dpi_scale=0.6)
            self.assertEqual(rc2, 1)
            self.assertIn("Metadata /Subject: 'Original Companion Passage'", buf2.getvalue())

    def test_external_forbidden_words_txt_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            txt_path = Path(td) / "words.txt"
            txt_path.write_text("\n# comment line\nLEGACY_A\n  LEGACY_B  \n", encoding="utf-8")
            merged = qa.load_forbidden_words(txt_path, replace_default=False)
            self.assertIn("LEGACY_A", merged)
            self.assertIn("LEGACY_B", merged)
            self.assertIn("Original Companion Passage", merged)

            replaced = qa.load_forbidden_words(txt_path, replace_default=True)
            self.assertEqual(replaced, ["LEGACY_A", "LEGACY_B"])

            json_path = Path(td) / "words.json"
            json_path.write_text(json.dumps(["TERM_ONE", "TERM_TWO", ""], ensure_ascii=False), encoding="utf-8")
            loaded_json = qa.load_forbidden_words(json_path, replace_default=True)
            self.assertEqual(loaded_json, ["TERM_ONE", "TERM_TWO"])

    def test_strict_gray_vs_default_tolerance(self):
        with tempfile.TemporaryDirectory() as td:
            pdf_tinted = Path(td) / "tinted.pdf"
            # Subtle RGB tint: (0.47, 0.47, 0.50) => approx (120, 120, 128), spread ~8
            # Passes default threshold=12, FAILS --strict-gray (threshold=0) and threshold=4.
            _build_pdf(
                pdf_tinted,
                [
                    {"content": _make_text_page_content(["Cover"], rgb=(0.1, 0.2, 0.6))},
                    {"content": _make_text_page_content(["Subtle anti-aliasing tint test"], rgb=(0.47, 0.47, 0.50))},
                ],
            )
            buf_tol = io.StringIO()
            with redirect_stdout(buf_tol):
                rc_tol = qa.run_audit(pdf_tinted, max_pages=10, min_fill=0.50, dpi_scale=0.6, color_threshold=12, strict_gray=False)
            self.assertEqual(rc_tol, 0)

            buf_strict = io.StringIO()
            with redirect_stdout(buf_strict):
                rc_strict = qa.run_audit(pdf_tinted, max_pages=10, min_fill=0.50, dpi_scale=0.6, color_threshold=12, strict_gray=True)
            self.assertEqual(rc_strict, 1)
            self.assertIn("threshold=0, strict zero-chroma", buf_strict.getvalue())

            buf_custom = io.StringIO()
            with redirect_stdout(buf_custom):
                rc_custom = qa.run_audit(pdf_tinted, max_pages=10, min_fill=0.50, dpi_scale=0.6, color_threshold=4, strict_gray=False)
            self.assertEqual(rc_custom, 1)

    def test_duplicate_question_number_detection(self):
        # Should detect start-of-line, multi-column, and inline echoed question numbers.
        sample = "\n".join(
            [
                "21 21 ____",
                "Column A      12 12. Answer here",
                "11 The museum closes at 11 ____",
                "3) Visitors waited near the gate at 3 ______",
                # Should NOT trigger false positives:
                "Year range 2025 2025 and 1999 1999",
                "Date 12/12 or 12 12 2026 or 03-03",
                "Values 3.3 and 3 3.5 and ratio 10:10",
                "Spacing 8 8 mm and score 50 50%",
                "Normal sentence with number 12 today.",
            ]
        )
        hits = qa.find_duplicate_question_numbers(sample)
        joined = " | ".join(hits)
        self.assertIn("21 21", joined)
        self.assertIn("12 12", joined)
        self.assertIn("11 The museum closes at 11 ____", joined)
        self.assertIn("3) Visitors waited near the gate at 3 ______", joined)
        self.assertNotIn("2025", joined)
        self.assertNotIn("1999", joined)
        self.assertNotIn("12/12", joined)
        self.assertNotIn("12 12 2026", joined)
        self.assertNotIn("3.3", joined)
        self.assertNotIn("3 3.5", joined)
        self.assertNotIn("10:10", joined)
        self.assertNotIn("8 8 mm", joined)
        self.assertNotIn("50 50%", joined)

    def test_ellipsis_gate_and_page_scope(self):
        with tempfile.TemporaryDirectory() as td:
            pdf_ell = Path(td) / "ellipsis.pdf"
            _build_pdf(
                pdf_ell,
                [
                    {"content": _make_text_page_content(["Cover"])},
                    {"content": _make_text_page_content(["Prose note without table truncation"])},
                    {"content": _make_text_page_content(["Truncated gloss meaning..."])},
                    {"content": _make_text_page_content(["Clean ending page"])},
                ],
            )
            # Default: INFO only -> PASS
            buf_info = io.StringIO()
            with redirect_stdout(buf_info):
                rc_info = qa.run_audit(pdf_ell, max_pages=10, min_fill=0.50, dpi_scale=0.6)
            self.assertEqual(rc_info, 0)
            self.assertIn("[INFO]", buf_info.getvalue())

            # --fail-on-ellipsis -> FAIL
            buf_fail = io.StringIO()
            with redirect_stdout(buf_fail):
                rc_fail = qa.run_audit(pdf_ell, max_pages=10, min_fill=0.50, dpi_scale=0.6, fail_on_ellipsis=True)
            self.assertEqual(rc_fail, 1)

            # --ellipsis-pages 2 (only P.2 checked strictly) -> PASS; --ellipsis-pages 3 -> FAIL
            buf_p2 = io.StringIO()
            with redirect_stdout(buf_p2):
                rc_p2 = qa.run_audit(pdf_ell, max_pages=10, min_fill=0.50, dpi_scale=0.6, ellipsis_pages={2})
            self.assertEqual(rc_p2, 0)

            buf_p3 = io.StringIO()
            with redirect_stdout(buf_p3):
                rc_p3 = qa.run_audit(pdf_ell, max_pages=10, min_fill=0.50, dpi_scale=0.6, ellipsis_pages={3})
            self.assertEqual(rc_p3, 1)

    def test_spoilers_and_toc_configs(self):
        with tempfile.TemporaryDirectory() as td:
            pdf_path = Path(td) / "hooks.pdf"
            _build_pdf(
                pdf_path,
                [
                    {"content": _make_text_page_content(["Cover"])},
                    {"content": _make_text_page_content(["Contents Overview", "Education note tests word boundary only"])},
                    {"content": _make_text_page_content(["Day 01 Listening", "Hint: visit the museum early"])},
                    {"content": _make_text_page_content(["Day 02 Writing"])},
                ],
            )
            toc_ok = Path(td) / "toc_ok.json"
            toc_ok.write_text(json.dumps({"2": "Contents", "3": "Day 01", "4": "Day 02"}), encoding="utf-8")
            toc_bad = Path(td) / "toc_bad.json"
            toc_bad.write_text(json.dumps({"2": "Contents", "3": "Day 99"}), encoding="utf-8")

            spoil_ok = Path(td) / "spoil_ok.json"
            # "cat" must NOT falsely match "Education", and "lantern" is absent from P.3.
            spoil_ok.write_text(json.dumps({"2": ["cat"], "3": ["lantern"]}), encoding="utf-8")
            spoil_bad = Path(td) / "spoil_bad.json"
            spoil_bad.write_text(json.dumps({"3": ["Museum"]}), encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    qa.run_audit(
                        pdf_path, max_pages=10, min_fill=0.50, dpi_scale=0.6,
                        toc_config_path=toc_ok, spoilers_config_path=spoil_ok,
                    ),
                    0,
                )
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    qa.run_audit(pdf_path, max_pages=10, min_fill=0.50, dpi_scale=0.6, toc_config_path=toc_bad),
                    1,
                )
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    qa.run_audit(pdf_path, max_pages=10, min_fill=0.50, dpi_scale=0.6, spoilers_config_path=spoil_bad),
                    1,
                )

    def test_lossless_ascii85_strip_and_zero_pixel_diff(self):
        with tempfile.TemporaryDirectory() as td:
            jpeg_bytes = _make_jpeg_bytes(size=(240, 320))
            # Direct decoder unit checks for standard Adobe <~...~>, ReportLab ...~>, and bare payloads.
            a85_adobe = base64.a85encode(jpeg_bytes, adobe=True)
            a85_reportlab = a85_adobe[2:]  # ReportLab omits leading '<~' (per ISO 32000-1 §7.4.3)
            a85_bare = base64.a85encode(jpeg_bytes, adobe=False)
            self.assertEqual(qa.decode_ascii85_payload(a85_adobe), jpeg_bytes)
            self.assertEqual(qa.decode_ascii85_payload(a85_reportlab), jpeg_bytes)
            self.assertEqual(qa.decode_ascii85_payload(a85_bare), jpeg_bytes)

            # Use spec-compliant PDF ASCII85 streams (no leading '<~', trailing '~>') so pdfium renders both cleanly.
            xobj_p1 = _make_ascii85_jpeg_xobject(jpeg_bytes, size=(240, 320), omit_leading_tilde=True)
            xobj_p2 = _make_ascii85_jpeg_xobject(jpeg_bytes, size=(240, 320), omit_leading_tilde=True)

            # Build uncompressed content stream inflated with repetitive vector ops so Flate also helps.
            cover_content = b"q 595.28 0 0 841.89 0 0 cm /Im0 Do Q\n"
            p2_ops = [b"0 0 0 rg"]
            for y in range(100, 760, 20):
                p2_ops.append(f"48 {y} m 547 {y} l S".encode("ascii"))
            p2_ops.append(b"q 120 0 0 160 60 120 cm /Im1 Do Q")
            p2_content = b"\n".join(p2_ops)

            src_pdf = Path(td) / "bloated.pdf"
            dst_pdf = Path(td) / "optimized.pdf"
            _build_pdf(
                src_pdf,
                [
                    {"content": cover_content, "xobjects": {"/Im0": xobj_p1}},
                    {"content": p2_content, "xobjects": {"/Im1": xobj_p2}},
                ],
                compress_streams=False,
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = qa.run_lossless_compress(src_pdf, dst_pdf, verify_pixels=True)

            self.assertEqual(rc, 0)
            self.assertIn("Stripped /ASCII85Decode wrapper from 2 stream(s)", buf.getvalue())
            self.assertIn("max_pixel_diff = 0", buf.getvalue())
            self.assertLess(dst_pdf.stat().st_size, src_pdf.stat().st_size)

            # Verify raw JPEG bytes remain bit-for-bit identical and /ASCII85Decode is gone.
            reader = PdfReader(str(dst_pdf))
            for page_idx, im_name in [(0, "/Im0"), (1, "/Im1")]:
                xobjs = reader.pages[page_idx]["/Resources"]["/XObject"].get_object()
                img_obj = xobjs[im_name].get_object()
                self.assertEqual(str(img_obj["/Filter"]), "/DCTDecode")
                self.assertEqual(img_obj._data, jpeg_bytes)


if __name__ == "__main__":
    unittest.main()
