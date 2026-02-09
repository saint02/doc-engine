"""
Document Validator: Validates DocumentV2 for correctness.

Returns:
- errors: Critical issues (e.g. malformed structure)
- warnings: Non-fatal issues (e.g. unresolved placeholders)
- stats: sections, blocks, placeholders_remaining
"""

from typing import List, Dict, Any

from .schemas_v2 import DocumentV2, DocumentSection, Appendix, PlaceholderContent


def _count_placeholders_in_blocks(blocks: List[Any]) -> int:
    count = 0
    for b in blocks:
        if getattr(b, "type", None) == "placeholder":
            count += 1
    return count


def validate_document_v2(document: DocumentV2) -> Dict[str, Any]:
    """
    Validate DocumentV2. Returns:
    {
        "errors": [...],
        "warnings": [...],
        "stats": {
            "sections": int,
            "appendices": int,
            "blocks": int,
            "placeholders_remaining": int,
        }
    }
    """
    errors: List[str] = []
    warnings: List[str] = []
    total_blocks = 0
    placeholders_remaining = 0

    if not document.sections:
        warnings.append("Document has no sections")

    for sec in document.sections:
        total_blocks += len(sec.content)
        placeholders_remaining += _count_placeholders_in_blocks(sec.content)

    for app in document.appendices:
        total_blocks += len(app.content)
        placeholders_remaining += _count_placeholders_in_blocks(app.content)

    if placeholders_remaining > 0:
        warnings.append(
            f"Document has {placeholders_remaining} unresolved placeholder(s)"
        )

    if not document.front_matter.cover_page:
        errors.append("front_matter.cover_page is required")

    stats = {
        "sections": len(document.sections),
        "appendices": len(document.appendices),
        "blocks": total_blocks,
        "placeholders_remaining": placeholders_remaining,
    }

    return {
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }
