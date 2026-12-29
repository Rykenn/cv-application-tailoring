# DESIGN.md — CV and Application Tailoring App

## 1. Foundation & Mood
- **App Type:** PyHAT web app (FastAPI + Jinja2 + HTMX + Alpine.js + Tailwind v4) for uploading existing base CV and Job Descriptions, getting an updated tailored CV with room to edit which can output to docx and pdf. Then the ability based on the JD and updated CV to generated tailored Cover Letter, Application Question Answers and automated Salary Expectation research.
- **Mood & Density:** Crisp neutral tool — clean grays, 1px hairline borders, one restrained accent, **balanced** density (comfortable padding, clear breathing room).
- **Components:** Basecoat UI (`basecoat-css`, ref: `https://basecoatui.com/llms.txt`). Call `window.basecoat.initAll()` after HTMX swaps. Use Pines UI copy-paste snippets only for Alpine modals/drawers/command palettes not covered by Basecoat.
- **Theme:** Light & dark mode following system preference (`prefers-color-scheme`), with an optional manual toggle.

## 2. Color Tokens

| Token | Light Mode | Dark Mode | Role |
|---|---|---|---|
| `--bg` | `#F8FAFC` | `#0B0F14` | Page canvas |
| `--surface` | `#FFFFFF` | `#121821` | Primary panels, tables, inputs |
| `--surface-subtle` | `#F1F5F9` | `#1A222E` | Table headers, hover rows, secondary wells |
| `--border` | `#E2E8F0` | `#263040` | 1px structural dividers & input borders |
| `--text-primary` | `#0F172A` | `#F1F5F9` | Headings, table values, primary labels |
| `--text-muted` | `#475569` | `#94A3B8` | Metadata, helper text, secondary headers |
| `--accent` | `#2563EB` | `#3B82F6` | Single primary action, active tab, focus ring |
| `--accent-hover` | `#1D4ED8` | `#60A5FA` | Primary button hover state |
| `--status-success` | `#15803D` | `#4ADE80` | Passing runs, healthy states |
| `--status-warn` | `#B45309` | `#FBBF24` | Warnings, stale data, pending actions |
| `--status-error` | `#B91C1C` | `#F87171` | Failed runs, validation errors, destructive confirms |

## 3. Typography (Max 3 Sizes per Screen)
- **Font Family:** System UI sans (`ui-sans-serif, system-ui, -apple-system, sans-serif`) for UI; monospace (`ui-monospace, SFMono-Regular, Menlo, monospace`) for SQL, IDs, and logs.
- **Scale:**
  - Page title: `20px` (`text-xl`), `font-semibold`, tight tracking (`-0.01em`).
  - Body / table cells / inputs: `14px` (`text-sm`), `leading-6`.
  - Metadata / table headers / badges: `12px` (`text-xs`), `font-medium`, `--text-muted`.
- **Numbers:** Always apply `tabular-nums` and right-align numeric columns in tables and metrics.

## 4. Spacing Rhythm & Radius
- **Base Unit:** Strict `8px` grid (`8px`, `16px`, `24px`, `32px`). Use `4px` only for tight inline icon-to-label gaps.
- **Balanced Density:** Panel padding `20px–24px`, section gaps `24px`, form field gaps `16px`, table row height `40px–44px`.
- **Border Radius:** `6px` (`rounded-md`) for buttons/inputs/badges; `8px` (`rounded-lg`) for panels/modals. No pill-shaped buttons unless small status tags.

## 5. Layout Rules
- **Desktop (`1280px+`):** Left sidebar (`224px–240px`) or single compact top bar (`56px`). Main content `max-w-6xl` (`1152px`) for forms/CRUD or full-width for dense data tables. Primary task and key data must sit above the fold at `1280x800`.
- **Mobile / Extension (`390px`):** Zero horizontal scrolling. Collapse sidebar into a drawer, stack filter bars vertically, and wrap wide tables in `overflow-x-auto` containers with sticky first columns when needed.
- **States:** Every async HTMX region must define real empty, loading (`hx-indicator`), and error states—no layout shift.

## 6. Banned Patterns (Zero Tolerance)
- No nested cards inside cards (use 1px dividers or `--surface-subtle` rows instead).
- No thick decorative colored left borders on cards.
- No decorative gradients, drop-shadow glows, or glassmorphism.
- No sparkle/AI icons or decorative uppercase eyebrow labels above every heading.
- Maximum **ONE** primary filled button per view; all other actions use outline or ghost variants.
- No vanity KPI summary cards showing non-actionable counts.
