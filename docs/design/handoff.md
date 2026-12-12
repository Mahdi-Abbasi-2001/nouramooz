# Design handoff: "Calm study" (chosen direction)

Mockups: `directions.html` (section A: dashboard, exam, result, review, admin question review) and `screens.html` (everything else).

## Tokens (light; dark values are in `screens.html`)
background `#f4f8fb` · surface `#ffffff` · ink `#172733` · muted `#586a78` · line `#d5e1ea` · accent `#3c96c8` ·
small accent text `#216a93` · accent tint `#e0eff8` · good `#2f8f5b` · bad `#b8473c` ·
heatmap `#e8eff5 #cce5f3 #8ec3e1 #3c96c8` (dark number on the darkest).
Light by default. Headings: Markazi Text. Body: Vazirmatn. Cards radius 22px, fields 14px, buttons pill. RTL, Persian digits,
English question text in LTR isolates.

## Components
card, primary and ghost button, field, pill (neutral / good / bad), meter, readiness ring, topic heatmap with counts and
"N of M terms" label, option row, filter chips, state block (icon, title, text, actions), admin side menu, data table.

## API additions for the design (built)
- `GET /admin/explanations?status=draft`; per-term counts in the topic map.
- Question text in the reports list.
- Still open: server-side expiry and rate limit for login codes (no resend countdown in the UI yet).
