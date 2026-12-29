from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import (
    AVAILABLE_CV_FONTS,
    AVAILABLE_GEMINI_MODELS,
    AVAILABLE_PAGE_SIZES,
    settings,
)
from app.db.migrations import init_database, seed_demo_database
from app.deps import MODE_COOKIE, base_context, db_manager, get_profile_mode, profile_store, repo, templates
from app.services.export_pdf import detect_chromium_binary

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_class=HTMLResponse)
def settings_page(request: Request, saved: bool = False, demo_reset: bool = False):
    ctx = base_context(request, active_nav="settings")
    ctx.update(
        {
            "saved": saved,
            "demo_reset": demo_reset,
            "detected_chrome": detect_chromium_binary(),
        }
    )
    return templates.TemplateResponse(request, "settings/index.html", ctx)


@router.post("")
def update_settings(
    request: Request,
    model_tailor: str = Form(...),
    model_fast: str = Form(...),
    cv_font: str = Form("Arial"),
    page_size: str = Form("A4"),
):
    mode = get_profile_mode(request)
    updates = {}
    if model_tailor in AVAILABLE_GEMINI_MODELS:
        updates["model_tailor"] = model_tailor
    if model_fast in AVAILABLE_GEMINI_MODELS:
        updates["model_fast"] = model_fast
    if cv_font in AVAILABLE_CV_FONTS:
        updates["cv_font"] = cv_font
    if page_size in AVAILABLE_PAGE_SIZES:
        updates["page_size"] = page_size
    if updates:
        repo.set_settings(mode, updates)
    return RedirectResponse("/settings?saved=true", status_code=303)


@router.post("/mode")
def switch_mode(
    mode: str = Form(...),
    next: str = Form("/applications"),
):
    resolved = "private" if mode == "private" else "demo"
    init_database(db_manager, resolved)
    if resolved == "demo":
        seed_demo_database(db_manager, profile_store, settings)
    safe_next = next if next.startswith("/") and not next.startswith("//") else "/applications"
    # If currently viewing a specific application, redirect to /applications because IDs differ between private.db and demo.db
    if safe_next.startswith("/applications/") and len(safe_next) > len("/applications/"):
        safe_next = "/applications"
    resp = RedirectResponse(safe_next, status_code=303)
    resp.set_cookie(MODE_COOKIE, resolved, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 365)
    return resp


@router.post("/reset-demo")
def reset_demo():
    seed_demo_database(db_manager, profile_store, settings, force=True)
    return RedirectResponse("/settings?demo_reset=true", status_code=303)
