from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.deps import get_profile_mode, profile_store, repo, templates
from app.routers.applications import _tab_context
from app.schemas.tailoring import DecisionState
from app.services.cv_resolver import merge_decisions_preserving_approved
from app.services.gemini_client import GeminiConfigurationError, gemini_service

router = APIRouter(prefix="/applications/{app_id}", tags=["tailor"])


@router.post("/tailor", response_class=HTMLResponse)
def run_tailoring(
    request: Request,
    app_id: str,
    steering_note: str = Form(""),
    reset_all: str = Form("false"),
):
    mode = get_profile_mode(request)
    app_data = repo.get_application(mode, app_id)
    if app_data is None:
        raise HTTPException(status_code=404, detail="Application not found")

    should_reset = reset_all.lower() in ("true", "1", "yes", "on")
    app_settings = repo.get_settings_map(mode)
    latest_master = profile_store.load_master_cv(mode)
    extended_evidence = profile_store.load_extended_evidence(mode)

    # Use latest Master CV if this is the first run or a full reset; otherwise keep app snapshot consistent
    base_master = latest_master if (app_data["proposal"] is None or should_reset) else app_data["master_cv"]
    locked = None if should_reset else app_data["decisions"]

    error_message = ""
    try:
        proposal = gemini_service.tailor_cv(
            master_cv=base_master,
            extended_evidence=extended_evidence,
            jd_text=app_data["jd_text"],
            company=app_data["company"],
            role_title=app_data["role_title"],
            location=app_data["location"],
            steering_note=steering_note,
            locked_decisions=locked,
            model=app_settings["model_tailor"],
        )
        merged_decisions = merge_decisions_preserving_approved(
            old_decisions=app_data["decisions"],
            new_proposal=proposal,
            reset_all=should_reset,
        )
        repo.save_tailoring_result(
            mode,
            app_id,
            master_cv=base_master,
            proposal=proposal,
            decisions=merged_decisions,
            steering_note=steering_note,
        )
    except GeminiConfigurationError as exc:
        error_message = str(exc)
    except Exception as exc:
        error_message = f"CV tailoring failed: {exc}"

    refreshed = repo.get_application(mode, app_id)
    ctx = _tab_context(request, mode, refreshed, "tailor")  # type: ignore[arg-type]
    ctx["tailor_error"] = error_message
    return templates.TemplateResponse(request, "applications/partials/tab_tailor.html", ctx)


@router.patch("/cv-state")
def save_cv_decision_state(request: Request, app_id: str, decisions: DecisionState):
    mode = get_profile_mode(request)
    res = repo.save_decision_state(mode, app_id, decisions)
    if res is None:
        raise HTTPException(status_code=404, detail="Application not found")
    _, cv_hash = res
    return JSONResponse({"ok": True, "approved_cv_hash": cv_hash})


@router.post("/cv-state")
def save_cv_decision_state_beacon(request: Request, app_id: str, decisions: DecisionState):
    """POST alias for navigator.sendBeacon / keepalive flushes on navigation."""
    return save_cv_decision_state(request, app_id, decisions)


@router.post("/sync-master")
def sync_master_cv(request: Request, app_id: str):
    mode = get_profile_mode(request)
    latest_master = profile_store.load_master_cv(mode)
    res = repo.sync_master_cv_snapshot(mode, app_id, latest_master)
    if res is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return RedirectResponse(f"/applications/{app_id}?tab=tailor", status_code=303)
