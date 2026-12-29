from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.schemas.cv import MasterCV


def extract_text_from_upload(filename: str, content: bytes) -> str:
    """Extract clean plain text from an uploaded .docx or .pdf CV."""
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".docx":
        doc = Document(io.BytesIO(content))
        parts: list[str] = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                parts.append(text)
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = []
        for page in reader.pages:
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(txt)
        return "\n\n".join(pages)

    if suffix in (".txt", ".md"):
        return content.decode("utf-8", errors="replace")

    raise ValueError("Unsupported file type. Upload a .docx, .pdf, .md, or .txt CV.")


def normalise_master_cv_ids(cv: MasterCV) -> MasterCV:
    """Guarantee every skill group, company, role, bullet, education, cert, project, and interest has a unique stable ID."""
    cv = cv.model_copy(deep=True)
    for idx, sg in enumerate(cv.skill_groups, start=1):
        if not sg.id.strip():
            sg.id = f"sg_{idx}"

    role_counter = 0
    for c_idx, comp in enumerate(cv.experience, start=1):
        if not comp.id.strip():
            comp.id = f"comp_{c_idx}"
        for role in comp.roles:
            role_counter += 1
            if not role.id.strip():
                role.id = f"role_{role_counter}"
            for b_idx, bullet in enumerate(role.bullets, start=1):
                if not bullet.id.strip():
                    bullet.id = f"b_{role_counter}_{b_idx}"

    for idx, edu in enumerate(cv.education, start=1):
        if not edu.id.strip():
            edu.id = f"edu_{idx}"
    for idx, cert in enumerate(cv.certifications, start=1):
        if not cert.id.strip():
            cert.id = f"cert_{idx}"
    for idx, proj in enumerate(cv.projects, start=1):
        if not proj.id.strip():
            proj.id = f"proj_{idx}"
    for idx, item in enumerate(cv.interests, start=1):
        if not item.id.strip():
            item.id = f"int_{idx}"
    return cv
