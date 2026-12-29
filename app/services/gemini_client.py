from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import Settings, settings
from app.schemas.application import JDMetadataExtraction
from app.schemas.companion import (
    GroundedSource,
    QAAnswerStructured,
    SalaryResearchSummary,
)
from app.schemas.cv import ApprovedCV, MasterCV
from app.schemas.tailoring import DecisionState, TailoringProposal
from app.services.cv_importer import normalise_master_cv_ids
from app.services.grounding_validator import validate_and_annotate_proposal
from app.services.prompts import (
    ANTI_FABRICATION_SYSTEM_PROMPT,
    BRITISH_ENGLISH_RULE,
    build_cover_letter_prompt,
    build_cv_import_prompt,
    build_qa_prompt,
    build_salary_research_prompt,
    build_short_intro_prompt,
    build_tailoring_prompt,
)

T = TypeVar("T", bound=BaseModel)


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing."""


class GeminiService:
    """Thin, testable wrapper around the official google-genai SDK."""

    def __init__(self, cfg: Settings = settings, client: Any | None = None) -> None:
        self.cfg = cfg
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.cfg.has_gemini_api_key:
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is not set in .env. Add your key in .env and restart the server."
            )
        self._client = genai.Client(api_key=self.cfg.gemini_api_key.strip())
        return self._client

    @staticmethod
    def _thinking_config(level: str) -> types.ThinkingConfig:
        return types.ThinkingConfig(thinking_level=level)

    @staticmethod
    def _parse_structured_response(response: Any, schema_cls: type[T]) -> T:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema_cls):
            return parsed
        if isinstance(parsed, dict):
            return schema_cls.model_validate(parsed)
        raw_text = (getattr(response, "text", None) or "").strip()
        # Strip accidental markdown json fences if a fallback call produced them
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)
        return schema_cls.model_validate_json(raw_text)

    @staticmethod
    def _extract_grounding_metadata(response: Any) -> tuple[list[GroundedSource], list[str]]:
        sources: list[GroundedSource] = []
        queries: list[str] = []
        seen_uris: set[str] = set()

        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return sources, queries
        gm = getattr(candidates[0], "grounding_metadata", None)
        if not gm:
            return sources, queries

        raw_queries = getattr(gm, "web_search_queries", None) or []
        for q in raw_queries:
            if isinstance(q, str) and q.strip() and q not in queries:
                queries.append(q.strip())

        chunks = getattr(gm, "grounding_chunks", None) or []
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            if not web:
                continue
            uri = (getattr(web, "uri", None) or "").strip()
            title = (getattr(web, "title", None) or "").strip() or uri
            if uri and uri not in seen_uris:
                seen_uris.add(uri)
                sources.append(GroundedSource(title=title, uri=uri))

        return sources, queries

    def extract_jd_metadata(self, jd_text: str, model: str | None = None) -> JDMetadataExtraction:
        client = self._get_client()
        prompt = (
            f"Extract the company name, exact job title, and location (e.g. 'London, UK (Hybrid)') "
            f"from the following job description. {BRITISH_ENGLISH_RULE}\n\n"
            f"JOB DESCRIPTION:\n{jd_text[:6000]}"
        )
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_fast,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=JDMetadataExtraction,
                thinking_config=self._thinking_config("low"),
                temperature=0.1,
            ),
        )
        return self._parse_structured_response(response, JDMetadataExtraction)

    def parse_cv_text(self, raw_text: str, model: str | None = None) -> MasterCV:
        client = self._get_client()
        prompt = build_cv_import_prompt(raw_text)
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_fast,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MasterCV,
                thinking_config=self._thinking_config("low"),
                temperature=0.1,
            ),
        )
        parsed = self._parse_structured_response(response, MasterCV)
        return normalise_master_cv_ids(parsed)

    def tailor_cv(
        self,
        *,
        master_cv: MasterCV,
        extended_evidence: str,
        jd_text: str,
        company: str,
        role_title: str,
        location: str,
        steering_note: str = "",
        locked_decisions: DecisionState | None = None,
        model: str | None = None,
    ) -> TailoringProposal:
        client = self._get_client()
        prompt = build_tailoring_prompt(
            master_cv=master_cv,
            extended_evidence=extended_evidence,
            jd_text=jd_text,
            company=company,
            role_title=role_title,
            location=location,
            steering_note=steering_note,
            locked_decisions=locked_decisions,
        )
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_tailor,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=ANTI_FABRICATION_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=TailoringProposal,
                thinking_config=self._thinking_config("medium"),
                temperature=0.2,
            ),
        )
        raw_proposal = self._parse_structured_response(response, TailoringProposal)
        return validate_and_annotate_proposal(raw_proposal, master_cv, extended_evidence)

    def generate_cover_letter(
        self,
        *,
        approved_cv: ApprovedCV,
        extended_evidence: str,
        jd_text: str,
        company: str,
        role_title: str,
        tone: str = "standard",
        custom_note: str = "",
        model: str | None = None,
    ) -> str:
        client = self._get_client()
        prompt = build_cover_letter_prompt(
            approved_cv=approved_cv,
            extended_evidence=extended_evidence,
            jd_text=jd_text,
            company=company,
            role_title=role_title,
            tone=tone,
            custom_note=custom_note,
        )
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_fast,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=ANTI_FABRICATION_SYSTEM_PROMPT,
                thinking_config=self._thinking_config("medium"),
                temperature=0.35,
            ),
        )
        return (response.text or "").strip()

    def generate_short_intro(
        self,
        *,
        approved_cv: ApprovedCV,
        jd_text: str,
        company: str,
        role_title: str,
        preset: str,
        model: str | None = None,
    ) -> str:
        client = self._get_client()
        prompt = build_short_intro_prompt(
            approved_cv=approved_cv,
            jd_text=jd_text,
            company=company,
            role_title=role_title,
            preset=preset,
        )
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_fast,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=ANTI_FABRICATION_SYSTEM_PROMPT,
                thinking_config=self._thinking_config("medium"),
                temperature=0.35,
            ),
        )
        return (response.text or "").strip()

    def answer_portal_question(
        self,
        *,
        approved_cv: ApprovedCV,
        extended_evidence: str,
        jd_text: str,
        company: str,
        role_title: str,
        question: str,
        limit_type: str = "none",
        limit_value: int | None = None,
        model: str | None = None,
    ) -> QAAnswerStructured:
        client = self._get_client()
        prompt = build_qa_prompt(
            approved_cv=approved_cv,
            extended_evidence=extended_evidence,
            jd_text=jd_text,
            company=company,
            role_title=role_title,
            question=question,
            limit_type=limit_type,
            limit_value=limit_value,
        )
        response = client.models.generate_content(
            model=model or self.cfg.gemini_model_fast,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=ANTI_FABRICATION_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=QAAnswerStructured,
                thinking_config=self._thinking_config("medium"),
                temperature=0.25,
            ),
        )
        return self._parse_structured_response(response, QAAnswerStructured)

    def research_salary(
        self,
        *,
        approved_cv: ApprovedCV,
        jd_text: str,
        company: str,
        role_title: str,
        location: str,
        model: str | None = None,
    ) -> tuple[SalaryResearchSummary, list[GroundedSource], list[str]]:
        """Run Google Search-grounded UK salary research and extract verified grounding_chunks URLs."""
        client = self._get_client()
        target_model = model or self.cfg.gemini_model_fast
        prompt = build_salary_research_prompt(
            approved_cv=approved_cv,
            jd_text=jd_text,
            company=company,
            role_title=role_title,
            location=location,
        )
        search_tool = types.Tool(google_search=types.GoogleSearch())

        # Attempt single-call Search Grounding + Structured Output; fallback to 2-step if API rejects combining them
        try:
            response = client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[search_tool],
                    response_mime_type="application/json",
                    response_schema=SalaryResearchSummary,
                    thinking_config=self._thinking_config("medium"),
                    temperature=0.2,
                ),
            )
            summary = self._parse_structured_response(response, SalaryResearchSummary)
            sources, queries = self._extract_grounding_metadata(response)
            return summary, sources, queries
        except Exception:
            grounded_resp = client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[search_tool],
                    thinking_config=self._thinking_config("medium"),
                    temperature=0.2,
                ),
            )
            sources, queries = self._extract_grounding_metadata(grounded_resp)
            raw_research = (grounded_resp.text or "").strip()
            struct_resp = client.models.generate_content(
                model=target_model,
                contents=(
                    f"Convert the following grounded UK salary research report into the required JSON schema. "
                    f"Preserve exact GBP integers and do not invent figures not in the report. {BRITISH_ENGLISH_RULE}\n\n"
                    f"REPORT:\n{raw_research}"
                ),
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=SalaryResearchSummary,
                    thinking_config=self._thinking_config("low"),
                    temperature=0.0,
                ),
            )
            summary = self._parse_structured_response(struct_resp, SalaryResearchSummary)
            return summary, sources, queries


gemini_service = GeminiService(settings)
