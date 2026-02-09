"""
Proper Document Export Generators
Uses native libraries to generate PDF and DOCX (not screenshots!)
"""

import io
import re
import logging
from typing import Dict, Any
from html.parser import HTMLParser

from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from weasyprint import HTML

logger = logging.getLogger("doc_engine.export")


# ═══════════════════════════════════════════════════════════════════════
# HTML Preprocessing (Mermaid & Charts)
# ═══════════════════════════════════════════════════════════════════════

def _preprocess_mermaid_blocks(html_content: str) -> str:
    """
    Replace mermaid diagram blocks with placeholder text for PDF/DOCX export.

    TODO: Implement server-side mermaid rendering with puppeteer/mermaid-cli
    for proper diagram export. Current implementation adds placeholder text.
    """
    # Match <div class="mermaid">...</div> or <pre class="mermaid">...</pre>
    pattern = r'<(div|pre)\s+class=["\']mermaid["\'][^>]*>(.*?)</\1>'

    def replace_mermaid(match):
        tag = match.group(1)
        mermaid_code = match.group(2).strip()

        # Extract diagram type from first line
        first_line = mermaid_code.split('\n')[0].strip()
        diagram_type = "Diagram"

        if 'flowchart' in first_line or 'graph' in first_line:
            diagram_type = "Flowchart"
        elif 'sequenceDiagram' in first_line:
            diagram_type = "Sequence Diagram"
        elif 'classDiagram' in first_line:
            diagram_type = "Class Diagram"
        elif 'gantt' in first_line:
            diagram_type = "Gantt Chart"
        elif 'erDiagram' in first_line:
            diagram_type = "Entity Relationship Diagram"
        elif 'stateDiagram' in first_line:
            diagram_type = "State Diagram"
        elif 'pie' in first_line:
            diagram_type = "Pie Chart"

        # Return placeholder with border and note
        return f'''
<div style="border: 2px dashed #cbd5e0; background-color: #f7fafc; padding: 16px; margin: 16px 0; border-radius: 4px;">
    <p style="margin: 0 0 8px 0; font-weight: bold; color: #2d3748;">📊 {diagram_type}</p>
    <p style="margin: 0; font-size: 10pt; color: #718096; font-style: italic;">
        Note: Diagrams are rendered in the web view. For full diagram visualization, please view this document online.
    </p>
</div>
'''

    return re.sub(pattern, replace_mermaid, html_content, flags=re.DOTALL | re.IGNORECASE)


def _preprocess_chart_blocks(html_content: str) -> str:
    """
    Replace chart blocks with placeholder text for PDF/DOCX export.

    TODO: Implement server-side chart rendering (convert JSON to PNG/SVG)
    for proper chart export. Current implementation adds placeholder text.
    """
    # Match chart containers with data-chart attribute
    pattern = r'<div[^>]*class=["\'][^"\']*chart[^"\']*["\'][^>]*data-chart=["\']({[^"\']+})["\'][^>]*>.*?</div>'

    def replace_chart(match):
        chart_json = match.group(1)

        # Try to extract chart type from JSON
        chart_type = "Chart"
        if '"type"' in chart_json:
            type_match = re.search(r'"type"\s*:\s*"([^"]+)"', chart_json)
            if type_match:
                chart_type = type_match.group(1).capitalize() + " Chart"

        # Return placeholder with border and note
        return f'''
<div style="border: 2px dashed #cbd5e0; background-color: #f7fafc; padding: 16px; margin: 16px 0; border-radius: 4px;">
    <p style="margin: 0 0 8px 0; font-weight: bold; color: #2d3748;">📈 {chart_type}</p>
    <p style="margin: 0; font-size: 10pt; color: #718096; font-style: italic;">
        Note: Interactive charts are rendered in the web view. For full chart visualization, please view this document online.
    </p>
</div>
'''

    return re.sub(pattern, replace_chart, html_content, flags=re.DOTALL | re.IGNORECASE)


def preprocess_html_for_export(html_content: str) -> str:
    """
    Preprocess HTML before PDF/DOCX export to handle special content types.
    Currently handles: mermaid diagrams and charts.
    """
    html_content = _preprocess_mermaid_blocks(html_content)
    html_content = _preprocess_chart_blocks(html_content)
    return html_content


# ═══════════════════════════════════════════════════════════════════════
# HTML to DOCX Converter
# ═══════════════════════════════════════════════════════════════════════

class HTMLToDocxConverter(HTMLParser):
    """Convert HTML to proper DOCX format"""
    
    def __init__(self, document: Document):
        super().__init__()
        self.doc = document
        self.current_paragraph = None
        self.in_list = False
        self.list_level = 0
        self.in_table = False
        self.table_data = []
        self.current_row = []
        self.in_heading = None
        self.in_bold = False
        self.in_italic = False
        self.text_buffer = []
        
    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        
        if tag in ['h1', 'h2', 'h3', 'h4']:
            self.in_heading = tag
            self.text_buffer = []
            
        elif tag == 'p':
            self.current_paragraph = self.doc.add_paragraph()
            
        elif tag == 'strong' or tag == 'b':
            self.in_bold = True
            
        elif tag == 'em' or tag == 'i':
            self.in_italic = True
            
        elif tag == 'ul' or tag == 'ol':
            self.in_list = tag
            self.list_level += 1
            
        elif tag == 'li':
            self.current_paragraph = self.doc.add_paragraph(style='List Bullet' if self.in_list == 'ul' else 'List Number')
            
        elif tag == 'table':
            self.in_table = True
            self.table_data = []
            
        elif tag == 'tr':
            self.current_row = []
            
        elif tag == 'th' or tag == 'td':
            self.text_buffer = []
            
        elif tag == 'br':
            if self.current_paragraph:
                self.current_paragraph.add_run('\n')
    
    def handle_endtag(self, tag):
        if tag in ['h1', 'h2', 'h3', 'h4']:
            text = ''.join(self.text_buffer).strip()
            if text:
                para = self.doc.add_paragraph(text)
                # Style based on heading level
                if tag == 'h1':
                    para.style = 'Heading 1'
                elif tag == 'h2':
                    para.style = 'Heading 2'
                    # Add page break before H2 (except first)
                    if len(self.doc.paragraphs) > 1:
                        para.runs[0].add_break()
                elif tag == 'h3':
                    para.style = 'Heading 3'
                elif tag == 'h4':
                    para.style = 'Heading 4'
            self.in_heading = None
            self.text_buffer = []
            
        elif tag == 'p':
            self.current_paragraph = None
            
        elif tag == 'strong' or tag == 'b':
            self.in_bold = False
            
        elif tag == 'em' or tag == 'i':
            self.in_italic = False
            
        elif tag in ['ul', 'ol']:
            self.in_list = False
            self.list_level -= 1
            
        elif tag == 'li':
            self.current_paragraph = None
            
        elif tag == 'th' or tag == 'td':
            self.current_row.append(''.join(self.text_buffer).strip())
            self.text_buffer = []
            
        elif tag == 'tr':
            if self.current_row:
                self.table_data.append(self.current_row)
            self.current_row = []
            
        elif tag == 'table':
            if self.table_data:
                self._create_table()
            self.in_table = False
            self.table_data = []
    
    def handle_data(self, data):
        data = data.strip()
        if not data:
            return
            
        if self.in_heading:
            self.text_buffer.append(data)
        elif self.in_table:
            self.text_buffer.append(data)
        elif self.current_paragraph:
            run = self.current_paragraph.add_run(data)
            if self.in_bold:
                run.bold = True
            if self.in_italic:
                run.italic = True
    
    def _create_table(self):
        """Create table in document"""
        if not self.table_data:
            return
            
        rows = len(self.table_data)
        cols = max(len(row) for row in self.table_data)
        
        table = self.doc.add_table(rows=rows, cols=cols)
        table.style = 'Light Grid Accent 1'
        
        for i, row_data in enumerate(self.table_data):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                if j < len(row.cells):
                    cell = row.cells[j]
                    cell.text = cell_text
                    
                    # Header row formatting
                    if i == 0:
                        for paragraph in cell.paragraphs:
                            for run in paragraph.runs:
                                run.font.bold = True
                                run.font.color.rgb = RGBColor(255, 255, 255)
                        # Blue background for header
                        shading_elm = OxmlElement('w:shd')
                        shading_elm.set(qn('w:fill'), '1a365d')
                        cell._element.get_or_add_tcPr().append(shading_elm)


def generate_docx(html_content: str, title: str = "Document") -> bytes:
    """
    Generate proper DOCX from HTML using python-docx.
    NOT a screenshot - native Word format!
    """
    logger.info(f"Generating DOCX: {title}")

    # Preprocess HTML (handle mermaid diagrams and charts)
    html_content = preprocess_html_for_export(html_content)

    # Create document
    doc = Document()

    # Set base typography
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Georgia"
    normal_style.font.size = Pt(11)

    # Headings styling
    for style_name, size in [
        ("Title", 18),
        ("Heading 1", 16),
        ("Heading 2", 14),
        ("Heading 3", 12),
        ("Heading 4", 11),
    ]:
        try:
            s = doc.styles[style_name]
            s.font.name = "Arial"
            s.font.size = Pt(size)
        except Exception:
            pass
    
    # Set document properties
    doc.core_properties.title = title
    
    # Add title
    title_para = doc.add_paragraph(title)
    title_para.style = 'Title'
    
    # Parse HTML and convert to DOCX
    converter = HTMLToDocxConverter(doc)
    converter.feed(html_content)
    
    # Save to bytes
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    
    logger.info(f"DOCX generated: {len(buffer.getvalue())} bytes")
    return buffer.getvalue()


# ═══════════════════════════════════════════════════════════════════════
# HTML to PDF Converter (WeasyPrint)
# ═══════════════════════════════════════════════════════════════════════

def _extract_custom_css(html_content: str) -> tuple[str | None, str]:
    """
    If the HTML includes <style data-docv2>...</style>, extract it and return (css, body_html).
    Otherwise return (None, original_html).
    """
    match = re.findall(r"<style[^>]*data-docv2[^>]*>(.*?)</style>", html_content, flags=re.DOTALL | re.IGNORECASE)
    if not match:
        return None, html_content
    css = "\n".join(match).strip()
    body = re.sub(r"<style[^>]*data-docv2[^>]*>.*?</style>", "", html_content, flags=re.DOTALL | re.IGNORECASE)
    return css, body


def generate_pdf(html_content: str, title: str = "Document") -> bytes:
    """
    Generate proper PDF from HTML using WeasyPrint.
    NOT a screenshot - proper PDF rendering with page breaks!
    """
    logger.info(f"Generating PDF: {title}")

    # Preprocess HTML (handle mermaid diagrams and charts)
    html_content = preprocess_html_for_export(html_content)

    custom_css, body_html = _extract_custom_css(html_content)
    if custom_css:
        full_html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{title}</title>
    <style>
    {custom_css}
    </style>
</head>
<body>
    {body_html}
</body>
</html>
"""
    else:
        # Wrap HTML with default structure and styling
        full_html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{title}</title>
    <style>
        @page {{
            size: A4;
            margin: 2.5cm 2cm;
        }}
        
        body {{
            font-family: 'Calibri', 'Arial', sans-serif;
            font-size: 11pt;
            line-height: 1.5;
            color: #1a1a1a;
        }}
        
        h1 {{
            font-size: 24pt;
            font-weight: bold;
            color: #1a365d;
            margin: 24pt 0 12pt 0;
            page-break-after: avoid;
        }}
        
        h2 {{
            font-size: 18pt;
            font-weight: bold;
            color: #1a365d;
            margin: 18pt 0 10pt 0;
            page-break-after: avoid;
            page-break-before: always;
        }}
        
        h2:first-of-type {{
            page-break-before: auto;
        }}
        
        h3 {{
            font-size: 14pt;
            font-weight: bold;
            color: #2b6cb0;
            margin: 14pt 0 8pt 0;
            page-break-after: avoid;
        }}
        
        h4 {{
            font-size: 12pt;
            font-weight: bold;
            margin: 12pt 0 6pt 0;
            page-break-after: avoid;
        }}
        
        p {{
            margin: 0 0 10pt 0;
            text-align: justify;
        }}
        
        ul, ol {{
            margin: 10pt 0;
            padding-left: 24pt;
        }}
        
        li {{
            margin-bottom: 6pt;
        }}
        
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 12pt 0;
            page-break-inside: avoid;
        }}
        
        table th,
        table td {{
            border: 1px solid #ddd;
            padding: 8pt;
            text-align: left;
        }}
        
        table th {{
            background-color: #1a365d;
            color: white;
            font-weight: bold;
        }}
        
        .document-table {{
            width: 100%;
            border-collapse: collapse;
            margin: 12pt 0;
        }}
        
        .document-table th {{
            background-color: #1a365d;
            color: white;
            font-weight: bold;
            padding: 10pt;
        }}
        
        .document-table td {{
            padding: 8pt;
            border: 1px solid #ddd;
        }}
        
        .table-title {{
            font-weight: bold;
            margin-bottom: 6pt;
        }}
        
        .callout {{
            padding: 12pt;
            margin: 12pt 0;
            border-left: 4pt solid;
            page-break-inside: avoid;
        }}
        
        .callout-info {{
            border-left-color: #2196f3;
            background-color: #e3f2fd;
        }}
        
        .callout-success {{
            border-left-color: #4caf50;
            background-color: #e8f5e9;
        }}
        
        .callout-warning {{
            border-left-color: #ff9800;
            background-color: #fff3e0;
        }}
        
        .callout-danger {{
            border-left-color: #f44336;
            background-color: #ffebee;
        }}
        
        .code-block {{
            background-color: #f5f5f5;
            border: 1px solid #ddd;
            padding: 12pt;
            margin: 12pt 0;
            font-family: 'Courier New', monospace;
            font-size: 10pt;
            page-break-inside: avoid;
        }}
        
        blockquote {{
            margin: 12pt 0;
            padding: 12pt 18pt;
            border-left: 4pt solid #2b6cb0;
            background-color: #f9f9f9;
            font-style: italic;
            page-break-inside: avoid;
        }}
    </style>
</head>
<body>
    {html_content}
</body>
</html>
"""
    
    # Generate PDF using WeasyPrint
    pdf_bytes = HTML(string=full_html).write_pdf()
    
    logger.info(f"PDF generated: {len(pdf_bytes)} bytes")
    return pdf_bytes
