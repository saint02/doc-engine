"""
Enhanced Document Schema V2 - Pydantic Models

Supports professional document generation with:
- Front matter (cover, TOC, version control, approvals)
- Flexible content types (paragraphs, lists, tables, figures, callouts, code, quotes)
- Document control and versioning
- Auto-generation features
- Export to HTML, DOCX, PDF
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Union, Literal
from datetime import datetime

# ═══════════════════════════════════════════════════════════════════════
# Metadata & Front Matter
# ═══════════════════════════════════════════════════════════════════════

class DocumentMetadata(BaseModel):
    """Document metadata and properties."""
    title: str
    author: str
    organization: str = ""
    version: str = "1.0"
    status: Literal["Draft", "In Review", "Approved", "Published", "Archived"] = "Draft"
    created_date: str
    last_updated: str
    tags: List[str] = []
    category: str = "General"

class CoverPage(BaseModel):
    """Cover page content."""
    title: str
    subtitle: Optional[str] = ""
    author: str
    organization: Optional[str] = ""
    date: str
    logo_url: Optional[str] = None  # URL or base64 image

class VersionHistoryEntry(BaseModel):
    """Single version history entry."""
    version: str
    date: str
    author: str = ""
    changes: str

class ApprovalEntry(BaseModel):
    """Document approval record."""
    name: str
    role: str
    date: str
    status: Literal["Pending", "Approved", "Rejected"] = "Pending"
    comments: Optional[str] = ""

class DocumentControl(BaseModel):
    """Document control information."""
    version_history: List[VersionHistoryEntry] = []
    approvals: List[ApprovalEntry] = []
    review_cycle: Optional[str] = ""  # e.g., "Quarterly", "Annual"
    next_review_date: Optional[str] = ""

class FrontMatter(BaseModel):
    """Document front matter."""
    cover_page: CoverPage
    document_control: Optional[DocumentControl] = None
    table_of_contents: bool = True
    list_of_figures: bool = False
    list_of_tables: bool = False
    executive_summary: Optional[str] = None

# ═══════════════════════════════════════════════════════════════════════
# Content Blocks
# ═══════════════════════════════════════════════════════════════════════

class ParagraphContent(BaseModel):
    """Paragraph text block."""
    type: Literal["paragraph"] = "paragraph"
    text: str
    alignment: Literal["left", "center", "right", "justify"] = "left"
    indent: bool = False

class ListItem(BaseModel):
    """List item with optional nested sub-items."""
    text: str
    sub_items: List['ListItem'] = []

# Fix forward reference
ListItem.model_rebuild()

class BulletListContent(BaseModel):
    """Unordered (bullet) list."""
    type: Literal["bullet_list"] = "bullet_list"
    items: List[ListItem]
    style: Literal["disc", "circle", "square"] = "disc"

class NumberedListContent(BaseModel):
    """Ordered (numbered) list."""
    type: Literal["numbered_list"] = "numbered_list"
    items: List[ListItem]
    start_number: int = 1
    style: Literal["decimal", "roman", "alpha"] = "decimal"

class TableContent(BaseModel):
    """Table with headers and rows."""
    type: Literal["table"] = "table"
    title: Optional[str] = ""
    id: Optional[str] = None  # For cross-referencing
    columns: List[str]
    column_widths: Optional[List[str]] = None  # e.g., ["30%", "70%"]
    rows: List[List[str]]
    header_style: Literal["primary", "secondary", "minimal"] = "primary"
    striped: bool = True

class FigureContent(BaseModel):
    """Figure/image with caption."""
    type: Literal["figure"] = "figure"
    id: Optional[str] = None  # For cross-referencing
    src: Optional[str] = None  # Image URL or base64 data URI
    alt: str = ""
    description: str = ""
    caption: str
    width: str = "100%"  # e.g., "100%", "500px", "80%"
    alignment: Literal["left", "center", "right"] = "center"

class CalloutContent(BaseModel):
    """Callout/alert box."""
    type: Literal["callout"] = "callout"
    style: Literal["info", "success", "warning", "danger", "note"] = "info"
    title: Optional[str] = None
    text: str
    icon: bool = True

class CodeBlockContent(BaseModel):
    """Code block with syntax highlighting."""
    type: Literal["code_block"] = "code_block"
    language: str = "text"  # e.g., "python", "javascript", "json"
    code: str
    title: Optional[str] = None
    line_numbers: bool = False

class QuoteContent(BaseModel):
    """Block quote."""
    type: Literal["quote"] = "quote"
    text: str
    attribution: Optional[str] = None  # Author or source
    style: Literal["simple", "fancy", "bordered"] = "simple"

class HorizontalRuleContent(BaseModel):
    """Horizontal divider line."""
    type: Literal["horizontal_rule"] = "horizontal_rule"
    style: Literal["solid", "dashed", "dotted"] = "solid"

class PageBreakContent(BaseModel):
    """Explicit page break."""
    type: Literal["page_break"] = "page_break"
    style: Literal["normal", "chapter", "section"] = "normal"

class ReferenceContent(BaseModel):
    """Cross-reference to table, figure, or section."""
    type: Literal["reference"] = "reference"
    ref_type: Literal["table", "figure", "section", "appendix"]
    ref_id: str  # ID of the referenced item
    text: Optional[str] = None  # Custom text (auto-generates if None)

class SpacerContent(BaseModel):
    """Vertical spacing."""
    type: Literal["spacer"] = "spacer"
    height: str = "24px"  # e.g., "24px", "2rem"

class PlaceholderContent(BaseModel):
    """Placeholder for AI_WRITE, AI_ADAPT, or USER_INPUT; replaced during fill step."""
    type: Literal["placeholder"] = "placeholder"
    placeholder_type: Literal["AI_WRITE", "AI_ADAPT", "USER_INPUT"]
    key: str
    format: Literal["paragraph", "bullets"] = "paragraph"  # bullets -> BulletListContent when value is list

# Union of all content types
ContentBlock = Union[
    ParagraphContent,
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
    PlaceholderContent,
]

# ═══════════════════════════════════════════════════════════════════════
# Sections & Structure
# ═══════════════════════════════════════════════════════════════════════

class DocumentSection(BaseModel):
    """Document section with heading and content."""
    id: Optional[str] = None  # For cross-referencing
    heading: Literal["H1", "H2", "H3", "H4", "H5", "H6"]
    title: str
    number: Optional[str] = None  # e.g., "1.", "1.1", "A."
    start_on_new_page: bool = False
    content: List[ContentBlock]

class Appendix(BaseModel):
    """Appendix section."""
    id: Optional[str] = None  # For cross-referencing
    letter: str  # e.g., "A", "B", "C"
    title: str
    start_on_new_page: bool = True
    content: List[ContentBlock]

# ═══════════════════════════════════════════════════════════════════════
# Footer & Styling
# ═══════════════════════════════════════════════════════════════════════

class Footer(BaseModel):
    """Document footer configuration."""
    page_numbers: bool = True
    page_number_position: Literal["bottom-right", "bottom-center", "bottom-left"] = "bottom-right"
    confidentiality: Optional[str] = ""  # e.g., "Confidential", "Internal Use Only"
    footer_text: Optional[str] = ""  # e.g., "© 2026 ABC Corp"
    show_date: bool = False

class LayoutRules(BaseModel):
    """Global layout rules. Defaults ensure consultant-grade output."""
    start_h1_on_new_page: bool = True  # H1 sections (except first) start on new page

class StylingOptions(BaseModel):
    """Document styling and theme options."""
    primary_color: str = "#1a365d"
    accent_color: str = "#2b6cb0"
    font_family: str = "Arial, sans-serif"
    font_size: str = "14px"
    line_height: str = "1.6"
    page_size: Literal["A4", "Letter", "Legal"] = "A4"
    page_orientation: Literal["portrait", "landscape"] = "portrait"
    margins: str = "80px 60px"  # top/bottom left/right

# ═══════════════════════════════════════════════════════════════════════
# Main Document
# ═══════════════════════════════════════════════════════════════════════

class DocumentV2(BaseModel):
    """Complete document structure."""
    metadata: DocumentMetadata
    front_matter: FrontMatter
    sections: List[DocumentSection]
    appendices: List[Appendix] = []
    footer: Footer
    styling: Optional[StylingOptions] = None
    layout_rules: Optional[LayoutRules] = None  # If None, defaults: start_h1_on_new_page=True

# ═══════════════════════════════════════════════════════════════════════
# API Request/Response
# ═══════════════════════════════════════════════════════════════════════

class GenerateDocumentV2Request(BaseModel):
    """Request to generate a document."""
    document_type: str = Field(..., description="Type of document (e.g., 'Business Plan', 'Technical Report')")
    prompt: str = Field(..., description="User prompt describing the document content")
    include_cover: bool = True
    include_toc: bool = True
    include_version_control: bool = False
    author: str = "User"
    organization: str = ""
    styling: Optional[StylingOptions] = None

class GenerateDocumentV2Response(BaseModel):
    """Response with generated document."""
    status: Literal["success", "error"]
    document: Optional[DocumentV2] = None
    html: Optional[str] = None
    error: Optional[str] = None
    word_count: int = 0
