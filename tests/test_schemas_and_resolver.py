from __future__ import annotations

import json
from pathlib import Path

from app.schemas.cv import MasterCV
from app.schemas.tailoring import (
    BulletDecision,
    CustomBullet,
    DecisionState,
    FieldDecision,
    SkillGroupDecision,
    TailoringProposal,
)
from app.services.cv_resolver import (
    compute_cv_hash,
    merge_decisions_preserving_approved,
    resolve_approved_cv,
)

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"


def _load_demo():
    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    seed = json.loads((DEMO_DIR / "seed_demo.json").read_text(encoding="utf-8"))
    proposal = TailoringProposal.model_validate(seed["applications"][0]["tailoring_proposal"])
    return master, proposal


def test_resolve_only_applies_approved_or_edited_changes():
    master, proposal = _load_demo()

    # Empty decision state must match MasterCV verbatim (no unapproved changes or additions)
    approved_default = resolve_approved_cv(master, proposal, DecisionState())
    assert approved_default.header.headline == master.header.headline
    assert approved_default.summary_paragraphs == master.summary_paragraphs()
    role_1 = approved_default.experience[0].roles[0]
    assert len(role_1.bullets) == len(master.experience[0].roles[0].bullets)

    # Approve headline, edit summary, accept one addition, hide one bullet, add manual custom bullet
    decisions = DecisionState(
        header=FieldDecision(status="accepted"),
        summary=FieldDecision(status="edited", custom_text="Custom first para.\n\nCustom second para."),
        skill_groups={"sg_1": SkillGroupDecision(status="accepted")},
        bullets={
            "b_1_1": BulletDecision(status="accepted"),
            "b_1_4": BulletDecision(status="rejected", hidden=True),
        },
        additions={
            "role_1__add_1": BulletDecision(status="accepted"),
            "role_1__add_2": BulletDecision(status="pending"),
        },
        custom_bullets=[CustomBullet(id="manual_1", role_id="role_1", text="Manual extra bullet.")],
    )
    resolved = resolve_approved_cv(master, proposal, decisions)
    assert resolved.header.headline == proposal.header.proposed_headline
    assert resolved.summary_paragraphs == ["Custom first para.", "Custom second para."]
    assert "Auto Loader / Structured Streaming" in resolved.skill_groups[0].skills

    r1_texts = [b.text for b in resolved.experience[0].roles[0].bullets]
    assert any("PySpark/SQL" in t for t in r1_texts)
    assert not any("14 engineers" in t for t in r1_texts)  # hidden b_1_4
    assert any("Auto Loader micro-batch pipeline" in t for t in r1_texts)  # accepted add_1
    assert not any("FCA Consumer Duty" in t for t in r1_texts)  # pending add_2 excluded
    assert "Manual extra bullet." in r1_texts


def test_cv_hash_changes_only_when_resolved_cv_changes():
    master, proposal = _load_demo()
    d1 = DecisionState()
    d2 = DecisionState(header=FieldDecision(status="rejected"))
    d3 = DecisionState(header=FieldDecision(status="accepted"))

    h1 = compute_cv_hash(resolve_approved_cv(master, proposal, d1))
    h2 = compute_cv_hash(resolve_approved_cv(master, proposal, d2))
    h3 = compute_cv_hash(resolve_approved_cv(master, proposal, d3))

    assert h1 == h2  # rejected falls back to MasterCV just like pending
    assert h1 != h3  # accepted changes resolved CV and hash


def test_merge_decisions_preserves_approved_and_edited():
    _, proposal = _load_demo()
    old = DecisionState(
        header=FieldDecision(status="edited", custom_text="My Custom Headline"),
        summary=FieldDecision(status="rejected"),
        bullets={
            "b_1_1": BulletDecision(status="accepted"),
            "b_1_3": BulletDecision(status="rejected"),
        },
        additions={"role_1__add_1": BulletDecision(status="accepted")},
    )
    merged = merge_decisions_preserving_approved(old, proposal, reset_all=False)
    assert merged.header.status == "edited"
    assert merged.header.custom_text == "My Custom Headline"
    assert merged.summary.status == "pending"  # rejected gets refreshed
    assert merged.bullets["b_1_1"].status == "accepted"
    assert "b_1_3" not in merged.bullets
    assert merged.additions["role_1__add_1"].status == "accepted"

    reset = merge_decisions_preserving_approved(old, proposal, reset_all=True)
    assert reset.header.status == "pending"
    assert not reset.bullets
