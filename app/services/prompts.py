from __future__ import annotations

import json
from app.schemas.cv import ApprovedCV, MasterCV
from app.schemas.tailoring import DecisionState

BRITISH_ENGLISH_RULE = (
    "LANGUAGE REQUIREMENT: Always write in crisp, natural British English (en-GB) "
    "(e.g., 'optimisation', 'standardised', 'modelling', 'organisational', 'programme', "
    "'realised', GBP '£', and UK date conventions such as 'Jul 2025 – Present'). "
    "Avoid American spellings, buzzword fluff, and clichés."
)

ANTI_FABRICATION_SYSTEM_PROMPT = f"""You are a meticulous, honest UK Data Engineering career strategist and CV editor.
{BRITISH_ENGLISH_RULE}

NON-NEGOTIABLE ANTI-FABRICATION RULES:
1. NEVER invent, exaggerate, or extrapolate experience, tools, metrics, job titles, employers, or percentages that are not explicitly stated in the candidate's Master CV or Extended Evidence document.
2. Every 'modify' or 'hide' bullet MUST cite its exact existing 'source_bullet_id' from the Master CV and preserve every verified metric without inflating numbers.
3. Every 'add' bullet MUST be strictly sourced from the Extended Evidence document (or Master CV) and MUST include a verbatim 'evidence_excerpt' copied directly from that source text.
4. For Skills, you may ONLY reorder, prune, or surface skills that already exist in the Master CV or are explicitly backed by a verbatim 'evidence_excerpt' from the Extended Evidence document.
5. If a Job Description requirement is NOT supported by the Master CV or Extended Evidence, DO NOT squeeze it into a bullet or skill. Instead, place it in 'jd_gaps' with an honest priority and practical mitigation note.
6. Preserve the candidate's authentic voice: concise, action-oriented Data Engineering bullets focused on measurable outcomes, architecture, governance, and reliability.
"""


def build_tailoring_prompt(
    master_cv: MasterCV,
    extended_evidence: str,
    jd_text: str,
    company: str,
    role_title: str,
    location: str,
    steering_note: str = "",
    locked_decisions: DecisionState | None = None,
) -> str:
    locked_summary = ""
    if locked_decisions is not None:
        locked_parts = []
        if locked_decisions.header.status in ("accepted", "edited"):
            locked_parts.append(f"- Header already locked ({locked_decisions.header.status})")
        if locked_decisions.summary.status in ("accepted", "edited"):
            locked_parts.append(f"- Summary already locked ({locked_decisions.summary.status})")
        locked_bullets = [
            bid for bid, dec in locked_decisions.bullets.items() if dec.status in ("accepted", "edited") or dec.hidden
        ]
        if locked_bullets:
            locked_parts.append(f"- Already locked bullet IDs: {', '.join(locked_bullets)}")
        if locked_parts:
            locked_summary = (
                "\nALREADY APPROVED BY USER (maintain consistency and do not contradict these):\n"
                + "\n".join(locked_parts)
                + "\n"
            )

    steering_block = f"\nUSER STEERING FOCUS FOR THIS RUN:\n{steering_note.strip()}\n" if steering_note.strip() else ""

    return f"""Analyse the target Job Description against the candidate's Master CV and Extended Evidence document.
Return a granular, structured TailoringProposal JSON matching the required schema.

TARGET APPLICATION:
- Company: {company}
- Role: {role_title}
- Location: {location or "UK"}
{steering_block}{locked_summary}
JOB DESCRIPTION:
---
{jd_text.strip()}
---

CANDIDATE MASTER CV (JSON with stable IDs — cite exact group_id, role_id, and source_bullet_id):
---
{json.dumps(master_cv.model_dump(mode="json"), indent=2, ensure_ascii=False)}
---

CANDIDATE EXTENDED EVIDENCE DOCUMENT (Markdown — cite verbatim excerpts when proposing 'add' bullets or evidence-backed skills):
---
{extended_evidence.strip() or "(None provided)"}
---

INSTRUCTIONS:
- Propose a sharp, role-aligned headline tweak (keep the clean pipe-separated format).
- Propose a tailored 2-paragraph Professional Summary separated by a blank line (\\n\\n).
- For skill_groups: include existing group_id entries where reordering, pruning, or verified evidence-backed additions improve relevance.
- For roles: review every existing bullet. Use action='keep' when a bullet is already optimal, 'modify' when reframing improves JD alignment without inventing facts, 'hide' when low-relevance for page budget, and 'add' ONLY for high-value JD requirements backed by a verbatim excerpt from Extended Evidence.
- Populate 'jd_gaps' honestly for any JD requirements not supported by the candidate's evidence.
"""


def build_cover_letter_prompt(
    approved_cv: ApprovedCV,
    extended_evidence: str,
    jd_text: str,
    company: str,
    role_title: str,
    tone: str = "standard",
    custom_note: str = "",
) -> str:
    tone_guidance = {
        "concise": "Target 220–260 words (3 tight paragraphs). Crisp, direct, executive-friendly.",
        "standard": "Target 300–360 words (3–4 balanced paragraphs). Warm, authoritative, specific.",
        "technical": "Target 320–380 words. Emphasise architectural trade-offs, lakehouse/platform depth, and measurable reliability impact.",
    }.get(tone, "Target 300–360 words (3–4 balanced paragraphs).")

    extra = f"\nUSER GUIDANCE:\n{custom_note.strip()}\n" if custom_note.strip() else ""

    return f"""Draft a tailored UK cover letter for {company} — {role_title}.
{BRITISH_ENGLISH_RULE}

STRICT GROUNDING RULES:
- Base EVERY claim strictly on the candidate's APPROVED CV below (reflecting only the changes the user actually approved) and the Extended Evidence document.
- Do NOT invent skills, projects, or metrics not present in these sources.
- Do NOT include postal address headers or date lines (those are added automatically on export); start with 'Dear Hiring Team,' and end with 'Yours faithfully,\\n{approved_cv.header.full_name}'.
- Tone & Length: {tone_guidance}
{extra}
JOB DESCRIPTION:
---
{jd_text.strip()}
---

APPROVED TAILORED CV (JSON):
---
{json.dumps(approved_cv.model_dump(mode="json"), indent=2, ensure_ascii=False)}
---

EXTENDED EVIDENCE (optional deeper context):
---
{extended_evidence.strip() or "(None provided)"}
---

Return ONLY the plain-text cover letter body (no Markdown fences or commentary).
"""


def build_short_intro_prompt(
    approved_cv: ApprovedCV,
    jd_text: str,
    company: str,
    role_title: str,
    preset: str,
) -> str:
    preset_instructions = {
        "why_this_role": "Write a 90–130 word answer to 'Why are you interested in this role and company?' grounded in concrete alignment between the candidate's approved CV impact and the JD.",
        "recruiter_dm": "Write a friendly, concise 60–90 word LinkedIn / recruiter outreach message referencing 2–3 high-signal verified achievements matching the JD.",
        "thirty_sec_intro": "Write a natural 110–140 word spoken 30-second introduction ('Tell me about yourself') tailored to this interview.",
        "application_bio": "Write a crisp 70–100 word third-person or first-person short bio suitable for an application portal summary box.",
    }.get(preset, "Write a concise 90–120 word introduction tailored to this role.")

    return f"""{preset_instructions}
{BRITISH_ENGLISH_RULE}

STRICT GROUNDING: Cite ONLY experience and figures present in the Approved CV below. Never invent facts.

TARGET ROLE: {company} — {role_title}

JOB DESCRIPTION:
---
{jd_text.strip()}
---

APPROVED CV (JSON):
---
{json.dumps(approved_cv.model_dump(mode="json"), indent=2, ensure_ascii=False)}
---

Return ONLY the final text with no preamble or Markdown formatting.
"""


def build_qa_prompt(
    approved_cv: ApprovedCV,
    extended_evidence: str,
    jd_text: str,
    company: str,
    role_title: str,
    question: str,
    limit_type: str = "none",
    limit_value: int | None = None,
) -> str:
    limit_rule = ""
    if limit_type == "words" and limit_value:
        limit_rule = f"HARD LENGTH CONSTRAINT: Stay strictly at or under {limit_value} words (aim for {int(limit_value * 0.85)}–{limit_value} words)."
    elif limit_type == "chars" and limit_value:
        limit_rule = f"HARD LENGTH CONSTRAINT: Stay strictly at or under {limit_value} characters (including spaces)."

    return f"""Answer the following job application portal question for {company} — {role_title}.
{BRITISH_ENGLISH_RULE}
{limit_rule}

STRICT GROUNDING:
- Draw ONLY from the candidate's Approved CV and Extended Evidence document.
- Never fabricate scenarios, numbers, or technologies.
- Use STAR-style clarity (Situation/Action/Measurable Result) naturally without robotic headings unless appropriate.
- In 'evidence_used', list 1–4 short bullet notes citing exactly which Approved CV bullet or Extended Evidence section backed your answer.

PORTAL QUESTION:
---
{question.strip()}
---

JOB DESCRIPTION:
---
{jd_text.strip()}
---

APPROVED CV (JSON):
---
{json.dumps(approved_cv.model_dump(mode="json"), indent=2, ensure_ascii=False)}
---

EXTENDED EVIDENCE:
---
{extended_evidence.strip() or "(None provided)"}
---
"""


def build_salary_research_prompt(
    approved_cv: ApprovedCV,
    jd_text: str,
    company: str,
    role_title: str,
    location: str,
) -> str:
    return f"""Research current UK market compensation benchmarks using Google Search for this Data Engineering role.
{BRITISH_ENGLISH_RULE}

TARGET ROLE:
- Company: {company}
- Role Title: {role_title}
- Location: {location or "UK (London / Hybrid / Remote)"}

JOB DESCRIPTION EXCERPT:
---
{jd_text[:2500].strip()}
---

CANDIDATE SENIORITY CONTEXT (from Approved CV):
- Headline: {approved_cv.header.headline}
- Summary: {" ".join(approved_cv.summary_paragraphs)[:600]}

INSTRUCTIONS:
- Use Google Search to find current UK (GBP £) salary benchmarks for this exact role seniority, domain, and location (e.g., Levels.fyi, Harnham UK Data & Analytics Salary Guide, Glassdoor UK, Robert Walters, Reed, Otta/Welcome to the Jungle, and relevant job listings).
- Provide a realistic, tightly scoped target base salary range in GBP (integers, e.g. 85000–105000) specifically anchored to this role's exact seniority level and location for base_low, base_median, and base_high (do not span junior-to-staff in the headline range; put adjacent seniority tiers in the separate 'bands' table).
- Include 2–3 seniority/tier bands, total comp context (bonus, equity, pension), London vs UK regional/remote adjustments, and 3 concise negotiation points grounded in the candidate's verified profile.
- State clear caveats if company-specific public data is limited.
"""


def build_cv_import_prompt(raw_text: str) -> str:
    return f"""Parse the following CV text into the structured MasterCV JSON schema.
{BRITISH_ENGLISH_RULE}

RULES:
- Preserve EVERY fact, date, company, role, and bullet verbatim — do NOT rewrite, omit, or invent anything.
- Group multiple promoted roles at the same employer under a single ExperienceCompany entry (company, start_date, end_date, roles=[...]).
- If a role has a short italic/intro scope paragraph before its bullets, place it in role.context.
- Join multi-paragraph summaries with a double newline (\\n\\n).
- Assign clean stable sequential IDs: sg_1, sg_2...; comp_1, comp_2...; role_1, role_2...; b_1_1, b_1_2...; edu_1...; cert_1...; proj_1...; int_1...
- Preserve Interests & Leadership entries under 'interests'.

RAW CV TEXT:
---
{raw_text.strip()}
---
"""
