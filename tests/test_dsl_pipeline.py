"""
DSL -> DocumentV2 -> HTML Pipeline Tests

Validates:
- DSL compilation (headings, TOC, page breaks, callouts, tables, placeholders)
- Placeholder filling (AI_WRITE, USER_INPUT)
- Missing key fallbacks
- Document validation
- HTML output structure (TOC anchors, section IDs)
"""

import pytest
from pathlib import Path

# Import from parent
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.dsl_compiler import compile_dsl
from app.placeholder_filler import fill_placeholders, AI_WRITE_FALLBACK, USER_INPUT_FALLBACK
from app.document_validator import validate_document_v2
from app.document_builder_v2 import build_document_html_v2


# ═══════════════════════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════════════════════

PRD_DSL = """
[TOC]

# 1. Introduction

This PRD describes the Product Requirements.

[AI_WRITE:key=intro_overview]

[USER_INPUT:key=stakeholders]

## 1.1 Background

[AI_WRITE:key=background]

[PAGE_BREAK]

# 2. Goals

[AI_WRITE:key=goals]

[CALLOUT:DECISION|Key Decision|The product owner approved scope.]

[CALLOUT:RISK|Technical Risk|Legacy integration may cause delays.]

[TABLE:USER_INPUT:key=req_matrix columns="ID|Requirement|Priority"]

# 3. Appendix

[USER_INPUT:key=appendix_notes]
"""


@pytest.fixture
def prd_document():
    """Compiled PRD DocumentV2 from fixture DSL."""
    return compile_dsl(PRD_DSL, title="PRD Example", author="Test Author", organization="Test Org")


# ═══════════════════════════════════════════════════════════════════════
# A) Correctness Tests
# ═══════════════════════════════════════════════════════════════════════

def test_compile_basic_headings():
    """Headings #, ##, ### map correctly to DocumentSection."""
    dsl = """
# Main Section One

Some intro text.

## Subsection 1.1

Sub content.

### Sub-subsection

Deep content.
"""
    doc = compile_dsl(dsl, title="Test")
    assert len(doc.sections) >= 2, "Expected at least 2 sections from # and ##"
    # First section is Main Section One
    first = doc.sections[0]
    assert first.heading == "H1"
    assert "Main Section One" in first.title or "Section" in first.title
    assert first.content
    # Check paragraph from plain text
    para = next((b for b in first.content if getattr(b, "type", None) == "paragraph"), None)
    assert para is not None, "Expected paragraph from plain text line"
    assert "intro text" in para.text


def test_compile_placeholders():
    """[AI_WRITE:key=x] and [USER_INPUT:key=y] become placeholder blocks."""
    dsl = """
# Section

[AI_WRITE:key=ai_block]

[USER_INPUT:key=user_block]
"""
    doc = compile_dsl(dsl, title="Test")
    blocks = doc.sections[0].content
    ai_placeholders = [b for b in blocks if getattr(b, "type", None) == "placeholder" and getattr(b, "placeholder_type", None) == "AI_WRITE"]
    user_placeholders = [b for b in blocks if getattr(b, "type", None) == "placeholder" and getattr(b, "placeholder_type", None) == "USER_INPUT"]
    assert len(ai_placeholders) == 1, f"Expected 1 AI_WRITE placeholder, got {len(ai_placeholders)}"
    assert ai_placeholders[0].key == "ai_block"
    assert len(user_placeholders) == 1, f"Expected 1 USER_INPUT placeholder, got {len(user_placeholders)}"
    assert user_placeholders[0].key == "user_block"


def test_compile_table_callout_pagebreak_toc():
    """TOC, PAGE_BREAK, CALLOUT, TABLE compile correctly."""
    dsl = """
[TOC]

# Section A

[CALLOUT:NOTE|Title|Callout text here.]

[PAGE_BREAK]

# Section B

[TABLE:USER_INPUT:key=t1 columns="Col1|Col2|Col3"]
"""
    doc = compile_dsl(dsl, title="Test")
    assert doc.front_matter.table_of_contents is True, "Expected [TOC] to set table_of_contents"
    blocks = doc.sections[0].content
    callouts = [b for b in blocks if getattr(b, "type", None) == "callout"]
    page_breaks = [b for b in blocks if getattr(b, "type", None) == "page_break"]
    assert len(callouts) == 1, f"Expected 1 callout, got {len(callouts)}"
    assert callouts[0].style == "note"
    assert "Callout text" in callouts[0].text
    assert len(page_breaks) == 1, f"Expected 1 page break, got {len(page_breaks)}"
    tables = [b for b in doc.sections[1].content if getattr(b, "type", None) == "table"]
    assert len(tables) == 1, f"Expected 1 table, got {len(tables)}"
    assert tables[0].columns == ["Col1", "Col2", "Col3"]
    assert tables[0].id == "table-t1"


def test_fill_placeholders_ai_and_user_inputs():
    """Placeholder fill merges AI_WRITE and USER_INPUT correctly."""
    doc = compile_dsl(
        "# S\n[AI_WRITE:key=a]\n[USER_INPUT:key=u]",
        title="Test"
    )
    ai = {"a": "AI generated content here."}
    user = {"u": "User provided value."}
    filled, errors, warnings = fill_placeholders(doc, ai, user)
    assert len(errors) == 0
    blocks = filled.sections[0].content
    paras = [b for b in blocks if getattr(b, "type", None) == "paragraph"]
    assert len(paras) == 2
    texts = [p.text for p in paras]
    assert "AI generated content here." in texts
    assert "User provided value." in texts


def test_missing_keys_fallbacks():
    """Missing AI_WRITE and USER_INPUT keys get fallback text and warnings."""
    doc = compile_dsl(
        "# S\n[AI_WRITE:key=missing_ai]\n[USER_INPUT:key=missing_user]",
        title="Test"
    )
    filled, errors, warnings = fill_placeholders(doc, {}, {})
    assert len(errors) == 0
    assert any("missing_ai" in w for w in warnings)
    assert any("missing_user" in w for w in warnings)
    blocks = filled.sections[0].content
    paras = [b for b in blocks if getattr(b, "type", None) == "paragraph"]
    assert len(paras) == 2
    texts = [p.text for p in paras]
    assert AI_WRITE_FALLBACK in texts
    assert USER_INPUT_FALLBACK in texts


# ═══════════════════════════════════════════════════════════════════════
# Validation and HTML Tests
# ═══════════════════════════════════════════════════════════════════════

def test_validate_document_v2(prd_document):
    """validate_document_v2 returns errors, warnings, stats."""
    result = validate_document_v2(prd_document)
    assert "errors" in result
    assert "warnings" in result
    assert "stats" in result
    assert "sections" in result["stats"]
    assert "blocks" in result["stats"]
    assert "placeholders_remaining" in result["stats"]
    assert result["stats"]["sections"] >= 3
    assert result["stats"]["placeholders_remaining"] > 0, "PRD has unfilled placeholders"


def test_validate_catches_unresolved_placeholders(prd_document):
    """Validation flags unresolved placeholders."""
    result = validate_document_v2(prd_document)
    assert result["stats"]["placeholders_remaining"] > 0
    assert any("placeholder" in w.lower() for w in result["warnings"])


def test_html_output_has_toc_and_section_anchors(prd_document):
    """HTML contains TOC links and section id anchors."""
    html = build_document_html_v2(prd_document)
    assert "Table of Contents" in html or "toc" in html.lower()
    assert 'href="#' in html
    assert 'id="section-' in html or 'id="' in html


def test_filled_document_no_placeholders_in_html():
    """After fill, HTML contains no placeholder fallback (when keys provided)."""
    dsl = "# S\n[AI_WRITE:key=k]\n[USER_INPUT:key=u]"
    doc = compile_dsl(dsl, title="Test")
    filled, _, _ = fill_placeholders(doc, {"k": "Filled AI"}, {"u": "Filled User"})
    html = build_document_html_v2(filled)
    assert AI_WRITE_FALLBACK not in html
    assert USER_INPUT_FALLBACK not in html
    assert "Filled AI" in html
    assert "Filled User" in html


def test_table_fill_from_user_input():
    """Table rows filled from user_input key."""
    dsl = """
# S

[TABLE:USER_INPUT:key=mytable columns="A|B|C"]
"""
    doc = compile_dsl(dsl, title="Test")
    user = {
        "mytable": [
            ["1", "x", "y"],
            ["2", "p", "q"],
        ]
    }
    filled, _, _ = fill_placeholders(doc, {}, user)
    tables = [b for b in filled.sections[0].content if getattr(b, "type", None) == "table"]
    assert len(tables) == 1
    assert tables[0].rows == [["1", "x", "y"], ["2", "p", "q"]]


def test_prd_fixture_file_compiles():
    """PRD fixture file compiles without crashing."""
    fixture_path = Path(__file__).parent / "fixtures" / "prd.dsl"
    if fixture_path.exists():
        text = fixture_path.read_text()
        doc = compile_dsl(text, title="PRD Fixture", author="Test")
        assert doc.sections
        assert doc.front_matter.table_of_contents
    else:
        pytest.skip("fixtures/prd.dsl not found")


def test_duplicate_placeholder_keys_reused():
    """Same placeholder key can appear twice; fill uses same value (reused content)."""
    dsl = "# S\n[AI_WRITE:key=same]\n[AI_WRITE:key=same]"
    doc = compile_dsl(dsl, title="Test")
    filled, _, _ = fill_placeholders(doc, {"same": "Reused content"}, {})
    paras = [b for b in filled.sections[0].content if getattr(b, "type", None) == "paragraph"]
    assert len(paras) == 2
    assert all(p.text == "Reused content" for p in paras)


def test_invalid_line_falls_back_to_paragraph():
    """Invalid/unrecognised DSL lines become paragraph content (robustness)."""
    dsl = "# S\n\n[UNKNOWN:foo]\nNormal paragraph text.\n"
    doc = compile_dsl(dsl, title="Test")
    blocks = doc.sections[0].content
    paras = [b for b in blocks if getattr(b, "type", None) == "paragraph"]
    assert len(paras) >= 1
    assert any("Normal paragraph" in p.text or "UNKNOWN" in p.text for p in paras)
