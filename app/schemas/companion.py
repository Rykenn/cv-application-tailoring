from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


CoverLetterTone = Literal["concise", "standard", "technical"]
IntroPreset = Literal["why_this_role", "recruiter_dm", "thirty_sec_intro", "application_bio"]
LimitType = Literal["none", "words", "chars"]


class CoverLetterRecord(BaseModel):
    application_id: str
    tone: CoverLetterTone = "standard"
    custom_note: str = ""
    content: str = ""
    generated_cv_hash: str = ""
    updated_at: str = ""


class ShortIntroRecord(BaseModel):
    id: str
    application_id: str
    preset: IntroPreset
    content: str = ""
    generated_cv_hash: str = ""
    updated_at: str = ""


class QAAnswerStructured(BaseModel):
    answer: str
    evidence_used: list[str] = Field(default_factory=list)


class QAItemRecord(BaseModel):
    id: str
    application_id: str
    question: str
    limit_type: LimitType = "none"
    limit_value: int | None = None
    answer: str = ""
    evidence_notes: list[str] = Field(default_factory=list)
    generated_cv_hash: str = ""
    created_at: str = ""
    updated_at: str = ""


class GroundedSource(BaseModel):
    title: str
    uri: str


class SalaryRangeBand(BaseModel):
    label: str
    low_gbp: int
    median_gbp: int
    high_gbp: int
    notes: str = ""


class SalaryResearchSummary(BaseModel):
    role_summary: str
    location: str
    currency: str = "GBP"
    base_low: int
    base_median: int
    base_high: int
    total_comp_notes: str = ""
    location_adjustment_notes: str = ""
    bands: list[SalaryRangeBand] = Field(default_factory=list)
    negotiation_points: list[str] = Field(default_factory=list)
    caveats: str = ""


class SalaryResearchRecord(BaseModel):
    application_id: str
    query_location: str
    currency: str = "GBP"
    summary: SalaryResearchSummary
    sources: list[GroundedSource] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    updated_at: str = ""
