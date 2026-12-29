from __future__ import annotations

import hashlib
import json
from app.schemas.cv import (
    ApprovedCV,
    BulletItem,
    ExperienceCompany,
    ExperienceRole,
    MasterCV,
    SkillGroup,
)
from app.schemas.tailoring import DecisionState, TailoringProposal


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]


def resolve_approved_cv(
    master: MasterCV,
    proposal: TailoringProposal | None,
    decisions: DecisionState | None,
) -> ApprovedCV:
    """Deterministically build the finalized ApprovedCV from MasterCV + accepted/edited decisions ONLY.

    Pending and rejected proposals always fall back to MasterCV originals (and unapproved additions are excluded).
    """
    if proposal is None or decisions is None:
        return ApprovedCV.from_master(master)

    # 1. Header headline
    header = master.header.model_copy(deep=True)
    if decisions.header.status == "accepted" and proposal.header.proposed_headline.strip():
        header.headline = proposal.header.proposed_headline.strip()
    elif decisions.header.status == "edited" and decisions.header.custom_text.strip():
        header.headline = decisions.header.custom_text.strip()

    # 2. Summary paragraphs
    summary_text = master.summary
    if decisions.summary.status == "accepted" and proposal.summary.proposed_summary.strip():
        summary_text = proposal.summary.proposed_summary.strip()
    elif decisions.summary.status == "edited" and decisions.summary.custom_text.strip():
        summary_text = decisions.summary.custom_text.strip()
    summary_paragraphs = _split_paragraphs(summary_text)

    # 3. Skill groups
    sg_proposals = {sg.group_id: sg for sg in proposal.skill_groups}
    resolved_skills: list[SkillGroup] = []
    for sg in master.skill_groups:
        sg_dec = decisions.skill_groups.get(sg.id)
        sg_prop = sg_proposals.get(sg.id)
        if sg_dec and sg_dec.status == "edited":
            skills = [s.strip() for s in sg_dec.custom_skills if s.strip()]
        elif sg_dec and sg_dec.status == "accepted" and sg_prop is not None:
            skills = [s.strip() for s in sg_prop.ordered_skills if s.strip()]
        else:
            skills = list(sg.skills)
        if skills:
            resolved_skills.append(SkillGroup(id=sg.id, category=sg.category, skills=skills))

    # 4. Experience companies, roles, and bullets
    role_proposals = {rp.role_id: rp for rp in proposal.roles}
    custom_by_role: dict[str, list[BulletItem]] = {}
    for cb in decisions.custom_bullets:
        if cb.text.strip():
            custom_by_role.setdefault(cb.role_id, []).append(BulletItem(id=cb.id, text=cb.text.strip()))

    resolved_experience: list[ExperienceCompany] = []
    for comp in master.experience:
        resolved_roles: list[ExperienceRole] = []
        for role in comp.roles:
            rp = role_proposals.get(role.id)
            prop_by_source = {}
            add_proposals = []
            if rp:
                for bp in rp.bullets:
                    if bp.action == "add":
                        add_proposals.append(bp)
                    elif bp.source_bullet_id:
                        prop_by_source[bp.source_bullet_id] = bp

            final_bullets: list[BulletItem] = []
            for orig_b in role.bullets:
                b_dec = decisions.bullets.get(orig_b.id)
                bp = prop_by_source.get(orig_b.id)
                if b_dec:
                    if b_dec.hidden:
                        continue
                    if b_dec.status == "edited" and b_dec.custom_text.strip():
                        final_bullets.append(BulletItem(id=orig_b.id, text=b_dec.custom_text.strip()))
                    elif b_dec.status == "accepted" and bp is not None:
                        if bp.action == "hide":
                            continue
                        final_bullets.append(BulletItem(id=orig_b.id, text=bp.proposed_text.strip()))
                    else:
                        final_bullets.append(BulletItem(id=orig_b.id, text=orig_b.text))
                else:
                    final_bullets.append(BulletItem(id=orig_b.id, text=orig_b.text))

            # Approved / edited AI additions (evidence-backed)
            for idx, add_bp in enumerate(add_proposals):
                add_key = add_bp.proposal_id or f"{role.id}__add_{idx}"
                a_dec = decisions.additions.get(add_key)
                if a_dec and not a_dec.hidden:
                    if a_dec.status == "accepted" and add_bp.proposed_text.strip():
                        final_bullets.append(BulletItem(id=add_key, text=add_bp.proposed_text.strip()))
                    elif a_dec.status == "edited" and a_dec.custom_text.strip():
                        final_bullets.append(BulletItem(id=add_key, text=a_dec.custom_text.strip()))

            # User's manual custom bullets
            final_bullets.extend(custom_by_role.get(role.id, []))

            resolved_roles.append(
                ExperienceRole(
                    id=role.id,
                    title=role.title,
                    start_date=role.start_date,
                    end_date=role.end_date,
                    context=role.context,
                    bullets=final_bullets,
                )
            )
        resolved_experience.append(
            ExperienceCompany(
                id=comp.id,
                company=comp.company,
                location=comp.location,
                start_date=comp.start_date,
                end_date=comp.end_date,
                roles=resolved_roles,
            )
        )

    hidden = set(decisions.hidden_sections)
    return ApprovedCV(
        header=header,
        summary_paragraphs=summary_paragraphs,
        skill_groups=[] if "skills" in hidden else resolved_skills,
        experience=resolved_experience,
        education=[] if "education" in hidden else [e.model_copy(deep=True) for e in master.education],
        certifications=[] if "certifications" in hidden else [c.model_copy(deep=True) for c in master.certifications],
        projects=[] if "projects" in hidden else [p.model_copy(deep=True) for p in master.projects],
        interests=[] if "interests" in hidden else [i.model_copy(deep=True) for i in master.interests],
    )


def compute_cv_hash(approved_cv: ApprovedCV) -> str:
    """Stable SHA-256 digest of the canonical ApprovedCV JSON for companion staleness detection."""
    canonical = json.dumps(approved_cv.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def merge_decisions_preserving_approved(
    old_decisions: DecisionState | None,
    new_proposal: TailoringProposal,
    reset_all: bool = False,
) -> DecisionState:
    """Build a fresh DecisionState for a new proposal while preserving accepted/edited choices by default."""
    if reset_all or old_decisions is None:
        return DecisionState()

    merged = DecisionState(
        hidden_sections=list(old_decisions.hidden_sections),
        custom_bullets=[cb.model_copy(deep=True) for cb in old_decisions.custom_bullets],
    )

    if old_decisions.header.status in ("accepted", "edited"):
        merged.header = old_decisions.header.model_copy(deep=True)
    if old_decisions.summary.status in ("accepted", "edited"):
        merged.summary = old_decisions.summary.model_copy(deep=True)

    for sg_id, dec in old_decisions.skill_groups.items():
        if dec.status in ("accepted", "edited"):
            merged.skill_groups[sg_id] = dec.model_copy(deep=True)

    for b_id, dec in old_decisions.bullets.items():
        if dec.status in ("accepted", "edited") or dec.hidden:
            merged.bullets[b_id] = dec.model_copy(deep=True)

    # Preserve previously approved additions only if their proposal_id still exists in the new proposal
    valid_add_ids = {
        bp.proposal_id
        for rp in new_proposal.roles
        for bp in rp.bullets
        if bp.action == "add" and bp.proposal_id
    }
    for add_id, dec in old_decisions.additions.items():
        if add_id in valid_add_ids and dec.status in ("accepted", "edited"):
            merged.additions[add_id] = dec.model_copy(deep=True)

    return merged
