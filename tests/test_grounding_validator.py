from __future__ import annotations

from pathlib import Path

from app.schemas.cv import MasterCV
from app.schemas.tailoring import (
    BulletProposal,
    EvidenceBackedSkill,
    HeaderRecommendation,
    RoleProposal,
    SkillGroupProposal,
    SummaryRecommendation,
    TailoringProposal,
)
from app.services.grounding_validator import validate_and_annotate_proposal

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"


def test_grounding_validator_flags_hallucinated_ids_quotes_and_metrics():
    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    evidence = (DEMO_DIR / "extended_evidence.md").read_text(encoding="utf-8")

    raw = TailoringProposal(
        header=HeaderRecommendation(proposed_headline="Senior Data Engineer", rationale="Match"),
        summary=SummaryRecommendation(proposed_summary="Summary text", rationale="Match"),
        skill_groups=[
            SkillGroupProposal(
                group_id="sg_1",
                category="Data Platform, Cloud & Pipelines",
                ordered_skills=["Databricks", "Auto Loader", "InventedFrameworkXYZ"],
                added_from_evidence=[
                    EvidenceBackedSkill(
                        skill="Auto Loader",
                        evidence_source="extended_evidence",
                        evidence_excerpt="productionised micro-batch Auto Loader pipeline on Databricks",
                    ),
                    EvidenceBackedSkill(
                        skill="InventedFrameworkXYZ",
                        evidence_source="extended_evidence",
                        evidence_excerpt="completely fabricated excerpt never written anywhere",
                    ),
                ],
                rationale="Test skill audit",
            )
        ],
        roles=[
            RoleProposal(
                role_id="role_1",
                bullets=[
                    BulletProposal(
                        action="modify",
                        source_bullet_id="b_1_1",
                        proposed_text="Architected pipelines cutting SLA by 95% and saving £9M.",
                        jd_requirement="Scale",
                        rationale="Exaggerated numbers test",
                    ),
                    BulletProposal(
                        action="modify",
                        source_bullet_id="nonexistent_bullet_id",
                        proposed_text="Should be dropped.",
                    ),
                    BulletProposal(
                        action="add",
                        source_bullet_id=None,
                        proposed_text="Built Auto Loader pipeline at 90-second end-to-end latency.",
                        evidence_source="extended_evidence",
                        evidence_excerpt="productionised micro-batch Auto Loader pipeline on Databricks ingesting Kafka payment authorisation events via Event Hubs with 90-second end-to-end latency",
                    ),
                    BulletProposal(
                        action="add",
                        source_bullet_id=None,
                        proposed_text="Invented Rust compiler saving 80% CPU.",
                        evidence_source="extended_evidence",
                        evidence_excerpt="built a custom rust compiler in 2024",
                    ),
                ],
            ),
            RoleProposal(role_id="nonexistent_role", bullets=[]),
        ],
    )

    audited = validate_and_annotate_proposal(raw, master, evidence)

    # Hallucinated role & bullet IDs removed
    assert len(audited.roles) == 1
    bullets = audited.roles[0].bullets
    assert len(bullets) == 3

    # InventedFrameworkXYZ filtered out of ordered_skills and flagged check_quote
    sg1 = audited.skill_groups[0]
    assert "InventedFrameworkXYZ" not in sg1.ordered_skills
    assert "Auto Loader" in sg1.ordered_skills
    assert sg1.added_from_evidence[0].verification_status == "verified"
    assert sg1.added_from_evidence[1].verification_status == "check_quote"

    # Metric hallucination warning on b_1_1
    b_mod = bullets[0]
    assert b_mod.source_bullet_id == "b_1_1"
    assert b_mod.metric_warning is True

    # Verified add vs unverified add
    b_add_ok = bullets[1]
    assert b_add_ok.proposal_id == "role_1__add_1"
    assert b_add_ok.verification_status == "verified"
    assert b_add_ok.metric_warning is False

    b_add_bad = bullets[2]
    assert b_add_bad.proposal_id == "role_1__add_2"
    assert b_add_bad.verification_status == "check_quote"
    assert b_add_bad.metric_warning is True
