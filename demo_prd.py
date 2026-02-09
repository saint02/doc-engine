#!/usr/bin/env python3
"""
Demo: Load templates/prd.dsl, compile to DocumentV2, fill placeholders, render to HTML.

Usage:
    python demo_prd.py

Output:
    - Prints HTML to stdout (pipe to file for saving)
    - Writes demo_prd_output.html in current directory
"""

import sys
from pathlib import Path

# Add app to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.dsl_compiler import compile_dsl
from app.placeholder_filler import fill_placeholders
from app.document_builder_v2 import build_document_html_v2

# Sample AI outputs (inferred/generated)
SAMPLE_AI_OUTPUTS = {
    "exec_summary": (
        "This Product Requirements Document outlines the vision for the Example System, "
        "a platform designed to streamline document generation and collaboration. "
        "The scope covers core features including AI-powered content generation, "
        "template management, and export to multiple formats. Key outcomes include "
        "reduced time-to-document and improved consistency across deliverables."
    ),
    "background": (
        "The business has identified a need for faster, higher-quality document production "
        "across multiple teams. Current manual processes lead to inconsistency and delay. "
        "This PRD addresses those pain points through structured templates and AI assistance."
    ),
    "scope": (
        "In scope: Document DSL, AI generation pipeline, HTML/PDF export, cover page and TOC. "
        "Out of scope: Real-time collaboration, version control, and mobile native apps for v1."
    ),
    "goals": (
        "Strategic goals: (1) Reduce average document creation time by 50%. "
        "(2) Ensure consultant-grade formatting consistency. (3) Support export to PDF and DOCX. "
        "Success criteria: User satisfaction score > 4.0, export success rate > 99%."
    ),
    "functional_requirements": (
        "FR-1: Users shall create documents from DSL templates. "
        "FR-2: AI shall infer section inputs from user prompts. "
        "FR-3: Documents shall render to HTML with cover, TOC, and proper styling. "
        "FR-4: Export to PDF and DOCX shall preserve layout and formatting."
    ),
    "nfr": (
        "Performance: Page load < 2s. Security: All content escaped to prevent XSS. "
        "Accessibility: WCAG 2.1 AA. Compliance: GDPR-compliant data handling."
    ),
    "architecture": (
        "High-level: Frontend (React) -> API (Node/Express) -> Doc Engine (Python). "
        "Key components: DSL compiler, placeholder filler, HTML renderer. "
        "Integration points: Gemini API for AI, WeasyPrint for PDF."
    ),
    "tech_stack": [
        "Python 3.13 with FastAPI for doc_engine",
        "React + TypeScript for frontend",
        "Node.js backend for auth and orchestration",
        "PostgreSQL for document metadata",
        "WeasyPrint for PDF export",
    ],
    "risks": (
        "R1: Legacy system integration delays. Mitigation: Phased rollout with fallbacks. "
        "R2: AI output quality variance. Mitigation: Template-first approach, human review."
    ),
}

# Sample user/inferred inputs (tables, structured data)
SAMPLE_USER_INPUTS = {
    "requirements_matrix": [
        ["R1", "DSL template support", "High", "Done"],
        ["R2", "AI inference pipeline", "High", "In progress"],
        ["R3", "PDF export", "Medium", "Planned"],
    ],
    "timeline": [
        ["Phase 1", "Core DSL + HTML", "Q1 2026"],
        ["Phase 2", "AI integration", "Q2 2026"],
        ["Phase 3", "PDF/DOCX export", "Q3 2026"],
    ],
    "appendix_notes": "Appendix A: WCAG 2.1 AA checklist. Appendix B: Glossary of terms.",
}


def main() -> int:
    templates_dir = Path(__file__).parent / "templates"
    prd_path = templates_dir / "prd.dsl"

    if not prd_path.exists():
        print(f"Error: {prd_path} not found", file=sys.stderr)
        return 1

    dsl_text = prd_path.read_text()

    # Compile
    document = compile_dsl(
        dsl_text,
        title="Product Requirements Document",
        author="Demo Author",
        organization="Example Corp",
        subtitle="Example System v1.0",
    )

    # Fill placeholders
    filled, errors, warnings = fill_placeholders(
        document,
        ai_outputs=SAMPLE_AI_OUTPUTS,
        user_inputs=SAMPLE_USER_INPUTS,
    )

    if errors:
        print("Errors:", errors, file=sys.stderr)
    if warnings:
        print("Warnings:", warnings, file=sys.stderr)

    # Render to HTML
    html = build_document_html_v2(filled)

    # Wrap in full HTML document for browser viewing
    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{filled.metadata.title}</title>
</head>
<body>
{html}
</body>
</html>"""

    # Write output file
    output_path = Path(__file__).parent / "demo_prd_output.html"
    output_path.write_text(full_html, encoding="utf-8")
    print(f"Written: {output_path}")
    print(f"Open in browser: file://{output_path.resolve()}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
