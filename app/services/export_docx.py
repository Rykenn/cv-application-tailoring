from __future__ import annotations

import io
from datetime import datetime

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.schemas.cv import ApprovedCV
from app.services.layout_spec import CVLayoutSpec

BLACK = RGBColor(0x00, 0x00, 0x00)
LINK_SLATE = RGBColor(0x33, 0x41, 0x55)


def _apply_font(run, font_name: str, size_pt: float, *, bold: bool = False, italic: bool = False, colour: RGBColor = BLACK, underline: bool = False) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    run.font.color.rgb = colour
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), font_name)
    rfonts.set(qn("w:hAnsi"), font_name)
    rfonts.set(qn("w:cs"), font_name)
    rfonts.set(qn("w:eastAsia"), font_name)


def _configure_document(spec: CVLayoutSpec) -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(spec.page_width_mm)
    section.page_height = Mm(spec.page_height_mm)
    section.top_margin = Mm(spec.margin_mm)
    section.bottom_margin = Mm(spec.margin_mm)
    section.left_margin = Mm(spec.margin_mm)
    section.right_margin = Mm(spec.margin_mm)

    normal = doc.styles["Normal"]
    normal.font.name = spec.docx_font_name
    normal.font.size = Pt(spec.body_pt)
    normal.font.color.rgb = BLACK
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = spec.line_spacing
    return doc


def _add_header_block(doc: Document, cv: ApprovedCV, spec: CVLayoutSpec) -> None:
    font = spec.docx_font_name

    # Full Name — ALL CAPS Bold
    p_name = doc.add_paragraph()
    p_name.paragraph_format.space_before = Pt(0)
    p_name.paragraph_format.space_after = Pt(spec.name_after_pt)
    p_name.paragraph_format.line_spacing = 1.15
    _apply_font(p_name.add_run(cv.header.full_name.upper()), font, spec.name_pt, bold=True)

    # Headline — Bold
    if cv.header.headline:
        p_head = doc.add_paragraph()
        p_head.paragraph_format.space_before = Pt(0)
        p_head.paragraph_format.space_after = Pt(spec.headline_after_pt)
        p_head.paragraph_format.line_spacing = 1.2
        _apply_font(p_head.add_run(cv.header.headline), font, spec.headline_pt, bold=True)

    # Contact line — pipe-separated
    p_contact = doc.add_paragraph()
    p_contact.paragraph_format.space_before = Pt(0)
    p_contact.paragraph_format.space_after = Pt(spec.contact_after_pt)
    p_contact.paragraph_format.line_spacing = 1.25

    items: list[tuple[str, bool]] = []
    if cv.header.location:
        items.append((cv.header.location, False))
    if cv.header.phone:
        items.append((cv.header.phone, False))
    if cv.header.email:
        items.append((cv.header.email, True))
    for lnk in cv.header.links:
        if lnk.url:
            items.append((lnk.url, True))

    for idx, (text, is_link) in enumerate(items):
        if idx > 0:
            _apply_font(p_contact.add_run(" | "), font, spec.contact_pt)
        _apply_font(
            p_contact.add_run(text),
            font,
            spec.contact_pt,
            colour=LINK_SLATE if is_link else BLACK,
            underline=is_link,
        )


def _add_section_heading(doc: Document, title: str, spec: CVLayoutSpec) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(spec.section_before_pt)
    p.paragraph_format.space_after = Pt(spec.section_after_pt)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.line_spacing = 1.2
    _apply_font(p.add_run(title.upper()), spec.docx_font_name, spec.section_heading_pt, bold=True)


def _add_hanging_bullet(
    doc: Document,
    spec: CVLayoutSpec,
    *,
    left_mm: float,
    hanging_mm: float,
    space_after_pt: float,
    bold_prefix: str = "",
    body_text: str = "",
) -> None:
    font = spec.docx_font_name
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Mm(left_mm)
    p.paragraph_format.first_line_indent = Mm(-hanging_mm)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after_pt)
    p.paragraph_format.line_spacing = spec.line_spacing

    _apply_font(p.add_run("•\t"), font, spec.body_pt)
    if bold_prefix:
        _apply_font(p.add_run(bold_prefix), font, spec.body_pt, bold=True)
    if body_text:
        _apply_font(p.add_run(body_text), font, spec.body_pt)


def build_cv_docx_bytes(cv: ApprovedCV, spec: CVLayoutSpec) -> bytes:
    """Build a clean, ATS-friendly single-column DOCX matching CVLayoutSpec."""
    doc = _configure_document(spec)
    font = spec.docx_font_name

    _add_header_block(doc, cv, spec)

    # 1. Professional Summary
    if cv.summary_paragraphs:
        _add_section_heading(doc, "Professional Summary", spec)
        for idx, para_text in enumerate(cv.summary_paragraphs):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(
                spec.paragraph_after_pt if idx < len(cv.summary_paragraphs) - 1 else 2.0
            )
            p.paragraph_format.line_spacing = spec.line_spacing
            _apply_font(p.add_run(para_text), font, spec.body_pt)

    # 2. Technical Skills
    if cv.skill_groups:
        _add_section_heading(doc, "Technical Skills", spec)
        for sg in cv.skill_groups:
            _add_hanging_bullet(
                doc,
                spec,
                left_mm=spec.skill_left_indent_mm,
                hanging_mm=spec.skill_hanging_mm,
                space_after_pt=spec.skill_after_pt,
                bold_prefix=f"{sg.category}: ",
                body_text=", ".join(sg.skills),
            )

    # 3. Work Experience
    if cv.experience:
        _add_section_heading(doc, "Work Experience", spec)
        for c_idx, comp in enumerate(cv.experience):
            p_comp = doc.add_paragraph()
            p_comp.paragraph_format.space_before = Pt(0 if c_idx == 0 else spec.company_before_pt)
            p_comp.paragraph_format.space_after = Pt(spec.company_after_pt)
            p_comp.paragraph_format.keep_with_next = True
            date_span = f" | {comp.start_date} – {comp.end_date}" if comp.start_date and comp.end_date else (
                f" | {comp.start_date}" if comp.start_date else ""
            )
            _apply_font(p_comp.add_run(f"{comp.company}{date_span}"), font, spec.body_pt, bold=True)

            for r_idx, role in enumerate(comp.roles):
                p_role = doc.add_paragraph()
                p_role.paragraph_format.space_before = Pt(0 if r_idx == 0 else spec.role_before_pt)
                p_role.paragraph_format.space_after = Pt(spec.role_after_pt)
                p_role.paragraph_format.keep_with_next = True
                r_dates = f" | {role.start_date} – {role.end_date}" if role.start_date and role.end_date else (
                    f" | {role.start_date}" if role.start_date else ""
                )
                _apply_font(p_role.add_run(f"{role.title}{r_dates}"), font, spec.body_pt, bold=True, italic=True)

                if role.context:
                    p_ctx = doc.add_paragraph()
                    p_ctx.paragraph_format.space_before = Pt(0)
                    p_ctx.paragraph_format.space_after = Pt(spec.context_after_pt)
                    p_ctx.paragraph_format.line_spacing = spec.line_spacing
                    p_ctx.paragraph_format.keep_with_next = True
                    _apply_font(p_ctx.add_run(role.context), font, spec.body_pt, italic=True)

                for b in role.bullets:
                    _add_hanging_bullet(
                        doc,
                        spec,
                        left_mm=spec.bullet_left_indent_mm,
                        hanging_mm=spec.bullet_hanging_mm,
                        space_after_pt=spec.bullet_after_pt,
                        body_text=b.text,
                    )

    # 4. Education
    if cv.education:
        _add_section_heading(doc, "Education", spec)
        for edu in cv.education:
            p1 = doc.add_paragraph()
            p1.paragraph_format.space_before = Pt(0)
            p1.paragraph_format.space_after = Pt(1.5)
            p1.paragraph_format.keep_with_next = True
            _apply_font(p1.add_run(edu.degree), font, spec.body_pt, bold=True)

            p2 = doc.add_paragraph()
            p2.paragraph_format.space_before = Pt(0)
            p2.paragraph_format.space_after = Pt(4.0)
            dates = f" | {edu.start_date} – {edu.end_date}" if edu.start_date and edu.end_date else (
                f" | {edu.start_date}" if edu.start_date else ""
            )
            _apply_font(p2.add_run(f"{edu.institution}{dates}"), font, spec.body_pt)

    # 5. Certifications
    if cv.certifications:
        _add_section_heading(doc, "Certifications", spec)
        for cert in cv.certifications:
            extra = f" — {cert.issuer}" if cert.issuer else ""
            if cert.date:
                extra += f" ({cert.date})"
            _add_hanging_bullet(
                doc,
                spec,
                left_mm=spec.skill_left_indent_mm,
                hanging_mm=spec.skill_hanging_mm,
                space_after_pt=spec.skill_after_pt,
                bold_prefix=cert.name,
                body_text=extra,
            )

    # 6. Projects
    if cv.projects:
        _add_section_heading(doc, "Projects", spec)
        for proj in cv.projects:
            p1 = doc.add_paragraph()
            p1.paragraph_format.space_before = Pt(0)
            p1.paragraph_format.space_after = Pt(1.5)
            p1.paragraph_format.keep_with_next = True
            _apply_font(p1.add_run(proj.name), font, spec.body_pt, bold=True)
            if proj.url:
                _apply_font(p1.add_run(" | "), font, spec.body_pt)
                _apply_font(p1.add_run(proj.url), font, spec.body_pt, colour=LINK_SLATE, underline=True)
            if proj.description:
                p2 = doc.add_paragraph()
                p2.paragraph_format.space_before = Pt(0)
                p2.paragraph_format.space_after = Pt(4.0)
                _apply_font(p2.add_run(proj.description), font, spec.body_pt)

    # 7. Interests & Leadership
    if cv.interests:
        _add_section_heading(doc, "Interests & Leadership", spec)
        for item in cv.interests:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(3.5)
            p.paragraph_format.line_spacing = spec.line_spacing
            _apply_font(p.add_run(f"{item.title}: "), font, spec.body_pt, bold=True)
            _apply_font(p.add_run(item.description), font, spec.body_pt)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_cover_letter_docx_bytes(
    cv: ApprovedCV,
    cover_letter_text: str,
    company: str,
    role_title: str,
    spec: CVLayoutSpec,
) -> bytes:
    """Build a matching DOCX Cover Letter with the candidate's header and UK date convention."""
    doc = _configure_document(spec)
    font = spec.docx_font_name

    _add_header_block(doc, cv, spec)

    uk_date = datetime.now().strftime("%d %B %Y").lstrip("0")

    p_date = doc.add_paragraph()
    p_date.paragraph_format.space_before = Pt(4.0)
    p_date.paragraph_format.space_after = Pt(8.0)
    _apply_font(p_date.add_run(uk_date), font, spec.body_pt, colour=LINK_SLATE)

    p_re = doc.add_paragraph()
    p_re.paragraph_format.space_before = Pt(0)
    p_re.paragraph_format.space_after = Pt(10.0)
    _apply_font(p_re.add_run(f"Application: {role_title} — {company}"), font, spec.body_pt, bold=True)

    paragraphs = [p.strip() for p in cover_letter_text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    for para_text in paragraphs:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(8.5)
        p.paragraph_format.line_spacing = 1.35
        _apply_font(p.add_run(para_text), font, spec.body_pt)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
