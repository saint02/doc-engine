"""
Document Builder V2 - Enhanced HTML Generation

Converts DocumentV2 schema to professional HTML with:
- Cover page, TOC, document control
- 12 content types (paragraphs, lists, tables, figures, callouts, code, quotes, etc.)
- Page breaks and styling
- Auto-generated table of contents, list of figures, list of tables
"""

from typing import List, Dict, Any, Tuple
from .schemas_v2 import (
    DocumentV2,
    DocumentSection,
    Appendix,
    ListItem,
    ParagraphContent,
    PlaceholderContent,
    BulletListContent,
    NumberedListContent,
    TableContent,
    FigureContent,
    CalloutContent,
    CodeBlockContent,
    QuoteContent,
    HorizontalRuleContent,
    PageBreakContent,
    ReferenceContent,
    SpacerContent,
)
import html
import re

# ═══════════════════════════════════════════════════════════════════════
# Content Type Renderers
# ═══════════════════════════════════════════════════════════════════════

def _render_paragraph(content: ParagraphContent) -> str:
    """Render paragraph with alignment and indent."""
    style_parts = []
    if content.alignment != "left":
        style_parts.append(f"text-align: {content.alignment}")
    if content.indent:
        style_parts.append("text-indent: 2em")
    
    style = f' style="{"; ".join(style_parts)}"' if style_parts else ""
    text = html.escape(content.text)
    return f'<p{style}>{text}</p>'

def _render_list_items(items: List[ListItem], ordered: bool = False, level: int = 0) -> str:
    """Render list items with nested sub-items."""
    tag = "ol" if ordered else "ul"
    html_parts = [f'<{tag}>']
    
    for item in items:
        text = html.escape(item.text)
        html_parts.append(f'<li>{text}')
        
        # Render sub-items recursively
        if item.sub_items:
            html_parts.append(_render_list_items(item.sub_items, ordered, level + 1))
        
        html_parts.append('</li>')
    
    html_parts.append(f'</{tag}>')
    return '\n'.join(html_parts)

def _render_bullet_list(content: BulletListContent) -> str:
    """Render bullet list with style."""
    style = f' style="list-style-type: {content.style}"' if content.style != "disc" else ""
    items_html = _render_list_items(content.items, ordered=False)
    # Wrap with style if needed
    if style:
        return f'<div{style}>{items_html}</div>'
    return items_html

def _render_numbered_list(content: NumberedListContent) -> str:
    """Render numbered list with style and start number."""
    attrs = []
    if content.start_number != 1:
        attrs.append(f'start="{content.start_number}"')
    
    # Map style to CSS
    style_map = {"decimal": "decimal", "roman": "lower-roman", "alpha": "lower-alpha"}
    list_style = style_map.get(content.style, "decimal")
    attrs.append(f'style="list-style-type: {list_style}"')
    
    attr_str = " " + " ".join(attrs) if attrs else ""
    
    # Modify the rendering to include attributes
    html_parts = [f'<ol{attr_str}>']
    for item in content.items:
        text = html.escape(item.text)
        html_parts.append(f'<li>{text}')
        if item.sub_items:
            html_parts.append(_render_list_items(item.sub_items, ordered=True))
        html_parts.append('</li>')
    html_parts.append('</ol>')
    
    return '\n'.join(html_parts)

def _render_table(content: TableContent) -> str:
    """Render table with caption below table, left-aligned."""
    parts = ['<div class="table-wrapper">']
    
    # Table classes (caption rendered after table)
    classes = ["document-table"]
    if content.striped:
        classes.append("table-striped")
    if content.header_style:
        classes.append(f"table-header-{content.header_style}")
    
    table_id = f' id="{content.id}"' if content.id else ""
    parts.append(f'<table class="{" ".join(classes)}"{table_id}>')
    
    # Column group (for widths)
    if content.column_widths:
        parts.append('<colgroup>')
        for width in content.column_widths:
            parts.append(f'<col style="width: {width}">')
        parts.append('</colgroup>')
    
    # Header
    parts.append('<thead><tr>')
    for col in content.columns:
        parts.append(f'<th>{html.escape(col)}</th>')
    parts.append('</tr></thead>')
    
    # Body
    parts.append('<tbody>')
    for row in content.rows:
        parts.append('<tr>')
        for cell in row:
            parts.append(f'<td>{html.escape(cell)}</td>')
        parts.append('</tr>')
    parts.append('</tbody>')
    
    parts.append('</table>')
    if content.title:
        parts.append(f'<p class="table-caption">{html.escape(content.title)}</p>')
    parts.append('</div>')
    return '\n'.join(parts)

def _render_figure(content: FigureContent) -> str:
    """Render figure/image with caption."""
    parts = []
    fig_id = f' id="{content.id}"' if content.id else ""
    parts.append(f'<figure class="document-figure"{fig_id} style="text-align: {content.alignment}">')
    
    if content.src:
        parts.append(f'<img src="{content.src}" alt="{html.escape(content.alt or content.description)}" style="width: {content.width}; max-width: 100%;">')
    else:
        # Placeholder
        parts.append(f'<div class="figure-placeholder" style="width: {content.width}; margin: 0 auto; padding: 60px 20px; background: #f5f5f5; border: 2px dashed #ccc; text-align: center;">')
        parts.append(f'<p style="color: #999; margin: 0;">{html.escape(content.description)}</p>')
        parts.append('</div>')
    
    if content.caption:
        parts.append(f'<figcaption>{html.escape(content.caption)}</figcaption>')
    
    parts.append('</figure>')
    return '\n'.join(parts)

def _render_callout(content: CalloutContent) -> str:
    """Render callout/alert box."""
    icon_map = {
        "info": "ℹ️",
        "success": "✅",
        "warning": "⚠️",
        "danger": "🚨",
        "note": "📝"
    }
    
    icon = icon_map.get(content.style, "ℹ️") if content.icon else ""
    title_html = f'<strong>{icon} {html.escape(content.title)}</strong><br>' if content.title else (f'{icon} ' if icon else '')
    
    return f'<div class="callout callout-{content.style}">{title_html}{html.escape(content.text)}</div>'

def _render_code_block(content: CodeBlockContent) -> str:
    """Render code block with syntax highlighting placeholder."""
    title_html = f'<div class="code-title">{html.escape(content.title)}</div>' if content.title else ""
    line_numbers_class = " line-numbers" if content.line_numbers else ""
    
    return f'''<div class="code-block{line_numbers_class}">
    {title_html}
    <pre><code class="language-{content.language}">{html.escape(content.code)}</code></pre>
</div>'''

def _render_quote(content: QuoteContent) -> str:
    """Render block quote."""
    attribution = f'<cite>— {html.escape(content.attribution)}</cite>' if content.attribution else ""
    return f'<blockquote class="quote-{content.style}">{html.escape(content.text)}{attribution}</blockquote>'

def _render_horizontal_rule(content: HorizontalRuleContent) -> str:
    """Render horizontal rule."""
    return f'<hr class="hr-{content.style}">'

def _render_page_break(content: PageBreakContent) -> str:
    """Render page break."""
    return f'</div><div class="document-page page-break-{content.style}">'

def _render_reference(content: ReferenceContent) -> str:
    """Render cross-reference."""
    link_text = content.text or f"See {content.ref_type.title()} {content.ref_id}"
    return f'<a href="#{content.ref_id}" class="document-reference">{html.escape(link_text)}</a>'

def _render_spacer(content: SpacerContent) -> str:
    """Render vertical spacer."""
    return f'<div style="height: {content.height}"></div>'

# ═══════════════════════════════════════════════════════════════════════
# Content Block Router
# ═══════════════════════════════════════════════════════════════════════

def _render_content_block(block: Any) -> str:
    """Route content block to appropriate renderer."""
    if block.type == "paragraph":
        return _render_paragraph(block)
    elif block.type == "bullet_list":
        return _render_bullet_list(block)
    elif block.type == "numbered_list":
        return _render_numbered_list(block)
    elif block.type == "table":
        return _render_table(block)
    elif block.type == "figure":
        return _render_figure(block)
    elif block.type == "callout":
        return _render_callout(block)
    elif block.type == "code_block":
        return _render_code_block(block)
    elif block.type == "quote":
        return _render_quote(block)
    elif block.type == "horizontal_rule":
        return _render_horizontal_rule(block)
    elif block.type == "page_break":
        return _render_page_break(block)
    elif block.type == "reference":
        return _render_reference(block)
    elif block.type == "spacer":
        return _render_spacer(block)
    elif block.type == "placeholder":
        fallback = (
            "Content unavailable — regenerate this section."
            if block.placeholder_type in ("AI_WRITE", "AI_ADAPT")
            else "[TBD]"
        )
        return f'<p class="placeholder-fallback">{html.escape(fallback)}</p>'
    else:
        return f'<p>[Unsupported content type: {block.type}]</p>'

# ═══════════════════════════════════════════════════════════════════════
# Section & Structure Renderers
# ═══════════════════════════════════════════════════════════════════════

def _render_cover_page(document: DocumentV2) -> str:
    """Render professional cover page."""
    cover = document.front_matter.cover_page
    logo = f'<img src="{cover.logo_url}" alt="Logo" style="max-width: 200px; margin-bottom: 32px;">' if cover.logo_url else ""
    subtitle = f'<p class="cover-subtitle">{html.escape(cover.subtitle)}</p>' if cover.subtitle else ""
    org = f'<p><strong>{html.escape(cover.organization)}</strong></p>' if cover.organization else ""
    
    return f'''<div class="document-page document-cover" data-page="Cover">
    <div class="cover-content">
        {logo}
        <h1 class="cover-title">{html.escape(cover.title)}</h1>
        {subtitle}
        <div class="cover-meta">
            <p><strong>Author:</strong> {html.escape(cover.author)}</p>
            {org}
            <p><strong>Date:</strong> {html.escape(cover.date)}</p>
        </div>
    </div>
</div>'''

def _render_document_control(control: Any) -> str:
    """Render version history and approvals."""
    parts = ['<div class="document-page" data-page="Document Control">']
    parts.append('<h1>Document Control</h1>')
    
    # Version History
    if control.version_history:
        parts.append('<h2>Version History</h2>')
        parts.append('<table class="document-table">')
        parts.append('<thead><tr><th>Version</th><th>Date</th><th>Author</th><th>Changes</th></tr></thead>')
        parts.append('<tbody>')
        for entry in control.version_history:
            author = html.escape(entry.author) if entry.author else ""
            parts.append(f'<tr><td>{html.escape(entry.version)}</td><td>{html.escape(entry.date)}</td><td>{author}</td><td>{html.escape(entry.changes)}</td></tr>')
        parts.append('</tbody></table>')
    
    # Approvals
    if control.approvals:
        parts.append('<h2>Approvals</h2>')
        parts.append('<table class="document-table">')
        parts.append('<thead><tr><th>Name</th><th>Role</th><th>Date</th><th>Status</th><th>Comments</th></tr></thead>')
        parts.append('<tbody>')
        for approval in control.approvals:
            comments = html.escape(approval.comments) if approval.comments else ""
            parts.append(f'<tr><td>{html.escape(approval.name)}</td><td>{html.escape(approval.role)}</td><td>{html.escape(approval.date)}</td><td><span class="status-{approval.status.lower()}">{approval.status}</span></td><td>{comments}</td></tr>')
        parts.append('</tbody></table>')
    
    parts.append('</div>')
    return '\n'.join(parts)

def _render_toc(document: DocumentV2) -> str:
    """Render table of contents with nested indentation by heading level."""
    parts = ['<div class="document-page" data-page="Table of Contents">']
    parts.append('<h1>Table of Contents</h1>')
    parts.append('<ul class="toc-list">')

    prev_level = 0
    for section in document.sections:
        level = int(section.heading[1])
        number = f"{section.number} " if section.number else ""
        section_id = section.id or f"section-{section.title.lower().replace(' ', '-')}"
        link = f'<a href="#{section_id}">{number}{html.escape(section.title)}</a>'

        # Close ULs when going to same or shallower level
        while prev_level > level and prev_level > 0:
            parts.append('</ul>')
            prev_level -= 1

        # Open new UL when going deeper
        if level > prev_level and level > 1:
            parts.append('<ul class="toc-sublist">')

        parts.append(f'<li class="toc-level-{level}">{link}</li>')
        prev_level = level

    # Close remaining ULs
    while prev_level > 1:
        parts.append('</ul>')
        prev_level -= 1

    if document.appendices:
        parts.append('<li class="toc-appendices">Appendices</li>')
        parts.append('<ul class="toc-sublist">')
        for appendix in document.appendices:
            appendix_id = appendix.id or f"appendix-{appendix.letter}"
            parts.append(f'<li class="toc-appendix"><a href="#{appendix_id}">Appendix {appendix.letter}: {html.escape(appendix.title)}</a></li>')
        parts.append('</ul>')

    parts.append('</ul>')
    parts.append('</div>')
    return '\n'.join(parts)

def _render_section(section: DocumentSection, document: DocumentV2, is_first_main_section: bool) -> str:
    """Render document section."""
    parts = []
    # Page break: section requests it, or layout_rules enforce H1 new-page (except first)
    layout = document.layout_rules if document.layout_rules else None
    start_h1_new_page = layout.start_h1_on_new_page if layout else True
    force_new_page = (
        section.start_on_new_page
        or (not is_first_main_section and section.heading == "H1" and start_h1_new_page)
    )
    if force_new_page:
        parts.append('</div><div class="document-page">')
    
    # Section heading with ID
    section_id = section.id or f"section-{section.title.lower().replace(' ', '-')}"
    heading_tag = section.heading.lower()
    number = f"{section.number} " if section.number else ""
    parts.append(f'<{heading_tag} id="{section_id}">{number}{html.escape(section.title)}</{heading_tag}>')
    
    # Content blocks
    for block in section.content:
        parts.append(_render_content_block(block))
    
    return '\n'.join(parts)

def _render_appendix(appendix: Appendix) -> str:
    """Render appendix."""
    parts = []
    
    if appendix.start_on_new_page:
        parts.append('</div><div class="document-page">')
    
    appendix_id = appendix.id or f"appendix-{appendix.letter}"
    parts.append(f'<h1 id="{appendix_id}">Appendix {appendix.letter}: {html.escape(appendix.title)}</h1>')
    
    for block in appendix.content:
        parts.append(_render_content_block(block))
    
    return '\n'.join(parts)

# ═══════════════════════════════════════════════════════════════════════
# Main Builder
# ═══════════════════════════════════════════════════════════════════════

def build_document_html_v2(document: DocumentV2) -> str:
    """
    Build complete HTML document from DocumentV2 schema.
    
    Returns HTML with embedded styles and structure.
    """
    parts = []
    
    # Styling
    styling = document.styling
    if styling:
        primary = styling.primary_color if hasattr(styling, 'primary_color') else styling.get('primary_color', "#1a365d")
        accent = styling.accent_color if hasattr(styling, 'accent_color') else styling.get('accent_color', "#2b6cb0")
        font = styling.font_family if hasattr(styling, 'font_family') else styling.get('font_family', "Arial, sans-serif")
    else:
        primary = "#1a365d"
        accent = "#2b6cb0"
        # system-ui: native OS font; fallback to clean sans-serif
        font = "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
    
    # CSS Styles
    parts.append(_generate_styles(primary, accent, font))
    
    # Cover Page
    parts.append(_render_cover_page(document))
    
    # Document Control
    if document.front_matter.document_control:
        parts.append(_render_document_control(document.front_matter.document_control))
    
    # Executive Summary
    if document.front_matter.executive_summary:
        parts.append('<div class="document-page" data-page="Executive Summary">')
        parts.append('<h1>Executive Summary</h1>')
        parts.append(f'<p>{html.escape(document.front_matter.executive_summary)}</p>')
        parts.append('</div>')
    
    # Table of Contents
    if document.front_matter.table_of_contents:
        parts.append(_render_toc(document))
    
    # Start first content page
    parts.append('<div class="document-page" data-page="1">')
    
    # Main Sections
    for i, section in enumerate(document.sections):
        is_first = i == 0
        parts.append(_render_section(section, document, is_first))
    
    # Appendices
    for appendix in document.appendices:
        parts.append(_render_appendix(appendix))
    
    # Close last page
    parts.append('</div>')
    
    return '\n'.join(parts)

def _generate_styles(primary: str, accent: str, font: str) -> str:
    """Generate CSS styles for professional consultant-grade documents."""
    # Spacing scale: 8px base (s1=8, s2=16, s3=24, s4=32)
    s1, s2, s3, s4 = '8px', '16px', '24px', '32px'
    return f'''<style>
/* Base typography - system-ui for clean, distinctive look */
.document-page {{
    font-family: {font};
    font-size: 11pt;
    line-height: 1.6;
    color: #333;
}}

/* Heading hierarchy - 8px spacing scale */
.document-page h1 {{
    font-size: 22pt;
    color: {primary};
    margin: {s4} 0 {s2} 0;
    padding-bottom: {s1};
    border-bottom: 2px solid {primary};
    page-break-after: avoid;
}}

.document-page h2 {{
    font-size: 16pt;
    color: {primary};
    margin: {s3} 0 {s2} 0;
    page-break-after: avoid;
}}

.document-page h3 {{
    font-size: 13pt;
    color: #444;
    margin: {s3} 0 {s2} 0;
    page-break-after: avoid;
}}

.document-page h4 {{
    font-size: 12pt;
    color: #555;
    margin: {s2} 0 {s1} 0;
    page-break-after: avoid;
}}

.document-page p {{
    margin: 0 0 {s2} 0;
    line-height: 1.55;
    max-width: 65ch;
}}

/* Block spacing - consistent scale */
.document-page > * + * {{
    margin-top: {s1};
}}

/* Avoid page breaks mid-block (PDF printing) */
.document-table, .document-figure, .callout, .code-block, .table-wrapper {{
    break-inside: avoid;
    page-break-inside: avoid;
}}

/* Cover Page - writer name, date, org at bottom right */
.document-cover {{
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    position: relative;
    min-height: 70vh;
}}

.cover-content {{
    max-width: 600px;
}}

.cover-title {{
    font-size: 36pt;
    color: {primary};
    margin: {s3} 0;
}}

.cover-subtitle {{
    font-size: 18pt;
    color: {accent};
    margin: {s2} 0;
}}

.cover-meta {{
    position: absolute;
    bottom: 32px;
    right: 48px;
    text-align: right;
    font-size: 12pt;
    line-height: 1.6;
}}

/* Tables - responsive: auto layout, horizontal scroll for wide tables */
.table-wrapper {{
    max-width: 100%;
    overflow-x: auto;
    margin: {s2} 0;
}}

.document-table {{
    width: 100%;
    min-width: 300px;
    border-collapse: collapse;
    table-layout: auto;
}}

.document-table th,
.document-table td {{
    border: 1px solid #ddd;
    padding: 10px;
    text-align: left;
    vertical-align: top;
    word-wrap: break-word;
    overflow-wrap: break-word;
    white-space: normal;
}}

.document-table thead th {{
    background: {primary};
    color: white;
    font-weight: 600;
}}

.table-striped tbody tr:nth-child(even) {{
    background: #f9f9f9;
}}

.table-title {{
    color: {primary};
    margin: {s3} 0 {s1} 0;
}}

.table-caption {{
    margin-top: 8px;
    text-align: left;
    font-size: 13px;
    color: #374151;
}}

/* Figures */
.document-figure {{
    margin: {s3} 0;
}}

.document-figure figcaption {{
    margin-top: {s1};
    font-style: italic;
    color: #666;
    text-align: center;
}}

/* Callouts - clear styling with spacing */
.callout {{
    padding: {s2} 20px;
    margin: {s2} 0;
    border-left: 4px solid;
    border-radius: 4px;
    line-height: 1.5;
}}

.callout-info {{
    background: #e3f2fd;
    border-color: #2196f3;
}}

.callout-success {{
    background: #e8f5e9;
    border-color: #4caf50;
}}

.callout-warning {{
    background: #fff3e0;
    border-color: #ff9800;
}}

.callout-danger {{
    background: #ffebee;
    border-color: #f44336;
}}

.callout-note {{
    background: #f5f5f5;
    border-color: #9e9e9e;
}}

/* Code Blocks */
.code-block {{
    margin: {s2} 0;
    background: #f5f5f5;
    border: 1px solid #ddd;
    border-radius: 4px;
    overflow-x: auto;
}}

.code-title {{
    padding: 8px 12px;
    background: #e0e0e0;
    font-weight: 600;
    font-size: 12px;
}}

.code-block pre {{
    margin: 0;
    padding: 12px;
}}

.code-block code {{
    font-family: 'Courier New', monospace;
    font-size: 13px;
}}

/* Quotes */
blockquote {{
    margin: {s3} 0;
    padding: {s2} {s3};
    border-left: 4px solid {accent};
    background: #f9f9f9;
    font-style: italic;
}}

blockquote cite {{
    display: block;
    margin-top: {s1};
    font-size: 14px;
    color: #666;
    font-style: normal;
}}

/* TOC - nested indentation by level */
.toc-list {{
    list-style: none;
    padding: 0;
}}

.toc-list > li {{
    margin: {s1} 0;
}}

.toc-sublist {{
    list-style: none;
    padding-left: {s3};
    margin: 4px 0;
}}

.toc-sublist li {{
    margin: 6px 0;
}}

.toc-level-1 {{
    font-weight: 600;
}}

.toc-level-2 {{
    font-weight: 500;
    padding-left: 0;
}}

.toc-level-3, .toc-level-4 {{
    font-weight: 400;
    padding-left: 0;
}}

.toc-list a {{
    color: {primary};
    text-decoration: none;
}}

.toc-list a:hover {{
    text-decoration: underline;
}}

.toc-appendices {{
    margin-top: {s3};
    font-weight: 600;
}}

.toc-appendix {{
    margin-left: {s3};
}}

/* Status Badges */
.status-approved {{
    color: #4caf50;
    font-weight: 600;
}}

.status-pending {{
    color: #ff9800;
    font-weight: 600;
}}

.status-rejected {{
    color: #f44336;
    font-weight: 600;
}}

/* Page breaks */
.page-break-normal {{
    page-break-before: always;
}}

/* Print media - better PDF output */
@media print {{
    .document-page {{
        margin: 0;
        padding: 12mm 15mm;
        orphans: 3;
        widows: 3;
    }}

    .document-cover {{
        padding: 20mm;
    }}

    .document-table, .document-figure, .callout, .code-block, .table-wrapper {{
        page-break-inside: avoid;
        break-inside: avoid;
    }}

    .document-page h1, .document-page h2, .document-page h3, .document-page h4 {{
        page-break-after: avoid;
    }}

    .toc-list a {{
        color: {primary};
    }}

    .table-wrapper {{
        overflow-x: visible;
    }}
}}
</style>'''
