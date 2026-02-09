"""
Document Engine V2 - HTML Document Builder

Assembles section content into a complete styled HTML document.

Two rendering modes:
- DOCUMENT mode: paginated with cover page, TOC, page breaks, page numbers
- SLIDE DECK mode: visual slide cards (16:9 aspect ratio) when all sections are slides
"""

import html as html_lib
import re
from typing import List, Dict, Any, Optional

from .schemas import StylingOptions, GenerationContext, DocumentMetadata


def _inline_markdown_to_html(text: str) -> str:
    """Convert **bold** to HTML. Escapes the rest for safety."""
    if not text:
        return ""
    parts = []
    pos = 0
    for m in re.finditer(r"\*\*(.+?)\*\*", text):
        parts.append(html_lib.escape(text[pos : m.start()]))
        parts.append(f"<strong>{html_lib.escape(m.group(1))}</strong>")
        pos = m.end()
    parts.append(html_lib.escape(text[pos:]))
    return "".join(parts)


def _render_table(table_data: Dict[str, Any], primary: str, accent: str) -> str:
    """Render a table as HTML with styling."""
    title = table_data.get("title", "")
    columns = table_data.get("columns", [])
    rows = table_data.get("rows", [])
    
    if not columns:
        return ""
    
    # Build header
    header_cells = "".join(f"<th>{html_lib.escape(str(col))}</th>" for col in columns)
    header_html = f"<thead><tr>{header_cells}</tr></thead>"
    
    # Build rows
    rows_html = []
    for row in rows:
        cells = "".join(f"<td>{_inline_markdown_to_html(str(cell))}</td>" for cell in row)
        rows_html.append(f"<tr>{cells}</tr>")
    body_html = f"<tbody>{''.join(rows_html)}</tbody>"
    
    # Caption below table, left-aligned (no title above)
    caption_html = f'<p class="table-caption">{html_lib.escape(title)}</p>' if title else ""
    
    return f'''<div class="slide-table">
  <table>
    {header_html}
    {body_html}
  </table>
  {caption_html}
</div>'''


def _render_chart(chart_data: Dict[str, Any], primary: str, accent: str) -> str:
    """Render a chart placeholder that will be rendered by Chart.js on frontend."""
    import uuid
    chart_id = f"chart-{str(uuid.uuid4())[:8]}"
    chart_type = chart_data.get("type", "bar")
    title = chart_data.get("title", "")
    data = chart_data.get("data", {})
    
    # Apply theme colors to chart
    datasets = data.get("datasets", [])
    if datasets and chart_type in ["bar", "line"]:
        if not datasets[0].get("backgroundColor"):
            datasets[0]["backgroundColor"] = accent
        if not datasets[0].get("borderColor"):
            datasets[0]["borderColor"] = primary
    elif chart_type in ["pie", "doughnut"] and datasets:
        if not datasets[0].get("backgroundColor"):
            # Generate color palette
            datasets[0]["backgroundColor"] = [primary, accent, f"{primary}80", f"{accent}80"]
    
    # JSON encode data for embedding (escaped for HTML attribute safety)
    import json
    data_json = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    data_json_attr = html_lib.escape(data_json, quote=True)
    
    title_html = f'<h4 class="chart-title">{html_lib.escape(title)}</h4>' if title else ""
    
    return f'''<div class="slide-chart">
  {title_html}
  <canvas id="{chart_id}" data-chart-type="{chart_type}" data-chart-data="{data_json_attr}"></canvas>
</div>'''


def _render_diagram(diagram_data: Dict[str, Any]) -> str:
    """Render a Mermaid.js diagram."""
    title = diagram_data.get("title", "")
    content = diagram_data.get("content", "")
    
    if not content:
        return ""
    
    title_html = f'<h4 class="diagram-title">{html_lib.escape(title)}</h4>' if title else ""
    
    safe_content = html_lib.escape(content)

    return f'''<div class="slide-diagram">
  {title_html}
  <div class="mermaid">
{safe_content}
  </div>
</div>'''


def _render_icon(icon_data: Dict[str, Any]) -> str:
    """Render an icon placeholder (frontend will render actual icon)."""
    name = icon_data.get("name", "")
    placement = icon_data.get("placement", "center")
    size = icon_data.get("size", 48)
    color = icon_data.get("color", "currentColor")
    
    if not name:
        return ""
    
    return f'<div class="slide-icon" data-icon="{name}" data-placement="{placement}" data-size="{size}" data-color="{color}"></div>'


def _render_image(image_data: Dict[str, Any]) -> str:
    """Render an image as HTML."""
    url = image_data.get("url", "")
    alt = image_data.get("alt", "")
    caption = image_data.get("caption", "")
    width = image_data.get("width", "")
    height = image_data.get("height", "")
    
    if not url:
        return ""
    
    def _safe_css_size(value: str) -> Optional[str]:
        if not value:
            return None
        v = str(value).strip()
        if re.fullmatch(r"\d+(\.\d+)?(px|%|em|rem|vh|vw)", v):
            return v
        return None

    style_parts = []
    safe_width = _safe_css_size(width)
    safe_height = _safe_css_size(height)
    if safe_width:
        style_parts.append(f"width:{safe_width}")
    if safe_height:
        style_parts.append(f"height:{safe_height}")
    style_attr = f' style="{";".join(style_parts)}"' if style_parts else ""
    
    caption_html = f'<p class="image-caption">{html_lib.escape(caption)}</p>' if caption else ""
    
    return f'''<div class="slide-image">
  <img src="{html_lib.escape(url)}" alt="{html_lib.escape(alt)}"{style_attr} />
  {caption_html}
</div>'''


def build_html_document(
    document_type: str,
    sections: List[Dict[str, Any]],
    styling: Optional[StylingOptions] = None,
    gen_context: Optional[GenerationContext] = None,
    metadata: Optional[DocumentMetadata] = None,
) -> str:
    s = styling or StylingOptions()
    font = s.font or "Inter"
    page_size = s.pageSize or "A4"
    primary = s.primaryColour or "#1a365d"
    accent = s.accentColour or "#2b6cb0"
    include_toc = s.includeTOC if s.includeTOC is not None else True
    page_numbers = s.pageNumbers if s.pageNumbers is not None else True
    cover_page = s.coverPage or False

    # Detect mode: if ALL sections are slides, use slide deck layout
    is_slide_deck = (
        len(sections) > 0
        and all(sec.get("kind") == "ai_slide" for sec in sections)
    )

    raw_geo = (s.geometryStyle or "triangles").strip().lower()
    # Only known styles have custom SVG; others fall back to triangles
    geometry_style = raw_geo if raw_geo in ("triangles", "circles", "diagonal", "blocks", "waves", "hexagon") else "triangles"
    geometry_per_slide = s.geometryPerSlideType or {}
    layout_config = s.layoutConfig or {}
    accent_arrangement = s.accentArrangement

    if is_slide_deck:
        return _build_slide_deck(
            document_type, sections, font, primary, accent, gen_context,
            geometry_style, geometry_per_slide, layout_config, accent_arrangement
        )

    return _build_document(
        document_type, sections, font, page_size, primary, accent,
        include_toc, page_numbers, cover_page, gen_context, metadata,
    )


# ═══════════════════════════════════════════════════════════════════════
# GEOMETRY SVG HELPERS
# ═══════════════════════════════════════════════════════════════════════

def _hex_points(cx: float, cy: float, r: float) -> str:
    """Generate hexagon polygon points."""
    import math
    return " ".join(
        f"{cx + r * math.cos(math.pi / 3 * i - math.pi / 6):.1f},"
        f"{cy + r * math.sin(math.pi / 3 * i - math.pi / 6):.1f}"
        for i in range(6)
    )


def _get_slide_geometry(slide_type: str, geo: str, primary: str, accent: str) -> str:
    """Return SVG geometry decorations for a given slide type and geometry style."""
    S = 'class="slide-geo" style="position:absolute;pointer-events:none'

    if geo == "circles":
        if slide_type == "cover":
            return (
                f'<svg {S};bottom:-20%;right:-10%;width:60%;height:80%" viewBox="0 0 400 400">'
                f'<circle cx="200" cy="200" r="200" fill="white" fill-opacity="0.06"/>'
                f'<circle cx="200" cy="200" r="140" fill="white" fill-opacity="0.04"/>'
                f'<circle cx="200" cy="200" r="80" fill="white" fill-opacity="0.03"/></svg>'
                f'<svg {S};top:-15%;left:-10%;width:35%;height:45%" viewBox="0 0 200 200">'
                f'<circle cx="100" cy="100" r="100" fill="white" fill-opacity="0.05"/></svg>'
            )
        if slide_type == "agenda":
            return (
                f'<svg {S};bottom:-10%;right:-5%;width:30%;height:40%" viewBox="0 0 200 200">'
                f'<circle cx="100" cy="100" r="100" fill="{accent}" fill-opacity="0.06"/>'
                f'<circle cx="100" cy="100" r="60" fill="{accent}" fill-opacity="0.04"/></svg>'
            )
        if slide_type == "content":
            return (
                f'<svg {S};bottom:-8%;left:-5%;width:22%;height:30%" viewBox="0 0 200 200">'
                f'<circle cx="100" cy="100" r="100" fill="{accent}" fill-opacity="0.05"/>'
                f'<circle cx="100" cy="100" r="55" fill="{accent}" fill-opacity="0.04"/></svg>'
            )
        # conclusion
        return (
            f'<svg {S};bottom:-15%;right:-8%;width:50%;height:65%" viewBox="0 0 400 400">'
            f'<circle cx="200" cy="200" r="200" fill="white" fill-opacity="0.06"/>'
            f'<circle cx="200" cy="200" r="130" fill="white" fill-opacity="0.04"/></svg>'
        )

    if geo == "diagonal":
        if slide_type == "cover":
            return (
                f'<svg {S};top:0;left:0;width:100%;height:100%" viewBox="0 0 1600 900" preserveAspectRatio="none">'
                f'<polygon points="1100,0 1600,0 1600,900 600,900" fill="white" fill-opacity="0.06"/>'
                f'<polygon points="1300,0 1600,0 1600,900 1000,900" fill="white" fill-opacity="0.04"/></svg>'
            )
        if slide_type == "agenda":
            return (
                f'<svg {S};top:0;left:0;width:100%;height:100%" viewBox="0 0 1600 900" preserveAspectRatio="none">'
                f'<polygon points="1200,0 1600,0 1600,300" fill="{primary}" fill-opacity="0.04"/>'
                f'<polygon points="0,700 400,900 0,900" fill="{accent}" fill-opacity="0.06"/></svg>'
            )
        if slide_type == "content":
            return (
                f'<svg {S};top:0;left:0;width:100%;height:100%" viewBox="0 0 1600 900" preserveAspectRatio="none">'
                f'<polygon points="1300,600 1600,900 1600,900 1100,900" fill="{accent}" fill-opacity="0.05"/></svg>'
            )
        # conclusion
        return (
            f'<svg {S};top:0;left:0;width:100%;height:100%" viewBox="0 0 1600 900" preserveAspectRatio="none">'
            f'<polygon points="0,0 500,0 1600,900 1100,900" fill="white" fill-opacity="0.05"/>'
            f'<polygon points="1200,0 1600,0 1600,400" fill="white" fill-opacity="0.04"/></svg>'
        )

    if geo == "blocks":
        if slide_type == "cover":
            return (
                f'<svg {S};bottom:0;right:0;width:35%;height:40%" viewBox="0 0 400 400" preserveAspectRatio="none">'
                f'<rect x="200" y="0" width="200" height="200" fill="white" fill-opacity="0.06"/>'
                f'<rect x="0" y="200" width="200" height="200" fill="white" fill-opacity="0.04"/>'
                f'<rect x="200" y="200" width="200" height="200" fill="white" fill-opacity="0.08"/></svg>'
                f'<svg {S};top:0;left:0;width:15%;height:20%" viewBox="0 0 200 200">'
                f'<rect x="0" y="0" width="200" height="200" fill="white" fill-opacity="0.05"/></svg>'
            )
        if slide_type == "agenda":
            return (
                f'<svg {S};top:0;right:0;width:20%;height:25%" viewBox="0 0 200 200">'
                f'<rect x="50" y="0" width="150" height="150" fill="{primary}" fill-opacity="0.04"/>'
                f'<rect x="100" y="50" width="100" height="100" fill="{accent}" fill-opacity="0.04"/></svg>'
            )
        if slide_type == "content":
            return (
                f'<svg {S};bottom:0;right:0;width:15%;height:18%" viewBox="0 0 200 200">'
                f'<rect x="0" y="0" width="90" height="90" fill="{accent}" fill-opacity="0.05"/>'
                f'<rect x="100" y="100" width="100" height="100" fill="{accent}" fill-opacity="0.04"/></svg>'
            )
        # conclusion
        return (
            f'<svg {S};bottom:0;right:0;width:30%;height:35%" viewBox="0 0 400 400">'
            f'<rect x="200" y="0" width="200" height="200" fill="white" fill-opacity="0.05"/>'
            f'<rect x="0" y="200" width="200" height="200" fill="white" fill-opacity="0.04"/>'
            f'<rect x="200" y="200" width="200" height="200" fill="white" fill-opacity="0.07"/></svg>'
        )

    if geo == "waves":
        if slide_type == "cover":
            return (
                f'<svg {S};bottom:0;left:0;width:100%;height:35%" viewBox="0 0 1600 400" preserveAspectRatio="none">'
                f'<path d="M0,200 C400,100 800,350 1200,200 C1400,130 1600,180 1600,180 L1600,400 L0,400 Z" fill="white" fill-opacity="0.06"/>'
                f'<path d="M0,280 C300,220 700,350 1100,270 C1350,230 1600,260 1600,260 L1600,400 L0,400 Z" fill="white" fill-opacity="0.04"/></svg>'
                f'<svg {S};top:0;right:0;width:40%;height:25%" viewBox="0 0 600 200" preserveAspectRatio="none">'
                f'<path d="M0,100 C150,40 350,160 600,80 L600,0 L0,0 Z" fill="white" fill-opacity="0.04"/></svg>'
            )
        if slide_type == "agenda":
            return (
                f'<svg {S};bottom:0;left:0;width:100%;height:15%" viewBox="0 0 1600 150" preserveAspectRatio="none">'
                f'<path d="M0,80 C400,30 800,130 1200,60 C1400,30 1600,50 1600,50 L1600,150 L0,150 Z" fill="{accent}" fill-opacity="0.06"/></svg>'
            )
        if slide_type == "content":
            return (
                f'<svg {S};bottom:0;left:0;width:100%;height:12%" viewBox="0 0 1600 120" preserveAspectRatio="none">'
                f'<path d="M0,60 C400,20 800,100 1200,40 C1400,15 1600,40 1600,40 L1600,120 L0,120 Z" fill="{accent}" fill-opacity="0.05"/></svg>'
            )
        # conclusion
        return (
            f'<svg {S};bottom:0;left:0;width:100%;height:30%" viewBox="0 0 1600 300" preserveAspectRatio="none">'
            f'<path d="M0,150 C400,60 800,250 1200,120 C1400,60 1600,100 1600,100 L1600,300 L0,300 Z" fill="white" fill-opacity="0.06"/>'
            f'<path d="M0,220 C300,180 700,280 1100,200 C1350,160 1600,190 1600,190 L1600,300 L0,300 Z" fill="white" fill-opacity="0.04"/></svg>'
        )

    if geo == "hexagon":
        h1 = _hex_points(200, 200, 180)
        h2 = _hex_points(200, 200, 120)
        h3 = _hex_points(100, 100, 90)
        h4 = _hex_points(100, 100, 55)
        h5 = _hex_points(200, 200, 110)
        if slide_type == "cover":
            return (
                f'<svg {S};bottom:-10%;right:-5%;width:45%;height:60%" viewBox="0 0 400 400">'
                f'<polygon points="{h1}" fill="white" fill-opacity="0.06"/>'
                f'<polygon points="{h2}" fill="white" fill-opacity="0.04"/></svg>'
                f'<svg {S};top:-8%;left:-3%;width:25%;height:35%" viewBox="0 0 200 200">'
                f'<polygon points="{h3}" fill="white" fill-opacity="0.05"/></svg>'
            )
        if slide_type == "agenda":
            return (
                f'<svg {S};bottom:-5%;right:-3%;width:20%;height:28%" viewBox="0 0 200 200">'
                f'<polygon points="{h3}" fill="{accent}" fill-opacity="0.06"/>'
                f'<polygon points="{h4}" fill="{accent}" fill-opacity="0.04"/></svg>'
            )
        if slide_type == "content":
            return (
                f'<svg {S};bottom:-4%;left:-2%;width:16%;height:22%" viewBox="0 0 200 200">'
                f'<polygon points="{h3}" fill="{accent}" fill-opacity="0.05"/></svg>'
            )
        # conclusion
        return (
            f'<svg {S};bottom:-8%;right:-4%;width:40%;height:55%" viewBox="0 0 400 400">'
            f'<polygon points="{h1}" fill="white" fill-opacity="0.06"/>'
            f'<polygon points="{h5}" fill="white" fill-opacity="0.04"/></svg>'
        )

    # Default: triangles
    if slide_type == "cover":
        return (
            f'<svg {S};bottom:0;right:0;width:45%;height:65%" viewBox="0 0 400 300" preserveAspectRatio="none">'
            f'<polygon points="400,0 400,300 0,300" fill="white" fill-opacity="0.07"/></svg>'
            f'<svg {S};top:-10px;left:-10px;width:30%;height:50%" viewBox="0 0 200 200">'
            f'<circle cx="80" cy="80" r="140" fill="white" fill-opacity="0.05"/></svg>'
            f'<svg {S};top:0;right:0;width:20%;height:30%" viewBox="0 0 200 200">'
            f'<polygon points="60,0 200,0 200,140" fill="white" fill-opacity="0.04"/></svg>'
        )
    if slide_type == "agenda":
        return (
            f'<svg {S};top:0;right:0;width:25%;height:35%" viewBox="0 0 200 200" preserveAspectRatio="none">'
            f'<polygon points="40,0 200,0 200,160" fill="{primary}" fill-opacity="0.05"/></svg>'
        )
    if slide_type == "content":
        return (
            f'<svg {S};bottom:0;left:0;width:18%;height:28%" viewBox="0 0 200 200" preserveAspectRatio="none">'
            f'<polygon points="0,200 0,40 160,200" fill="{accent}" fill-opacity="0.06"/></svg>'
        )
    # conclusion
    return (
        f'<svg {S};bottom:0;right:0;width:40%;height:60%" viewBox="0 0 400 300" preserveAspectRatio="none">'
        f'<polygon points="400,60 400,300 100,300" fill="white" fill-opacity="0.07"/></svg>'
        f'<svg {S};top:-6px;right:-6px;width:18%;height:30%" viewBox="0 0 200 200">'
        f'<circle cx="120" cy="80" r="100" fill="white" fill-opacity="0.04"/></svg>'
    )


# ═══════════════════════════════════════════════════════════════════════
# SLIDE DECK MODE
# ═══════════════════════════════════════════════════════════════════════

def _build_slide_deck(
    document_type: str,
    sections: List[Dict[str, Any]],
    font: str,
    primary: str,
    accent: str,
    gen_context: Optional[GenerationContext],
    geometry_style: str = "triangles",
    geometry_per_slide: Optional[Dict[str, str]] = None,
    layout_config: Optional[Dict[str, Any]] = None,
    accent_arrangement: Optional[str] = None,
) -> str:
    font_url = font.replace(" ", "+")
    title = document_type
    if gen_context and gen_context.documentTitle:
        title = gen_context.documentTitle

    parts: List[str] = []
    parts.append(f"""<style>
  @import url('https://fonts.googleapis.com/css2?family={font_url}:wght@300;400;500;600;700&display=swap');

  /* Reset: override Tailwind prose/prose-invert inherited styles */
  .slide-deck,
  .slide-deck * {{
    all: revert;
    box-sizing: border-box;
  }}

  .slide-deck {{
    font-family: '{font}', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 32px !important;
    padding: 24px !important;
    background: #111111 !important;
    border-radius: 12px;
    color: #1a202c !important;
  }}

  /* ── Base slide card ── */
  .slide-card {{
    background: #ffffff !important;
    border-radius: 12px !important;
    box-shadow: 0 8px 32px rgba(0,0,0,0.2) !important;
    aspect-ratio: 16 / 9;
    padding: 48px 56px !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    position: relative !important;
    overflow: hidden !important;
    page-break-inside: avoid;
    page-break-after: always;
    color: #1a202c !important;
  }}

  /* ── Geometric decorations ── */
  .slide-card .slide-geo {{
    position: absolute !important;
    pointer-events: none !important;
    z-index: 0 !important;
  }}

  /* ── Cover slide ── */
  .slide-deck .slide-card.slide-cover {{
    text-align: center !important;
    justify-content: center !important;
    background: linear-gradient(135deg, {primary} 0%, {accent} 100%) !important;
    color: white !important;
  }}

  .slide-deck .slide-card.slide-cover h1 {{
    font-size: 36pt !important;
    font-weight: 700 !important;
    margin: 0 0 16px !important;
    color: white !important;
    border: none !important;
    padding: 0 !important;
    line-height: 1.2 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-cover .subtitle {{
    font-size: 16pt !important;
    opacity: 0.85;
    color: white !important;
    margin: 0 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-cover .slide-meta {{
    margin-top: 32px !important;
    font-size: 10pt !important;
    opacity: 0.65;
    color: white !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  /* ── Agenda slide ── */
  .slide-card.slide-agenda {{
    background: #ffffff !important;
    border-left: 6px solid {primary} !important;
  }}

  .slide-card.slide-agenda h2 {{
    color: {primary} !important;
    font-size: 26pt !important;
    font-weight: 700 !important;
    margin: 0 0 28px !important;
    padding: 0 0 12px !important;
    border-bottom: 2px solid {accent}40 !important;
    border-top: none !important;
    line-height: 1.3 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-agenda ol {{
    list-style: none !important;
    padding: 0 !important;
    margin: 0 !important;
    counter-reset: agenda !important;
    flex: 1;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    gap: 16px !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-agenda ol li {{
    font-size: 15pt !important;
    line-height: 1.5 !important;
    padding-left: 44px !important;
    position: relative !important;
    color: #2d3748 !important;
    margin: 0 !important;
    counter-increment: agenda !important;
  }}

  .slide-card.slide-agenda ol li::before {{
    content: counter(agenda) !important;
    position: absolute !important;
    left: 0 !important;
    top: 2px !important;
    width: 28px !important;
    height: 28px !important;
    background: {accent} !important;
    color: white !important;
    border-radius: 50% !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    font-size: 12pt !important;
    font-weight: 600 !important;
  }}

  /* ── Content slide ── */
  .slide-card.slide-content {{
    border-top: 4px solid transparent !important;
    border-image: linear-gradient(90deg, {primary}, {accent}) 1 !important;
  }}

  .slide-card.slide-content h2 {{
    color: {primary} !important;
    font-size: 22pt !important;
    font-weight: 700 !important;
    margin: 0 0 24px !important;
    padding: 0 0 12px 0 !important;
    border-bottom: 3px solid {accent} !important;
    border-top: none !important;
    line-height: 1.3 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-content ul {{
    list-style: none !important;
    padding: 0 !important;
    margin: 0 !important;
    flex: 1;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    gap: 14px !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-content ul li {{
    font-size: 14pt !important;
    line-height: 1.5 !important;
    padding-left: 28px !important;
    position: relative !important;
    color: #2d3748 !important;
    margin: 0 !important;
  }}

  .slide-card.slide-content ul li::before {{
    content: '' !important;
    position: absolute !important;
    left: 0 !important;
    top: 10px !important;
    width: 10px !important;
    height: 10px !important;
    background: {accent} !important;
    border-radius: 50% !important;
  }}

  /* ── Conclusion slide ── */
  .slide-card.slide-conclusion {{
    background: linear-gradient(135deg, {primary} 0%, {primary}dd 100%) !important;
    color: white !important;
  }}

  .slide-card.slide-conclusion h2 {{
    color: white !important;
    font-size: 24pt !important;
    font-weight: 700 !important;
    margin: 0 0 28px !important;
    padding: 0 !important;
    border: none !important;
    line-height: 1.3 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-conclusion ul {{
    list-style: none !important;
    padding: 0 !important;
    margin: 0 !important;
    flex: 1;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    gap: 16px !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-card.slide-conclusion ul li {{
    font-size: 15pt !important;
    line-height: 1.5 !important;
    padding-left: 32px !important;
    position: relative !important;
    color: rgba(255,255,255,0.95) !important;
    margin: 0 !important;
  }}

  .slide-card.slide-conclusion ul li::before {{
    content: '\\2713' !important;
    position: absolute !important;
    left: 0 !important;
    top: 2px !important;
    font-size: 14pt !important;
    color: {accent} !important;
  }}

  /* ── Tables in slides ── */
  .slide-table {{
    margin: 16px 0 !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-table .table-title {{
    font-size: 12pt !important;
    font-weight: 600 !important;
    color: {primary} !important;
    margin: 0 0 10px !important;
  }}

  .slide-table table {{
    width: 100% !important;
    border-collapse: collapse !important;
    font-size: 10pt !important;
    background: white !important;
    border-radius: 6px !important;
    overflow: hidden !important;
  }}

  .slide-table thead th {{
    background: {primary} !important;
    color: white !important;
    padding: 8px 12px !important;
    text-align: left !important;
    font-weight: 600 !important;
    font-size: 10pt !important;
  }}

  .slide-table tbody td {{
    padding: 8px 12px !important;
    border-bottom: 1px solid #e2e8f0 !important;
    color: #2d3748 !important;
  }}

  .slide-table tbody tr:last-child td {{
    border-bottom: none !important;
  }}

  .slide-table tbody tr:nth-child(even) {{
    background: #f7fafc !important;
  }}

  /* ── Charts in slides ── */
  .slide-chart {{
    margin: 16px 0 !important;
    padding: 12px !important;
    background: white !important;
    border-radius: 8px !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-chart .chart-title {{
    font-size: 11pt !important;
    font-weight: 600 !important;
    color: {primary} !important;
    margin: 0 0 12px !important;
    text-align: center !important;
  }}

  .slide-chart canvas {{
    max-height: 250px !important;
    width: 100% !important;
  }}

  /* ── Diagrams in slides ── */
  .slide-diagram {{
    margin: 16px 0 !important;
    padding: 12px !important;
    background: white !important;
    border-radius: 8px !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-diagram .diagram-title {{
    font-size: 11pt !important;
    font-weight: 600 !important;
    color: {primary} !important;
    margin: 0 0 12px !important;
    text-align: center !important;
  }}

  .slide-diagram .mermaid {{
    display: flex !important;
    justify-content: center !important;
    align-items: center !important;
    min-height: 150px !important;
  }}

  /* ── Icons in slides ── */
  .slide-icon {{
    display: inline-block !important;
    margin: 8px !important;
    color: {accent} !important;
  }}

  /* ── Images in slides ── */
  .slide-image {{
    margin: 12px 0 !important;
    text-align: center !important;
    position: relative !important;
    z-index: 1 !important;
  }}

  .slide-image img {{
    max-width: 100% !important;
    height: auto !important;
    border-radius: 8px !important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.1) !important;
  }}

  .slide-image .image-caption {{
    font-size: 9pt !important;
    color: #718096 !important;
    font-style: italic !important;
    margin: 8px 0 0 !important;
  }}

  /* ── Shared elements ── */
  .slide-card .speaker-notes {{
    position: absolute !important;
    bottom: 0 !important;
    left: 0 !important;
    right: 0 !important;
    padding: 12px 56px !important;
    background: rgba(247,250,252,0.95) !important;
    border-top: 1px solid #e2e8f0 !important;
    font-size: 9pt !important;
    color: #718096 !important;
    font-style: italic !important;
    z-index: 2 !important;
  }}

  .slide-card.slide-cover .speaker-notes,
  .slide-card.slide-conclusion .speaker-notes {{
    background: rgba(0,0,0,0.25) !important;
    border-top: 1px solid rgba(255,255,255,0.15) !important;
    color: rgba(255,255,255,0.7) !important;
  }}

  .slide-card .slide-number {{
    position: absolute !important;
    bottom: 16px !important;
    right: 24px !important;
    font-size: 9pt !important;
    color: #a0aec0 !important;
    z-index: 2 !important;
  }}

  .slide-card.slide-cover .slide-number,
  .slide-card.slide-conclusion .slide-number {{
    color: rgba(255,255,255,0.4) !important;
  }}

  /* ── Responsive ── */
  .slide-deck {{
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
  }}
  .slide-card {{
    width: 100% !important;
    max-width: 100% !important;
    min-width: 0 !important;
    box-sizing: border-box !important;
  }}
  @media (max-width: 1024px) {{
    .slide-deck {{
      padding: 16px !important;
      gap: 24px !important;
    }}
    .slide-card {{
      padding: 32px 36px !important;
    }}
    .slide-card.slide-cover h1 {{
      font-size: clamp(18px, 4vw, 28px) !important;
    }}
    .slide-card.slide-cover .subtitle {{
      font-size: clamp(12px, 2vw, 16px) !important;
    }}
    .slide-card h2 {{
      font-size: clamp(16px, 2.5vw, 22px) !important;
    }}
    .slide-card ul li,
    .slide-card ol li {{
      font-size: clamp(12px, 1.5vw, 15px) !important;
    }}
    .slide-card .speaker-notes {{
      padding: 10px 36px !important;
    }}
  }}
  @media (max-width: 768px) {{
    .slide-deck {{
      padding: 12px !important;
      gap: 16px !important;
    }}
    .slide-card {{
      padding: 20px 24px !important;
    }}
    .slide-card.slide-cover h1 {{
      font-size: clamp(16px, 5vw, 22px) !important;
    }}
    .slide-card.slide-cover .subtitle {{
      font-size: clamp(11px, 2.5vw, 14px) !important;
    }}
    .slide-card h2 {{
      font-size: clamp(14px, 4vw, 18px) !important;
    }}
    .slide-card ul li,
    .slide-card ol li {{
      font-size: clamp(11px, 2vw, 13px) !important;
      padding-left: 24px !important;
    }}
    .slide-card.slide-agenda ol li {{
      padding-left: 36px !important;
    }}
    .slide-card .speaker-notes {{
      padding: 8px 20px !important;
      font-size: 8pt !important;
    }}
  }}
  @media (max-width: 480px) {{
    .slide-deck {{
      padding: 8px !important;
      gap: 12px !important;
    }}
    .slide-card {{
      padding: 14px 16px !important;
    }}
    .slide-card.slide-cover h1 {{
      font-size: clamp(14px, 6vw, 18px) !important;
    }}
    .slide-card.slide-cover .subtitle {{
      font-size: clamp(10px, 3vw, 12px) !important;
    }}
    .slide-card h2 {{
      font-size: clamp(13px, 4.5vw, 16px) !important;
    }}
    .slide-card ul li,
    .slide-card ol li {{
      font-size: clamp(10px, 2.5vw, 12px) !important;
      padding-left: 20px !important;
    }}
    .slide-card.slide-agenda ol li {{
      padding-left: 32px !important;
    }}
    .slide-card .speaker-notes {{
      padding: 6px 12px !important;
      font-size: 7pt !important;
    }}
  }}

  @media print {{
    .slide-deck {{
      background: none !important;
      padding: 0 !important;
      gap: 0 !important;
    }}
    .slide-card {{
      border-radius: 0 !important;
      box-shadow: none !important;
      page-break-after: always;
    }}
    .slide-card .speaker-notes {{
      display: none !important;
    }}
    .slide-card .slide-geo {{
      display: none !important;
    }}
  }}
</style>
<div class="slide-deck">""")

    total = len(sections)

    for i, sec in enumerate(sections):
        slide = sec.get("content", {})
        if isinstance(slide, str):
            slide = {"type": "content", "title": sec.get("title", "Slide"), "bullets": [slide]}

        slide_type = slide.get("type", "content")
        slide_title = slide.get("title", sec.get("title", f"Slide {i + 1}"))
        subtitle = slide.get("subtitle", "")
        
        # Support both old 'bullets' and new 'body' fields
        bullets = slide.get("body", slide.get("bullets", []))
        
        # Support both old 'speaker_notes' and new 'notes' fields
        notes = slide.get("notes", slide.get("speaker_notes", ""))
        
        # New fields: tables, charts, diagrams, icons, and images
        tables = slide.get("tables", [])
        charts = slide.get("charts", [])
        diagrams = slide.get("diagrams", [])
        icons = slide.get("icons", [])
        images = slide.get("images", [])

        notes_html = (
            f'\n  <div class="speaker-notes">{html_lib.escape(notes)}</div>'
            if notes else ""
        )
        number_html = f'<div class="slide-number">{i + 1} / {total}</div>'

        # Geometry per slide: Admin geometryPerSlideType overrides geometryStyle
        gps = geometry_per_slide or {}
        geo_raw = (gps.get(slide_type) or geometry_style).strip().lower()
        geo_for_slide = geo_raw if geo_raw in ("triangles", "circles", "diagonal", "blocks", "waves", "hexagon") else "triangles"
        slide_geo = _get_slide_geometry(slide_type, geo_for_slide, primary, accent)

        if slide_type == "cover":
            # Cover slide: gradient bg, large title, subtitle, optional metadata
            sub_html = f'\n  <div class="subtitle">{_inline_markdown_to_html(subtitle or document_type)}</div>' if (subtitle or document_type) else ""
            meta_parts = []
            if gen_context and gen_context.orgName:
                meta_parts.append(html_lib.escape(gen_context.orgName))
            if gen_context and gen_context.userName:
                meta_parts.append(html_lib.escape(gen_context.userName))
            meta_html = f'\n  <div class="slide-meta">{" | ".join(meta_parts)}</div>' if meta_parts else ""
            parts.append(f"""<div class="slide-card slide-cover" data-slide-type="cover">
  {slide_geo}
  <h1>{_inline_markdown_to_html(slide_title)}</h1>{sub_html}{meta_html}{notes_html}
  {number_html}
</div>""")

        elif slide_type == "agenda":
            # Agenda slide: numbered ordered list with left accent bar
            items_html = "\n    ".join(
                f"<li>{_inline_markdown_to_html(str(b))}</li>" for b in bullets
            )
            parts.append(f"""<div class="slide-card slide-agenda" data-slide-type="agenda">
  {slide_geo}
  <h2>{_inline_markdown_to_html(slide_title)}</h2>
  <ol>
    {items_html}
  </ol>{notes_html}
  {number_html}
</div>""")
        
        elif slide_type == "toc":
            # Table of Contents slide: similar to agenda
            items_html = "\n    ".join(
                f"<li>{_inline_markdown_to_html(str(b))}</li>" for b in bullets
            )
            parts.append(f"""<div class="slide-card slide-agenda" data-slide-type="toc">
  {slide_geo}
  <h2>{_inline_markdown_to_html(slide_title)}</h2>
  <ol>
    {items_html}
  </ol>{notes_html}
  {number_html}
</div>""")

        elif slide_type == "conclusion":
            # Conclusion slide: primary bg gradient, checkmark bullets
            items_html = "\n    ".join(
                f"<li>{_inline_markdown_to_html(str(b))}</li>" for b in bullets
            )
            parts.append(f"""<div class="slide-card slide-conclusion" data-slide-type="conclusion">
  {slide_geo}
  <h2>{_inline_markdown_to_html(slide_title)}</h2>
  <ul>
    {items_html}
  </ul>{notes_html}
  {number_html}
</div>""")

        else:
            # Content slide: top gradient strip, accent dot bullets, optional tables/charts/diagrams/images
            items_html = "\n    ".join(
                f"<li>{_inline_markdown_to_html(str(b))}</li>" for b in bullets
            ) if bullets else ""
            
            # Build content sections
            content_parts = []
            if items_html:
                content_parts.append(f"<ul>\n    {items_html}\n  </ul>")
            
            # Add charts if present (before tables for better visual hierarchy)
            for chart in charts:
                chart_html = _render_chart(chart, primary, accent)
                if chart_html:
                    content_parts.append(chart_html)
            
            # Add tables if present
            for table in tables:
                table_html = _render_table(table, primary, accent)
                if table_html:
                    content_parts.append(table_html)
            
            # Add diagrams if present
            for diagram in diagrams:
                diagram_html = _render_diagram(diagram)
                if diagram_html:
                    content_parts.append(diagram_html)
            
            # Add icons if present
            for icon in icons:
                icon_html = _render_icon(icon)
                if icon_html:
                    content_parts.append(icon_html)
            
            # Add images if present
            for image in images:
                image_html = _render_image(image)
                if image_html:
                    content_parts.append(image_html)
            
            content_html = "\n  ".join(content_parts) if content_parts else ""
            
            parts.append(f"""<div class="slide-card slide-content" data-slide-type="content">
  {slide_geo}
  <h2>{_inline_markdown_to_html(slide_title)}</h2>
  {content_html}{notes_html}
  {number_html}
</div>""")

    parts.append("</div>")
    
    # Add Chart.js and Mermaid.js initialization scripts for visualizations
    if _needs_charts(sections) or _needs_mermaid(sections):
        parts.append(_build_visualization_scripts(sections))
    
    return "\n".join(parts)


# ═══════════════════════════════════════════════════════════════════════
# DOCUMENT MODE
# ═══════════════════════════════════════════════════════════════════════

def _build_document(
    document_type: str,
    sections: List[Dict[str, Any]],
    font: str,
    page_size: str,
    primary: str,
    accent: str,
    include_toc: bool,
    page_numbers: bool,
    cover_page: bool,
    gen_context: Optional[GenerationContext],
    metadata: Optional[DocumentMetadata],
) -> str:
    parts: List[str] = []

    parts.append(_build_doc_styles(font, page_size, primary, accent, page_numbers))

    if cover_page:
        parts.append(_build_cover_page(document_type, gen_context, primary, accent))

    toc_sections = [
        sec for sec in sections if not sec.get("excludeFromTOC", False)
    ]
    if include_toc and len(toc_sections) > 2:
        parts.append(_build_toc(toc_sections))

    for i, sec in enumerate(sections):
        parts.append(_build_section(sec, i, primary))

    # Page number footer
    if page_numbers:
        parts.append('<div class="page-footer"></div>')

    if include_toc and len(toc_sections) > 2:
        parts.append(_build_toc_pagination_script())

    # Add Chart.js and Mermaid.js initialization scripts for visualizations
    if _needs_charts(sections) or _needs_mermaid(sections):
        parts.append(_build_visualization_scripts(sections))

    parts.append("</div>")
    return "\n".join(parts)


def _build_doc_styles(
    font: str,
    page_size: str,
    primary: str,
    accent: str,
    page_numbers: bool,
) -> str:
    font_url = font.replace(" ", "+")

    page_number_css = ""
    if page_numbers:
        page_number_css = f"""
  @page {{
    size: {page_size};
    margin: 25mm 20mm 30mm 20mm;
    @bottom-center {{
      content: counter(page);
      font-size: 9pt;
      color: #a0aec0;
    }}
  }}

  .page-footer {{
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    text-align: center;
    font-size: 9pt;
    color: #a0aec0;
    padding: 8px;
    display: none;
  }}"""

    return f"""<style>
  @import url('https://fonts.googleapis.com/css2?family={font_url}:wght@300;400;500;600;700&display=swap');
  {page_number_css}

  /* Reset: override Tailwind prose/prose-invert inherited styles */
  .doc-container,
  .doc-container * {{
    all: revert;
    box-sizing: border-box;
  }}

  .doc-container {{
    font-family: '{font}', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    color: #1a202c !important;
    line-height: 1.65 !important;
    max-width: 210mm !important;
    margin: 0 auto !important;
    padding: 40px 50px !important;
    background: #ffffff !important;
    font-size: 11.25pt !important;
    border-radius: 8px;
    box-shadow: 0 2px 16px rgba(0,0,0,0.1);
  }}

  .doc-container h1 {{
    color: {primary} !important;
    font-size: 26pt !important;
    font-weight: 700 !important;
    margin: 36px 0 18px !important;
    padding-bottom: 8px !important;
    border-bottom: 2px solid {accent} !important;
    border-top: none !important;
    line-height: 1.3 !important;
  }}

  .doc-container h2 {{
    color: {primary} !important;
    font-size: 19pt !important;
    font-weight: 600 !important;
    margin: 30px 0 14px !important;
    padding-bottom: 6px !important;
    border-bottom: 1px solid #e2e8f0 !important;
    border-top: none !important;
    line-height: 1.3 !important;
  }}

  .doc-container h3 {{
    color: {accent} !important;
    font-size: 15pt !important;
    font-weight: 600 !important;
    margin: 22px 0 10px !important;
    line-height: 1.3 !important;
  }}

  .doc-container h4 {{
    color: #2d3748 !important;
    font-size: 12pt !important;
    font-weight: 600 !important;
    margin: 16px 0 8px !important;
  }}

  .doc-container p {{
    margin: 10px 0 !important;
    text-align: justify !important;
    color: #1a202c !important;
    text-indent: 14px !important;
  }}

  .doc-container h1 + p,
  .doc-container h2 + p,
  .doc-container h3 + p,
  .doc-container h4 + p {{
    text-indent: 0 !important;
  }}

  .doc-container ul, .doc-container ol {{
    margin: 10px 0 10px 24px !important;
    padding: 0 !important;
    color: #1a202c !important;
  }}

  .doc-container li {{
    margin: 4px 0 !important;
    line-height: 1.6 !important;
    color: #1a202c !important;
  }}

  .doc-container figure {{
    margin: 16px 0 !important;
    text-align: center !important;
  }}

  .doc-container figcaption {{
    font-size: 9pt !important;
    color: #718096 !important;
    margin-top: 6px !important;
  }}

  .doc-container img {{
    max-width: 100% !important;
    height: auto !important;
  }}

  .doc-container .mermaid {{
    margin: 12px auto !important;
    max-width: 680px !important;
  }}

  .doc-container .doc-chart {{
    width: 100% !important;
    max-width: 520px !important;
    margin: 12px auto !important;
    display: block !important;
  }}

  .doc-container table {{
    width: 100% !important;
    border-collapse: collapse !important;
    margin: 16px 0 !important;
    font-size: 10pt !important;
  }}

  .doc-container th {{
    background: {primary} !important;
    color: white !important;
    padding: 10px 12px !important;
    text-align: left !important;
    font-weight: 600 !important;
  }}

  .doc-container td {{
    padding: 8px 12px !important;
    border-bottom: 1px solid #e2e8f0 !important;
    color: #1a202c !important;
  }}

  .doc-container tr:nth-child(even) td {{
    background: #f7fafc !important;
  }}

  .doc-container blockquote {{
    border-left: 4px solid {accent} !important;
    margin: 16px 0 !important;
    padding: 12px 20px !important;
    background: #f7fafc !important;
    color: #4a5568 !important;
    font-style: italic !important;
  }}

  .doc-container strong {{
    font-weight: 600 !important;
    color: #1a202c !important;
  }}

  .doc-container a {{
    color: {accent} !important;
    text-decoration: underline !important;
  }}

  /* ── Cover page (writer/org/date at bottom right) ── */
  .doc-container .cover-page {{
    position: relative !important;
    min-height: 60vh !important;
    text-align: center !important;
    padding: 80px 40px 60px !important;
    margin-bottom: 40px !important;
    page-break-after: always;
    border-bottom: 3px solid {accent} !important;
  }}

  .doc-container .cover-page .doc-title {{
    font-size: 32pt !important;
    font-weight: 700 !important;
    color: {primary} !important;
    margin-bottom: 16px !important;
    border: none !important;
    padding: 0 !important;
    line-height: 1.2 !important;
  }}

  .doc-container .cover-page .doc-subtitle {{
    font-size: 14pt !important;
    color: #4a5568 !important;
    margin-bottom: 40px !important;
  }}

  .doc-container .cover-page .doc-meta {{
    position: absolute !important;
    bottom: 24px !important;
    right: 40px !important;
    text-align: right !important;
    font-size: 10pt !important;
    color: #718096 !important;
    line-height: 1.8 !important;
  }}

  /* ── TOC ── */
  .doc-container .toc {{
    margin: 22px 0 40px !important;
    padding: 22px 28px !important;
    background: #f8fafc !important;
    border-radius: 10px !important;
    border: 1px solid #e2e8f0 !important;
    page-break-after: always;
  }}

  .doc-container .toc h2 {{
    font-size: 16.5pt !important;
    margin-bottom: 14px !important;
    border-bottom: none !important;
    color: {primary} !important;
  }}

  .doc-container .toc-item {{
    display: grid !important;
    grid-template-columns: 1fr auto !important;
    gap: 12px !important;
    align-items: baseline !important;
    padding: 7px 0 !important;
    border-bottom: 1px dotted #cbd5e0 !important;
    font-size: 10.75pt !important;
  }}

  .doc-container .toc-item a {{
    color: {primary} !important;
    text-decoration: none !important;
  }}

  .doc-container .toc-item .toc-page {{
    color: #718096 !important;
    font-variant-numeric: tabular-nums;
    min-width: 28px !important;
    text-align: right !important;
  }}

  /* ── Sections ── */
  .doc-container .section {{
    margin-bottom: 32px !important;
    page-break-inside: avoid;
  }}

  .doc-container .section-break {{
    page-break-before: always;
  }}

  /* ── Static fields ── */
  .doc-container .static-content {{
    background: #f7fafc !important;
    border: 1px solid #e2e8f0 !important;
    border-radius: 6px !important;
    padding: 16px 20px !important;
    margin: 12px 0 !important;
  }}

  .doc-container .static-content .field {{
    margin: 6px 0 !important;
    display: flex !important;
    gap: 8px !important;
  }}

  .doc-container .static-content .field-label {{
    font-weight: 600 !important;
    color: #4a5568 !important;
    min-width: 140px !important;
  }}

  .doc-container .static-content .field-value {{
    color: #1a202c !important;
  }}

  /* ── Page separator (visible in web view) ── */
  .doc-container .page-separator {{
    border: none !important;
    border-top: 2px dashed #cbd5e0 !important;
    margin: 48px 0 !important;
    position: relative !important;
    height: 0 !important;
    padding: 0 !important;
  }}

  .doc-container .page-separator::after {{
    content: 'Page Break' !important;
    position: absolute !important;
    top: -10px !important;
    left: 50% !important;
    transform: translateX(-50%) !important;
    background: #fff !important;
    padding: 0 12px !important;
    font-size: 8pt !important;
    color: #a0aec0 !important;
    text-transform: uppercase !important;
    letter-spacing: 1px !important;
  }}

  /* ── Slide sections inside document mode ── */
  .doc-container .doc-slide {{
    border: 1px solid #e2e8f0 !important;
    border-radius: 10px !important;
    padding: 16px 18px !important;
    margin: 14px 0 !important;
    background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%) !important;
    box-shadow: 0 1px 6px rgba(0,0,0,0.06);
  }}
  .doc-container .doc-slide .doc-slide-title {{
    font-size: 13.5pt !important;
    font-weight: 600 !important;
    color: {primary} !important;
    margin: 0 0 8px !important;
  }}
  .doc-container .doc-slide ul {{
    margin-left: 20px !important;
  }}
  .doc-container .doc-slide blockquote {{
    margin: 10px 0 0 !important;
  }}

  @media print {{
    .doc-container {{
      padding: 0 !important;
      max-width: none !important;
      box-shadow: none !important;
      border-radius: 0 !important;
    }}
    .doc-container .section-break {{
      page-break-before: always;
    }}
    .doc-container .page-separator {{
      display: none !important;
    }}
    .page-footer {{
      display: block !important;
    }}
  }}
</style>
<div class="doc-container" data-page-size="{page_size}">"""


def _build_cover_page(
    document_type: str,
    gen_context: Optional[GenerationContext],
    primary: str,
    accent: str,
) -> str:
    title = document_type
    if gen_context and gen_context.documentTitle:
        title = gen_context.documentTitle

    org_name = (gen_context.orgName or "") if gen_context else ""
    user_name = (gen_context.userName or "") if gen_context else ""
    date_str = (gen_context.generatedAt or "") if gen_context else ""

    meta_lines: List[str] = []
    if org_name:
        meta_lines.append(
            f"<div><strong>Organisation:</strong> {html_lib.escape(org_name)}</div>"
        )
    if user_name:
        meta_lines.append(
            f"<div><strong>Prepared by:</strong> {html_lib.escape(user_name)}</div>"
        )
    if date_str:
        meta_lines.append(
            f"<div><strong>Date:</strong> {html_lib.escape(date_str)}</div>"
        )

    meta_html = "\n    ".join(meta_lines)

    return f"""<div class="cover-page">
  <h1 class="doc-title">{html_lib.escape(title)}</h1>
  <div class="doc-subtitle">{html_lib.escape(document_type)}</div>
  <div class="doc-meta">
    {meta_html}
  </div>
</div>
<hr class="page-separator">
"""


def _sanitize_id(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "-", value or "")
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned or fallback


def _build_toc(sections: List[Dict[str, Any]]) -> str:
    items: List[str] = []
    for i, sec in enumerate(sections):
        title = sec.get("title", f"Section {i + 1}")
        sec_id = _sanitize_id(sec.get("id", f"section-{i}"), f"section-{i}")
        items.append(
            f'<div class="toc-item">'
            f'<a href="#{sec_id}">{i + 1}. {html_lib.escape(title)}</a>'
            f'<span class="toc-page" data-toc-target="{sec_id}">—</span>'
            f"</div>"
        )

    items_html = "\n  ".join(items)

    return f"""
<div class="toc">
  <h2>Table of Contents</h2>
  {items_html}
</div>
<hr class="page-separator">
"""


def _build_section(sec: Dict[str, Any], index: int, primary: str) -> str:
    title = sec.get("title", f"Section {index + 1}")
    sec_id = _sanitize_id(sec.get("id", f"section-{index}"), f"section-{index}")
    kind = sec.get("kind", "static")
    starts_new_page = sec.get("startsNewPage", False)
    heading_level = sec.get("headingLevel", "H2")
    trusted_html = sec.get("trustedHtml")

    css_class = "section"
    if starts_new_page:
        css_class += " section-break"

    h_tag = heading_level.lower() if heading_level else "h2"
    if h_tag not in ("h1", "h2", "h3", "h4", "h5", "h6"):
        h_tag = "h2"

    parts = [f'<div class="{css_class}" id="{sec_id}">']

    # Only add a structural heading for static sections.
    # AI sections (ai_text, ai_adapt) already generate their own headings
    # via STANDARD_RULES, so adding one here would create duplicates.
    if kind not in ("ai_text", "ai_adapt"):
        parts.append(f"<{h_tag}>{html_lib.escape(title)}</{h_tag}>")

    if kind == "static":
        content = sec.get("content", {})
        if isinstance(content, dict):
            parts.append(_format_static_fields(content))
        elif isinstance(content, str):
            if trusted_html is True:
                parts.append(content)
            else:
                parts.append(f"<p>{html_lib.escape(content)}</p>")
        else:
            parts.append(f"<p>{content}</p>")

    elif kind in ("ai_text", "ai_adapt"):
        html_content = sec.get("html", sec.get("content", ""))
        if isinstance(html_content, str):
            if trusted_html is False:
                parts.append(html_lib.escape(html_content))
            else:
                parts.append(html_content)

    elif kind == "ai_slide":
        slide = sec.get("content", {})
        if isinstance(slide, dict):
            parts.append(_format_slide_as_html(slide))
        elif isinstance(slide, str):
            parts.append(slide)

    else:
        parts.append(f"<p><em>Unknown section kind: {kind}</em></p>")

    parts.append("</div>")

    # Add visual page separator between major sections in web view
    if starts_new_page:
        parts.append('<hr class="page-separator">')

    return "\n".join(parts)


def _format_static_fields(content: Dict[str, Any]) -> str:
    if not content:
        return ""

    fields: List[str] = []
    for key, value in content.items():
        label = key.replace("_", " ").replace("-", " ").title()

        if isinstance(value, list):
            val_html = (
                "<ul>"
                + "".join(f"<li>{html_lib.escape(str(v))}</li>" for v in value)
                + "</ul>"
            )
        elif isinstance(value, dict):
            val_html = (
                "<ul>"
                + "".join(
                    f"<li><strong>{html_lib.escape(str(k))}:</strong> "
                    f"{html_lib.escape(str(v))}</li>"
                    for k, v in value.items()
                )
                + "</ul>"
            )
        else:
            val_html = html_lib.escape(str(value))

        fields.append(
            f'<div class="field">'
            f'<span class="field-label">{html_lib.escape(label)}:</span>'
            f'<span class="field-value">{val_html}</span>'
            f"</div>"
        )

    return f'<div class="static-content">{"".join(fields)}</div>'


def _format_slide_as_html(slide: Dict[str, Any]) -> str:
    title = slide.get("title", "Slide")
    bullets = slide.get("bullets", [])
    notes = slide.get("speaker_notes", "")

    parts = [f'<div class="doc-slide"><div class="doc-slide-title">{html_lib.escape(title)}</div>']

    if bullets:
        parts.append("<ul>")
        for b in bullets:
            parts.append(f"<li>{html_lib.escape(str(b))}</li>")
        parts.append("</ul>")

    if notes:
        parts.append(
            f"<blockquote><em>Speaker notes:</em> "
            f"{html_lib.escape(notes)}</blockquote>"
        )

    parts.append("</div>")
    return "\n".join(parts)


def _needs_charts(sections: List[Dict[str, Any]]) -> bool:
    for sec in sections:
        if sec.get("kind") == "ai_slide":
            slide = sec.get("content", {})
            if isinstance(slide, dict) and slide.get("charts"):
                return True
        if sec.get("kind") in ("ai_text", "ai_adapt", "static"):
            if isinstance(sec.get("content"), dict) and sec["content"].get("charts"):
                return True
    return False


def _needs_mermaid(sections: List[Dict[str, Any]]) -> bool:
    for sec in sections:
        if sec.get("kind") == "ai_slide":
            slide = sec.get("content", {})
            if isinstance(slide, dict) and slide.get("diagrams"):
                return True
        if sec.get("kind") in ("ai_text", "ai_adapt", "static"):
            if isinstance(sec.get("content"), dict) and sec["content"].get("diagrams"):
                return True
    return False


def _build_visualization_scripts(sections: List[Dict[str, Any]]) -> str:
    needs_charts = _needs_charts(sections)
    needs_mermaid = _needs_mermaid(sections)
    script_parts: List[str] = []
    if needs_charts:
        script_parts.append("<script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js\"></script>")
    if needs_mermaid:
        script_parts.append("<script src=\"https://cdn.jsdelivr.net/npm/mermaid@10.6.1/dist/mermaid.min.js\"></script>")
    script_parts.append("<script>")
    if needs_mermaid:
        script_parts.append("  mermaid.initialize({ startOnLoad: true, theme: 'default', securityLevel: 'strict' });")
    if needs_charts:
        script_parts.append("  document.addEventListener('DOMContentLoaded', function() {")
        script_parts.append("    const canvases = document.querySelectorAll('canvas[data-chart-type]');")
        script_parts.append("    canvases.forEach(canvas => {")
        script_parts.append("      const chartType = canvas.getAttribute('data-chart-type');")
        script_parts.append("      const chartDataStr = canvas.getAttribute('data-chart-data');")
        script_parts.append("      if (!chartType || !chartDataStr) return;")
        script_parts.append("      try {")
        script_parts.append("        const chartData = JSON.parse(chartDataStr);")
        script_parts.append("        const ctx = canvas.getContext('2d');")
        script_parts.append("        if (!ctx) return;")
        script_parts.append("        new Chart(ctx, {")
        script_parts.append("          type: chartType,")
        script_parts.append("          data: chartData,")
        script_parts.append("          options: { responsive: true, maintainAspectRatio: true, plugins: { legend: { position: 'bottom' } } }")
        script_parts.append("        });")
        script_parts.append("      } catch (err) {")
        script_parts.append("        console.error('Chart init error:', err);")
        script_parts.append("      }")
        script_parts.append("    });")
        script_parts.append("  });")
    script_parts.append("</script>")
    return "\n".join(script_parts)


def _build_toc_pagination_script() -> str:
    return """
<script>
  document.addEventListener('DOMContentLoaded', function() {
    const tocItems = document.querySelectorAll('.toc-item .toc-page[data-toc-target]');
    if (!tocItems.length) return;
    const container = document.querySelector('.doc-container');
    if (!container) return;
    const mmToPx = (mm) => (mm * 96) / 25.4;
    const pageSize = (container.getAttribute('data-page-size') || 'A4').trim();
    const pageHeights = { A4: 297, Letter: 279.4 };
    const pageHeightMm = pageHeights[pageSize] || 297;
    const contentHeightMm = pageHeightMm - 25 - 30;
    const pageHeightPx = mmToPx(contentHeightMm);
    const containerTop = container.getBoundingClientRect().top + window.scrollY;
    tocItems.forEach(item => {
      const targetId = item.getAttribute('data-toc-target');
      const target = document.getElementById(targetId);
      if (!target) return;
      const targetTop = target.getBoundingClientRect().top + window.scrollY;
      const offset = Math.max(0, targetTop - containerTop);
      const pageNum = Math.floor(offset / pageHeightPx) + 1;
      item.textContent = String(pageNum);
    });
  });
</script>
"""
