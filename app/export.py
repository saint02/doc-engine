"""
Document Engine V2 - Export Module

Supports:
- PDF export via weasyprint
- DOCX export via python-docx
"""

import re
import uuid
import logging
from pathlib import Path
from typing import Optional

from .config import settings

logger = logging.getLogger("doc_engine.export")


def _ensure_output_dir() -> Path:
    """Ensure output directory exists and return it."""
    out = Path(settings.OUTPUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    return out


# ═══════════════════════════════════════════════════════════════════════
# PDF Export
# ═══════════════════════════════════════════════════════════════════════

def export_pdf(html: str, filename: Optional[str] = None) -> str:
    """
    Export HTML document to PDF using weasyprint.
    Returns the file path of the generated PDF.
    """
    try:
        from weasyprint import HTML
    except ImportError:
        raise RuntimeError(
            "weasyprint is required for PDF export. "
            "Install it: pip install weasyprint"
        )

    out_dir = _ensure_output_dir()
    fname = filename or f"document_{uuid.uuid4().hex[:8]}.pdf"
    if not fname.endswith(".pdf"):
        fname += ".pdf"
    file_path = out_dir / fname

    # Wrap in full HTML document for weasyprint
    full_html = f"""<!DOCTYPE html>
<html><head>
  <meta charset="utf-8">
  <style>
    @page {{
      size: A4;
      margin: 25mm 20mm;
    }}
  </style>
</head><body>
{html}
</body></html>"""

    HTML(string=full_html).write_pdf(str(file_path))
    logger.info("PDF exported to %s", file_path)
    return str(file_path)


# ═══════════════════════════════════════════════════════════════════════
# DOCX Export
# ═══════════════════════════════════════════════════════════════════════

def export_docx(
    html: str,
    document_type: str,
    filename: Optional[str] = None,
) -> str:
    """
    Export HTML document to DOCX using python-docx.
    Converts the HTML structure to DOCX paragraphs and formatting.
    Returns the file path of the generated DOCX.
    """
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError:
        raise RuntimeError(
            "python-docx is required for DOCX export. "
            "Install it: pip install python-docx"
        )

    out_dir = _ensure_output_dir()
    fname = filename or f"document_{uuid.uuid4().hex[:8]}.docx"
    if not fname.endswith(".docx"):
        fname += ".docx"
    file_path = out_dir / fname

    doc = Document()

    # Set default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Calibri"
    font.size = Pt(11)

    # Parse HTML into DOCX elements
    _html_to_docx(doc, html)

    doc.save(str(file_path))
    logger.info("DOCX exported to %s", file_path)
    return str(file_path)


def _html_to_docx(doc, html: str):
    """Convert HTML content to DOCX document elements."""
    from docx.shared import Pt

    # Strip style tags
    clean = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL)
    # Strip div wrappers (keep content)
    clean = re.sub(r"</?div[^>]*>", "\n", clean)

    # Split into meaningful block-level elements
    blocks = re.split(
        r"(<h[1-6][^>]*>.*?</h[1-6]>"
        r"|<p[^>]*>.*?</p>"
        r"|<ul>.*?</ul>"
        r"|<ol>.*?</ol>"
        r"|<table>.*?</table>"
        r"|<blockquote>.*?</blockquote>)",
        clean,
        flags=re.DOTALL,
    )

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        plain = re.sub(r"<[^>]*>", "", block).strip()
        if not plain:
            continue

        # Headings
        h_match = re.match(r"<h([1-6])[^>]*>(.*?)</h\1>", block, re.DOTALL)
        if h_match:
            level = int(h_match.group(1))
            text = re.sub(r"<[^>]*>", "", h_match.group(2)).strip()
            doc.add_heading(text, level=min(level, 4))
            continue

        # List items
        if "<li>" in block:
            items = re.findall(r"<li>(.*?)</li>", block, re.DOTALL)
            is_ordered = block.strip().startswith("<ol")
            for i, item in enumerate(items):
                item_text = re.sub(r"<[^>]*>", "", item).strip()
                if is_ordered:
                    doc.add_paragraph(f"{i + 1}. {item_text}")
                else:
                    doc.add_paragraph(item_text, style="List Bullet")
            continue

        # Table
        if "<table" in block:
            _add_table_to_docx(doc, block)
            continue

        # Blockquote
        if "<blockquote" in block:
            p = doc.add_paragraph(plain)
            p.paragraph_format.left_indent = Pt(36)
            for run in p.runs:
                run.italic = True
            continue

        # Regular paragraph
        if plain:
            p = doc.add_paragraph()
            _add_formatted_text(p, block)


def _add_formatted_text(paragraph, html: str):
    """Add text with inline formatting (bold, italic) to a paragraph."""
    from docx.shared import Pt

    # Remove outer tags
    text = re.sub(r"^<[^>]+>|</[^>]+>$", "", html.strip())

    # Split on inline formatting tags
    parts = re.split(
        r"(<strong>.*?</strong>|<em>.*?</em>|<b>.*?</b>|<i>.*?</i>)",
        text,
        flags=re.DOTALL,
    )

    for part in parts:
        if not part:
            continue

        plain = re.sub(r"<[^>]*>", "", part).strip()
        if not plain:
            continue

        run = paragraph.add_run(plain)
        run.font.size = Pt(11)

        if "<strong>" in part or "<b>" in part:
            run.bold = True
        if "<em>" in part or "<i>" in part:
            run.italic = True


def _add_table_to_docx(doc, html: str):
    """Parse HTML table and add to DOCX."""
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.DOTALL)
    if not rows:
        return

    first_cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", rows[0], re.DOTALL)
    num_cols = len(first_cells)
    if num_cols == 0:
        return

    table = doc.add_table(rows=0, cols=num_cols)
    table.style = "Light Grid"

    for row_html in rows:
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row_html, re.DOTALL)
        row = table.add_row()
        for i, cell_html in enumerate(cells):
            if i < num_cols:
                cell_text = re.sub(r"<[^>]*>", "", cell_html).strip()
                row.cells[i].text = cell_text
