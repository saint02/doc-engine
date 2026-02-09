"""
Document Engine V2 - Enhanced PPTX Generator

Creates professional PowerPoint presentations with:
- Title/cover slide
- Content slides with bullets and speaker notes
- Proper styling with configurable colours
- Closing slide
"""

import uuid
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from .config import settings

logger = logging.getLogger("doc_engine.slides")


def generate_pptx(
    slides: List[Dict[str, Any]],
    document_type: str = "Presentation",
    output_dir: Optional[str] = None,
    primary_colour: str = "#1a365d",
    accent_colour: str = "#2b6cb0",
    filename: Optional[str] = None,
) -> str:
    """
    Generate a PPTX file from slide data.

    Args:
        slides: List of slide dicts with 'title', 'bullets', optional 'speaker_notes'
        document_type: Used for cover slide title
        output_dir: Output directory (defaults to settings.OUTPUT_DIR)
        primary_colour: Primary colour for slide styling
        filename: Optional output filename

    Returns:
        File path of generated PPTX
    """
    try:
        from pptx import Presentation
        from pptx.util import Pt, Inches
        from pptx.dml.color import RGBColor
        from pptx.enum.text import PP_ALIGN
    except ImportError:
        raise RuntimeError("python-pptx is required for PPTX generation")

    out_path = Path(output_dir or settings.OUTPUT_DIR)
    out_path.mkdir(parents=True, exist_ok=True)

    fname = filename or f"presentation_{uuid.uuid4().hex[:8]}.pptx"
    if not fname.endswith(".pptx"):
        fname += ".pptx"
    file_path = out_path / fname

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    r, g, b = _hex_to_rgb(primary_colour)
    primary_rgb = RGBColor(r, g, b)
    ar, ag, ab = _hex_to_rgb(accent_colour)
    accent_rgb = RGBColor(ar, ag, ab)

    # ── Cover slide (use first slide if type=cover, else generic title) ───
    first = slides[0] if slides else {}
    if first.get("type") == "cover":
        _add_cover_slide(prs, first.get("title", document_type), first.get("subtitle", ""), primary_rgb, accent_rgb)
        content_slides = slides[1:]
    else:
        _add_cover_slide(prs, document_type, "", primary_rgb, accent_rgb)
        content_slides = slides

    # ── Content slides ─────────────────────────────────────────
    for slide_data in content_slides:
        _add_content_slide(prs, slide_data, primary_rgb, accent_rgb)

    # ── Thank you slide ────────────────────────────────────────
    _add_end_slide(prs, primary_rgb, accent_rgb)

    prs.save(str(file_path))
    logger.info("PPTX exported to %s", file_path)
    return str(file_path)


def _hex_to_rgb(hex_colour: str) -> Tuple[int, int, int]:
    """Convert hex colour to RGB tuple."""
    hex_colour = hex_colour.lstrip("#")
    if len(hex_colour) != 6:
        return (26, 54, 93)  # default navy
    return (
        int(hex_colour[0:2], 16),
        int(hex_colour[2:4], 16),
        int(hex_colour[4:6], 16),
    )


def _set_gradient_background(slide, primary_rgb, accent_rgb):
    """Set gradient background (primary → accent) on slide."""
    try:
        fill = slide.background.fill
        fill.gradient()
        fill.gradient_angle = 135
        stops = fill.gradient_stops
        if len(stops) >= 1:
            stops[0].color.rgb = primary_rgb
            stops[0].position = 0
        if len(stops) >= 2:
            stops[1].color.rgb = accent_rgb
            stops[1].position = 1
    except Exception as e:
        logger.warning(f"Could not set gradient background: {e}")


def _add_cover_slide(prs, title: str, subtitle: str, primary_rgb, accent_rgb):
    """Add a title/cover slide with gradient background."""
    from pptx.util import Pt, Inches
    from pptx.enum.text import PP_ALIGN

    slide_layout = prs.slide_layouts[6]  # Blank
    slide = prs.slides.add_slide(slide_layout)
    _set_gradient_background(slide, primary_rgb, accent_rgb)

    # Title box
    tx = slide.shapes.add_textbox(Inches(0.5), Inches(2.2), Inches(12.333), Inches(1.2))
    tf = tx.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.alignment = PP_ALIGN.CENTER
    for run in p.runs:
        run.font.size = Pt(36)
        run.font.color.rgb = _white()
        run.font.bold = True

    # Subtitle
    if subtitle:
        sub = slide.shapes.add_textbox(Inches(0.5), Inches(3.5), Inches(12.333), Inches(0.6))
        tfs = sub.text_frame
        tfs.word_wrap = True
        ps = tfs.paragraphs[0]
        ps.text = subtitle
        ps.alignment = PP_ALIGN.CENTER
        for run in ps.runs:
            run.font.size = Pt(18)
            run.font.color.rgb = _white(0.85)


def _white(alpha: float = 1):
    from pptx.dml.color import RGBColor
    v = int(255 * min(1, max(0, alpha)))
    return RGBColor(v, v, v)


def _add_content_slide(prs, slide_data: Dict[str, Any], primary_rgb, accent_rgb):
    """Add a content slide with title, bullets, tables, and charts."""
    from pptx.util import Pt, Inches
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor

    slide_layout = prs.slide_layouts[1]  # Title and Content
    slide = prs.slides.add_slide(slide_layout)

    title = slide_data.get("title", "Slide")
    bullets = slide_data.get("bullets", slide_data.get("body", []))  # Support both old and new
    speaker_notes = slide_data.get("speaker_notes", slide_data.get("notes", ""))

    # Title
    if slide.shapes.title:
        tf = slide.shapes.title.text_frame
        tf.text = title
        for para in tf.paragraphs:
            for run in para.runs:
                run.font.size = Pt(28)
                run.font.color.rgb = primary_rgb
                run.font.bold = True

    # Calculate layout positions
    y_pos = Inches(2)  # Start position for content
    
    # Bullets
    if bullets and len(bullets) > 0:
        if len(slide.placeholders) > 1:
            body = slide.placeholders[1]
            tf = body.text_frame
            tf.word_wrap = True

            for i, bullet in enumerate(bullets):
                if i == 0:
                    tf.text = str(bullet)
                    para = tf.paragraphs[0]
                else:
                    para = tf.add_paragraph()
                    para.text = str(bullet)
                para.level = 0
                para.space_after = Pt(8)
                for run in para.runs:
                    run.font.size = Pt(18)
        
        y_pos += Inches(1.5)  # Move down after bullets
    
    # Charts
    charts_data = slide_data.get("charts", [])
    if charts_data and len(charts_data) > 0:
        for i, chart_data in enumerate(charts_data):
            try:
                chart_type_str = chart_data.get("type", "line")
                chart_title = chart_data.get("title", "")
                data = chart_data.get("data", {})
                
                # Map chart types
                chart_type_map = {
                    "line": XL_CHART_TYPE.LINE,
                    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                    "pie": XL_CHART_TYPE.PIE,
                    "doughnut": XL_CHART_TYPE.DOUGHNUT,
                    "area": XL_CHART_TYPE.AREA,
                }
                chart_type = chart_type_map.get(chart_type_str, XL_CHART_TYPE.LINE)
                
                # Create chart data
                chart_data_obj = CategoryChartData()
                labels = data.get("labels", [])
                datasets = data.get("datasets", [])
                
                if labels:
                    chart_data_obj.categories = labels
                
                for dataset in datasets:
                    series_name = dataset.get("label", "Data")
                    series_data = dataset.get("data", [])
                    if series_data:
                        chart_data_obj.add_series(series_name, series_data)
                
                # Add chart to slide
                x = Inches(1)
                y = y_pos
                cx = Inches(8)
                cy = Inches(3)
                
                chart_shape = slide.shapes.add_chart(
                    chart_type, x, y, cx, cy, chart_data_obj
                )
                
                # Add chart title if provided
                if chart_title:
                    chart_shape.chart.chart_title.text_frame.text = chart_title
                
                y_pos += Inches(3.5)  # Move down for next element
                
            except Exception as e:
                logger.warning(f"Failed to add chart to PPTX: {e}")
    
    # Tables
    tables_data = slide_data.get("tables", [])
    if tables_data and len(tables_data) > 0:
        for table_data in tables_data:
            try:
                columns = table_data.get("columns", [])
                rows = table_data.get("rows", [])
                
                if columns and rows:
                    # Create table
                    x = Inches(1)
                    y = y_pos
                    cx = Inches(8)
                    row_count = len(rows) + 1  # +1 for header
                    col_count = len(columns)
                    
                    # Calculate row height
                    row_height = Inches(0.4)
                    cy = row_height * row_count
                    
                    table_shape = slide.shapes.add_table(
                        row_count, col_count, x, y, cx, cy
                    )
                    table = table_shape.table
                    
                    # Add headers
                    for col_idx, col_name in enumerate(columns):
                        cell = table.cell(0, col_idx)
                        cell.text = str(col_name)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = primary_rgb
                        # Set text color to white for header
                        for para in cell.text_frame.paragraphs:
                            for run in para.runs:
                                run.font.color.rgb = RGBColor(255, 255, 255)
                                run.font.bold = True
                                run.font.size = Pt(12)
                    
                    # Add data rows
                    for row_idx, row_data in enumerate(rows, 1):
                        for col_idx, cell_value in enumerate(row_data):
                            if col_idx < col_count:  # Ensure we don't exceed columns
                                cell = table.cell(row_idx, col_idx)
                                cell.text = str(cell_value)
                                for para in cell.text_frame.paragraphs:
                                    for run in para.runs:
                                        run.font.size = Pt(11)
                    
                    y_pos += cy + Inches(0.3)  # Move down for next element
                    
            except Exception as e:
                logger.warning(f"Failed to add table to PPTX: {e}")

    # Images (diagrams, slide images) - base64 PNG
    images_data = slide_data.get("images", [])
    if images_data:
        try:
            import base64
            import io
            for img in images_data:
                b64 = img.get("base64")
                if not b64:
                    continue
                try:
                    img_bytes = base64.b64decode(b64)
                    slide.shapes.add_picture(io.BytesIO(img_bytes), Inches(1), y_pos, width=Inches(8), height=Inches(3.5))
                    y_pos += Inches(3.8)
                except Exception as e:
                    logger.warning(f"Failed to add image: {e}")
        except Exception as e:
            logger.warning(f"Failed to add images: {e}")

    # Speaker notes
    if speaker_notes:
        try:
            notes_slide = slide.notes_slide
            notes_slide.notes_text_frame.text = speaker_notes
        except Exception:
            pass  # Some layouts may not support notes


def _add_end_slide(prs, primary_rgb, accent_rgb):
    """Add a closing/thank you slide with gradient background."""
    from pptx.util import Pt, Inches
    from pptx.enum.text import PP_ALIGN

    slide_layout = prs.slide_layouts[6]  # Blank
    slide = prs.slides.add_slide(slide_layout)
    _set_gradient_background(slide, primary_rgb, accent_rgb)

    tx = slide.shapes.add_textbox(Inches(0.5), Inches(2.8), Inches(12.333), Inches(1))
    tf = tx.text_frame
    p = tf.paragraphs[0]
    p.text = "Thank You"
    p.alignment = PP_ALIGN.CENTER
    for run in p.runs:
        run.font.size = Pt(36)
        run.font.color.rgb = _white()
        run.font.bold = True
