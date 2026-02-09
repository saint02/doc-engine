"""
DSL Compiler: Text DSL -> DocumentV2

Grammar (minimum viable):
- # / ## / ### -> DocumentSection
- [TOC] -> table_of_contents
- [PAGE_BREAK] -> PageBreakContent
- > [CALLOUT:VARIANT] text -> CalloutContent (DECISION|RISK|ASSUMPTION|NOTE|INFO)
- [AI_WRITE:key=... max_words=... guidance="..."] -> PlaceholderContent(AI_WRITE)
- [AI_ADAPT:key=... guidance="..."] -> PlaceholderContent(AI_ADAPT)
- [USER_INPUT:key=... guidance="..."] -> PlaceholderContent(USER_INPUT)
- [TABLE:CLASS:key=... columns="A|B|C" rows_hint="x;y;z"] CLASS in AI_WRITE|AI_ADAPT|USER_INPUT
- [BULLETS:CLASS:key=... min=... max=...] -> PlaceholderContent (format=bullets)
- Plain text -> ParagraphContent

Invalid lines fall back to paragraph (robustness).
All ids are URL-safe.
"""

import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

from .schemas_v2 import (
    DocumentV2,
    DocumentMetadata,
    FrontMatter,
    CoverPage,
    DocumentSection,
    ParagraphContent,
    TableContent,
    CalloutContent,
    PageBreakContent,
    PlaceholderContent,
    BulletListContent,
    ListItem,
    Appendix,
    Footer,
)

# CALLOUT style map
CALLOUT_STYLE_MAP = {
    "DECISION": "info",
    "RISK": "danger",
    "ASSUMPTION": "warning",
    "NOTE": "note",
    "INFO": "info",
}


def _url_safe_id(s: str) -> str:
    """Stable, URL-safe id from title."""
    return re.sub(r"[^\w\-]", "-", s.lower()).strip("-") or "section"


def _parse_heading_level(line: str) -> Optional[Tuple[int, str]]:
    m = re.match(r'^(#{1,6})\s+(.+)$', line.strip())
    if not m:
        return None
    return (len(m.group(1)), m.group(2).strip())


def _parse_toc(line: str) -> bool:
    return line.strip() == "[TOC]"


def _parse_page_break(line: str) -> bool:
    return line.strip() == "[PAGE_BREAK]"


def _parse_callout_line(line: str) -> Optional[CalloutContent]:
    """> [CALLOUT:VARIANT] text or [CALLOUT:STYLE|title|text]"""
    stripped = line.strip()
    # > [CALLOUT:VARIANT] text
    m = re.match(r'^>\s*\[CALLOUT:(\w+)\]\s*(.*)$', stripped)
    if m:
        style_key = m.group(1).upper()
        text = m.group(2).strip()
        style = CALLOUT_STYLE_MAP.get(style_key, "info")
        return CalloutContent(style=style, title=style_key.capitalize(), text=text or style_key, icon=True)
    # [CALLOUT:STYLE|title|text]
    m = re.match(r'^\s*\[CALLOUT:(\w+)\|([^\]]+)\]\s*$', stripped)
    if m:
        style_key = m.group(1).upper()
        rest = m.group(2)
        style = CALLOUT_STYLE_MAP.get(style_key, "info")
        parts = rest.split("|", 1)
        title = parts[0].strip() if len(parts) == 2 else style_key.capitalize()
        text = parts[1].strip() if len(parts) == 2 else rest.strip()
        return CalloutContent(style=style, title=title, text=text, icon=True)
    return None


def _parse_placeholder_line(line: str) -> Optional[Tuple[str, str]]:
    """[AI_WRITE:key=x], [AI_ADAPT:key=y], [USER_INPUT:key=z]. Optional max_words=, guidance="". Returns (type, key)."""
    m = re.match(r'^\s*\[(AI_WRITE|AI_ADAPT|USER_INPUT):key=(\w+)(?:\s+[^\]]*)?\]\s*$', line)
    if m:
        return (m.group(1), m.group(2))
    return None


def _parse_table_line(line: str) -> Optional[Tuple[str, str, List[str]]]:
    """[TABLE:CLASS:key=x columns="A|B|C" rows_hint="..."] -> (class, key, columns)."""
    m = re.match(
        r'^\s*\[TABLE:(AI_WRITE|AI_ADAPT|USER_INPUT):key=(\w+)\s+columns="([^"]+)"(?:\s+rows_hint="[^"]*")?\]\s*$',
        line,
    )
    if m:
        cls, key, cols_str = m.group(1), m.group(2), m.group(3)
        cols = [c.strip() for c in cols_str.split("|")]
        return (cls, key, cols)
    # Legacy: [TABLE:USER_INPUT:key=x columns="A|B|C"]
    m = re.match(r'^\s*\[TABLE:USER_INPUT:key=(\w+)\s+columns="([^"]+)"\]\s*$', line)
    if m:
        return ("USER_INPUT", m.group(1), [c.strip() for c in m.group(2).split("|")])
    return None


def _parse_bullets_line(line: str) -> Optional[Tuple[str, str]]:
    """[BULLETS:CLASS:key=... min=... max=...] -> (class, key). Minimal parsing."""
    m = re.match(r'^\s*\[BULLETS:(AI_WRITE|AI_ADAPT|USER_INPUT):key=(\w+)(?:\s+[^\]]*)?\]\s*$', line)
    if m:
        return (m.group(1), m.group(2))
    return None


def compile_dsl(
    dsl_text: str,
    title: str = "Document",
    author: str = "Author",
    organization: str = "",
    subtitle: str = "",
) -> DocumentV2:
    """
    Compile DSL text to DocumentV2.
    O(n) in lines. All section ids are stable and URL-safe.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    today_display = datetime.now().strftime("%B %d, %Y")

    table_of_contents = False
    sections: List[DocumentSection] = []
    current_section_content: List[Any] = []
    current_heading = "H1"
    current_title = ""
    current_id: Optional[str] = None
    current_number: Optional[str] = None
    section_counter = 0
    h1_counter = 0

    lines = dsl_text.splitlines()

    def flush_section():
        nonlocal current_section_content, current_heading, current_title, current_id, current_number, section_counter, h1_counter
        if current_title or current_section_content:
            section_counter += 1
            if current_heading == "H1":
                h1_counter += 1
                current_number = str(h1_counter)
            safe_id = _url_safe_id(current_title) if current_title else f"section-{section_counter}"
            section_id = current_id or safe_id
            sections.append(
                DocumentSection(
                    id=section_id,
                    heading=current_heading,
                    title=current_title or f"Section {section_counter}",
                    number=current_number,
                    start_on_new_page=(current_heading == "H1" and section_counter > 1),
                    content=current_section_content.copy(),
                )
            )
        current_section_content = []
        current_title = ""
        current_id = None
        current_number = None

    for raw_line in lines:
        line = raw_line.rstrip()

        if _parse_toc(line):
            table_of_contents = True
            continue

        if _parse_page_break(line):
            current_section_content.append(PageBreakContent(type="page_break", style="normal"))
            continue

        h = _parse_heading_level(line)
        if h is not None:
            level, title = h
            flush_section()
            current_heading = f"H{min(level, 6)}"
            current_title = title
            current_id = _url_safe_id(title)
            continue

        callout = _parse_callout_line(line)
        if callout is not None:
            current_section_content.append(callout)
            continue

        ph = _parse_placeholder_line(line)
        if ph is not None:
            ptype, key = ph
            current_section_content.append(
                PlaceholderContent(
                    type="placeholder",
                    placeholder_type=ptype,
                    key=key,
                    format="paragraph",
                )
            )
            continue

        table_parsed = _parse_table_line(line)
        if table_parsed is not None:
            _cls, key, columns = table_parsed
            current_section_content.append(
                TableContent(
                    type="table",
                    columns=columns,
                    rows=[],
                    id=f"table-{key}",
                )
            )
            continue

        bullets_parsed = _parse_bullets_line(line)
        if bullets_parsed is not None:
            ptype, key = bullets_parsed
            current_section_content.append(
                PlaceholderContent(
                    type="placeholder",
                    placeholder_type=ptype,
                    key=key,
                    format="bullets",
                )
            )
            continue

        if line.strip():
            current_section_content.append(
                ParagraphContent(type="paragraph", text=line.strip(), alignment="left", indent=False)
            )

    flush_section()

    if not sections:
        sections = [
            DocumentSection(
                id="section-1",
                heading="H1",
                title="Content",
                number="1",
                start_on_new_page=False,
                content=[],
            )
        ]

    return DocumentV2(
        metadata=DocumentMetadata(
            title=title,
            author=author,
            organization=organization,
            version="1.0",
            status="Draft",
            created_date=today,
            last_updated=today,
            tags=[],
            category="General",
        ),
        front_matter=FrontMatter(
            cover_page=CoverPage(
                title=title,
                subtitle=subtitle,
                author=author,
                organization=organization,
                date=today_display,
            ),
            document_control=None,
            table_of_contents=table_of_contents,
            list_of_figures=False,
            list_of_tables=False,
            executive_summary=None,
        ),
        sections=sections,
        appendices=[],
        footer=Footer(
            page_numbers=True,
            page_number_position="bottom-right",
            confidentiality="",
            footer_text="",
            show_date=False,
        ),
        styling=None,
    )
