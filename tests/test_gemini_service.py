from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace

from docx import Document

from app.config import Settings
from app.schemas.companion import SalaryRangeBand, SalaryResearchSummary
from app.schemas.cv import ApprovedCV, MasterCV
from app.services.cv_importer import extract_text_from_upload, normalise_master_cv_ids
from app.services.gemini_client import GeminiService

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"


class FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.models = FakeModels(responses)


def test_cv_importer_extracts_docx_and_normalises_ids():
    doc = Document()
    doc.add_paragraph("ALEX MORGAN")
    doc.add_paragraph("Senior Data Engineer")
    buf = io.BytesIO()
    doc.save(buf)

    text = extract_text_from_upload("sample.docx", buf.getvalue())
    assert "ALEX MORGAN" in text
    assert "Senior Data Engineer" in text

    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    master.experience[0].id = ""
    master.experience[0].roles[0].id = ""
    master.experience[0].roles[0].bullets[0].id = ""
    normalised = normalise_master_cv_ids(master)
    assert normalised.experience[0].id == "comp_1"
    assert normalised.experience[0].roles[0].id == "role_1"
    assert normalised.experience[0].roles[0].bullets[0].id == "b_1_1"


def test_gemini_service_uses_configured_models_thinking_levels_and_grounding_metadata():
    master = MasterCV.model_validate_json((DEMO_DIR / "master_cv.json").read_text(encoding="utf-8"))
    approved = ApprovedCV.from_master(master)

    summary = SalaryResearchSummary(
        role_summary="Senior Data Engineer — London FinTech",
        location="London, UK",
        currency="GBP",
        base_low=80000,
        base_median=95000,
        base_high=110000,
        bands=[SalaryRangeBand(label="Senior", low_gbp=85000, median_gbp=95000, high_gbp=110000)],
        negotiation_points=["Highlight £420k savings"],
    )
    fake_resp = SimpleNamespace(
        parsed=summary,
        text=summary.model_dump_json(),
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    web_search_queries=["Senior Data Engineer salary London UK 2026"],
                    grounding_chunks=[
                        SimpleNamespace(
                            web=SimpleNamespace(
                                title="Levels.fyi London Data Engineer",
                                uri="https://www.levels.fyi/t/data-engineer/locations/london-metro-area",
                            )
                        )
                    ],
                )
            )
        ],
    )
    fake_client = FakeClient([fake_resp])
    cfg = Settings(gemini_api_key="test-key")
    svc = GeminiService(cfg=cfg, client=fake_client)

    res_summary, sources, queries = svc.research_salary(
        approved_cv=approved,
        jd_text="Senior Data Engineer London Databricks",
        company="ThamesPay",
        role_title="Senior Data Engineer",
        location="London, UK",
    )

    assert res_summary.base_median == 95000
    assert len(sources) == 1
    assert sources[0].uri.startswith("https://www.levels.fyi/")
    assert queries == ["Senior Data Engineer salary London UK 2026"]

    call = fake_client.models.calls[0]
    assert call["model"] == "gemini-helium"
    assert call["config"].thinking_config.thinking_level.value.lower() == "medium"
    assert call["config"].tools is not None
