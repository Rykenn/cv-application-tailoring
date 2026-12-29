from __future__ import annotations

from datetime import datetime
from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.config import (
    AVAILABLE_CV_FONTS,
    AVAILABLE_GEMINI_MODELS,
    AVAILABLE_PAGE_SIZES,
    settings,
)
from app.db.database import DatabaseManager
from app.db.repositories import AppRepository
from app.services.layout_spec import FONT_CSS_STACKS
from app.services.profile_store import ProfileMode, ProfileStore

db_manager = DatabaseManager(settings)
profile_store = ProfileStore(settings)
repo = AppRepository(db_manager)

templates = Jinja2Templates(directory=str(settings.templates_dir))


def _format_short_date(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%d %b %Y")
    except ValueError:
        return iso_str[:10]


def _format_gbp(amount: int | float | None) -> str:
    if amount is None:
        return "—"
    return f"£{int(round(amount)):,}"


templates.env.filters["short_date"] = _format_short_date
templates.env.filters["gbp"] = _format_gbp

MODE_COOKIE = "cv_tailor_profile_mode"


def get_profile_mode(request: Request) -> ProfileMode:
    cookie_val = request.cookies.get(MODE_COOKIE)
    return profile_store.resolve_mode(cookie_val)


def base_context(request: Request, active_nav: str = "applications") -> dict:
    mode = get_profile_mode(request)
    app_settings = repo.get_settings_map(mode)
    cv_font = app_settings.get("cv_font", "Arial")
    return {
        "request": request,
        "active_nav": active_nav,
        "profile_mode": mode,
        "has_private_profile": profile_store.has_private_profile(),
        "has_gemini_api_key": settings.has_gemini_api_key,
        "app_settings": app_settings,
        "cv_font_css": FONT_CSS_STACKS.get(cv_font, FONT_CSS_STACKS["Arial"]),
        "available_models": AVAILABLE_GEMINI_MODELS,
        "available_fonts": AVAILABLE_CV_FONTS,
        "available_page_sizes": AVAILABLE_PAGE_SIZES,
    }
