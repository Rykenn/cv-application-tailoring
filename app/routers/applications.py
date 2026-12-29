from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from app.deps import base_context, get_profile_mode, profile_store, repo, templates
from app.schemas.application import APPLICATION_STATUSES, ApplicationCreate
from app.services.export_pdf import detect_chromium_binary

router = APIRouter(prefix="/applications", tags=["applications"])

VALID_TABS = ("tailor", "cover_letter", "intro", "qa", "salary")


class ParseJDRequest(BaseModel):
    jd_text: str


@router.get("", response_class=HTMLResponse)
def list_applications_page(
    request: Request,
    q: str = "",
    status: str = "all",
    sort: str = "updated_desc",
    new: bool = False,
):
    mode = get_profile_mode(request)
    apps = repo.list_applications(mode, q=q, status=status, sort=sort)
    ctx = base_context(request, active_nav="applications")
    ctx.update(
        {
            "applications": apps,
            "q": q,
            "status": status,
            "sort": sort,
            "statuses": APPLICATION_STATUSES,
            "show_new_modal": new,
            "error_message": "",
        }
    )
    return templates.TemplateResponse(request, "applications/index.html", ctx)


@router.get("/rows", response_class=HTMLResponse)
def list_applications_rows(
    request: Request,
    q: str = "",
    status: str = "all",
    sort: str = "updated_desc",
):
    mode = get_profile_mode(request)
    apps = repo.list_applications(mode, q=q, status=status, sort=sort)
    return templates.TemplateResponse(
        request,
        "applications/partials/table_rows.html",
        {"request": request, "applications": apps, "q": q, "status": status},
    )


@router.post("/parse-jd")
def parse_jd_metadata(request: Request, payload: ParseJDRequest):
    from app.services.gemini_client import GeminiConfigurationError, gemini_service

    mode = get_profile_mode(request)
    app_settings = repo.get_settings_map(mode)
    try:
        meta = gemini_service.extract_jd_metadata(
            payload.jd_text,
            model=app_settings["model_fast"],
        )
        return JSONResponse(meta.model_dump())
    except GeminiConfigurationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"error": f"Could not extract metadata: {exc}"}, status_code=500)


@router.post("")
def create_application(
    request: Request,
    company: str = Form(...),
    role_title: str = Form(...),
    location: str = Form(""),
    job_url: str = Form(""),
    jd_text: str = Form(...),
):
    mode = get_profile_mode(request)
    try:
        payload = ApplicationCreate(
            company=company,
            role_title=role_title,
            location=location,
            job_url=job_url,
            jd_text=jd_text,
        )
    except Exception as exc:
        apps = repo.list_applications(mode)
        ctx = base_context(request, active_nav="applications")
        ctx.update(
            {
                "applications": apps,
                "q": "",
                "status": "all",
                "sort": "updated_desc",
                "statuses": APPLICATION_STATUSES,
                "show_new_modal": True,
                "error_message": str(exc),
            }
        )
        return templates.TemplateResponse(request, "applications/index.html", ctx, status_code=422)

    master_cv = profile_store.load_master_cv(mode)
    app_id = repo.create_application(mode, payload, master_cv)
    return RedirectResponse(f"/applications/{app_id}?tab=tailor", status_code=303)


def _tab_context(request: Request, mode: str, app_data: dict, tab: str) -> dict:
    ctx = base_context(request, active_nav="applications")
    ctx.update(
        {
            "app_data": app_data,
            "active_tab": tab,
            "statuses": APPLICATION_STATUSES,
            "pdf_available": bool(detect_chromium_binary()),
        }
    )
    if tab == "tailor":
        bootstrap = {
            "app_id": app_data["id"],
            "master_cv": app_data["master_cv"].model_dump(mode="json"),
            "proposal": app_data["proposal"].model_dump(mode="json") if app_data["proposal"] else None,
            "decisions": app_data["decisions"].model_dump(mode="json"),
            "approved_cv_hash": app_data["approved_cv_hash"],
        }
        ctx["tailor_bootstrap"] = bootstrap
    elif tab == "cover_letter":
        cl = repo.get_cover_letter(mode, app_data["id"])  # type: ignore[arg-type]
        ctx["cover_letter"] = cl
        ctx["is_stale"] = bool(cl and cl.generated_cv_hash and cl.generated_cv_hash != app_data["approved_cv_hash"])
    elif tab == "intro":
        intros = repo.list_short_intros(mode, app_data["id"])  # type: ignore[arg-type]
        ctx["short_intros"] = intros
        ctx["intro_presets"] = [
            ("why_this_role", "Why this role?"),
            ("recruiter_dm", "Recruiter / LinkedIn DM"),
            ("thirty_sec_intro", "30-second intro"),
            ("application_bio", "Short application bio"),
        ]
    elif tab == "qa":
        ctx["qa_items"] = repo.list_qa_items(mode, app_data["id"])  # type: ignore[arg-type]
    elif tab == "salary":
        ctx["salary_record"] = repo.get_salary_research(mode, app_data["id"])  # type: ignore[arg-type]
    return ctx


@router.get("/{app_id}", response_class=HTMLResponse)
def workspace_page(request: Request, app_id: str, tab: str = "tailor"):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    safe_tab = tab if tab in VALID_TABS else "tailor"
    ctx = _tab_context(request, mode, app_data, safe_tab)
    return templates.TemplateResponse(request, "applications/workspace.html", ctx)


@router.get("/{app_id}/tab/{tab}", response_class=HTMLResponse)
def workspace_tab_partial(request: Request, app_id: str, tab: str):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")
    safe_tab = tab if tab in VALID_TABS else "tailor"
    ctx = _tab_context(request, mode, app_data, safe_tab)
    return templates.TemplateResponse(request, f"applications/partials/tab_{safe_tab}.html", ctx)


@router.post("/{app_id}/status")
def update_status(request: Request, app_id: str, status: str = Form(...)):
    mode = get_profile_mode(request)
    valid_statuses = {s[0] for s in APPLICATION_STATUSES}
    if status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")
    repo.update_application_meta(mode, app_id, status=status)  # type: ignore[arg-type]
    return HTMLResponse("", status_code=204)


@router.post("/{app_id}/meta")
def update_meta(
    request: Request,
    app_id: str,
    company: str = Form(...),
    role_title: str = Form(...),
    location: str = Form(""),
    job_url: str = Form(""),
    jd_text: str = Form(...),
    tab: str = Form("tailor"),
):
    mode = get_profile_mode(request)
    repo.update_application_meta(
        mode,
        app_id,
        company=company,
        role_title=role_title,
        location=location,
        job_url=job_url,
        jd_text=jd_text,
    )
    safe_tab = tab if tab in VALID_TABS else "tailor"
    return RedirectResponse(f"/applications/{app_id}?tab={safe_tab}", status_code=303)


@router.post("/{app_id}/delete")
def delete_application(request: Request, app_id: str):
    mode = get_profile_mode(request)
    repo.delete_application(mode, app_id)
    return RedirectResponse("/applications", status_code=303)
