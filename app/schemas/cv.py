from __future__ import annotations

from pydantic import BaseModel, Field


class CVLink(BaseModel):
    label: str = ""
    url: str = ""


class CVHeader(BaseModel):
    full_name: str = ""
    headline: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    links: list[CVLink] = Field(default_factory=list)


class SkillGroup(BaseModel):
    id: str
    category: str
    skills: list[str] = Field(default_factory=list)


class BulletItem(BaseModel):
    id: str
    text: str


class ExperienceRole(BaseModel):
    id: str
    title: str
    start_date: str = ""
    end_date: str = ""
    context: str = ""
    bullets: list[BulletItem] = Field(default_factory=list)


class ExperienceCompany(BaseModel):
    id: str
    company: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    roles: list[ExperienceRole] = Field(default_factory=list)


class EducationItem(BaseModel):
    id: str
    degree: str
    institution: str
    start_date: str = ""
    end_date: str = ""
    details: str = ""


class CertificationItem(BaseModel):
    id: str
    name: str
    issuer: str = ""
    date: str = ""


class ProjectItem(BaseModel):
    id: str
    name: str
    url: str = ""
    description: str = ""


class InterestItem(BaseModel):
    id: str
    title: str
    description: str = ""


class MasterCV(BaseModel):
    schema_version: int = 1
    header: CVHeader = Field(default_factory=CVHeader)
    summary: str = ""
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    experience: list[ExperienceCompany] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    interests: list[InterestItem] = Field(default_factory=list)

    def summary_paragraphs(self) -> list[str]:
        return [p.strip() for p in self.summary.replace("\r\n", "\n").split("\n\n") if p.strip()]

    def bullet_index(self) -> dict[str, tuple[ExperienceCompany, ExperienceRole, BulletItem]]:
        idx: dict[str, tuple[ExperienceCompany, ExperienceRole, BulletItem]] = {}
        for comp in self.experience:
            for role in comp.roles:
                for bullet in role.bullets:
                    idx[bullet.id] = (comp, role, bullet)
        return idx

    def role_index(self) -> dict[str, tuple[ExperienceCompany, ExperienceRole]]:
        idx: dict[str, tuple[ExperienceCompany, ExperienceRole]] = {}
        for comp in self.experience:
            for role in comp.roles:
                idx[role.id] = (comp, role)
        return idx

    def skill_group_index(self) -> dict[str, SkillGroup]:
        return {sg.id: sg for sg in self.skill_groups}

    def all_skills_lower(self) -> set[str]:
        return {s.strip().lower() for sg in self.skill_groups for s in sg.skills if s.strip()}


class ApprovedCV(BaseModel):
    """Deterministic resolved CV snapshot rendered in Live Preview, PDF/DOCX exports, and Companion prompts."""

    header: CVHeader
    summary_paragraphs: list[str] = Field(default_factory=list)
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    experience: list[ExperienceCompany] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    interests: list[InterestItem] = Field(default_factory=list)

    @classmethod
    def from_master(cls, master: MasterCV) -> "ApprovedCV":
        return cls(
            header=master.header.model_copy(deep=True),
            summary_paragraphs=master.summary_paragraphs(),
            skill_groups=[sg.model_copy(deep=True) for sg in master.skill_groups],
            experience=[comp.model_copy(deep=True) for comp in master.experience],
            education=[e.model_copy(deep=True) for e in master.education],
            certifications=[c.model_copy(deep=True) for c in master.certifications],
            projects=[p.model_copy(deep=True) for p in master.projects],
            interests=[i.model_copy(deep=True) for i in master.interests],
        )
