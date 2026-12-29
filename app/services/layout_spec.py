from __future__ import annotations

from dataclasses import dataclass


FONT_CSS_STACKS: dict[str, str] = {
    "Arial": 'Arial, "Helvetica Neue", Helvetica, sans-serif',
    "Calibri": 'Calibri, "Segoe UI", Arial, sans-serif',
    "Inter": 'Inter, ui-sans-serif, system-ui, -apple-system, sans-serif',
    "System Sans": 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Arial, sans-serif',
}

FONT_DOCX_NAMES: dict[str, str] = {
    "Arial": "Arial",
    "Calibri": "Calibri",
    "Inter": "Arial",  # Fallback cleanly if Inter is not installed in Word
    "System Sans": "Arial",
}


@dataclass(frozen=True)
class CVLayoutSpec:
    """Single source of truth for CV and Cover Letter layout across Live Preview, PDF, and DOCX."""

    page_size: str = "A4"  # "A4" or "Letter"
    font_name: str = "Arial"
    margin_mm: float = 18.0  # Uniform 18mm margins on all four sides

    # Page dimensions in mm
    @property
    def page_width_mm(self) -> float:
        return 215.9 if self.page_size == "Letter" else 210.0

    @property
    def page_height_mm(self) -> float:
        return 279.4 if self.page_size == "Letter" else 297.0

    @property
    def css_font_stack(self) -> str:
        return FONT_CSS_STACKS.get(self.font_name, FONT_CSS_STACKS["Arial"])

    @property
    def docx_font_name(self) -> str:
        return FONT_DOCX_NAMES.get(self.font_name, "Arial")

    # Typography sizes (pt) calibrated to reference CV
    name_pt: float = 17.0
    headline_pt: float = 10.5
    contact_pt: float = 9.5
    section_heading_pt: float = 10.5
    body_pt: float = 10.0
    line_spacing: float = 1.22

    # Spacing (pt)
    name_after_pt: float = 4.0
    headline_after_pt: float = 4.0
    contact_after_pt: float = 10.0
    section_before_pt: float = 10.0
    section_after_pt: float = 4.0
    paragraph_after_pt: float = 5.5
    skill_after_pt: float = 2.0
    company_before_pt: float = 6.0
    company_after_pt: float = 2.5
    role_before_pt: float = 4.0
    role_after_pt: float = 2.0
    context_after_pt: float = 3.5
    bullet_after_pt: float = 3.0

    # Indents (mm)
    skill_left_indent_mm: float = 6.0
    skill_hanging_mm: float = 3.5
    bullet_left_indent_mm: float = 7.5
    bullet_hanging_mm: float = 4.0
