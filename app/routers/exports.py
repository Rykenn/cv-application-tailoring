from __future__ import annotations

import re
from datetime import datetime
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.config import settings
from app.deps import get_profile_mode, repo, templates
from app.services.export_docx import build_cover_letter_docx_bytes, build_cv_docx_bytes
from app.services.export_pdf import PDFExportUnavailableError, render_html_to_pdf_bytes
from app.services.layout_spec import CVLayoutSpec

router = APIRouter(prefix="/applications/{app_id}/export", tags=["exports"])

_SLUG_RE = re.compile(r"[^A-Za-z0-9]+")


def _slug(text: str, fallback: str = "Document") -> str:
    cleaned = _SLUG_RE.sub("_", (text or "").strip()).strip("_")
    return cleaned[:48] or fallback


def _get_layout_spec(mode: str) -> CVLayoutSpec:
    app_settings = repo.get_settings_map(mode)  # type: ignore[arg-type]
    return CVLayoutSpec(
        page_size=app_settings.get("page_size", "A4"),
        font_name=app_settings.get("cv_font", "Arial"),
        margin_mm=18.0,
    )


def _read_print_css() -> str:
    return (settings.static_dir / "css" / "cv-print.css").read_text(encoding="utf-8")


@router.get("/cv.docx")
def export_cv_docx(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    spec = _get_layout_spec(mode)
    docx_bytes = build_cv_docx_bytes(app_data["approved_cv"], spec)
    filename = f"{_slug(app_data['approved_cv'].header.full_name, 'CV')}_CV_{_slug(app_data['company'])}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cv/print", response_class=HTMLResponse)
def export_cv_print_view(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    spec = _get_layout_spec(mode)
    return templates.TemplateResponse(
        request,
        "export/cv_pdf.html",
        {
            "request": request,
            "app_id": app_id,
            "cv": app_data["approved_cv"],
            "spec": spec,
            "print_css": _read_print_css(),
            "show_print_toolbar": True,
        },
    )


@router.get("/cv.pdf")
def export_cv_pdf(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    spec = _get_layout_spec(mode)
    html = templates.get_template("export/cv_pdf.html").render(
        app_id=app_id,
        cv=app_data["approved_cv"],
        spec=spec,
        print_css=_read_print_css(),
        show_print_toolbar=False,
    )
    try:
        pdf_bytes = render_html_to_pdf_bytes(html)
    except PDFExportUnavailableError:
        return RedirectResponse(f"/applications/{app_id}/export/cv/print", status_code=302)

    filename = f"{_slug(app_data['approved_cv'].header.full_name, 'CV')}_CV_{_slug(app_data['company'])}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cover-letter.docx")
def export_cover_letter_docx(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    cl = repo.get_cover_letter(mode, app_id)
    if cl is None or not cl.content.strip():
        raise HTTPException(status_code=404, detail="No cover letter drafted yet")

    spec = _get_layout_spec(mode)
    docx_bytes = build_cover_letter_docx_bytes(
        app_data["approved_cv"],
        cl.content,
        app_data["company"],
        app_data["role_title"],
        spec,
    )
    filename = f"{_slug(app_data['approved_cv'].header.full_name, 'Applicant')}_Cover_Letter_{_slug(app_data['company'])}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/cover-letter/print", response_class=HTMLResponse)
def export_cover_letter_print_view(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    cl = repo.get_cover_letter(mode, app_id)
    if cl is None or not cl.content.strip():
        raise HTTPException(status_code=404, detail="No cover letter drafted yet")

    spec = _get_layout_spec(mode)
    paragraphs = [p.strip() for p in cl.content.replace("\r\n", "\n").split("\n\n") if p.strip()]
    uk_date = datetime.now().strftime("%d %B %Y").lstrip("0")
    return templates.TemplateResponse(
        request,
        "export/cover_letter_pdf.html",
        {
            "request": request,
            "app_id": app_id,
            "cv": app_data["approved_cv"],
            "company": app_data["company"],
            "role_title": app_data["role_title"],
            "uk_date": uk_date,
            "paragraphs": paragraphs,
            "spec": spec,
            "print_css": _read_print_css(),
            "show_print_toolbar": True,
        },
    )


@router.get("/cover-letter.pdf")
def export_cover_letter_pdf(request: Request, app_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    cl = repo.get_cover_letter(mode, app_id)
    if cl is None or not cl.content.strip():
        raise HTTPException(status_code=404, detail="No cover letter drafted yet")

    spec = _get_layout_spec(mode)
    paragraphs = [p.strip() for p in cl.content.replace("\r\n", "\n").split("\n\n") if p.strip()]
    uk_date = datetime.now().strftime("%d %B %Y").lstrip("0")
    html = templates.get_template("export/cover_letter_pdf.html").render(
        app_id=app_id,
        cv=app_data["approved_cv"],
        company=app_data["company"],
        role_title=app_data["role_title"],
        uk_date=uk_date,
        paragraphs=paragraphs,
        spec=spec,
        print_css=_read_print_css(),
        show_print_toolbar=False,
    )
    try:
        pdf_bytes = render_html_to_pdf_bytes(html)
    except PDFExportUnavailableError:
        return RedirectResponse(f"/applications/{app_id}/export/cover-letter/print", status_code=302)

    filename = f"{_slug(app_data['approved_cv'].header.full_name, 'Applicant')}_Cover_Letter_{_slug(app_data['company'])}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
