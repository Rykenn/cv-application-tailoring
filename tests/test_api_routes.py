from __future__ import annotations

import json
from fastapi.testclient import TestClient

from app.main import create_app


def test_full_demo_workflow_tabs_staleness_and_exports(tmp_path, monkeypatch):
    """End-to-end FastAPI TestClient verification with isolated temporary private directory."""
    from app import config, deps
    from app.db.database import DatabaseManager
    from app.db.repositories import AppRepository
    from app.services.profile_store import ProfileStore

    # Point private data directory at tmp_path so tests never mutate the user's real data/private/
    test_cfg = config.Settings(data_dir=tmp_path / "data")
    # Copy committed data/demo into tmp_path/data/demo
    import shutil

    shutil.copytree(config.BASE_DIR / "data" / "demo", test_cfg.demo_dir)

    test_db = DatabaseManager(test_cfg)
    test_profile = ProfileStore(test_cfg)
    test_repo = AppRepository(test_db)

    monkeypatch.setattr(config, "settings", test_cfg)
    monkeypatch.setattr(deps, "db_manager", test_db)
    monkeypatch.setattr(deps, "profile_store", test_profile)
    monkeypatch.setattr(deps, "repo", test_repo)

    # Patch router module references imported from deps
    from app.routers import applications, companions, exports, profile, settings as settings_router, tailor
    from app import main as app_main

    for mod in (applications, companions, exports, profile, settings_router, tailor, app_main):
        if hasattr(mod, "repo"):
            monkeypatch.setattr(mod, "repo", test_repo)
        if hasattr(mod, "profile_store"):
            monkeypatch.setattr(mod, "profile_store", test_profile)
        if hasattr(mod, "db_manager"):
            monkeypatch.setattr(mod, "db_manager", test_db)
        if hasattr(mod, "settings"):
            monkeypatch.setattr(mod, "settings", test_cfg)

    app = create_app()
    with TestClient(app) as client:
        # 1. Lands in Demo Mode automatically when no private Master CV exists
        r = client.get("/applications")
        assert r.status_code == 200
        assert "ThamesPay Digital Bank" in r.text
        assert "Demo Mode" in r.text

        # 2. Search & status filter query params work cleanly
        r_filter = client.get("/applications/rows?q=ThamesPay&status=tailored")
        assert r_filter.status_code == 200
        assert "ThamesPay Digital Bank" in r_filter.text
        assert "ClydeGrid" not in r_filter.text

        # 3. Open Workspace across all 5 tabs
        app_id = "demo-app-thamespay-sde"
        for tab in ("tailor", "cover_letter", "intro", "qa", "salary"):
            rt = client.get(f"/applications/{app_id}?tab={tab}")
            assert rt.status_code == 200, f"Tab {tab} failed"
            rp = client.get(f"/applications/{app_id}/tab/{tab}")
            assert rp.status_code == 200, f"Tab partial {tab} failed"

        # 4. Cover letter & Q&A render populated textarea content cleanly without leaked Alpine expressions
        cl_before = client.get(f"/applications/{app_id}/tab/cover_letter")
        assert "CV updated since this draft" not in cl_before.text
        assert "Dear Hiring Team," in cl_before.text

        qa_resp = client.get(f"/applications/{app_id}/tab/qa")
        assert "At Northstar FinTech, I co-authored" in qa_resp.text
        assert "this.limitVal : (" not in qa_resp.text

        # 5. Update CV decision state via PATCH (simulating Alpine debounced auto-save)
        patch_resp = client.patch(
            f"/applications/{app_id}/cv-state",
            json={
                "header": {"status": "edited", "custom_text": "Lead Data Engineer | Databricks & Risk"},
                "summary": {"status": "accepted", "custom_text": ""},
                "skill_groups": {},
                "bullets": {},
                "additions": {},
                "custom_bullets": [],
                "hidden_sections": [],
            },
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["ok"] is True

        # 6. Cover letter now flags stale CV hash!
        cl_after = client.get(f"/applications/{app_id}/tab/cover_letter")
        assert "CV updated since this draft" in cl_after.text

        # 7. Export DOCX & Print HTML contain the newly edited headline
        r_docx = client.get(f"/applications/{app_id}/export/cv.docx")
        assert r_docx.status_code == 200
        assert "wordprocessingml" in r_docx.headers["content-type"]

        r_print = client.get(f"/applications/{app_id}/export/cv/print")
        assert r_print.status_code == 200
        assert "Lead Data Engineer | Databricks &amp; Risk" in r_print.text

        r_cl_docx = client.get(f"/applications/{app_id}/export/cover-letter.docx")
        assert r_cl_docx.status_code == 200

        # 8. Strict Private vs Demo DB isolation
        r_switch = client.post("/settings/mode", data={"mode": "private", "next": "/applications"}, follow_redirects=True)
        assert r_switch.status_code == 200
        assert "ThamesPay Digital Bank" not in r_switch.text  # Private DB is clean and isolated!

        # 9. Master Profile & Settings pages load cleanly
        assert client.get("/profile?tab=cv").status_code == 200
        assert client.get("/profile?tab=evidence").status_code == 200
        assert client.get("/profile?tab=import").status_code == 200
        assert client.get("/settings").status_code == 200
