from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.db.database import DatabaseManager
from app.schemas.application import ApplicationCreate, ApplicationStatus, ApplicationSummaryRow
from app.schemas.companion import (
    CoverLetterRecord,
    GroundedSource,
    IntroPreset,
    LimitType,
    QAItemRecord,
    SalaryResearchRecord,
    SalaryResearchSummary,
    ShortIntroRecord,
)
from app.schemas.cv import ApprovedCV, MasterCV
from app.schemas.tailoring import DecisionState, TailoringProposal
from app.services.cv_resolver import compute_cv_hash, resolve_approved_cv
from app.services.profile_store import ProfileMode


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _count_proposals_and_decisions(
    proposal_json: str | None, decision_json: str | None
) -> tuple[int, int]:
    if not proposal_json:
        return 0, 0
    try:
        prop = json.loads(proposal_json)
        dec = json.loads(decision_json) if decision_json else {}
    except Exception:
        return 0, 0

    total = 2  # header + summary
    accepted = 0
    if (dec.get("header") or {}).get("status") in ("accepted", "edited"):
        accepted += 1
    if (dec.get("summary") or {}).get("status") in ("accepted", "edited"):
        accepted += 1

    sg_decs = dec.get("skill_groups") or {}
    for sg in prop.get("skill_groups") or []:
        total += 1
        if (sg_decs.get(sg.get("group_id")) or {}).get("status") in ("accepted", "edited"):
            accepted += 1

    b_decs = dec.get("bullets") or {}
    a_decs = dec.get("additions") or {}
    for role in prop.get("roles") or []:
        for bp in role.get("bullets") or []:
            action = bp.get("action")
            if action == "keep":
                continue
            total += 1
            if action == "add":
                pid = bp.get("proposal_id")
                if (a_decs.get(pid) or {}).get("status") in ("accepted", "edited"):
                    accepted += 1
            else:
                sid = bp.get("source_bullet_id")
                if (b_decs.get(sid) or {}).get("status") in ("accepted", "edited"):
                    accepted += 1

    return accepted, total


class AppRepository:
    """Typed CRUD repository over SQLite for the active ProfileMode."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # ── Settings ─────────────────────────────────────────────────────────────

    def get_settings_map(self, mode: ProfileMode) -> dict[str, str]:
        defaults = {
            "model_tailor": settings.gemini_model_tailor,
            "model_fast": settings.gemini_model_fast,
            "page_size": "A4",
            "cv_font": "Arial",
            "theme": "system",
        }
        with self.db.connect(mode) as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            for r in rows:
                defaults[r["key"]] = r["value"]
        return defaults

    def set_settings(self, mode: ProfileMode, updates: dict[str, str]) -> dict[str, str]:
        with self.db.connect(mode) as conn:
            for k, v in updates.items():
                conn.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, v),
                )
        return self.get_settings_map(mode)

    # ── Applications ─────────────────────────────────────────────────────────

    def list_applications(
        self,
        mode: ProfileMode,
        q: str = "",
        status: str = "",
        sort: str = "updated_desc",
    ) -> list[ApplicationSummaryRow]:
        clauses: list[str] = []
        params: list[Any] = []
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(company LIKE ? OR role_title LIKE ? OR location LIKE ?)")
            params.extend([like, like, like])
        if status.strip() and status != "all":
            clauses.append("status = ?")
            params.append(status.strip())

        order_map = {
            "updated_desc": "updated_at DESC",
            "created_desc": "created_at DESC",
            "company_asc": "company COLLATE NOCASE ASC",
            "status_asc": "status ASC, updated_at DESC",
        }
        order_sql = order_map.get(sort, "updated_at DESC")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with self.db.connect(mode) as conn:
            rows = conn.execute(
                f"""
                SELECT id, company, role_title, location, job_url, status,
                       tailoring_proposal_json, decision_state_json,
                       created_at, updated_at, applied_at
                FROM applications
                {where_sql}
                ORDER BY {order_sql}
                """,
                params,
            ).fetchall()

        results: list[ApplicationSummaryRow] = []
        for r in rows:
            accepted, total = _count_proposals_and_decisions(
                r["tailoring_proposal_json"], r["decision_state_json"]
            )
            results.append(
                ApplicationSummaryRow(
                    id=r["id"],
                    company=r["company"],
                    role_title=r["role_title"],
                    location=r["location"],
                    job_url=r["job_url"],
                    status=r["status"],
                    has_tailoring=bool(r["tailoring_proposal_json"]),
                    accepted_count=accepted,
                    total_proposals=total,
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                    applied_at=r["applied_at"],
                )
            )
        return results

    def create_application(
        self, mode: ProfileMode, payload: ApplicationCreate, master_cv: MasterCV
    ) -> str:
        app_id = str(uuid.uuid4())
        now = _utcnow()
        approved = ApprovedCV.from_master(master_cv)
        cv_hash = compute_cv_hash(approved)
        decisions = DecisionState()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                INSERT INTO applications (
                    id, company, role_title, location, job_url, jd_text, status, steering_note,
                    master_cv_snapshot_json, tailoring_proposal_json, decision_state_json,
                    approved_cv_json, approved_cv_hash, created_at, updated_at, applied_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, NULL, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    app_id,
                    payload.company.strip(),
                    payload.role_title.strip(),
                    payload.location.strip(),
                    payload.job_url.strip(),
                    payload.jd_text.strip(),
                    payload.status,
                    master_cv.model_dump_json(),
                    decisions.model_dump_json(),
                    approved.model_dump_json(),
                    cv_hash,
                    now,
                    now,
                ),
            )
        return app_id

    def get_application(self, mode: ProfileMode, app_id: str) -> dict[str, Any] | None:
        with self.db.connect(mode) as conn:
            row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        if row is None:
            return None

        master_cv = MasterCV.model_validate_json(row["master_cv_snapshot_json"])
        proposal = (
            TailoringProposal.model_validate_json(row["tailoring_proposal_json"])
            if row["tailoring_proposal_json"]
            else None
        )
        decisions = (
            DecisionState.model_validate_json(row["decision_state_json"])
            if row["decision_state_json"]
            else DecisionState()
        )
        approved = (
            ApprovedCV.model_validate_json(row["approved_cv_json"])
            if row["approved_cv_json"]
            else resolve_approved_cv(master_cv, proposal, decisions)
        )
        cv_hash = row["approved_cv_hash"] or compute_cv_hash(approved)
        return {
            "id": row["id"],
            "company": row["company"],
            "role_title": row["role_title"],
            "location": row["location"],
            "job_url": row["job_url"],
            "jd_text": row["jd_text"],
            "status": row["status"],
            "steering_note": row["steering_note"],
            "master_cv": master_cv,
            "proposal": proposal,
            "decisions": decisions,
            "approved_cv": approved,
            "approved_cv_hash": cv_hash,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "applied_at": row["applied_at"],
        }

    def update_application_meta(
        self,
        mode: ProfileMode,
        app_id: str,
        *,
        status: ApplicationStatus | None = None,
        company: str | None = None,
        role_title: str | None = None,
        location: str | None = None,
        job_url: str | None = None,
        jd_text: str | None = None,
        steering_note: str | None = None,
    ) -> None:
        fields: list[str] = []
        params: list[Any] = []
        now = _utcnow()
        if status is not None:
            fields.append("status = ?")
            params.append(status)
            if status == "applied":
                fields.append("applied_at = COALESCE(applied_at, ?)")
                params.append(now)
        if company is not None:
            fields.append("company = ?")
            params.append(company.strip())
        if role_title is not None:
            fields.append("role_title = ?")
            params.append(role_title.strip())
        if location is not None:
            fields.append("location = ?")
            params.append(location.strip())
        if job_url is not None:
            fields.append("job_url = ?")
            params.append(job_url.strip())
        if jd_text is not None:
            fields.append("jd_text = ?")
            params.append(jd_text.strip())
        if steering_note is not None:
            fields.append("steering_note = ?")
            params.append(steering_note.strip())

        if not fields:
            return
        fields.append("updated_at = ?")
        params.append(now)
        params.append(app_id)
        with self.db.connect(mode) as conn:
            conn.execute(f"UPDATE applications SET {', '.join(fields)} WHERE id = ?", params)

    def save_tailoring_result(
        self,
        mode: ProfileMode,
        app_id: str,
        master_cv: MasterCV,
        proposal: TailoringProposal,
        decisions: DecisionState,
        steering_note: str,
    ) -> tuple[ApprovedCV, str]:
        approved = resolve_approved_cv(master_cv, proposal, decisions)
        cv_hash = compute_cv_hash(approved)
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                UPDATE applications
                SET master_cv_snapshot_json = ?,
                    tailoring_proposal_json = ?,
                    decision_state_json = ?,
                    approved_cv_json = ?,
                    approved_cv_hash = ?,
                    steering_note = ?,
                    status = CASE WHEN status = 'draft' THEN 'tailored' ELSE status END,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    master_cv.model_dump_json(),
                    proposal.model_dump_json(),
                    decisions.model_dump_json(),
                    approved.model_dump_json(),
                    cv_hash,
                    steering_note.strip(),
                    now,
                    app_id,
                ),
            )
        return approved, cv_hash

    def save_decision_state(
        self, mode: ProfileMode, app_id: str, decisions: DecisionState
    ) -> tuple[ApprovedCV, str] | None:
        app = self.get_application(mode, app_id)
        if app is None:
            return None
        approved = resolve_approved_cv(app["master_cv"], app["proposal"], decisions)
        cv_hash = compute_cv_hash(approved)
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                UPDATE applications
                SET decision_state_json = ?,
                    approved_cv_json = ?,
                    approved_cv_hash = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    decisions.model_dump_json(),
                    approved.model_dump_json(),
                    cv_hash,
                    now,
                    app_id,
                ),
            )
        return approved, cv_hash

    def sync_master_cv_snapshot(
        self, mode: ProfileMode, app_id: str, latest_master: MasterCV
    ) -> tuple[ApprovedCV, str] | None:
        app = self.get_application(mode, app_id)
        if app is None:
            return None
        approved = resolve_approved_cv(latest_master, app["proposal"], app["decisions"])
        cv_hash = compute_cv_hash(approved)
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                UPDATE applications
                SET master_cv_snapshot_json = ?,
                    approved_cv_json = ?,
                    approved_cv_hash = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    latest_master.model_dump_json(),
                    approved.model_dump_json(),
                    cv_hash,
                    now,
                    app_id,
                ),
            )
        return approved, cv_hash

    def delete_application(self, mode: ProfileMode, app_id: str) -> None:
        with self.db.connect(mode) as conn:
            conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))

    # ── Cover Letters ────────────────────────────────────────────────────────

    def get_cover_letter(self, mode: ProfileMode, app_id: str) -> CoverLetterRecord | None:
        with self.db.connect(mode) as conn:
            row = conn.execute(
                "SELECT * FROM cover_letters WHERE application_id = ?", (app_id,)
            ).fetchone()
        if not row:
            return None
        return CoverLetterRecord(
            application_id=row["application_id"],
            tone=row["tone"],
            custom_note=row["custom_note"],
            content=row["content"],
            generated_cv_hash=row["generated_cv_hash"],
            updated_at=row["updated_at"],
        )

    def upsert_cover_letter(
        self,
        mode: ProfileMode,
        app_id: str,
        *,
        tone: str,
        custom_note: str,
        content: str,
        generated_cv_hash: str,
    ) -> CoverLetterRecord:
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                INSERT INTO cover_letters (application_id, tone, custom_note, content, generated_cv_hash, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(application_id) DO UPDATE SET
                    tone = excluded.tone,
                    custom_note = excluded.custom_note,
                    content = excluded.content,
                    generated_cv_hash = excluded.generated_cv_hash,
                    updated_at = excluded.updated_at
                """,
                (app_id, tone, custom_note, content, generated_cv_hash, now),
            )
        return CoverLetterRecord(
            application_id=app_id,
            tone=tone,  # type: ignore[arg-type]
            custom_note=custom_note,
            content=content,
            generated_cv_hash=generated_cv_hash,
            updated_at=now,
        )

    # ── Short Intros ─────────────────────────────────────────────────────────

    def list_short_intros(self, mode: ProfileMode, app_id: str) -> dict[str, ShortIntroRecord]:
        with self.db.connect(mode) as conn:
            rows = conn.execute(
                "SELECT * FROM short_intros WHERE application_id = ? ORDER BY updated_at DESC",
                (app_id,),
            ).fetchall()
        return {
            r["preset"]: ShortIntroRecord(
                id=r["id"],
                application_id=r["application_id"],
                preset=r["preset"],
                content=r["content"],
                generated_cv_hash=r["generated_cv_hash"],
                updated_at=r["updated_at"],
            )
            for r in rows
        }

    def upsert_short_intro(
        self,
        mode: ProfileMode,
        app_id: str,
        preset: IntroPreset,
        content: str,
        generated_cv_hash: str,
    ) -> ShortIntroRecord:
        now = _utcnow()
        intro_id = str(uuid.uuid4())
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                INSERT INTO short_intros (id, application_id, preset, content, generated_cv_hash, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(application_id, preset) DO UPDATE SET
                    content = excluded.content,
                    generated_cv_hash = excluded.generated_cv_hash,
                    updated_at = excluded.updated_at
                """,
                (intro_id, app_id, preset, content, generated_cv_hash, now),
            )
            row = conn.execute(
                "SELECT * FROM short_intros WHERE application_id = ? AND preset = ?",
                (app_id, preset),
            ).fetchone()
        return ShortIntroRecord(
            id=row["id"],
            application_id=row["application_id"],
            preset=row["preset"],
            content=row["content"],
            generated_cv_hash=row["generated_cv_hash"],
            updated_at=row["updated_at"],
        )

    # ── Q&A Items ────────────────────────────────────────────────────────────

    def list_qa_items(self, mode: ProfileMode, app_id: str) -> list[QAItemRecord]:
        with self.db.connect(mode) as conn:
            rows = conn.execute(
                "SELECT * FROM qa_items WHERE application_id = ? ORDER BY created_at DESC",
                (app_id,),
            ).fetchall()
        return [
            QAItemRecord(
                id=r["id"],
                application_id=r["application_id"],
                question=r["question"],
                limit_type=r["limit_type"],
                limit_value=r["limit_value"],
                answer=r["answer"],
                evidence_notes=json.loads(r["evidence_notes_json"] or "[]"),
                generated_cv_hash=r["generated_cv_hash"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def get_qa_item(self, mode: ProfileMode, qa_id: str) -> QAItemRecord | None:
        with self.db.connect(mode) as conn:
            r = conn.execute("SELECT * FROM qa_items WHERE id = ?", (qa_id,)).fetchone()
        if not r:
            return None
        return QAItemRecord(
            id=r["id"],
            application_id=r["application_id"],
            question=r["question"],
            limit_type=r["limit_type"],
            limit_value=r["limit_value"],
            answer=r["answer"],
            evidence_notes=json.loads(r["evidence_notes_json"] or "[]"),
            generated_cv_hash=r["generated_cv_hash"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    def create_qa_item(
        self,
        mode: ProfileMode,
        app_id: str,
        *,
        question: str,
        limit_type: LimitType,
        limit_value: int | None,
        answer: str,
        evidence_notes: list[str],
        generated_cv_hash: str,
    ) -> QAItemRecord:
        qa_id = str(uuid.uuid4())
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                INSERT INTO qa_items (
                    id, application_id, question, limit_type, limit_value,
                    answer, evidence_notes_json, generated_cv_hash, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    qa_id,
                    app_id,
                    question.strip(),
                    limit_type,
                    limit_value,
                    answer,
                    json.dumps(evidence_notes, ensure_ascii=False),
                    generated_cv_hash,
                    now,
                    now,
                ),
            )
        return QAItemRecord(
            id=qa_id,
            application_id=app_id,
            question=question.strip(),
            limit_type=limit_type,
            limit_value=limit_value,
            answer=answer,
            evidence_notes=evidence_notes,
            generated_cv_hash=generated_cv_hash,
            created_at=now,
            updated_at=now,
        )

    def update_qa_item(
        self,
        mode: ProfileMode,
        qa_id: str,
        *,
        answer: str,
        evidence_notes: list[str] | None = None,
        generated_cv_hash: str | None = None,
    ) -> QAItemRecord | None:
        now = _utcnow()
        fields = ["answer = ?", "updated_at = ?"]
        params: list[Any] = [answer, now]
        if evidence_notes is not None:
            fields.append("evidence_notes_json = ?")
            params.append(json.dumps(evidence_notes, ensure_ascii=False))
        if generated_cv_hash is not None:
            fields.append("generated_cv_hash = ?")
            params.append(generated_cv_hash)
        params.append(qa_id)
        with self.db.connect(mode) as conn:
            conn.execute(f"UPDATE qa_items SET {', '.join(fields)} WHERE id = ?", params)
        return self.get_qa_item(mode, qa_id)

    def delete_qa_item(self, mode: ProfileMode, qa_id: str) -> None:
        with self.db.connect(mode) as conn:
            conn.execute("DELETE FROM qa_items WHERE id = ?", (qa_id,))

    # ── Salary Research ──────────────────────────────────────────────────────

    def get_salary_research(self, mode: ProfileMode, app_id: str) -> SalaryResearchRecord | None:
        with self.db.connect(mode) as conn:
            row = conn.execute(
                "SELECT * FROM salary_research WHERE application_id = ?", (app_id,)
            ).fetchone()
        if not row:
            return None
        return SalaryResearchRecord(
            application_id=row["application_id"],
            query_location=row["query_location"],
            currency=row["currency"],
            summary=SalaryResearchSummary.model_validate_json(row["summary_json"]),
            sources=[GroundedSource.model_validate(s) for s in json.loads(row["sources_json"] or "[]")],
            search_queries=json.loads(row["search_queries_json"] or "[]"),
            updated_at=row["updated_at"],
        )

    def upsert_salary_research(
        self,
        mode: ProfileMode,
        app_id: str,
        *,
        query_location: str,
        summary: SalaryResearchSummary,
        sources: list[GroundedSource],
        search_queries: list[str],
    ) -> SalaryResearchRecord:
        now = _utcnow()
        with self.db.connect(mode) as conn:
            conn.execute(
                """
                INSERT INTO salary_research (
                    application_id, query_location, currency, summary_json,
                    sources_json, search_queries_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(application_id) DO UPDATE SET
                    query_location = excluded.query_location,
                    currency = excluded.currency,
                    summary_json = excluded.summary_json,
                    sources_json = excluded.sources_json,
                    search_queries_json = excluded.search_queries_json,
                    updated_at = excluded.updated_at
                """,
                (
                    app_id,
                    query_location,
                    summary.currency or "GBP",
                    summary.model_dump_json(),
                    json.dumps([s.model_dump(mode="json") for s in sources], ensure_ascii=False),
                    json.dumps(search_queries, ensure_ascii=False),
                    now,
                ),
            )
        return SalaryResearchRecord(
            application_id=app_id,
            query_location=query_location,
            currency=summary.currency or "GBP",
            summary=summary,
            sources=sources,
            search_queries=search_queries,
            updated_at=now,
        )
