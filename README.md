# CV & Application Tailor

A local-first **PyHAT** web application (`FastAPI + HTMX + Alpine.js + Jinja2 + Tailwind CSS v4 + Basecoat UI + SQLite`) designed for UK Data Engineering job applications.

Replace ad-hoc AI chat copy-pasting with structured, evidence-linked CV diffs, a live white-paper CV preview, ATS-friendly PDF & DOCX exports, and grounded application companions — while keeping your personal CV strictly gitignored.

---

## Core Capabilities

- **Privacy-First Master Profile (`data/private/` vs `data/demo/`):**
  - Personal CV JSON (`master_cv.json`), Extended Evidence Markdown (`extended_evidence.md`), and SQLite databases (`private.db`, `demo.db`) live inside `.gitignore`'d `data/private/`.
  - Ships with a pre-seeded synthetic UK Data Engineer showcase (`data/demo/`) so anyone cloning the repo can explore the full UI immediately without configuring an API key.
  - Built-in structured Profile Editor (supporting multi-role internal promotions under one company, italic role context blurbs, multi-paragraph summaries, Education, Certifications, Projects, and Interests & Leadership) plus an optional one-time **DOCX / PDF importer**.

- **Evidence-Grounded CV Tailoring & Live Diff UI:**
  - Powered by the `google-genai` SDK using **Structured Outputs (Pydantic)** and British English (`en-GB`) prompts.
  - Granular recommendations across Header headline, Summary (inline & side-by-side diffs), Skills (reordering/pruning proven skills only), and role-by-role bullets (`keep`, `modify`, `hide`, or `add` sourced strictly from `extended_evidence.md` with verbatim excerpts).
  - Server-side grounding validator checks `source_bullet_id` integrity, verifies `evidence_excerpt` quotes, and flags newly introduced figures before you approve them.
  - Unsupported JD requirements are routed to an **Unmatched JD Requirements & Gaps** panel instead of being fabricated into bullets.
  - Instant Alpine.js Live White-Paper CV Preview with debounced SQLite auto-save and non-destructive re-runs that preserve already-approved edits.

- **ATS-Friendly PDF & Editable DOCX Export:**
  - Uniform **18mm** margins on **A4** (UK standard, with US Letter toggle) and **Arial** default font (toggleable in Settings).
  - PDF export auto-detects local Chrome, Edge, or Chromium (`--headless --print-to-pdf`, zero GTK/DLL setup) rendering the exact shared `cv-print.css` stylesheet, with a clean `/print` browser fallback if no Chromium binary is present.
  - Editable `.docx` export via `python-docx` matching the exact linear single-column layout.

- **Grounded Application Companion Tabs:**
  - Grounded strictly in your **Approved CV** (tracking a SHA-256 `approved_cv_hash` to surface stale-draft warnings if you later edit a CV bullet):
    - **Cover Letter Drafter** (editable, copy, matching DOCX & PDF export)
    - **Short Summary / Intro Generator** (*Why this role?*, *Recruiter DM*, *30-second intro*, *Application bio*)
    - **Portal Q&A Answerer** (multi-question manager with word/character limits, live counters, and cited evidence notes)
    - **UK Salary Research** via Gemini API with **Google Search grounding**, rendering structured GBP bands and verified clickable links extracted directly from `grounding_metadata`.

---

## Quickstart

### Prerequisites
- Python 3.12+ with [`uv`](https://docs.astral.sh/uv/)
- Node.js (only needed if editing Tailwind CSS / Basecoat styles — compiled CSS and vendor JS are already checked in)
- Optional: local Chrome, Edge, or Chromium for direct one-click PDF downloads (otherwise uses the browser print view)

### 1. Install dependencies & run
```bash
uv sync
cp .env.example .env
# Add your GEMINI_API_KEY to .env (optional to explore Demo Mode)
uv run uvicorn app.main:app --reload
```
Open [http://127.0.0.1:8000](http://127.0.0.1:8000). On first launch without `data/private/master_cv.json`, the app automatically opens in **Demo Mode**.

### 2. Configure your personal profile (Private Mode)
1. Click **Master Profile** in the top navigation bar.
2. Either upload your existing `.docx` / `.pdf` CV under **Import DOCX / PDF**, or click **Copy Demo template into Private Mode** to edit the structured form directly.
3. Paste deeper project notes and promotion evidence into **Extended Evidence (Markdown)**.
4. All personal files and applications are stored exclusively in gitignored `data/private/`.

---

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (loaded server-side only; never exposed to the browser) |
| `GEMINI_MODEL_TAILOR` | `gemini-4-neon` | Core CV tailoring & diff generation (`thinking_level=medium`). Free-tier users can switch this to `gemini-helium` in **Settings** or `.env`. |
| `GEMINI_MODEL_FAST` | `gemini-helium` | Cover letters, intros, Q&A, Search-grounded salary research (`medium`), and JD/CV parsing (`low`). |
| `CHROME_PATH` | *(auto-detect)* | Optional explicit path to Chrome/Edge/Chromium for headless PDF export. |

---

## Development & Tests

```bash
# Run full automated test suite
uv run pytest -v

# Rebuild Tailwind v4 + Basecoat CSS after template/CSS edits
npm run build:css

# Refresh local vendor JS bundles (HTMX, Alpine.js, Basecoat JS)
npm run sync:vendor
```
