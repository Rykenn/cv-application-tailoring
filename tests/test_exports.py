from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.config import settings
from app.schemas.cv import ApprovedCV, MasterCV
from app.services.export_docx import build_cover_letter_docx_bytes, build_cv_docx_bytes
from app.services.export_pdf import (
    PDFExportUnavailableError,
    detect_chromium_binary,
    render_html_to_pdf_bytes,
)
from app.services.layout_spec import CVLayoutSpec

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"


def test_docx_export_applies_18mm_margins_arial_and_approved_content():
    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    cv = ApprovedCV.from_master(master)
    spec = CVLayoutSpec(page_size="A4", font_name="Arial", margin_mm=18.0)

    raw = build_cv_docx_bytes(cv, spec)
    assert len(raw) > 5000

    doc = Document(io.BytesIO(raw))
    sec = doc.sections[0]
    # Verify uniform 18mm margins (within 0.2mm EMU rounding)
    assert abs(sec.top_margin.mm - 18.0) < 0.2
    assert abs(sec.bottom_margin.mm - 18.0) < 0.2
    assert abs(sec.left_margin.mm - 18.0) < 0.2
    assert abs(sec.right_margin.mm - 18.0) < 0.2
    assert doc.styles["Normal"].font.name == "Arial"

    all_text = "\n".join(p.text for p in doc.paragraphs)
    assert "ALEX MORGAN" in all_text
    assert "PROFESSIONAL SUMMARY" in all_text
    assert "TECHNICAL SKILLS" in all_text
    assert "WORK EXPERIENCE" in all_text
    assert "Northstar FinTech Ltd" in all_text
    assert "INTERESTS & LEADERSHIP" in all_text

    # Cover letter DOCX
    cl_raw = build_cover_letter_docx_bytes(
        cv,
        "Dear Hiring Team,\n\nI am keen to apply.\n\nYours faithfully,\nAlex Morgan",
        "ThamesPay Digital Bank",
        "Senior Data Engineer",
        spec,
    )
    cl_doc = Document(io.BytesIO(cl_raw))
    cl_text = "\n".join(p.text for p in cl_doc.paragraphs)
    assert "ALEX MORGAN" in cl_text
    assert "ThamesPay Digital Bank" in cl_text
    assert "Yours faithfully" in cl_text


def test_pdf_export_fallback_when_no_browser(monkeypatch):
    monkeypatch.setattr("app.services.export_pdf.detect_chromium_binary", lambda explicit=None: None)
    try:
        render_html_to_pdf_bytes("<html><body>Hello</body></html>")
        assert False, "Expected PDFExportUnavailableError"
    except PDFExportUnavailableError:
        pass


def test_pdf_export_renders_selectable_ats_text_if_chromium_installed():
    binary = detect_chromium_binary()
    if not binary:
        return  # Skip headless render on environments without Chrome/Edge

    from jinja2 import Environment, FileSystemLoader

    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    cv = ApprovedCV.from_master(master)
    spec = CVLayoutSpec(page_size="A4", font_name="Arial", margin_mm=18.0)

    env = Environment(loader=FileSystemLoader(str(settings.templates_dir)))
    print_css = (settings.static_dir / "css" / "cv-print.css").read_text(encoding="utf-8")
    html = env.get_template("export/cv_pdf.html").render(
        app_id="test",
        cv=cv,
        spec=spec,
        print_css=print_css,
        show_print_toolbar=False,
    )
    pdf_bytes = render_html_to_pdf_bytes(html)
    assert pdf_bytes.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1
    extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "ALEX MORGAN" in extracted
    assert "Northstar FinTech" in extracted
