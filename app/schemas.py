"""
Document Engine V2 - Pydantic schemas for the Document DSL.

The DSL carries the full blueprint context from TypeScript so the Python engine
has everything it needs to generate high-quality documents without duplicating
blueprint logic.
"""

from typing import List, Optional, Literal, Dict, Any, Union
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Section kinds
# ---------------------------------------------------------------------------
SectionKind = Literal["static", "ai_adapt", "ai_text", "ai_slide"]

ContentType = Literal[
    "PROSE", "TABLE", "COVER", "TOC", "APPENDIX",
    "HEADING", "LIST_BULLET", "LIST_NUMBERED",
]


# ---------------------------------------------------------------------------
# Styling & metadata
# ---------------------------------------------------------------------------
# Known geometry styles (document_builder has SVG for these). Custom values fall back to "triangles".
KNOWN_GEOMETRY_STYLES = {"triangles", "circles", "diagonal", "blocks", "waves", "hexagon"}


class StylingOptions(BaseModel):
    font: Optional[str] = "Inter"
    pageSize: Optional[str] = "A4"
    includeTOC: Optional[bool] = True
    pageNumbers: Optional[bool] = True
    coverPage: Optional[bool] = False
    primaryColour: Optional[str] = None
    accentColour: Optional[str] = None
    # Accept any string; unknown values fall back to "triangles" in document_builder
    geometryStyle: Optional[str] = None
    # Extensible: Admin JSON - layouts, geometry per slide, accent arrangement
    layoutConfig: Optional[Dict[str, Any]] = None
    geometryPerSlideType: Optional[Dict[str, str]] = None
    accentArrangement: Optional[str] = None
    extendedConfig: Optional[Dict[str, Any]] = None


class DocumentMetadata(BaseModel):
    templateId: Optional[str] = None
    version: Optional[str] = None
    status: Optional[str] = None
    tags: Optional[List[str]] = None
    ownerOrg: Optional[str] = None


# ---------------------------------------------------------------------------
# Enhanced Presentation Schema (New Format)
# ---------------------------------------------------------------------------
class PresentationMetadata(BaseModel):
    """Presentation-level metadata"""
    title: str
    author: Optional[str] = None
    organization: Optional[str] = None
    date: Optional[str] = None


class TableData(BaseModel):
    """Table structure for data-driven slides"""
    title: Optional[str] = None
    columns: List[str]
    rows: List[List[str]]


class ChartDataset(BaseModel):
    """Dataset for charts"""
    label: str
    data: List[float]
    backgroundColor: Optional[Union[str, List[str]]] = None
    borderColor: Optional[str] = None
    borderWidth: Optional[int] = None


class ChartData(BaseModel):
    """Chart/graph visualization"""
    type: Literal["bar", "line", "pie", "doughnut", "area"]
    title: Optional[str] = None
    data: Dict[str, Any]  # {labels: [], datasets: []}
    config: Optional[Dict[str, Any]] = None


class DiagramData(BaseModel):
    """Diagram (Mermaid.js syntax)"""
    type: Literal["flowchart", "sequence", "gantt", "class", "state"]
    title: Optional[str] = None
    content: str  # Mermaid syntax


class IconData(BaseModel):
    """Icon decoration"""
    name: str
    placement: Optional[str] = None
    size: Optional[int] = None
    color: Optional[str] = None


class ImageData(BaseModel):
    """Image/visual element for slides"""
    url: str
    alt: Optional[str] = None
    caption: Optional[str] = None
    width: Optional[str] = None  # e.g. "50%", "300px"
    height: Optional[str] = None


class SlideDataEnhanced(BaseModel):
    """Enhanced slide format with tables and images support"""
    slide_number: int
    type: Literal["cover", "agenda", "toc", "content", "conclusion"]
    title: str
    subtitle: Optional[str] = None  # cover slides
    body: List[str] = Field(default_factory=list)  # flexible content array
    tables: Optional[List[TableData]] = None  # content slides with structured data
    charts: Optional[List[ChartData]] = None  # data visualizations
    diagrams: Optional[List[DiagramData]] = None  # flowcharts, process diagrams
    icons: Optional[List[IconData]] = None  # decorative icons
    images: Optional[List[ImageData]] = None  # slides with visuals
    notes: str = ""  # speaker notes


class PresentationEnhanced(BaseModel):
    """Complete presentation in enhanced format"""
    metadata: PresentationMetadata
    slides: List[SlideDataEnhanced]


# ---------------------------------------------------------------------------
# Generation context - org & user info passed from TypeScript orchestrator
# ---------------------------------------------------------------------------
class GenerationContext(BaseModel):
    organizationId: Optional[str] = None
    orgName: Optional[str] = None
    userId: Optional[str] = None
    userName: Optional[str] = None
    industry: Optional[str] = None
    documentTitle: Optional[str] = None
    version: Optional[str] = None
    status: Optional[str] = None
    generatedAt: Optional[str] = None


# ---------------------------------------------------------------------------
# Blueprint context - the specialist "personality" for AI generation
# ---------------------------------------------------------------------------
class BlueprintContext(BaseModel):
    """Carries the full blueprint specialist prompt context from TypeScript."""
    persona: Optional[str] = None
    audienceDesc: Optional[str] = None
    guidelines: Optional[Union[str, List[str]]] = None
    antiPatterns: Optional[List[str]] = None
    qualityChecks: Optional[List[str]] = None
    defaultSpelling: Optional[str] = "en-GB"
    defaultSector: Optional[str] = None
    defaultJurisdiction: Optional[str] = None
    framework: Optional[str] = None
    estimatedWords: Optional[int] = None
    estimatedPages: Optional[int] = None


# ---------------------------------------------------------------------------
# Section definition
# ---------------------------------------------------------------------------
class Section(BaseModel):
    id: str
    title: str
    kind: SectionKind
    order: Optional[int] = None
    contentType: Optional[ContentType] = "PROSE"
    headingLevel: Optional[str] = "H2"
    required: Optional[bool] = True
    excludeFromTOC: Optional[bool] = False
    startsNewPage: Optional[bool] = False

    # For 'static' sections - fixed content dict
    content: Optional[Dict[str, Any]] = None

    # For 'ai_adapt' sections - template with {variable} placeholders
    adaptTemplate: Optional[str] = None
    adaptVariables: Optional[Dict[str, str]] = None

    # For 'ai_text' sections - full AI generation
    prompt: Optional[str] = None
    aiPromptTemplate: Optional[str] = None
    outputGuidelines: Optional[str] = None
    minWords: Optional[int] = None
    maxWords: Optional[int] = None
    requiredInputValues: Optional[Dict[str, Any]] = None

    # For 'ai_slide' sections
    slideLayout: Optional[str] = "title_content"
    bulletCount: Optional[int] = None


# ---------------------------------------------------------------------------
# Top-level Document DSL payload
# ---------------------------------------------------------------------------
class DocumentDSL(BaseModel):
    documentType: str
    sector: Optional[str] = None
    language: Optional[str] = "en-GB"
    outputFormats: List[str] = Field(default_factory=lambda: ["html"])
    targetWordCount: Optional[int] = None
    documentDepth: Optional[str] = None  # "brief" | "concise" | "full" - affects chart/table requirements
    use_v2_schema: Optional[bool] = False  # Enable rich content types (tables, callouts, etc.)
    # If true, generate all AI text sections in a single AI call
    single_call: Optional[bool] = False
    # If true, require AI to wrap each section for local splitting
    single_call_split: Optional[bool] = True
    # Web research settings (optional)
    use_web_research: Optional[bool] = False
    research_query: Optional[str] = None
    research_max_sources: Optional[int] = 5

    metadata: Optional[DocumentMetadata] = None
    styling: Optional[StylingOptions] = None
    blueprint: Optional[BlueprintContext] = None
    context: Optional[GenerationContext] = None

    sections: List[Section]


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------
class GenerateResponse(BaseModel):
    status: Literal["success", "error"]
    documentHtml: Optional[str] = None
    presentationFilePath: Optional[str] = None
    pdfFilePath: Optional[str] = None
    docxFilePath: Optional[str] = None
    wordCount: Optional[int] = None
    error: Optional[str] = None
