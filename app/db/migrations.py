from __future__ import annotations

import json
from datetime import datetime, timezone

from app.config import Settings, settings
from app.db.database import DatabaseManager
from app.schemas.cv import MasterCV
from app.schemas.tailoring import DecisionState, TailoringProposal
from app.services.cv_resolver import compute_cv_hash, resolve_approved_cv
from app.services.profile_store import ProfileMode, ProfileStore

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS applications (
    id TEXT PRIMARY KEY,
    company TEXT NOT NULL,
    role_title TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    job_url TEXT NOT NULL DEFAULT '',
    jd_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    steering_note TEXT NOT NULL DEFAULT '',
    master_cv_snapshot_json TEXT NOT NULL,
    tailoring_proposal_json TEXT,
    decision_state_json TEXT,
    approved_cv_json TEXT,
    approved_cv_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    applied_at TEXT
);

CREATE TABLE IF NOT EXISTS cover_letters (
    application_id TEXT PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
    tone TEXT NOT NULL DEFAULT 'standard',
    custom_note TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    generated_cv_hash TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS short_intros (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    preset TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    generated_cv_hash TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(application_id, preset)
);

CREATE TABLE IF NOT EXISTS qa_items (
    id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    limit_type TEXT NOT NULL DEFAULT 'none',
    limit_value INTEGER,
    answer TEXT NOT NULL DEFAULT '',
    evidence_notes_json TEXT NOT NULL DEFAULT '[]',
    generated_cv_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS salary_research (
    application_id TEXT PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
    query_location TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'GBP',
    summary_json TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    search_queries_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def init_database(db: DatabaseManager, mode: ProfileMode) -> None:
    with db.connect(mode) as conn:
        conn.executescript(SCHEMA_SQL)


def seed_demo_database(
    db: DatabaseManager,
    profile_store: ProfileStore,
    cfg: Settings = settings,
    force: bool = False,
) -> None:
    """Populate demo.db from committed data/demo/seed_demo.json if empty (or when forced)."""
    init_database(db, "demo")
    if not cfg.demo_seed_path.exists():
        return

    with db.connect("demo") as conn:
        existing = conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
        if existing > 0 and not force:
            return
        if force:
            conn.execute("DELETE FROM applications")

        demo_master: MasterCV = profile_store.load_master_cv("demo")
        seed = json.loads(cfg.demo_seed_path.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc).isoformat()

        for item in seed.get("applications", []):
            proposal_raw = item.get("tailoring_proposal")
            decision_raw = item.get("decision_state")
            proposal = TailoringProposal.model_validate(proposal_raw) if proposal_raw else None
            decisions = DecisionState.model_validate(decision_raw) if decision_raw else DecisionState()
            approved = resolve_approved_cv(demo_master, proposal, decisions)
            cv_hash = compute_cv_hash(approved)

            conn.execute(
                """
                INSERT INTO applications (
                    id, company, role_title, location, job_url, jd_text, status, steering_note,
                    master_cv_snapshot_json, tailoring_proposal_json, decision_state_json,
                    approved_cv_json, approved_cv_hash, created_at, updated_at, applied_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["company"],
                    item["role_title"],
                    item.get("location", ""),
                    item.get("job_url", ""),
                    item["jd_text"],
                    item.get("status", "draft"),
                    item.get("steering_note", ""),
                    demo_master.model_dump_json(),
                    proposal.model_dump_json() if proposal else None,
                    decisions.model_dump_json(),
                    approved.model_dump_json(),
                    cv_hash,
                    now,
                    now,
                    None,
                ),
            )

            cl = item.get("cover_letter")
            if cl:
                conn.execute(
                    """
                    INSERT INTO cover_letters (application_id, tone, custom_note, content, generated_cv_hash, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        cl.get("tone", "standard"),
                        cl.get("custom_note", ""),
                        cl.get("content", ""),
                        cv_hash,
                        now,
                    ),
                )

            for idx, intro in enumerate(item.get("short_intros", [])):
                conn.execute(
                    """
                    INSERT INTO short_intros (id, application_id, preset, content, generated_cv_hash, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"{item['id']}-intro-{idx + 1}",
                        item["id"],
                        intro["preset"],
                        intro["content"],
                        cv_hash,
                        now,
                    ),
                )

            for qa in item.get("qa_items", []):
                conn.execute(
                    """
                    INSERT INTO qa_items (
                        id, application_id, question, limit_type, limit_value,
                        answer, evidence_notes_json, generated_cv_hash, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        qa["id"],
                        item["id"],
                        qa["question"],
                        qa.get("limit_type", "none"),
                        qa.get("limit_value"),
                        qa.get("answer", ""),
                        json.dumps(qa.get("evidence_notes", []), ensure_ascii=False),
                        cv_hash,
                        now,
                        now,
                    ),
                )

            sal = item.get("salary_research")
            if sal:
                conn.execute(
                    """
                    INSERT INTO salary_research (
                        application_id, query_location, currency, summary_json,
                        sources_json, search_queries_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        sal.get("query_location", item.get("location", "London, UK")),
                        sal.get("currency", "GBP"),
                        json.dumps(sal["summary"], ensure_ascii=False),
                        json.dumps(sal.get("sources", []), ensure_ascii=False),
                        json.dumps(sal.get("search_queries", []), ensure_ascii=False),
                        now,
                    ),
                )
