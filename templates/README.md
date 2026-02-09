# DSL Templates

Production-ready DSL templates for consultant-grade documents.

## Layout

```
templates/
├── README.md
└── prd.dsl          # Product Requirements Document
```

## Usage

1. Load DSL text from file or string.
2. Compile with `compile_dsl(dsl_text, title=..., author=..., organization=...)`.
3. Fill placeholders with `fill_placeholders(document, ai_outputs, user_inputs)`.
4. Render to HTML with `build_document_html_v2(filled)`.

## Demo

```bash
python demo_prd.py
# Output: demo_prd_output.html
```

## DSL Grammar

- `#`, `##`, `###` — Headings (H1, H2, H3)
- `[TOC]` — Enable table of contents
- `[PAGE_BREAK]` — Page break
- `> [CALLOUT:VARIANT] text` — Callout (DECISION|RISK|ASSUMPTION|NOTE|INFO)
- `[CALLOUT:STYLE|title|text]` — Callout with title
- `[AI_WRITE:key=... max_words=... guidance="..."]` — AI-generated prose
- `[AI_ADAPT:key=... guidance="..."]` — AI-adapted template
- `[USER_INPUT:key=... guidance="..."]` — Inferred/user-editable content
- `[TABLE:CLASS:key=... columns="A|B|C" rows_hint="..."]` — Table (CLASS: AI_WRITE|AI_ADAPT|USER_INPUT)
- `[BULLETS:CLASS:key=... min=... max=...]` — Bullet list placeholder
