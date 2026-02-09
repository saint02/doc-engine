"""
Placeholder Filler: Merges AI_WRITE, AI_ADAPT, and USER_INPUT into DocumentV2.

- AI_WRITE / AI_ADAPT key -> from ai_outputs: ParagraphContent or BulletListContent
- USER_INPUT key -> from user_inputs: ParagraphContent, BulletListContent, or TableContent rows
- format="bullets": value as list of strings -> BulletListContent
- Missing AI key: fallback "Content unavailable — regenerate this section." + warning
- Missing USER_INPUT key: fallback "[TBD]" + warning
- Tables with id "table-{key}": rows from user_input[key] (List[List[str]])
- All content is html.escape'd to prevent XSS
"""

import html
from typing import Dict, Any, List

from .schemas_v2 import (
    DocumentV2,
    DocumentSection,
    Appendix,
    ParagraphContent,
    TableContent,
    BulletListContent,
    ListItem,
    PlaceholderContent,
)

# Fallback text when keys are missing
AI_WRITE_FALLBACK = "Content unavailable — regenerate this section."
USER_INPUT_FALLBACK = "[TBD]"


def _escape_text(text: str) -> str:
    return html.escape(str(text))


def _to_content_block(pc: PlaceholderContent, value: Any, fallback: str):
    """Convert filled value to ParagraphContent or BulletListContent."""
    fmt = getattr(pc, "format", "paragraph") or "paragraph"
    if fmt == "bullets" and isinstance(value, list):
        items = [ListItem(text=_escape_text(str(x)), sub_items=[]) for x in value]
        return BulletListContent(type="bullet_list", items=items, style="disc")
    if value is None or (isinstance(value, str) and not value.strip()):
        return ParagraphContent(type="paragraph", text=fallback, alignment="left", indent=False)
    text = value if isinstance(value, str) else str(value)
    return ParagraphContent(type="paragraph", text=_escape_text(text), alignment="left", indent=False)


def _fill_blocks(
    blocks: List[Any],
    ai_outputs: Dict[str, str],
    user_inputs: Dict[str, Any],
    errors: List[str],
    warnings: List[str],
) -> List[Any]:
    """Fill placeholders in blocks. Returns new list (immutable-style)."""
    result: List[Any] = []

    for block in blocks:
        if getattr(block, "type", None) == "placeholder":
            pc = block
            key = pc.key
            ptype = getattr(pc, "placeholder_type", "USER_INPUT")
            if ptype in ("AI_WRITE", "AI_ADAPT"):
                if key in ai_outputs and ai_outputs[key] is not None:
                    val = ai_outputs[key]
                    result.append(_to_content_block(pc, val, AI_WRITE_FALLBACK))
                else:
                    warnings.append(f"Missing {ptype} key: {key}")
                    result.append(_to_content_block(pc, None, AI_WRITE_FALLBACK))
            else:
                if key in user_inputs:
                    result.append(_to_content_block(pc, user_inputs[key], USER_INPUT_FALLBACK))
                else:
                    warnings.append(f"Missing USER_INPUT key: {key}")
                    result.append(_to_content_block(pc, None, USER_INPUT_FALLBACK))
        elif getattr(block, "type", None) == "table":
            tc = block
            if tc.id and tc.id.startswith("table-") and not tc.rows:
                key = tc.id[len("table-"):]
                if key in user_inputs:
                    rows_val = user_inputs[key]
                    if isinstance(rows_val, list):
                        rows = []
                        for r in rows_val:
                            if isinstance(r, list):
                                rows.append([_escape_text(str(c)) for c in r])
                            else:
                                rows.append([_escape_text(str(r))])
                        result.append(
                            TableContent(
                                type="table",
                                title=tc.title or "",
                                id=tc.id,
                                columns=tc.columns,
                                rows=rows,
                                header_style=tc.header_style,
                                striped=tc.striped,
                            )
                        )
                    else:
                        result.append(tc)
                else:
                    warnings.append(f"Missing USER_INPUT key for table rows: {key}")
                    result.append(tc)
            else:
                result.append(tc)
        else:
            result.append(block)

    return result


def fill_placeholders(
    document: DocumentV2,
    ai_outputs: Dict[str, str],
    user_inputs: Dict[str, Any],
) -> tuple[DocumentV2, List[str], List[str]]:
    """
    Fill AI_WRITE and USER_INPUT placeholders in document.
    Returns (filled_document, errors, warnings).
    O(n) in blocks.
    """
    errors: List[str] = []
    warnings: List[str] = []

    new_sections: List[DocumentSection] = []
    for sec in document.sections:
        new_content = _fill_blocks(
            sec.content, ai_outputs, user_inputs, errors, warnings
        )
        new_sections.append(
            DocumentSection(
                id=sec.id,
                heading=sec.heading,
                title=sec.title,
                number=sec.number,
                start_on_new_page=sec.start_on_new_page,
                content=new_content,
            )
        )

    new_appendices: List[Appendix] = []
    for app in document.appendices:
        new_content = _fill_blocks(
            app.content, ai_outputs, user_inputs, errors, warnings
        )
        new_appendices.append(
            Appendix(
                id=app.id,
                letter=app.letter,
                title=app.title,
                start_on_new_page=app.start_on_new_page,
                content=new_content,
            )
        )

    filled = DocumentV2(
        metadata=document.metadata,
        front_matter=document.front_matter,
        sections=new_sections,
        appendices=new_appendices,
        footer=document.footer,
        styling=document.styling,
    )

    return filled, errors, warnings
