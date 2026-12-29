from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class HeaderRecommendation(BaseModel):
    proposed_headline: str
    rationale: str
    jd_keywords_hit: list[str] = Field(default_factory=list)


class SummaryRecommendation(BaseModel):
    proposed_summary: str
    rationale: str
    jd_keywords_hit: list[str] = Field(default_factory=list)


class EvidenceBackedSkill(BaseModel):
    skill: str
    evidence_source: Literal["master_cv", "extended_evidence"] = "extended_evidence"
    evidence_excerpt: str
    verification_status: Literal["verified", "check_quote"] = "verified"


class SkillGroupProposal(BaseModel):
    group_id: str
    category: str
    ordered_skills: list[str] = Field(default_factory=list)
    removed_skills: list[str] = Field(default_factory=list)
    added_from_evidence: list[EvidenceBackedSkill] = Field(default_factory=list)
    rationale: str = ""


class BulletProposal(BaseModel):
    proposal_id: str = ""
    action: Literal["keep", "modify", "hide", "add"]
    source_bullet_id: str | None = None
    proposed_text: str
    jd_requirement: str = ""
    rationale: str = ""
    evidence_source: Literal["master_cv", "extended_evidence"] = "master_cv"
    evidence_excerpt: str = ""
    verification_status: Literal["verified", "check_quote"] = "verified"
    metric_warning: bool = False
    warning_message: str = ""


class RoleProposal(BaseModel):
    role_id: str
    bullets: list[BulletProposal] = Field(default_factory=list)


class JDGapItem(BaseModel):
    requirement: str
    priority: Literal["must_have", "nice_to_have"] = "must_have"
    mitigation_note: str = ""


class TailoringProposal(BaseModel):
    """Structured Output schema returned by Gemini and audited by grounding_validator."""

    header: HeaderRecommendation
    summary: SummaryRecommendation
    skill_groups: list[SkillGroupProposal] = Field(default_factory=list)
    roles: list[RoleProposal] = Field(default_factory=list)
    jd_gaps: list[JDGapItem] = Field(default_factory=list)
    overall_fit_notes: str = ""


DecisionStatus = Literal["pending", "accepted", "rejected", "edited"]


class FieldDecision(BaseModel):
    status: DecisionStatus = "pending"
    custom_text: str = ""


class SkillGroupDecision(BaseModel):
    status: DecisionStatus = "pending"
    custom_skills: list[str] = Field(default_factory=list)


class BulletDecision(BaseModel):
    status: DecisionStatus = "pending"
    custom_text: str = ""
    hidden: bool = False


class CustomBullet(BaseModel):
    id: str
    role_id: str
    text: str


class DecisionState(BaseModel):
    """User's working review state persisted to SQLite on debounced auto-save."""

    header: FieldDecision = Field(default_factory=FieldDecision)
    summary: FieldDecision = Field(default_factory=FieldDecision)
    skill_groups: dict[str, SkillGroupDecision] = Field(default_factory=dict)
    bullets: dict[str, BulletDecision] = Field(default_factory=dict)
    additions: dict[str, BulletDecision] = Field(default_factory=dict)
    custom_bullets: list[CustomBullet] = Field(default_factory=list)
    hidden_sections: list[str] = Field(default_factory=list)
