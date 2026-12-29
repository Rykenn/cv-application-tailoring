---
trigger: glob
globs: "**/*.html, **/*.jinja, **/*.jinja2, **/*.css, templates/**/*, static/**/*"
---

# UI & Frontend Standards (PyHAT Stack)

## Source of Truth
- Follow `DESIGN.md` in the project root for all colors, fonts, spacing, and density. Do not invent ad-hoc hex colors or arbitrary pixel spacing.
- Reuse existing Jinja2 macros in `templates/components/` before writing new HTML structures.
- If using Basecoat UI, consult `https://basecoatui.com/llms.txt` for exact markup and call `window.basecoat.initAll()` after HTMX swaps where needed.

## Stack Guardrails (Non-Negotiable)
- Never remove, rename, or break `hx-*` attributes, Alpine.js `x-*` directives, form `name` attributes, or server routes during styling changes.
- Prefer fast HTMX partial swaps and subtle inline `hx-indicator` states over full-page skeleton loaders.
- Persist filters, active tabs, search queries, and sort order in URL query parameters so page refreshes preserve state.
- For browser extension views (Manifest V3), avoid standard Alpine expression evaluation unless using `@alpinejs/csp`.

## Anti-Slop Rules
- Every screen has one clear primary task visible above the fold at 1280x800.
- Maximum ONE primary filled action button per view. Use clear verbs ("Run CV tailoring", "Save filter"), never generic "Submit".
- Banned: nested cards inside cards, decorative colored left borders on cards, gradients/glows, sparkle icons, decorative eyebrow labels, and KPI metric cards that show non-actionable counts.
- Data tables: right-align numbers with `tabular-nums`, keep row actions aligned, and make full rows clickable only when it does not block text selection or row buttons.
- Every view must work without horizontal scrolling at both 1280px (desktop) and 390px (mobile / Chrome Side Panel).
