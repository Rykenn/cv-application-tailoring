from __future__ import annotations

import json
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.deps import MODE_COOKIE, base_context, get_profile_mode, profile_store, repo, templates
from app.schemas.cv import MasterCV
from app.services.cv_importer import extract_text_from_upload, normalise_master_cv_ids
from app.services.gemini_client import GeminiConfigurationError, gemini_service

router = APIRouter(prefix="/profile", tags=["profile"])

VALID_PROFILE_TABS = ("cv", "evidence", "import")


@router.get("", response_class=HTMLResponse)
def profile_page(
    request: Request,
    tab: str = "cv",
    saved: bool = False,
    imported: bool = False,
    copied_demo: bool = False,
):
    mode = get_profile_mode(request)
    safe_tab = tab if tab in VALID_PROFILE_TABS else "cv"
    master_cv = profile_store.load_master_cv(mode)
    evidence_md = profile_store.load_extended_evidence(mode)

    ctx = base_context(request, active_nav="profile")
    ctx.update(
        {
            "active_tab": safe_tab,
            "master_cv": master_cv,
            "master_cv_json": json.dumps(master_cv.model_dump(mode="json"), ensure_ascii=False),
            "evidence_md": evidence_md,
            "is_readonly": (mode == "demo"),
            "saved": saved,
            "imported": imported,
            "copied_demo": copied_demo,
            "error_message": "",
            "imported_preview_json": "",
        }
    )
    return templates.TemplateResponse(request, "profile/index.html", ctx)


@router.post("/cv")
def save_master_cv(request: Request, cv_json: str = Form(...)):
    mode = get_profile_mode(request)
    if mode == "demo":
        return JSONResponse(
            {"error": "Demo Mode profile is read-only. Switch to Private Mode to edit your personal CV."},
            status_code=403,
        )
    try:
        parsed = MasterCV.model_validate_json(cv_json)
        normalised = normalise_master_cv_ids(parsed)
        profile_store.save_private_master_cv(normalised)
    except Exception as exc:
        ctx = base_context(request, active_nav="profile")
        ctx.update(
            {
                "active_tab": "cv",
                "master_cv": profile_store.load_master_cv(mode),
                "master_cv_json": cv_json,
                "evidence_md": profile_store.load_extended_evidence(mode),
                "is_readonly": False,
                "saved": False,
                "imported": False,
                "copied_demo": False,
                "error_message": f"Invalid CV data: {exc}",
                "imported_preview_json": "",
            }
        )
        return templates.TemplateResponse(request, "profile/index.html", ctx, status_code=422)

    return RedirectResponse("/profile?tab=cv&saved=true", status_code=303)


@router.post("/evidence")
def save_extended_evidence(request: Request, evidence_md: str = Form("")):
    mode = get_profile_mode(request)
    if mode == "demo":
        return RedirectResponse("/profile?tab=evidence", status_code=303)
    profile_store.save_private_extended_evidence(evidence_md)
    return RedirectResponse("/profile?tab=evidence&saved=true", status_code=303)


@router.post("/init-from-demo")
def init_private_from_demo():
    profile_store.initialise_private_from_demo()
    resp = RedirectResponse("/profile?tab=cv&copied_demo=true", status_code=303)
    resp.set_cookie(MODE_COOKIE, "private", httponly=True, samesite="lax", max_age=60 * 60 * 24 * 365)
    return resp


@router.post("/import", response_class=HTMLResponse)
async def import_cv_file(request: Request, cv_file: UploadFile = File(...)):
    mode = get_profile_mode(request)
    app_settings = repo.get_settings_map(mode)
    master_cv = profile_store.load_master_cv(mode)
    evidence_md = profile_store.load_extended_evidence(mode)

    ctx = base_context(request, active_nav="profile")
    ctx.update(
        {
            "active_tab": "import",
            "master_cv": master_cv,
            "master_cv_json": json.dumps(master_cv.model_dump(mode="json"), ensure_ascii=False),
            "evidence_md": evidence_md,
            "is_readonly": (mode == "demo"),
            "saved": False,
            "imported": False,
            "copied_demo": False,
            "error_message": "",
            "imported_preview_json": "",
        }
    )

    try:
        raw_bytes = await cv_file.read()
        if not raw_bytes:
            raise ValueError("Uploaded file is empty.")
        extracted_text = extract_text_from_upload(cv_file.filename or "", raw_bytes)
        if len(extracted_text.strip()) < 30:
            raise ValueError("Could not extract readable text from the uploaded file.")
        parsed_cv = gemini_service.parse_cv_text(
            extracted_text,
            model=app_settings["model_fast"],
        )
        ctx["imported_preview_json"] = json.dumps(
            parsed_cv.model_dump(mode="json"), indent=2, ensure_ascii=False
        )
    except GeminiConfigurationError as exc:
        ctx["error_message"] = str(exc)
    except Exception as exc:
        ctx["error_message"] = f"Import failed: {exc}"

    return templates.TemplateResponse(request, "profile/index.html", ctx)


@router.post("/import/apply")
def apply_imported_cv(request: Request, imported_json: str = Form(...)):
    parsed = MasterCV.model_validate_json(imported_json)
    normalised = normalise_master_cv_ids(parsed)
    profile_store.save_private_master_cv(normalised)
    resp = RedirectResponse("/profile?tab=cv&imported=true", status_code=303)
    resp.set_cookie(MODE_COOKIE, "private", httponly=True, samesite="lax", max_age=60 * 60 * 24 * 365)
    return resp
