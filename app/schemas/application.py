from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "draft",
    "tailored",
    "applied",
    "interviewing",
    "offer",
    "rejected",
    "archived",
]

APPLICATION_STATUSES: tuple[tuple[str, str], ...] = (
    ("draft", "Draft"),
    ("tailored", "Tailored"),
    ("applied", "Applied"),
    ("interviewing", "Interviewing"),
    ("offer", "Offer"),
    ("rejected", "Rejected"),
    ("archived", "Archived"),
)


class JDMetadataExtraction(BaseModel):
    company: str = ""
    role_title: str = ""
    location: str = ""


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role_title: str = Field(min_length=1, max_length=200)
    location: str = ""
    job_url: str = ""
    jd_text: str = Field(min_length=10)
    status: ApplicationStatus = "draft"


class ApplicationSummaryRow(BaseModel):
    id: str
    company: str
    role_title: str
    location: str
    job_url: str
    status: ApplicationStatus
    has_tailoring: bool
    accepted_count: int = 0
    total_proposals: int = 0
    created_at: str
    updated_at: str
    applied_at: str | None = None
