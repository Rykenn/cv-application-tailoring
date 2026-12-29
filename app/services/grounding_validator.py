from __future__ import annotations

import re
from app.schemas.cv import MasterCV
from app.schemas.tailoring import (
    BulletProposal,
    RoleProposal,
    SkillGroupProposal,
    TailoringProposal,
)

_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s£$€%+-]")
_NUMBER_RE = re.compile(r"(?:[£$€]?\d+(?:[.,]\d+)?(?:\s?(?:%|k|m|b|bn|ms|s|m|h|hr|hrs|tb|pb|gb|mb|\+))?)", re.IGNORECASE)


def _normalise(text: str) -> str:
    cleaned = _PUNCT_RE.sub(" ", text.lower())
    return _WS_RE.sub(" ", cleaned).strip()


def _verify_excerpt(excerpt: str, corpus_norm: str) -> bool:
    """Return True if the normalised excerpt appears directly or with >=70% content-token overlap."""
    ex_norm = _normalise(excerpt)
    if not ex_norm or len(ex_norm) < 6:
        return False
    if ex_norm in corpus_norm:
        return True
    tokens = [t for t in ex_norm.split() if len(t) > 2]
    if not tokens:
        return False
    corpus_tokens = set(corpus_norm.split())
    matched = sum(1 for t in tokens if t in corpus_tokens)
    return (matched / len(tokens)) >= 0.75


def _extract_numeric_tokens(text: str) -> set[str]:
    found = set()
    for match in _NUMBER_RE.findall(text):
        digits = re.sub(r"[^0-9.]", "", match)
        if digits and digits != ".":
            found.add(digits.lstrip("0") or "0")
    return found


def validate_and_annotate_proposal(
    proposal: TailoringProposal,
    master: MasterCV,
    extended_evidence: str,
) -> TailoringProposal:
    """Audit Gemini's TailoringProposal against MasterCV and extended_evidence.md.

    - Assigns deterministic proposal_id values for additions.
    - Drops proposals referencing nonexistent role_id / source_bullet_id / group_id.
    - Checks verbatim/near-verbatim grounding of evidence_excerpt for additions & added skills.
    - Flags brand-new numeric metrics not present in source bullet + evidence excerpt.
    """
    bullet_idx = master.bullet_index()
    role_idx = master.role_index()
    sg_idx = master.skill_group_index()
    master_skills_lower = master.all_skills_lower()

    master_corpus_norm = _normalise(master.model_dump_json())
    evidence_corpus_norm = _normalise(extended_evidence)
    combined_corpus_norm = f"{master_corpus_norm} {evidence_corpus_norm}".strip()

    # 1. Validate skill groups
    validated_sgs: list[SkillGroupProposal] = []
    for sg_prop in proposal.skill_groups:
        orig_sg = sg_idx.get(sg_prop.group_id)
        if orig_sg is None:
            continue
        verified_additions = []
        allowed_evidence_skills: set[str] = set()
        for added in sg_prop.added_from_evidence:
            corpus = evidence_corpus_norm if added.evidence_source == "extended_evidence" else master_corpus_norm
            ok = _verify_excerpt(added.evidence_excerpt, corpus) or (
                _normalise(added.skill) in combined_corpus_norm
            )
            added.verification_status = "verified" if ok else "check_quote"
            verified_additions.append(added)
            if ok:
                allowed_evidence_skills.add(added.skill.strip().lower())

        # Ensure ordered_skills only contains skills from MasterCV or verified evidence additions
        safe_ordered = []
        for skill in sg_prop.ordered_skills:
            s_clean = skill.strip()
            s_low = s_clean.lower()
            if s_low in master_skills_lower or s_low in allowed_evidence_skills or _normalise(s_clean) in combined_corpus_norm:
                if s_clean not in safe_ordered:
                    safe_ordered.append(s_clean)

        validated_sgs.append(
            SkillGroupProposal(
                group_id=orig_sg.id,
                category=orig_sg.category,
                ordered_skills=safe_ordered or list(orig_sg.skills),
                removed_skills=sg_prop.removed_skills,
                added_from_evidence=verified_additions,
                rationale=sg_prop.rationale,
            )
        )

    # 2. Validate role bullet proposals
    validated_roles: list[RoleProposal] = []
    for role_prop in proposal.roles:
        if role_prop.role_id not in role_idx:
            continue
        _, role_obj = role_idx[role_prop.role_id]
        role_bullet_ids = {b.id for b in role_obj.bullets}

        audited_bullets: list[BulletProposal] = []
        add_counter = 0
        seen_source_ids: set[str] = set()

        for bp in role_prop.bullets:
            if bp.action in ("keep", "modify", "hide"):
                if not bp.source_bullet_id or bp.source_bullet_id not in role_bullet_ids:
                    continue
                if bp.source_bullet_id in seen_source_ids:
                    continue
                seen_source_ids.add(bp.source_bullet_id)
                _, _, orig_bullet = bullet_idx[bp.source_bullet_id]

                source_text = orig_bullet.text
                if bp.action == "keep":
                    bp.proposed_text = source_text
                    bp.verification_status = "verified"
                    bp.metric_warning = False
                    bp.warning_message = ""
                else:
                    # Check if new numbers crept into the modified text
                    src_nums = _extract_numeric_tokens(source_text + " " + bp.evidence_excerpt)
                    prop_nums = _extract_numeric_tokens(bp.proposed_text)
                    new_nums = prop_nums - src_nums
                    if new_nums:
                        bp.metric_warning = True
                        bp.warning_message = (
                            f"New numeric value(s) detected ({', '.join(sorted(new_nums))}) — verify against your source experience."
                        )
                    else:
                        bp.metric_warning = False
                        bp.warning_message = ""
                    bp.verification_status = "verified"
                bp.proposal_id = bp.source_bullet_id
                audited_bullets.append(bp)
            elif bp.action == "add":
                add_counter += 1
                bp.source_bullet_id = None
                bp.proposal_id = f"{role_prop.role_id}__add_{add_counter}"
                corpus = evidence_corpus_norm if bp.evidence_source == "extended_evidence" else master_corpus_norm
                excerpt_ok = _verify_excerpt(bp.evidence_excerpt, corpus)
                bp.verification_status = "verified" if excerpt_ok else "check_quote"

                src_nums = _extract_numeric_tokens(bp.evidence_excerpt + " " + extended_evidence)
                prop_nums = _extract_numeric_tokens(bp.proposed_text)
                new_nums = prop_nums - src_nums
                warnings: list[str] = []
                if not excerpt_ok:
                    warnings.append("Cited excerpt could not be matched verbatim — check your extended evidence doc.")
                if new_nums:
                    bp.metric_warning = True
                    warnings.append(f"Unverified figure(s): {', '.join(sorted(new_nums))}.")
                else:
                    bp.metric_warning = False
                bp.warning_message = " ".join(warnings)
                audited_bullets.append(bp)

        validated_roles.append(RoleProposal(role_id=role_prop.role_id, bullets=audited_bullets))

    return TailoringProposal(
        header=proposal.header,
        summary=proposal.summary,
        skill_groups=validated_sgs,
        roles=validated_roles,
        jd_gaps=proposal.jd_gaps,
        overall_fit_notes=proposal.overall_fit_notes,
    )
