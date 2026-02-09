"""
Document Engine V2 - FastAPI Application

Endpoints:
- GET  /health              → Health check
- POST /generate-document   → Full document generation (AI + HTML + exports)
- POST /convert-document    → Upload & convert PDF/DOCX to HTML
"""

import io
import logging
from typing import List, Dict, Any

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .schemas import DocumentDSL, GenerateResponse, StylingOptions
from .schemas_v2 import DocumentV2, GenerateDocumentV2Request, GenerateDocumentV2Response
from .ai_generator import (
    generate_section_content,
    adapt_section_content,
    generate_slide_content,
    count_words,
    generate_document_content,
    split_wrapped_sections,
    fetch_web_research,
    generate_pptx_template,
    generate_blueprint_template,
)
from .document_builder import build_html_document
from .slide_generator import generate_pptx
from .export import export_pdf, export_docx

logging.basicConfig(
    level=logging.INFO,
    format="[DocEngine] %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("doc_engine.main")

app = FastAPI(title="Document Engine V2", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════
# Health
# ═══════════════════════════════════════════════════════════════════════

@app.get("/health")
def health_check() -> dict:
    from .config import settings
    return {
        "status": "ok",
        "service": "doc-engine-v2",
        "version": "1.0.0",
        "ai_available": settings.has_keys,
        "api_keys_count": len(settings.gemini_keys),
    }


# ═══════════════════════════════════════════════════════════════════════
# Document Generation
# ═══════════════════════════════════════════════════════════════════════

@app.post("/generate-document", response_model=GenerateResponse)
async def generate_document(payload: DocumentDSL) -> GenerateResponse:
    """
    Generate a complete document from a DSL payload.

    Processes each section according to its kind:
    - static:   Pass through content as-is
    - ai_adapt: Template substitution + optional AI fill
    - ai_text:  Full AI generation with continuation logic
    - ai_slide: AI-generated slide content (JSON)

    Then assembles HTML, and optionally exports to PDF/DOCX/PPTX.
    """
    try:
        processed_sections: List[Dict[str, Any]] = []
        slide_sections: List[Dict[str, Any]] = []

        blueprint = payload.blueprint
        gen_context = payload.context
        language = payload.language or "en-GB"

        # Optional single-call generation to reduce API requests
        use_v2 = getattr(payload, 'use_v2_schema', False)
        single_call = getattr(payload, 'single_call', False)
        single_call_split = getattr(payload, 'single_call_split', True)
        document_depth = getattr(payload, 'documentDepth', None)
        use_web_research = getattr(payload, 'use_web_research', False)
        research_query = getattr(payload, 'research_query', None)
        research_max_sources = getattr(payload, 'research_max_sources', 5)

        research_context = None
        if use_web_research:
            default_query = f"{payload.documentType} {payload.sector or ''}".strip()
            raw_research = await fetch_web_research(
                research_query or default_query,
                research_max_sources or 5,
            )
            if raw_research:
                from .config import settings as _cfg
                max_chars = _cfg.RESEARCH_CONTEXT_MAX_CHARS
                research_context = raw_research if len(raw_research) <= max_chars else (
                    raw_research[:max_chars] + "\n\n[... truncated for token efficiency]"
                )

        # Fast-path for inference: return raw JSON without HTML wrapping
        if str(payload.documentType).lower().strip() == "inference":
            # Expect a single ai_text section containing the inference prompt
            inference_section = next((s for s in payload.sections if s.kind == "ai_text"), None)
            if not inference_section:
                raise HTTPException(status_code=400, detail="Inference requires an ai_text section")
            logger.info("🚀 Inference fast-path: returning raw JSON (no HTML wrapping)")
            raw_json = await generate_section_content(
                inference_section,
                payload.documentType,
                blueprint,
                gen_context,
                language,
                use_v2_schema=use_v2,
                research_context=research_context,
            )
            logger.info("🔍 Inference output (first 500 chars): %s", raw_json[:500])
            return GenerateResponse(
                status="success",
                documentHtml=raw_json,
                wordCount=len(raw_json.split()),
            )

        single_call_html = None
        single_call_sections: List[Dict[str, str]] = []
        single_call_by_id: Dict[str, str] = {}
        single_call_order: List[str] = []

        ai_text_sections = [s for s in payload.sections if s.kind == "ai_text"]
        from .config import settings as _cfg
        max_for_single = _cfg.SINGLE_CALL_MAX_SECTIONS
        use_single_call = single_call and len(ai_text_sections) <= max_for_single
        if single_call and len(ai_text_sections) > max_for_single:
            logger.info(
                "Hybrid: using per-section (7+ sections). ai_text=%d, max=%d",
                len(ai_text_sections), max_for_single,
            )

        if use_single_call:
            if ai_text_sections:
                single_call_html, finish_reason = await generate_document_content(
                    ai_text_sections,
                    payload.documentType,
                    blueprint,
                    gen_context,
                    language,
                    use_v2_schema=use_v2,
                    wrap_sections=single_call_split,
                    research_context=research_context,
                    document_depth=document_depth,
                )
                if single_call_split and single_call_html:
                    single_call_sections = split_wrapped_sections(single_call_html)
                    single_call_by_id = {
                        s["id"]: s["html"] for s in single_call_sections if s.get("id")
                    }
                    single_call_order = [s["html"] for s in single_call_sections if s.get("html")]

                    # Per-section fallback on truncation: fill missing sections
                    if str(finish_reason).upper() == "MAX_TOKENS":
                        expected_ids = {s.id for s in ai_text_sections}
                        parsed_ids = set(single_call_by_id.keys())
                        missing_ids = expected_ids - parsed_ids
                        if missing_ids:
                            logger.info(
                                "Truncation fallback: generating %d missing section(s): %s",
                                len(missing_ids), sorted(missing_ids),
                            )
                            for section in ai_text_sections:
                                if section.id in missing_ids:
                                    html = await generate_section_content(
                                        section,
                                        payload.documentType,
                                        blueprint,
                                        gen_context,
                                        language,
                                        use_v2_schema=use_v2,
                                        research_context=research_context,
                                        document_depth=document_depth,
                                    )
                                    single_call_by_id[section.id] = html

        for section in payload.sections:
            sec_dict: Dict[str, Any] = {
                "id": section.id,
                "title": section.title,
                "kind": section.kind,
                "order": section.order,
                "headingLevel": section.headingLevel or "H2",
                "startsNewPage": section.startsNewPage or False,
                "excludeFromTOC": section.excludeFromTOC or False,
            }

            if section.kind == "static":
                sec_dict["content"] = section.content or {}

            elif section.kind == "ai_adapt":
                html = await adapt_section_content(
                    section, blueprint, gen_context
                )
                sec_dict["html"] = html

            elif section.kind == "ai_text":
                if use_single_call and single_call_split and single_call_sections:
                    html = single_call_by_id.get(section.id)
                    if not html and single_call_order:
                        html = single_call_order.pop(0)
                    if not html:
                        html = "<p><em>[Section content missing from single-call output]</em></p>"
                elif use_single_call and single_call_html:
                    # Fallback: use entire single-call HTML for the first ai_text section
                    html = single_call_html
                    single_call_html = None
                else:
                    html = await generate_section_content(
                        section,
                        payload.documentType,
                        blueprint,
                        gen_context,
                        language,
                        use_v2_schema=use_v2,
                        research_context=research_context,
                        document_depth=document_depth,
                    )
                sec_dict["html"] = html

            elif section.kind == "ai_slide":
                slides_list = await generate_slide_content(
                    section,
                    payload.documentType,
                    blueprint,
                    gen_context,
                    language,
                )
                # generate_slide_content returns a list of slides
                # Expand each slide into its own section for HTML rendering
                for i, slide_data in enumerate(slides_list):
                    slide_sec = {
                        "id": f"{section.id}-{i}",
                        "title": slide_data.get("title", f"Slide {i + 1}"),
                        "kind": "ai_slide",
                        "order": section.order,
                        "headingLevel": "H3",
                        "startsNewPage": False,
                        "excludeFromTOC": True if i > 0 else False,
                        "content": slide_data,
                    }
                    processed_sections.append(slide_sec)
                    slide_sections.append(slide_data)
                # Skip the normal append since we added sections above
                continue

            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown section kind: {section.kind}",
                )

            processed_sections.append(sec_dict)

        # Sort by order if specified, preserving original position as tiebreaker
        for idx, sec in enumerate(processed_sections):
            sec["_orig_idx"] = idx
        processed_sections.sort(
            key=lambda s: (s.get("order") or 0, s["_orig_idx"])
        )
        for sec in processed_sections:
            sec.pop("_orig_idx", None)

        # ── Build HTML ─────────────────────────────────────────
        html = build_html_document(
            payload.documentType,
            processed_sections,
            styling=payload.styling,
            gen_context=gen_context,
            metadata=payload.metadata,
        )
        # Apply heading numbering once on full document (avoids 0.x and repeats from per-section/chunk numbering)
        from .ai_generator import _fix_heading_numbering
        html = _fix_heading_numbering(html)

        word_count = count_words(html)

        # ── Export formats ─────────────────────────────────────
        output_formats = [f.lower() for f in payload.outputFormats]
        pptx_path = None
        pdf_path = None
        docx_path = None

        primary_colour = "#1a365d"
        accent_colour = "#2b6cb0"
        if payload.styling:
            if payload.styling.primaryColour:
                primary_colour = payload.styling.primaryColour
            if payload.styling.accentColour:
                accent_colour = payload.styling.accentColour

        if "pptx" in output_formats and slide_sections:
            pptx_path = generate_pptx(
                slide_sections,
                document_type=payload.documentType,
                primary_colour=primary_colour,
                accent_colour=accent_colour,
            )

        if "pdf" in output_formats:
            try:
                pdf_path = export_pdf(html)
            except RuntimeError as e:
                logger.warning("PDF export failed: %s", e)

        if "docx" in output_formats:
            try:
                docx_path = export_docx(html, payload.documentType)
            except RuntimeError as e:
                logger.warning("DOCX export failed: %s", e)

        logger.info(
            "Generated %s: %d words, %d sections, formats=%s",
            payload.documentType,
            word_count,
            len(processed_sections),
            output_formats,
        )

        return GenerateResponse(
            status="success",
            documentHtml=html,
            presentationFilePath=pptx_path,
            pdfFilePath=pdf_path,
            docxFilePath=docx_path,
            wordCount=word_count,
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Document generation failed")
        return GenerateResponse(
            status="error",
            error=str(exc) or "Unknown error during document generation",
        )


# ═══════════════════════════════════════════════════════════════════════
# File Download
# ═══════════════════════════════════════════════════════════════════════

@app.get("/download/{file_type}/{filename}")
async def download_file(file_type: str, filename: str):
    """Download a generated file (pdf, docx, pptx)."""
    from pathlib import Path
    from .config import settings

    file_path = Path(settings.OUTPUT_DIR) / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    media_types = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }

    return FileResponse(
        path=str(file_path),
        media_type=media_types.get(file_type, "application/octet-stream"),
        filename=filename,
    )


# ═══════════════════════════════════════════════════════════════════════
# PPTX Export from HTML (Direct)
# ═══════════════════════════════════════════════════════════════════════

from pydantic import BaseModel
from typing import List, Optional

class PPTXSlide(BaseModel):
    slide_number: int
    type: str
    title: str
    subtitle: Optional[str] = ""
    body: List[str] = []
    charts: List[dict] = []
    tables: List[dict] = []
    images: List[dict] = []
    notes: Optional[str] = ""

class PPTXExportRequest(BaseModel):
    slides: List[PPTXSlide]
    primary_colour: str = "#1a365d"
    accent_colour: str = "#2b6cb0"
    title: str = "Presentation"

@app.post("/generate-pptx")
async def generate_pptx_direct(payload: PPTXExportRequest):
    """Generate PPTX directly from slide data (for export from view page)."""
    try:
        logger.info(f"Received PPTX export request: {len(payload.slides)} slides, title='{payload.title}'")
        
        from .slide_generator import generate_pptx
        from fastapi.responses import Response
        from pathlib import Path
        
        # Sanitize title for filename
        safe_title = payload.title.replace('/', '-').replace('\\', '-').replace(':', '-')
        safe_title = ''.join(c for c in safe_title if c.isalnum() or c in (' ', '-', '_'))[:100]
        if not safe_title:
            safe_title = 'Presentation'
        
        logger.info(f"Sanitized title: '{safe_title}'")
        
        # Convert payload to expected format
        slides_data = []
        for slide in payload.slides:
            slide_dict = {
                "slide_number": slide.slide_number,
                "type": slide.type,
                "title": slide.title,
                "subtitle": slide.subtitle or "",
                "body": slide.body,
                "charts": slide.charts,
                "tables": slide.tables,
                "images": slide.images or [],
                "notes": slide.notes or ""
            }
            slides_data.append(slide_dict)
        
        logger.info(f"Processing {len(slides_data)} slides for PPTX generation")
        
        # Generate PPTX to temp file
        pptx_path = generate_pptx(
            slides=slides_data,
            document_type=safe_title,
            primary_colour=payload.primary_colour,
            accent_colour=payload.accent_colour,
            filename=f"{safe_title.replace(' ', '_')}.pptx"
        )
        
        logger.info(f"PPTX generated at: {pptx_path}")
        
        # Read the file and return as bytes
        with open(pptx_path, "rb") as f:
            pptx_bytes = f.read()
        
        logger.info(f"PPTX file size: {len(pptx_bytes)} bytes")
        
        # Clean up temp file
        Path(pptx_path).unlink(missing_ok=True)
        
        return Response(
            content=pptx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_title}.pptx"'
            }
        )
        
    except Exception as exc:
        logger.exception("PPTX export failed")
        raise HTTPException(status_code=500, detail=str(exc))


# ═══════════════════════════════════════════════════════════════════════
# AI PPTX Template Generation (centralized in doc_engine)
# ═══════════════════════════════════════════════════════════════════════

class GeneratePPTXTemplateRequest(BaseModel):
    prompt: str

@app.post("/generate-pptx-template")
async def generate_pptx_template_endpoint(payload: GeneratePPTXTemplateRequest) -> dict:
    """
    Generate a PPTX design template JSON using AI.
    Admin PPTX Designs page calls this directly (doc_engine does all AI heavy lifting).
    """
    try:
        content = await generate_pptx_template(payload.prompt)
        return {"content": content}
    except Exception as exc:
        logger.exception("PPTX template generation failed")
        raise HTTPException(status_code=500, detail=str(exc))


class GenerateBlueprintTemplateRequest(BaseModel):
    prompt: str


@app.post("/generate-blueprint-template")
async def generate_blueprint_template_endpoint(payload: GenerateBlueprintTemplateRequest) -> dict:
    """
    Generate a document blueprint JSON using AI.
    Admin Blueprints page calls this for AI Generate.
    """
    try:
        content = await generate_blueprint_template(payload.prompt)
        return {"content": content}
    except Exception as exc:
        logger.exception("Blueprint template generation failed")
        raise HTTPException(status_code=500, detail=str(exc))


# ═══════════════════════════════════════════════════════════════════════
# Document Conversion (PDF/DOCX upload → HTML)
# ═══════════════════════════════════════════════════════════════════════

@app.post("/convert-document")
async def convert_document(file: UploadFile = File(...)) -> dict:
    """Convert an uploaded PDF or DOCX file to HTML with formatting preserved."""
    try:
        filename = file.filename or ""
        content = await file.read()
        html = ""

        if filename.lower().endswith(".docx") or file.content_type in [
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ]:
            # Use mammoth for DOCX → HTML (preserves formatting!)
            import mammoth
            
            logger.info(f"Converting DOCX file: {filename}")
            result = mammoth.convert_to_html(io.BytesIO(content))
            raw_html = result.value
            
            # Wrap in document page div
            html = f'<div class="document-page" data-page="1">{raw_html}</div>'
            
            # Log any warnings
            if result.messages:
                for msg in result.messages:
                    logger.warning(f"Mammoth warning: {msg}")
            
            logger.info(f"DOCX converted: {len(html)} chars, {len(result.messages)} warnings")

        elif filename.lower().endswith(".pdf") or file.content_type == "application/pdf":
            # Use pdfplumber for PDF → HTML (better text extraction)
            import pdfplumber
            
            logger.info(f"Converting PDF file: {filename}")
            pdf_bytes = io.BytesIO(content)
            
            html_parts = []
            with pdfplumber.open(pdf_bytes) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    # Add page break marker (except for first page)
                    if page_num > 1:
                        html_parts.append('</div>')
                        html_parts.append(f'<div class="document-page" data-page="{page_num}">')
                    else:
                        html_parts.append(f'<div class="document-page" data-page="{page_num}">')
                    
                    # Extract text
                    text = page.extract_text() or ""
                    
                    # Extract tables
                    tables = page.extract_tables()
                    
                    # Convert text to paragraphs
                    if text.strip():
                        lines = text.split('\n')
                        for line in lines:
                            line = line.strip()
                            if not line:
                                continue
                            # Detect headings (ALL CAPS, short lines)
                            if len(line) < 100 and line.isupper() and len(line.split()) < 10:
                                html_parts.append(f"<h2>{line}</h2>")
                            else:
                                html_parts.append(f"<p>{line}</p>")
                    
                    # Convert tables to HTML
                    for table_idx, table in enumerate(tables):
                        if not table:
                            continue
                        html_parts.append("<table>")
                        html_parts.append("<thead><tr>")
                        # First row is header
                        if table:
                            for cell in table[0]:
                                cell_text = str(cell) if cell else ""
                                html_parts.append(f"<th>{cell_text}</th>")
                        html_parts.append("</tr></thead>")
                        html_parts.append("<tbody>")
                        # Rest are data rows
                        for row in table[1:]:
                            html_parts.append("<tr>")
                            for cell in row:
                                cell_text = str(cell) if cell else ""
                                html_parts.append(f"<td>{cell_text}</td>")
                            html_parts.append("</tr>")
                        html_parts.append("</tbody></table>")
                
                # Close last page div
                html_parts.append('</div>')
            
            html = "\n".join(html_parts)
            logger.info(f"PDF converted: {len(pdf.pages)} pages, {len(html)} chars")

        else:
            return {"status": "error", "error": "Unsupported file type. Please upload PDF or DOCX."}

        if not html or not html.strip():
            return {"status": "error", "error": "No content could be extracted from the file"}

        return {"status": "success", "html": html}

    except Exception as exc:
        logger.exception("Document conversion failed")
        return {
            "status": "error",
            "error": str(exc) or "Failed to convert document",
        }


# ═══════════════════════════════════════════════════════════════════════
# Document V2 Generation
# ═══════════════════════════════════════════════════════════════════════

@app.post("/generate-document-v2", response_model=GenerateDocumentV2Response)
async def generate_document_v2_endpoint(request: GenerateDocumentV2Request):
    """
    Generate a document using V2 schema with enhanced features.
    
    For now, returns a sample document. AI generation coming in Phase 2.
    """
    try:
        from .document_builder_v2 import build_document_html_v2
        from .schemas_v2 import (
            DocumentV2,
            DocumentMetadata,
            FrontMatter,
            CoverPage,
            DocumentSection,
            ParagraphContent,
            BulletListContent,
            ListItem,
            Footer,
        )
        from datetime import datetime
        
        logger.info(f"Generating V2 document: {request.document_type}")
        
        # For now, create a sample document
        # AI generation will be added in Phase 2
        today = datetime.now().strftime("%Y-%m-%d")
        
        document = DocumentV2(
            metadata=DocumentMetadata(
                title=f"{request.document_type}: {request.prompt[:50]}",
                author=request.author or "User",
                organization=request.organization or "",
                version="1.0",
                status="Draft",
                created_date=today,
                last_updated=today,
                tags=[request.document_type.lower()],
                category=request.document_type
            ),
            front_matter=FrontMatter(
                cover_page=CoverPage(
                    title=f"{request.document_type}",
                    subtitle=request.prompt[:100],
                    author=request.author or "User",
                    organization=request.organization or "",
                    date=datetime.now().strftime("%B %d, %Y")
                ),
                document_control=None,
                table_of_contents=request.include_toc if request.include_toc is not None else True,
                list_of_figures=False,
                list_of_tables=False,
                executive_summary=None
            ),
            sections=[
                DocumentSection(
                    id="section-intro",
                    heading="H1",
                    title="1. Introduction",
                    number="1",
                    start_on_new_page=False,
                    content=[
                        ParagraphContent(
                            type="paragraph",
                            text=f"This document addresses: {request.prompt}",
                            alignment="left",
                            indent=False
                        ),
                        BulletListContent(
                            type="bullet_list",
                            items=[
                                ListItem(text="Key objectives and goals", sub_items=[]),
                                ListItem(text="Implementation strategy", sub_items=[]),
                                ListItem(text="Expected outcomes", sub_items=[])
                            ],
                            style="disc"
                        )
                    ]
                )
            ],
            appendices=[],
            footer=Footer(
                page_numbers=True,
                page_number_position="bottom-right",
                confidentiality="",
                footer_text="",
                show_date=False
            ),
            styling=request.styling
        )
        
        # Build HTML
        html = build_document_html_v2(document)
        
        # Count words (rough estimate)
        import re
        text_content = re.sub(r'<[^>]+>', '', html)
        word_count = len(text_content.split())
        
        logger.info(f"V2 document generated: {word_count} words")
        
        return GenerateDocumentV2Response(
            status="success",
            document=document,
            html=html,
            error=None,
            word_count=word_count
        )
        
    except Exception as exc:
        logger.exception("V2 document generation failed")
        return GenerateDocumentV2Response(
            status="error",
            document=None,
            html=None,
            error=str(exc) or "Failed to generate document",
            word_count=0
        )


# ═══════════════════════════════════════════════════════════════════════
# Proper PDF/DOCX Export (NOT screenshots!)


# ═══════════════════════════════════════════════════════════════════════
# Proper PDF/DOCX Export (NOT screenshots!)
# ═══════════════════════════════════════════════════════════════════════

from .export_generators import generate_docx, generate_pdf
from pydantic import BaseModel
import re

class ExportRequest(BaseModel):
    html: str
    title: str

@app.post("/export-pdf")
async def export_pdf_endpoint(request: ExportRequest):
    """
    Generate proper PDF from HTML using WeasyPrint.
    NOT a browser screenshot - real PDF rendering!
    """
    try:
        logger.info(f"PDF export request: {request.title}")
        
        # Generate PDF using WeasyPrint
        pdf_bytes = generate_pdf(request.html, request.title)
        
        # Return as downloadable file
        from fastapi.responses import Response
        
        # Sanitize filename
        filename = re.sub(r'[^a-z0-9]', '_', request.title.lower())[:100] + '.pdf'
        
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
    except Exception as exc:
        logger.exception("PDF export failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/export-docx")
async def export_docx_endpoint(request: ExportRequest):
    """
    Generate proper DOCX from HTML using python-docx.
    NOT HTML wrapped in Word tags - native Word format!
    """
    try:
        logger.info(f"DOCX export request: {request.title}")
        
        # Generate DOCX using python-docx
        docx_bytes = generate_docx(request.html, request.title)
        
        # Return as downloadable file
        from fastapi.responses import Response
        
        # Sanitize filename
        filename = re.sub(r'[^a-z0-9]', '_', request.title.lower())[:100] + '.docx'
        
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
    except Exception as exc:
        logger.exception("DOCX export failed")
        raise HTTPException(status_code=500, detail=str(exc))
