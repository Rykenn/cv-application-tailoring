from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from app.deps import get_profile_mode, profile_store, repo, templates
from app.routers.applications import _tab_context
from app.services.gemini_client import GeminiConfigurationError, gemini_service

router = APIRouter(prefix="/applications/{app_id}", tags=["companions"])


# ── Cover Letter ─────────────────────────────────────────────────────────────


@router.post("/cover-letter/generate", response_class=HTMLResponse)
def generate_cover_letter(
    request: Request,
    app_id: str,
    tone: str = Form("standard"),
    custom_note: str = Form(""),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    app_settings = repo.get_settings_map(mode)
    evidence = profile_store.load_extended_evidence(mode)
    error_message = ""
    try:
        draft = gemini_service.generate_cover_letter(
            approved_cv=app_data["approved_cv"],
            extended_evidence=evidence,
            jd_text=app_data["jd_text"],
            company=app_data["company"],
            role_title=app_data["role_title"],
            tone=tone,
            custom_note=custom_note,
            model=app_settings["model_fast"],
        )
        repo.upsert_cover_letter(
            mode,
            app_id,
            tone=tone,
            custom_note=custom_note,
            content=draft,
            generated_cv_hash=app_data["approved_cv_hash"],
        )
    except GeminiConfigurationError as exc:
        error_message = str(exc)
    except Exception as exc:
        error_message = f"Cover letter generation failed: {exc}"

    ctx = _tab_context(request, mode, app_data, "cover_letter")
    ctx["companion_error"] = error_message
    return templates.TemplateResponse(request, "applications/partials/tab_cover_letter.html", ctx)


@router.post("/cover-letter/save", response_class=HTMLResponse)
def save_cover_letter(
    request: Request,
    app_id: str,
    tone: str = Form("standard"),
    custom_note: str = Form(""),
    content: str = Form(""),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    existing = repo.get_cover_letter(mode, app_id)
    cv_hash = existing.generated_cv_hash if existing and existing.generated_cv_hash else app_data["approved_cv_hash"]
    repo.upsert_cover_letter(
        mode,
        app_id,
        tone=tone,
        custom_note=custom_note,
        content=content,
        generated_cv_hash=cv_hash,
    )
    ctx = _tab_context(request, mode, app_data, "cover_letter")
    ctx["companion_saved"] = True
    return templates.TemplateResponse(request, "applications/partials/tab_cover_letter.html", ctx)


# ── Short Intro ──────────────────────────────────────────────────────────────


@router.post("/intro/generate", response_class=HTMLResponse)
def generate_short_intro(
    request: Request,
    app_id: str,
    preset: str = Form("why_this_role"),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    app_settings = repo.get_settings_map(mode)
    error_message = ""
    try:
        text = gemini_service.generate_short_intro(
            approved_cv=app_data["approved_cv"],
            jd_text=app_data["jd_text"],
            company=app_data["company"],
            role_title=app_data["role_title"],
            preset=preset,
            model=app_settings["model_fast"],
        )
        repo.upsert_short_intro(
            mode,
            app_id,
            preset=preset,  # type: ignore[arg-type]
            content=text,
            generated_cv_hash=app_data["approved_cv_hash"],
        )
    except GeminiConfigurationError as exc:
        error_message = str(exc)
    except Exception as exc:
        error_message = f"Short intro generation failed: {exc}"

    ctx = _tab_context(request, mode, app_data, "intro")
    ctx["companion_error"] = error_message
    ctx["selected_preset"] = preset
    return templates.TemplateResponse(request, "applications/partials/tab_intro.html", ctx)


@router.post("/intro/save", response_class=HTMLResponse)
def save_short_intro(
    request: Request,
    app_id: str,
    preset: str = Form(...),
    content: str = Form(""),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    intros = repo.list_short_intros(mode, app_id)
    existing = intros.get(preset)
    cv_hash = existing.generated_cv_hash if existing and existing.generated_cv_hash else app_data["approved_cv_hash"]
    repo.upsert_short_intro(
        mode,
        app_id,
        preset=preset,  # type: ignore[arg-type]
        content=content,
        generated_cv_hash=cv_hash,
    )
    ctx = _tab_context(request, mode, app_data, "intro")
    ctx["companion_saved"] = True
    ctx["selected_preset"] = preset
    return templates.TemplateResponse(request, "applications/partials/tab_intro.html", ctx)


# ── Application Portal Q&A ───────────────────────────────────────────────────


@router.post("/qa/add", response_class=HTMLResponse)
def add_qa_item(
    request: Request,
    app_id: str,
    question: str = Form(...),
    limit_type: str = Form("none"),
    limit_value: str = Form(""),
    auto_generate: str = Form("true"),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    parsed_limit: int | None = None
    if limit_type in ("words", "chars") and limit_value.strip().isdigit():
        parsed_limit = int(limit_value.strip())
    else:
        limit_type = "none"

    should_gen = auto_generate.lower() in ("true", "1", "yes")
    answer = ""
    evidence_notes: list[str] = []
    error_message = ""

    if should_gen:
        app_settings = repo.get_settings_map(mode)
        evidence = profile_store.load_extended_evidence(mode)
        try:
            structured = gemini_service.answer_portal_question(
                approved_cv=app_data["approved_cv"],
                extended_evidence=evidence,
                jd_text=app_data["jd_text"],
                company=app_data["company"],
                role_title=app_data["role_title"],
                question=question,
                limit_type=limit_type,
                limit_value=parsed_limit,
                model=app_settings["model_fast"],
            )
            answer = structured.answer.strip()
            evidence_notes = structured.evidence_used
        except GeminiConfigurationError as exc:
            error_message = str(exc)
        except Exception as exc:
            error_message = f"Question answer generation failed: {exc}"

    if not error_message or not should_gen:
        repo.create_qa_item(
            mode,
            app_id,
            question=question,
            limit_type=limit_type,  # type: ignore[arg-type]
            limit_value=parsed_limit,
            answer=answer,
            evidence_notes=evidence_notes,
            generated_cv_hash=app_data["approved_cv_hash"] if answer else "",
        )

    ctx = _tab_context(request, mode, app_data, "qa")
    ctx["companion_error"] = error_message
    return templates.TemplateResponse(request, "applications/partials/tab_qa.html", ctx)


@router.post("/qa/{qa_id}/regenerate", response_class=HTMLResponse)
def regenerate_qa_item(request: Request, app_id: str, qa_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    qa = repo.get_qa_item(mode, qa_id)
    if app_data is None or qa is None:
        raise HTTPException(status_code=404, detail="Q&A item not found")

    app_settings = repo.get_settings_map(mode)
    evidence = profile_store.load_extended_evidence(mode)
    error_message = ""
    try:
        structured = gemini_service.answer_portal_question(
            approved_cv=app_data["approved_cv"],
            extended_evidence=evidence,
            jd_text=app_data["jd_text"],
            company=app_data["company"],
            role_title=app_data["role_title"],
            question=qa.question,
            limit_type=qa.limit_type,
            limit_value=qa.limit_value,
            model=app_settings["model_fast"],
        )
        repo.update_qa_item(
            mode,
            qa_id,
            answer=structured.answer.strip(),
            evidence_notes=structured.evidence_used,
            generated_cv_hash=app_data["approved_cv_hash"],
        )
    except GeminiConfigurationError as exc:
        error_message = str(exc)
    except Exception as exc:
        error_message = f"Regeneration failed: {exc}"

    ctx = _tab_context(request, mode, app_data, "qa")
    ctx["companion_error"] = error_message
    return templates.TemplateResponse(request, "applications/partials/tab_qa.html", ctx)


@router.post("/qa/{qa_id}/save", response_class=HTMLResponse)
def save_qa_item(request: Request, app_id: str, qa_id: str, answer: str = Form("")):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    repo.update_qa_item(mode, qa_id, answer=answer)
    ctx = _tab_context(request, mode, app_data, "qa")
    ctx["companion_saved"] = True
    return templates.TemplateResponse(request, "applications/partials/tab_qa.html", ctx)


@router.post("/qa/{qa_id}/delete", response_class=HTMLResponse)
def delete_qa_item(request: Request, app_id: str, qa_id: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    repo.delete_qa_item(mode, qa_id)
    ctx = _tab_context(request, mode, app_data, "qa")
    return templates.TemplateResponse(request, "applications/partials/tab_qa.html", ctx)


# ── Salary Research (Google Search Grounding) ────────────────────────────────


@router.post("/salary/research", response_class=HTMLResponse)
def run_salary_research(
    request: Request,
    app_id: str,
    query_location: str = Form(""),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    loc = query_location.strip() or app_data["location"] or "London, UK (Hybrid)"
    app_settings = repo.get_settings_map(mode)
    error_message = ""

    try:
        summary, sources, queries = gemini_service.research_salary(
            approved_cv=app_data["approved_cv"],
            jd_text=app_data["jd_text"],
            company=app_data["company"],
            role_title=app_data["role_title"],
            location=loc,
            model=app_settings["model_fast"],
        )
        repo.upsert_salary_research(
            mode,
            app_id,
            query_location=loc,
            summary=summary,
            sources=sources,
            search_queries=queries,
        )
    except GeminiConfigurationError as exc:
        error_message = str(exc)
    except Exception as exc:
        error_message = f"Salary research failed: {exc}"

    ctx = _tab_context(request, mode, app_data, "salary")
    ctx["companion_error"] = error_message
    return templates.TemplateResponse(request, "applications/partials/tab_salary.html", ctx)
