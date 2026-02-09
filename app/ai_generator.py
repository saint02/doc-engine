"""
Document Engine V2 - AI Generator

Real Gemini API integration with:
- Multi-key rotation with exponential backoff
- Token budgeting per section (word-to-token ratio)
- Continuation logic for short responses (up to 6 attempts)
- Truncation detection and completion (up to 2 attempts)
- Blueprint-aware prompt construction
- Markdown-to-HTML cleanup
"""

import re
import json
import asyncio
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List, Tuple

import httpx

from .config import settings
from .schemas import Section, BlueprintContext, GenerationContext

logger = logging.getLogger("doc_engine.ai")


# ═══════════════════════════════════════════════════════════════════════
# Key rotation
# ═══════════════════════════════════════════════════════════════════════

class KeyRotator:
    """Round-robin API key rotation with backoff on quota errors."""

    def __init__(self, keys: List[str]):
        self._keys = keys
        self._index = 0

    @property
    def current(self) -> str:
        if not self._keys:
            raise RuntimeError("No Gemini API keys configured")
        return self._keys[self._index % len(self._keys)]

    def rotate(self):
        if self._keys:
            self._index = (self._index + 1) % len(self._keys)

    @property
    def count(self) -> int:
        return len(self._keys)


_rotator = KeyRotator(settings.gemini_keys)


# ═══════════════════════════════════════════════════════════════════════
# Low-level Gemini call
# ═══════════════════════════════════════════════════════════════════════

async def _create_cached_content(
    system_prompt: str,
    api_key: str,
    model: str,
) -> Optional[str]:
    """
    Create a cached content entry for system prompt. Returns cache name or None.
    Min ~1024 tokens for Flash models; we require ~1500 chars (~400+ tokens) as rough minimum.
    """
    if len(system_prompt) < 1500:
        return None
    model_name = model if model.startswith("models/") else f"models/{model}"
    url = f"{settings.GEMINI_API_BASE}/cachedContents?key={api_key}"
    body = {
        "model": model_name,
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "ttl": "600s",  # 10 min
        "displayName": "doc-engine-system",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=body)
            if resp.status_code != 200:
                logger.debug("Context cache create failed: %s %s", resp.status_code, resp.text[:200])
                return None
            data = resp.json()
            name = data.get("name")
            if name:
                logger.info("Context cache created: %s", name[:60] + "..." if len(name) > 60 else name)
            return name
    except Exception as e:
        logger.debug("Context cache create error: %s", e)
        return None


async def _call_gemini(
    *,
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int = settings.DEFAULT_MAX_OUTPUT_TOKENS,
    temperature: float = settings.DEFAULT_TEMPERATURE,
) -> Tuple[str, str]:
    """
    Call Gemini API with key rotation and retry.
    Returns (text, finish_reason).
    """
    last_error: Optional[Exception] = None
    attempts = max(_rotator.count, settings.GEMINI_MAX_RETRIES)

    for attempt in range(attempts):
        api_key = _rotator.current
        model = settings.GEMINI_MODEL
        url = (
            f"{settings.GEMINI_API_BASE}/models/{model}"
            f":generateContent?key={api_key}"
        )

        cache_name: Optional[str] = None
        if settings.USE_CONTEXT_CACHE and len(system_prompt) >= 1500:
            cache_name = await _create_cached_content(system_prompt, api_key, model)

        if cache_name:
            body = {
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "cachedContent": cache_name,
                "generationConfig": {
                    "maxOutputTokens": max_output_tokens,
                    "temperature": temperature,
                },
            }
        else:
            body = {
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "generationConfig": {
                    "maxOutputTokens": max_output_tokens,
                    "temperature": temperature,
                },
            }

        try:
            async with httpx.AsyncClient(timeout=settings.GEMINI_TIMEOUT) as client:
                resp = await client.post(url, json=body)

                if resp.status_code == 429 or (
                    resp.status_code >= 400
                    and "quota" in resp.text.lower()
                ):
                    logger.warning(
                        "Quota hit on key #%d, rotating...", _rotator._index
                    )
                    _rotator.rotate()
                    await asyncio.sleep(min(2 ** attempt, 30))
                    continue

                resp.raise_for_status()
                data = resp.json()

                candidates = data.get("candidates", [])
                if not candidates:
                    raise RuntimeError("Gemini returned no candidates")

                candidate = candidates[0]
                text = ""
                for part in candidate.get("content", {}).get("parts", []):
                    text += part.get("text", "")

                finish_reason = candidate.get("finishReason", "STOP")
                return text.strip(), finish_reason

        except httpx.HTTPStatusError as e:
            logger.error("Gemini HTTP error: %s", e.response.status_code)
            last_error = e
            _rotator.rotate()
            await asyncio.sleep(min(2 ** attempt, 30))

        except (httpx.TimeoutException, httpx.ConnectError) as e:
            logger.error("Gemini timeout/connect error: %s", e)
            last_error = e
            _rotator.rotate()
            await asyncio.sleep(min(2 ** attempt, 30))

    raise RuntimeError(f"All Gemini API attempts failed: {last_error}")


# ═══════════════════════════════════════════════════════════════════════
# Word counting & text utilities
# ═══════════════════════════════════════════════════════════════════════

def count_words(html: str) -> int:
    """Count words after stripping HTML tags."""
    text = re.sub(r"<[^>]*>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()
    return len(text.split()) if text else 0


def _strip_code_fences(text: str) -> str:
    """Remove markdown code block wrappers."""
    text = re.sub(r"^```(?:html)?\s*\n?", "", text.strip())
    text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


def _apply_section_token_cap(section: Section, max_tokens: int) -> int:
    """Cap token budget based on section content type for cleaner output."""
    try:
        content_type = (section.contentType or "PROSE").upper()
    except Exception:
        content_type = "PROSE"
    cap = settings.SECTION_TOKEN_CAPS.get(content_type)
    if cap:
        return min(max_tokens, cap)
    return max_tokens


def _wrap_mermaid_blocks(html: str) -> str:
    """Wrap raw mermaid/gantt blocks in <div class="mermaid"> so Mermaid.js can render them."""
    # 1. ```mermaid ... ``` or ```gantt ... ``` → <div class="mermaid">...</div>
    def replacer(m: re.Match) -> str:
        content = m.group(1).strip()
        return f'<div class="mermaid">\n{content}\n</div>'

    html = re.sub(
        r"```(?:mermaid|gantt)\s*\n([\s\S]*?)```",
        replacer,
        html,
        flags=re.IGNORECASE,
    )
    return html


def _trim_html_to_word_limit(html: str, max_words: int) -> str:
    """Trim HTML to a maximum word count while preserving tag structure."""
    if max_words <= 0:
        return html

    tag_re = re.compile(r"(<[^>]+>)")
    tokens = tag_re.split(html)
    out: List[str] = []
    open_tags: List[str] = []
    word_count = 0

    def is_self_closing(tag: str) -> bool:
        return bool(re.match(r"<(br|hr|img|meta|link|input)(\s|/|>)", tag, re.I)) or tag.endswith("/>")

    def tag_name(tag: str) -> Optional[str]:
        m = re.match(r"</?\s*([a-zA-Z0-9]+)", tag)
        return m.group(1).lower() if m else None

    for token in tokens:
        if token.startswith("<"):
            name = tag_name(token)
            if name:
                if token.startswith("</"):
                    if name in open_tags:
                        # close tags up to this one
                        while open_tags:
                            t = open_tags.pop()
                            out.append(f"</{t}>")
                            if t == name:
                                break
                    else:
                        out.append(token)
                else:
                    out.append(token)
                    if not is_self_closing(token):
                        open_tags.append(name)
            else:
                out.append(token)
        else:
            if word_count >= max_words:
                continue
            words = re.findall(r"\S+", token)
            if not words:
                out.append(token)
                continue
            remaining = max_words - word_count
            if len(words) <= remaining:
                out.append(token)
                word_count += len(words)
            else:
                # trim text to remaining words
                trimmed_words = words[:remaining]
                # rebuild with spaces from original token (simple join)
                out.append(" ".join(trimmed_words))
                word_count = max_words

    # close any remaining open tags
    while open_tags:
        out.append(f"</{open_tags.pop()}>")

    return "".join(out).strip()


# ═══════════════════════════════════════════════════════════════════════
# Markdown → HTML conversion
# ═══════════════════════════════════════════════════════════════════════

def markdown_to_html(text: str) -> str:
    """Convert common markdown patterns to HTML."""
    # Headers (process longest first to avoid partial matches)
    text = re.sub(r"^######\s+(.+)$", r"<h6>\1</h6>", text, flags=re.MULTILINE)
    text = re.sub(r"^#####\s+(.+)$", r"<h5>\1</h5>", text, flags=re.MULTILINE)
    text = re.sub(r"^####\s+(.+)$", r"<h4>\1</h4>", text, flags=re.MULTILINE)
    text = re.sub(r"^###\s+(.+)$", r"<h3>\1</h3>", text, flags=re.MULTILINE)
    text = re.sub(r"^##\s+(.+)$", r"<h2>\1</h2>", text, flags=re.MULTILINE)
    text = re.sub(r"^#\s+(.+)$", r"<h1>\1</h1>", text, flags=re.MULTILINE)

    # Bold / Italic
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"<em>\1</em>", text)

    # Lists - process line by line
    lines = text.split("\n")
    result: List[str] = []
    in_ul = False
    in_ol = False

    for line in lines:
        stripped = line.strip()

        ul_match = re.match(r"^[-*]\s+(.+)$", stripped)
        ol_match = re.match(r"^\d+[.)]\s+(.+)$", stripped)

        if ul_match:
            if in_ol:
                result.append("</ol>")
                in_ol = False
            if not in_ul:
                result.append("<ul>")
                in_ul = True
            result.append(f"<li>{ul_match.group(1)}</li>")
        elif ol_match:
            if in_ul:
                result.append("</ul>")
                in_ul = False
            if not in_ol:
                result.append("<ol>")
                in_ol = True
            result.append(f"<li>{ol_match.group(1)}</li>")
        else:
            if in_ul:
                result.append("</ul>")
                in_ul = False
            if in_ol:
                result.append("</ol>")
                in_ol = False
            result.append(line)

    if in_ul:
        result.append("</ul>")
    if in_ol:
        result.append("</ol>")

    text = "\n".join(result)

    # Paragraphs: double newlines -> <p> tags (only for non-HTML content)
    paragraphs = re.split(r"\n{2,}", text)
    wrapped: List[str] = []
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        if re.match(r"^<(h[1-6]|ul|ol|li|p|div|table|blockquote|section)", p):
            wrapped.append(p)
        else:
            wrapped.append(f"<p>{p}</p>")

    return "\n".join(wrapped)


# ═══════════════════════════════════════════════════════════════════════
# Truncation detection
# ═══════════════════════════════════════════════════════════════════════

def detect_truncation(html: str) -> Dict[str, Any]:
    """Detect if AI output was truncated mid-document."""
    issues: List[str] = []

    # 1. Mid-sentence: doesn't end with sentence-ending punctuation
    text = re.sub(r"<[^>]*>", "", html).strip()
    if text and text[-1] not in '.!?:;"\')':
        issues.append("mid_sentence")

    # 2. Unclosed HTML tags
    for tag in ("h2", "h3", "ul", "ol", "table", "div", "section"):
        opens = len(re.findall(rf"<{tag}[\s>]", html))
        closes = len(re.findall(rf"</{tag}>", html))
        if opens > closes:
            issues.append(f"unclosed_{tag}")

    # 3. Ends with heading but no content after it
    if re.search(r"<h[2-6][^>]*>[^<]*</h[2-6]>\s*$", html):
        issues.append("heading_no_content")

    return {
        "is_truncated": len(issues) > 0,
        "issues": issues,
    }


# ═══════════════════════════════════════════════════════════════════════
# Intent parsing
# ═══════════════════════════════════════════════════════════════════════

def _extract_slide_count(prompt: str) -> Optional[int]:
    """Extract slide count from user prompt if they specified one.
    e.g. '10 slides about AI' → 10, 'create 5 slide deck' → 5"""
    if not prompt:
        return None
    m = re.search(r"(\d{1,2})\s*slides?", prompt, re.IGNORECASE)
    if m:
        count = int(m.group(1))
        if 2 <= count <= 30:
            return count
    return None


# ═══════════════════════════════════════════════════════════════════════
# Prompt builders
# ═══════════════════════════════════════════════════════════════════════

BRITISH_ENGLISH_RULE = (
    "Use British English spelling and conventions throughout "
    "(e.g., 'colour' not 'color', 'organise' not 'organize', "
    "'centre' not 'center', 'realise' not 'realize', "
    "'analyse' not 'analyze', 'programme' not 'program', "
    "'travelled' not 'traveled', 'cancelled' not 'canceled')."
)

STANDARD_RULES = """CRITICAL: Output ONLY clean HTML. No preamble, markdown fences, or AI phrases (e.g. "Here's", "Certainly", "In conclusion"). Write as a professional; be specific, not generic.

NUMBERING (STRICT): H2→1. 2. 3.; H3→1.1 1.2 2.1; H4→1.1.1 1.1.2. Each number unique, sequential. Never repeat e.g. "1.1 Background" twice. Use <h2>, <h3>, <h4>.

STRUCTURE: 2-3 paragraphs per section; 3-5 sentences each. Split long text into bullets/paragraphs. Use tables for data; <ul>/<ol> for lists. Caption tables/figures.

LABELS: Never "Label: content" inline. Use <strong>Label:</strong> on own line + <p class="indented">Content</p>, or <dl><dt><strong>Label</strong></dt><dd>Content</dd></dl>, or <ul><li><strong>Label:</strong> Content</li></ul>. Bold label; indent content.

FORMAT: Don't skip heading levels (H2→H3→H4). Nested lists for sub-items. Suitable for PDF/DOCX. Clarity over length. Charts/tables per depth rules."""


def _get_depth_chart_rules(depth: Optional[str]) -> str:
    """Return depth-specific chart/diagram/table requirements."""
    d = (depth or "").lower()
    if d == "brief":
        return (
            "CHARTS & TABLES (brief depth): Include at least ONE table for key data "
            "(objectives, scope, costs). A simple chart (bar/line) or Mermaid diagram is "
            "encouraged where it adds value (e.g. timeline, process flow). "
            "Wrap Mermaid in <div class=\"mermaid\">...</div>."
        )
    if d == "concise":
        return (
            "CHARTS & TABLES (concise depth): Include at least ONE table AND at least ONE "
            "chart or Mermaid diagram. Use tables for comparisons, objectives, risk registers. "
            "Use charts for trends/numeric data (e.g. revenue, timeline). Use Mermaid for "
            "process flows. Wrap in <div class=\"mermaid\">...</div> - never raw gantt/graph text."
        )
    # full or default
    return (
        "CHARTS & TABLES (full depth): Include MULTIPLE tables, at least ONE chart "
        "(bar/line/pie for financial or market data), and at least ONE Mermaid diagram "
        "(flowchart, timeline, or process). Financial sections MUST have a table. "
        "Market/analysis sections SHOULD have a chart. Risk sections benefit from a table. "
        "Implementation/timeline sections benefit from a Gantt or flowchart diagram. "
        "ALWAYS wrap Mermaid diagrams in <div class=\"mermaid\">...</div> - never output raw "
        "gantt/graph syntax as plain text."
    )


def _build_system_prompt(
    blueprint: Optional[BlueprintContext],
    gen_context: Optional[GenerationContext],
    language: str = "en-GB",
    research_context: Optional[str] = None,
    document_depth: Optional[str] = None,
) -> str:
    """Build the system-level prompt from blueprint + context."""
    parts: List[str] = []
    today = datetime.now().strftime("%Y-%m-%d")

    if blueprint and blueprint.persona:
        parts.append(blueprint.persona)

    if gen_context:
        if gen_context.orgName:
            parts.append(f"You are writing for {gen_context.orgName}.")
        if gen_context.userName:
            parts.append(f"Document requested by {gen_context.userName}.")
    else:
        parts.append("You are writing for Asher Holdings by default unless the user specifies another organisation.")

    if blueprint:
        if blueprint.framework:
            parts.append(f"Follow the {blueprint.framework} framework.")

        if blueprint.guidelines:
            if isinstance(blueprint.guidelines, list):
                parts.append(
                    "Guidelines:\n" + "\n".join(f"- {g}" for g in blueprint.guidelines)
                )
            else:
                parts.append(f"Guidelines: {blueprint.guidelines}")

        if blueprint.antiPatterns:
            parts.append(
                "AVOID the following:\n"
                + "\n".join(f"- {a}" for a in blueprint.antiPatterns)
            )

        if blueprint.audienceDesc:
            parts.append(f"Target audience: {blueprint.audienceDesc}")

    if language and language.startswith("en-GB"):
        parts.append(BRITISH_ENGLISH_RULE)

    parts.append(
        "STYLE: Write like a thoughtful human expert. Be natural, specific, and relatable. "
        "Avoid robotic or generic phrasing. Do NOT mention being an AI. "
        "Use British English spellings at all times."
    )

    parts.append(f"Reference date: {today}. Dates/stats: use provided values or plausible estimates.")
    if research_context:
        parts.append("RESEARCH EVIDENCE (use to ground claims and add citations):")
        parts.append(research_context)
    parts.append(STANDARD_RULES)
    parts.append(_get_depth_chart_rules(document_depth))
    return "\n\n".join(parts)


def _build_inference_system_prompt(research_context: Optional[str] = None) -> str:
    """Special prompt for JSON-only inference output (bullet points)."""
    parts = [
        "You are a document analyst. Extract BULLET POINTS from the user's input.",
        "CRITICAL RULES:",
        "- Each inferredAnswer = 3-5 bullet points (short phrases, not sentences)",
        "- Format: '- Point 1\\n- Point 2\\n- Point 3'",
        "- NO full prose, NO paragraphs - just intent bullets for AI to expand later",
        "- Return ONLY valid JSON array, no markdown, no code fences",
    ]
    if research_context:
        parts.append("RESEARCH EVIDENCE (use to ground bullets):")
        parts.append(research_context)
    return "\n\n".join(parts)


def _build_section_prompt(
    section: Section,
    document_type: str,
    gen_context: Optional[GenerationContext],
    use_v2_schema: bool = False,
) -> str:
    """Build the user-level prompt for a single section."""
    parts: List[str] = []

    parts.append(
        f'You are writing the "{section.title}" section of a {document_type} document.'
    )

    # User's prompt — this is the primary input from the frontend
    if section.prompt:
        parts.append(f"USER REQUEST:\n{section.prompt}")

    # Section-specific AI prompt template (additional structure from blueprints)
    if section.aiPromptTemplate:
        parts.append(f"SECTION REQUIREMENTS:\n{section.aiPromptTemplate}")

    # User input values for this section (often bullet-point intents from inference)
    if section.requiredInputValues:
        input_lines = ["INTENT / BULLET POINTS TO EXPAND (understand these and write full prose):"]
        for key, val in section.requiredInputValues.items():
            if isinstance(val, list):
                input_lines.append(f"- {key}:")
                for item in val:
                    if isinstance(item, dict):
                        input_lines.append(
                            f"  - {', '.join(f'{k}: {v}' for k, v in item.items())}"
                        )
                    else:
                        input_lines.append(f"  - {item}")
            elif isinstance(val, dict):
                input_lines.append(
                    f"- {key}: {', '.join(f'{k}: {v}' for k, v in val.items())}"
                )
            else:
                input_lines.append(f"{val}")
        parts.append("\n".join(input_lines))
        parts.append("\nExpand the above bullets into a full, professional section. Write complete paragraphs and proper structure.")

    # Output guidelines
    if section.outputGuidelines:
        parts.append(f"OUTPUT GUIDELINES:\n{section.outputGuidelines}")

    # Word limits
    if section.minWords or section.maxWords:
        min_w = section.minWords or 0
        max_w = section.maxWords or (min_w * 2 if min_w else 500)
        parts.append(
            f"WORD LIMIT: Write between {min_w} and {max_w} words for this section."
        )
        parts.append(
            "CRITICAL: Do NOT exceed the maximum word count. Stay within the limit while maintaining quality."
        )

    # Content type instructions
    ct_instructions = {
        "PROSE": (
            "Structure the content with clear <h2> and <h3> headings for each "
            "major topic or sub-topic. Use <p> for paragraphs, <ul>/<ol> for "
            "lists where appropriate. A well-structured document should read "
            "like a professional report with distinct sections, not a wall of text."
        ),
        "TABLE": "Output an HTML table with <table>, <thead>, <tbody>, <tr>, <th>, <td>.",
        "LIST_BULLET": "Output an unordered list with <ul> and <li> tags.",
        "LIST_NUMBERED": "Output an ordered list with <ol> and <li> tags.",
        "COVER": "Output a styled cover page section.",
        "TOC": "Output a table of contents.",
        "APPENDIX": "Output appendix content with proper references.",
        "HEADING": "Output a heading section.",
    }
    
    # V2 Schema: Enhanced content types
    if use_v2_schema:
        parts.append("""
ENHANCED FORMATTING OPTIONS (use these to create professional documents):

1. **Tables** - Use for data, comparisons, specifications:
   <table class="document-table">
     <thead><tr><th>Column 1</th><th>Column 2</th></tr></thead>
     <tbody><tr><td>Data 1</td><td>Data 2</td></tr></tbody>
   </table>

2. **Callouts** - Use for important notes, warnings, tips:
   <div class="callout callout-info">ℹ️ <strong>Note:</strong> Important information here</div>
   <div class="callout callout-success">✅ <strong>Success:</strong> Positive outcome</div>
   <div class="callout callout-warning">⚠️ <strong>Warning:</strong> Caution needed</div>
   <div class="callout callout-danger">🚨 <strong>Danger:</strong> Critical issue</div>

3. **Code Blocks** - Use for technical content, commands, examples:
   <div class="code-block">
     <pre><code class="language-python">def example():
    return "Hello"</code></pre>
   </div>

4. **Quotes** - Use for citations, testimonials:
   <blockquote>Quote text here<cite>— Author Name</cite></blockquote>

5. **Figures** - Use placeholder for diagrams, charts:
   <figure class="document-figure">
     <div class="figure-placeholder">[Diagram: System Architecture]</div>
     <figcaption>Figure 1: System Architecture Overview</figcaption>
   </figure>

**Use these elements appropriately based on content needs. Mix paragraphs with tables, callouts, and other elements for a rich, professional document.**
""")
    
    ct = section.contentType or "PROSE"
    if ct in ct_instructions:
        parts.append(f"FORMAT: {ct_instructions[ct]}")

    return "\n\n".join(parts)


async def fetch_web_research(query: str, max_sources: int = 5) -> Optional[str]:
    """Fetch real web research context from external API (optional).
    Tries providers in order and falls back if a provider is unavailable.
    """
    if not query:
        return None

    providers = [p.strip().lower() for p in settings.WEB_RESEARCH_PROVIDERS.split(",") if p.strip()]

    async def _format_sources(summary: str, sources: List[Dict[str, Any]]) -> Optional[str]:
        formatted_sources = []
        for s in sources[:max_sources]:
            title = s.get("title") or s.get("name") or "Source"
            url = s.get("url") or s.get("link") or ""
            snippet = s.get("content") or s.get("snippet") or ""
            formatted_sources.append(f"- {title}: {url} ({snippet[:140]})")

        if not summary and not formatted_sources:
            return None

        research_parts = []
        if summary:
            research_parts.append(f"Summary: {summary}")
        if formatted_sources:
            research_parts.append("Sources:\n" + "\n".join(formatted_sources))
        return "\n".join(research_parts)

    async def _tavily() -> Optional[str]:
        if not settings.WEB_RESEARCH_API_KEY:
            return None
        payload = {
            "query": query,
            "max_results": max_sources,
            "include_answer": True,
            "include_sources": True,
        }
        async with httpx.AsyncClient(timeout=settings.WEB_RESEARCH_TIMEOUT) as client:
            resp = await client.post(
                settings.WEB_RESEARCH_API_URL,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {settings.WEB_RESEARCH_API_KEY}",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        summary = data.get("answer") or data.get("summary") or ""
        sources = data.get("sources") or data.get("results") or []
        return await _format_sources(summary, sources)

    async def _serpapi() -> Optional[str]:
        if not settings.SERPAPI_KEY:
            return None
        params = {
            "engine": "google",
            "q": query,
            "api_key": settings.SERPAPI_KEY,
            "num": max_sources,
        }
        async with httpx.AsyncClient(timeout=settings.WEB_RESEARCH_TIMEOUT) as client:
            resp = await client.get("https://serpapi.com/search", params=params)
            resp.raise_for_status()
            data = resp.json()
        sources = []
        for item in (data.get("organic_results") or [])[:max_sources]:
            sources.append({
                "title": item.get("title"),
                "url": item.get("link"),
                "snippet": item.get("snippet"),
            })
        return await _format_sources("", sources)

    async def _bing() -> Optional[str]:
        if not settings.BING_SEARCH_KEY:
            return None
        headers = {"Ocp-Apim-Subscription-Key": settings.BING_SEARCH_KEY}
        params = {"q": query, "count": max_sources}
        async with httpx.AsyncClient(timeout=settings.WEB_RESEARCH_TIMEOUT) as client:
            resp = await client.get(settings.BING_SEARCH_URL, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()
        sources = []
        for item in (data.get("webPages", {}).get("value") or [])[:max_sources]:
            sources.append({
                "title": item.get("name"),
                "url": item.get("url"),
                "snippet": item.get("snippet"),
            })
        return await _format_sources("", sources)

    async def _cse() -> Optional[str]:
        if not settings.GOOGLE_CSE_KEY or not settings.GOOGLE_CSE_CX:
            return None
        params = {
            "key": settings.GOOGLE_CSE_KEY,
            "cx": settings.GOOGLE_CSE_CX,
            "q": query,
            "num": min(max_sources, 10),
        }
        async with httpx.AsyncClient(timeout=settings.WEB_RESEARCH_TIMEOUT) as client:
            resp = await client.get("https://www.googleapis.com/customsearch/v1", params=params)
            resp.raise_for_status()
            data = resp.json()
        sources = []
        for item in (data.get("items") or [])[:max_sources]:
            sources.append({
                "title": item.get("title"),
                "url": item.get("link"),
                "snippet": item.get("snippet"),
            })
        return await _format_sources("", sources)

    handlers = {
        "tavily": _tavily,
        "serpapi": _serpapi,
        "bing": _bing,
        "cse": _cse,
    }

    for provider in providers:
        handler = handlers.get(provider)
        if not handler:
            continue
        try:
            result = await handler()
            if result:
                logger.info("Web research provider used: %s", provider)
                return result
        except Exception as exc:
            logger.warning("Web research provider '%s' failed: %s", provider, exc)
            continue

    logger.warning("No web research provider available or all providers failed.")
    return None


def _build_document_prompt(
    sections: List[Section],
    document_type: str,
    gen_context: Optional[GenerationContext],
    use_v2_schema: bool = False,
    wrap_sections: bool = True,
    document_depth: Optional[str] = None,
) -> str:
    """Build a single prompt to generate all sections in one AI call."""
    parts: List[str] = []

    parts.append(f"You are writing a complete {document_type} document.")
    parts.append("Generate ALL sections in the order provided.")
    parts.append("Output ONLY clean HTML. No preamble, no markdown fences.")

    if wrap_sections:
        parts.append(
            "CRITICAL: Wrap EACH section in a <section> tag with attributes:\n"
            '  <section data-section-id="SECTION_ID" data-section-title="SECTION_TITLE">\n'
            "  ...section HTML...\n"
            "  </section>\n"
            "Do NOT add any extra text outside of <section> blocks."
        )

    # Provide section plan
    parts.append("SECTIONS TO GENERATE (in order):")
    for idx, section in enumerate(sections, start=1):
        target_words = section.maxWords or section.minWords or 400
        parts.append(
            f"{idx}. ID: {section.id} | Title: {section.title} | Target words: {target_words}"
        )

    if use_v2_schema:
        parts.append("Use tables, <div class=\"callout\">, <blockquote>, lists for data/key points/testimonials.")

    depth_rules = _get_depth_chart_rules(document_depth)
    parts.append(depth_rules)
    parts.append("Chart: <canvas class=\"doc-chart\" data-chart-type=\"bar\" data-chart-data='{...}'></canvas> Mermaid: <div class=\"mermaid\">graph TD; A-->B;</div>")

    return "\n\n".join(parts)


def split_wrapped_sections(html: str) -> List[Dict[str, str]]:
    """Extract <section data-section-id="..."> blocks from HTML."""
    pattern = re.compile(
        r'<section[^>]*data-section-id="([^"]+)"[^>]*>(.*?)</section>',
        re.IGNORECASE | re.DOTALL,
    )
    results: List[Dict[str, str]] = []
    for match in pattern.finditer(html):
        section_id = match.group(1).strip()
        content = match.group(2).strip()
        results.append({"id": section_id, "html": content})
    return results


async def generate_document_content(
    sections: List[Section],
    document_type: str,
    blueprint: Optional[BlueprintContext] = None,
    gen_context: Optional[GenerationContext] = None,
    language: str = "en-GB",
    use_v2_schema: bool = False,
    wrap_sections: bool = True,
    research_context: Optional[str] = None,
    document_depth: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Generate all AI text sections in ONE AI call.
    Returns (html, finish_reason). finish_reason is e.g. "STOP", "MAX_TOKENS".
    """
    if not settings.has_keys:
        return (
            f"<p><em>[AI generation unavailable - no API keys configured. "
            f"Document type: {document_type}]</em></p>",
            "STOP",
        )

    if document_type.lower() == "inference":
        system_prompt = _build_inference_system_prompt(research_context)
    else:
        system_prompt = _build_system_prompt(
            blueprint, gen_context, language, research_context, document_depth
        )
    if document_type.lower() == "inference":
        # Use raw prompts for inference (JSON only)
        user_prompt = "\n\n".join([s.prompt or "" for s in sections]).strip() or "Return only valid JSON."
    else:
        user_prompt = _build_document_prompt(
            sections, document_type, gen_context, use_v2_schema, wrap_sections, document_depth
        )

    # Estimate token budget from total target words
    total_target_words = 0
    for section in sections:
        total_target_words += section.maxWords or section.minWords or 400

    max_tokens = max(2048, int(total_target_words * settings.WORD_TOKEN_RATIO * 1.2))
    max_tokens = min(max_tokens, settings.DEFAULT_MAX_OUTPUT_TOKENS)

    logger.info(
        "Single-call generation: sections=%d, target_words=%d, tokens=%d",
        len(sections), total_target_words, max_tokens
    )

    raw, finish_reason = await _call_gemini(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_output_tokens=max_tokens,
    )

    html = _clean_ai_output(raw, apply_numbering=True)  # Single call = full doc, number here
    logger.info("Single-call finish: %s, words=%d", finish_reason, count_words(html))
    return html, finish_reason


def _build_continuation_prompt(
    current_html: str,
    current_words: int,
    target_words: int,
    section_title: str,
) -> str:
    """Build a prompt to continue/expand truncated content."""
    words_needed = target_words - current_words
    # Only send the last 2000 chars for context to save tokens
    tail = current_html[-2000:] if len(current_html) > 2000 else current_html

    return (
        f'EXPANDING a document section "{section_title}" that is too short.\n'
        f"Current word count: {current_words}. Target: {target_words}.\n"
        f"Generate approximately {words_needed} MORE words of substantial, "
        f"detailed content.\n\n"
        f"EXISTING CONTENT (continue from here, do NOT repeat):\n"
        f"---\n{tail}\n---\n\n"
        f"INSTRUCTIONS:\n"
        f"- Continue writing from where the above content ends.\n"
        f"- Add substantial detailed content - NOT summaries or filler.\n"
        f"- Each point should have multiple detailed paragraphs.\n"
        f"- Output clean HTML, no preamble.\n"
        f"- Do NOT repeat any content from above."
    )


def _build_completion_prompt(current_html: str, issues: List[str]) -> str:
    """Build a prompt to finish truncated content."""
    issue_desc = ", ".join(issues)
    tail = current_html[-2000:] if len(current_html) > 2000 else current_html

    return (
        f"The following document section was cut off ({issue_desc}).\n"
        f"Finish ONLY what is missing - do not rewrite existing content.\n\n"
        f"TRUNCATED CONTENT (complete from the end):\n"
        f"---\n{tail}\n---\n\n"
        f"INSTRUCTIONS:\n"
        f"- Finish any incomplete sentences or sections.\n"
        f"- Close any unclosed HTML tags.\n"
        f"- If a conclusion is missing, add a brief one.\n"
        f"- Keep it concise - just finish what is missing.\n"
        f"- Output ONLY the continuation HTML, not the whole document."
    )


def _fix_heading_numbering(html: str) -> str:
    """
    Fix repeated or incorrect heading numbers. Rewrites h1-h4 to use
    correct hierarchical numbering (1, 1.1, 1.2, 2, 2.1, etc.).
    Uses base_level so docs starting with H2 or H3 (no H1) get 1, 2, 3 instead of 0.1, 0.0.1.
    """
    counters = [0, 0, 0, 0, 0, 0]  # effective levels 1..6
    base_level: Optional[int] = None  # min heading level seen; top level gets 1, 2, 3

    def replace_heading(match: re.Match) -> str:
        nonlocal base_level
        tag = match.group(1).lower()
        content = match.group(2).strip()
        level = int(tag[1])
        if base_level is None:
            base_level = level
        effective = level - base_level + 1  # 1 = top, 2 = second level, etc.
        if effective < 1:
            effective = 1
        # Remove existing number prefix (e.g. "1.1.2 ", "2. ", "0.0.1 ")
        stripped = re.sub(r"^[\d.]+\s+", "", content).strip()
        if not stripped:
            stripped = content

        # When we have sub-headings before any top-level, ensure parent is at least 1
        if effective >= 2 and counters[0] == 0:
            counters[0] = 1

        if effective == 1:
            counters[0] += 1
            counters[1] = counters[2] = counters[3] = counters[4] = counters[5] = 0
            num = str(counters[0])
        elif effective == 2:
            counters[1] += 1
            counters[2] = counters[3] = counters[4] = counters[5] = 0
            num = f"{counters[0]}.{counters[1]}"
        elif effective == 3:
            counters[2] += 1
            counters[3] = counters[4] = counters[5] = 0
            num = f"{counters[0]}.{counters[1]}.{counters[2]}"
        elif effective == 4:
            counters[3] += 1
            counters[4] = counters[5] = 0
            num = f"{counters[0]}.{counters[1]}.{counters[2]}.{counters[3]}"
        elif effective == 5:
            counters[4] += 1
            counters[5] = 0
            num = f"{counters[0]}.{counters[1]}.{counters[2]}.{counters[3]}.{counters[4]}"
        else:
            counters[5] += 1
            num = f"{counters[0]}.{counters[1]}.{counters[2]}.{counters[3]}.{counters[4]}.{counters[5]}"

        return f"<{tag}>{num}. {stripped}</{tag}>"

    html = re.sub(
        r"<(h[1-4])\s*[^>]*>([^<]+)</\1>",
        replace_heading,
        html,
        flags=re.IGNORECASE,
    )
    return html


def _clean_ai_output(raw: str, apply_numbering: bool = False) -> str:
    """Strip code fences, convert markdown to HTML, optionally fix numbering, split long paragraphs.
    Numbering is NOT applied here - it must be applied once on the full assembled document
    to avoid 0.x and repeated numbers across sections/chunks."""
    html = _strip_code_fences(raw)
    html = _wrap_mermaid_blocks(html)  # ```mermaid/```gantt → <div class="mermaid">
    if re.search(r"^#{1,6}\s|\*\*|^[-*]\s", html, re.MULTILINE):
        html = markdown_to_html(html)
    if apply_numbering:
        html = _fix_heading_numbering(html)
    html = _split_long_paragraphs(html)
    return html


def _split_long_paragraphs(html: str) -> str:
    """Split overly long <p> blocks into multiple paragraphs."""
    def split_paragraph(text: str) -> str:
        # Skip if complex HTML inside paragraph
        allowed = re.compile(r'</?(strong|em|a)(\s[^>]*)?>', re.IGNORECASE)
        temp = allowed.sub("", text)
        if "<" in temp or ">" in temp:
            return f"<p>{text}</p>"

        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        if len(sentences) <= 2:
            return f"<p>{text}</p>"

        chunks = []
        for i in range(0, len(sentences), 3):
            chunk = " ".join(sentences[i:i+3]).strip()
            if chunk:
                chunks.append(f"<p>{chunk}</p>")
        return "\n".join(chunks) if chunks else f"<p>{text}</p>"

    pattern = re.compile(r"<p>(.*?)</p>", re.DOTALL | re.IGNORECASE)
    def replacer(match: re.Match) -> str:
        content = match.group(1).strip()
        if len(content) < 400:
            return f"<p>{content}</p>"
        return split_paragraph(content)

    return pattern.sub(replacer, html)


# ═══════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════

async def generate_section_content(
    section: Section,
    document_type: str,
    blueprint: Optional[BlueprintContext] = None,
    gen_context: Optional[GenerationContext] = None,
    language: str = "en-GB",
    use_v2_schema: bool = False,
    research_context: Optional[str] = None,
    document_depth: Optional[str] = None,
) -> str:
    """
    Generate AI content for a single section.

    Handles ai_text sections with full continuation logic.
    
    Args:
        use_v2_schema: If True, prompts AI to use structured content (tables, callouts, etc.)
    
    Returns clean HTML string.
    """
    if not settings.has_keys:
        return (
            f"<p><em>[AI generation unavailable - no API keys configured. "
            f"Section: {section.title}]</em></p>"
        )

    # Special handling for inference: JSON only, single call
    if document_type.lower() == "inference":
        system_prompt = _build_inference_system_prompt(research_context)
        # Use the raw prompt for inference to avoid HTML/formatting rules
        user_prompt = section.prompt or "Return only valid JSON."
        
        # Inference should be brief - 2048 tokens is plenty for short answers
        max_tokens = 2048
        raw, finish_reason = await _call_gemini(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_output_tokens=max_tokens,
            temperature=0.3,  # Lower temperature for more consistent JSON output
        )
        
        # If JSON is incomplete, fix it programmatically
        raw = raw.strip()
        
        # Validate and fix JSON
        try:
            json.loads(raw)
            logger.info("✅ Inference JSON validated successfully")
        except json.JSONDecodeError as e:
            logger.warning("⚠️ Inference JSON incomplete: %s, attempting fix...", e)
            # Common fixes for truncated JSON
            if not raw.endswith(']'):
                # Find last complete object and close array
                last_brace = raw.rfind('}')
                if last_brace > 0:
                    raw = raw[:last_brace + 1] + '\n]'
                else:
                    raw = raw + ']'
            
            # Try validation again
            try:
                json.loads(raw)
                logger.info("✅ Fixed and validated inference JSON")
            except json.JSONDecodeError as e2:
                logger.error("❌ Could not fix inference JSON: %s", e2)
        
        return raw

    system_prompt = _build_system_prompt(
        blueprint, gen_context, language, research_context, document_depth
    )
    user_prompt = _build_section_prompt(section, document_type, gen_context, use_v2_schema)

    # Calculate token budget from word targets
    target_words = section.maxWords or section.minWords or 500
    min_words = section.minWords or int(target_words * settings.SHORT_THRESHOLD)
    max_tokens = max(2048, int(target_words * settings.WORD_TOKEN_RATIO * 1.5))
    max_tokens = min(max_tokens, settings.DEFAULT_MAX_OUTPUT_TOKENS)
    max_tokens = _apply_section_token_cap(section, max_tokens)

    logger.info(
        "Generating section '%s': target=%dw, tokens=%d",
        section.title, target_words, max_tokens,
    )

    # ── Phase 1: Initial generation ────────────────────────────
    raw, finish_reason = await _call_gemini(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_output_tokens=max_tokens,
    )

    html = _clean_ai_output(raw)  # No numbering - applied on full doc later
    if section.maxWords:
        html = _trim_html_to_word_limit(html, section.maxWords)
    current_words = count_words(html)

    logger.info(
        "Initial: %dw (target: %dw, finish: %s)",
        current_words, target_words, finish_reason,
    )

    # ── Phase 2: Word-count continuation ───────────────────────
    is_too_short = (
        current_words < min_words
        or (finish_reason == "MAX_TOKENS" and current_words < target_words * 0.8)
    )

    for attempt in range(settings.MAX_CONTINUATION_ATTEMPTS):
        if not is_too_short:
            break

        logger.info(
            "Continuation attempt %d: %dw < %dw minimum",
            attempt + 1, current_words, min_words,
        )

        cont_prompt = _build_continuation_prompt(
            html, current_words, target_words, section.title
        )
        cont_tokens = max(
            2048, int((target_words - current_words) * settings.WORD_TOKEN_RATIO * 1.5)
        )
        cont_tokens = min(cont_tokens, settings.DEFAULT_MAX_OUTPUT_TOKENS)
        cont_tokens = _apply_section_token_cap(section, cont_tokens)

        cont_raw, cont_finish = await _call_gemini(
            system_prompt=system_prompt,
            user_prompt=cont_prompt,
            max_output_tokens=cont_tokens,
        )

        cont_html = _clean_ai_output(cont_raw)  # No numbering
        html = html + "\n" + cont_html
        if section.maxWords:
            html = _trim_html_to_word_limit(html, section.maxWords)
        current_words = count_words(html)

        is_too_short = (
            current_words < min_words
            or (cont_finish == "MAX_TOKENS" and current_words < target_words * 0.8)
        )

    # ── Phase 3: Truncation detection & completion ─────────────
    trunc = detect_truncation(html)
    if trunc["is_truncated"]:
        for attempt in range(settings.MAX_COMPLETION_ATTEMPTS):
            logger.info(
                "Completion attempt %d: %s", attempt + 1, trunc["issues"]
            )

            comp_prompt = _build_completion_prompt(html, trunc["issues"])
            comp_raw, _ = await _call_gemini(
                system_prompt=system_prompt,
                user_prompt=comp_prompt,
                max_output_tokens=min(2048, settings.DEFAULT_MAX_OUTPUT_TOKENS),
            )

            comp_html = _clean_ai_output(comp_raw)  # No numbering
            html = html + "\n" + comp_html
            if section.maxWords:
                html = _trim_html_to_word_limit(html, section.maxWords)
            trunc = detect_truncation(html)
            if not trunc["is_truncated"]:
                break

    logger.info("Final: %dw for section '%s'", count_words(html), section.title)
    return html


async def adapt_section_content(
    section: Section,
    blueprint: Optional[BlueprintContext] = None,
    gen_context: Optional[GenerationContext] = None,
    research_context: Optional[str] = None,
) -> str:
    """
    Handle ai_adapt sections: template with {variable} placeholders.
    If all variables are available, does simple substitution.
    If variables reference AI-needed content, makes a short AI call.
    """
    template = section.adaptTemplate or ""
    variables = section.adaptVariables or {}

    if not template:
        return "<p><em>[No adapt template provided]</em></p>"

    # Simple variable substitution
    result = template
    for key, value in variables.items():
        result = result.replace(f"{{{key}}}", str(value))

    # Check for remaining unresolved placeholders
    remaining = re.findall(r"\{(\w+)\}", result)
    if remaining and settings.has_keys:
        system_prompt = _build_system_prompt(blueprint, gen_context, research_context=research_context)
        user_prompt = (
            "Fill in the following template. Replace each placeholder with "
            "appropriate, specific content based on context.\n\n"
            f"TEMPLATE:\n{result}\n\n"
            f"PLACEHOLDERS TO FILL: {', '.join(remaining)}\n\n"
            "Output ONLY the completed text as clean HTML. No preamble."
        )

        raw, _ = await _call_gemini(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_output_tokens=2048,
        )
        result = _clean_ai_output(raw)

    # Ensure wrapped in HTML
    if not result.strip().startswith("<"):
        result = f"<p>{result}</p>"

    return result


def _build_slide_system_prompt(
    blueprint: Optional[BlueprintContext],
    gen_context: Optional[GenerationContext],
    language: str = "en-GB",
) -> str:
    """Build a system prompt specifically for slide/JSON generation.
    Does NOT include the 'output clean HTML' rule that conflicts with JSON output."""
    parts: List[str] = []

    if blueprint and blueprint.persona:
        parts.append(blueprint.persona)

    if gen_context:
        if gen_context.orgName:
            parts.append(f"You are creating a presentation for {gen_context.orgName}.")
        if gen_context.userName:
            parts.append(f"Presentation requested by {gen_context.userName}.")

    if blueprint:
        if blueprint.framework:
            parts.append(f"Follow the {blueprint.framework} framework.")
        if blueprint.guidelines:
            if isinstance(blueprint.guidelines, list):
                parts.append(
                    "Guidelines:\n" + "\n".join(f"- {g}" for g in blueprint.guidelines)
                )
            else:
                parts.append(f"Guidelines: {blueprint.guidelines}")
        if blueprint.audienceDesc:
            parts.append(f"Target audience: {blueprint.audienceDesc}")

    if language and language.startswith("en-GB"):
        parts.append(BRITISH_ENGLISH_RULE)

    parts.append(
        "You are a presentation specialist. "
        "You respond ONLY with valid JSON arrays. No markdown, no HTML, no explanation."
    )

    return "\n\n".join(parts)


async def generate_slide_content(
    section: Section,
    document_type: str,
    blueprint: Optional[BlueprintContext] = None,
    gen_context: Optional[GenerationContext] = None,
    language: str = "en-GB",
) -> List[Dict[str, Any]]:
    """
    Generate AI content for a slide section.

    Returns a LIST of slide dicts, each with title, bullets, and optional
    speaker_notes. A single user prompt produces a full multi-slide deck.
    """
    if not settings.has_keys:
        return [{
            "title": section.title,
            "bullets": ["[AI generation unavailable - no API keys configured]"],
        }]

    # Use slide-specific system prompt (no HTML rule conflict)
    system_prompt = _build_slide_system_prompt(blueprint, gen_context, language)
    bullet_count = section.bulletCount or 5

    # The user's topic/prompt — this is the primary input
    topic = section.prompt or section.aiPromptTemplate or section.title

    # Parse user intent for slide count from the prompt
    slide_count_hint = _extract_slide_count(topic)

    user_prompt = (
        f"Create a professional presentation about the following topic:\n\n"
        f"TOPIC: {topic}\n\n"
        f"Document type: {document_type}\n"
        f"Bullets per slide: {bullet_count}\n"
    )

    if section.aiPromptTemplate and section.prompt:
        user_prompt += f"\nADDITIONAL REQUIREMENTS:\n{section.aiPromptTemplate}\n"

    if section.requiredInputValues:
        input_lines = ["\nCONTEXT:"]
        for key, val in section.requiredInputValues.items():
            input_lines.append(f"- {key}: {val}")
        user_prompt += "\n".join(input_lines)

    if slide_count_hint:
        slide_range = f"exactly {slide_count_hint}"
    else:
        slide_range = "6-10"

    user_prompt += (
        f"\n\nGenerate {slide_range} slides for a complete, professional presentation.\n\n"
        "Respond with ONLY a JSON array (no markdown fences, no explanation).\n"
        "Each slide object MUST have: slide_number, type, title, body, notes.\n"
        "Optional fields: subtitle (cover only), tables, charts, diagrams, icons, images.\n\n"
        "SLIDE TYPES (use these exact values for the \"type\" field):\n\n"
        "1. \"cover\" (First slide ONLY):\n"
        "   - slide_number: 1\n"
        "   - title: Create a compelling, professional presentation title (NOT just the topic)\n"
        "   - subtitle: Add a descriptive tagline or brief context (REQUIRED)\n"
        "   - body: Can include author, organization, date if relevant, otherwise empty []\n"
        "   - notes: Welcome message and introduction\n\n"
        "2. \"agenda\" (Second slide):\n"
        "   - title: \"Agenda\" or \"What We'll Cover\"\n"
        "   - body: Clear list of topics to be discussed (as strings)\n"
        "   - notes: Brief overview of the presentation structure\n\n"
        "3. \"content\" (All main slides - **VARY THE LAYOUT STRUCTURE**):\n"
        "   - title: Clear section heading that describes the topic\n"
        f"   - body: Vary between: short paragraphs, {bullet_count} concise points, numbered lists, or key phrases\n"
        "   - **LAYOUT VARIETY** - Use different structures for different slides:\n"
        "     * Some slides: bullet points only (traditional)\n"
        "     * Some slides: 1-2 short paragraphs + chart/diagram\n"
        "     * Some slides: table with data\n"
        "     * Some slides: large chart/diagram + minimal text\n"
        "     * Some slides: split layout (text points + table/chart side-by-side)\n"
        "   - tables: **Use frequently** for comparisons, data, specifications, timelines\n"
        "   - charts: **USE FOR NUMERIC/TREND DATA** (see chart examples below)\n"
        "   - diagrams: **Use for processes, workflows, hierarchies** (Mermaid.js syntax)\n"
        "   - icons: Optional decorative icons\n"
        "   - notes: Detailed talking points and context\n\n"
        "4. \"conclusion\" (Last slide ONLY):\n"
        "   - title: \"Key Takeaways\" or \"Summary\" or \"Next Steps\"\n"
        "   - body: Main summary points or action items\n"
        "   - notes: Closing remarks and call to action\n\n"
        "═══════════════════════════════════════════════════════════════\n"
        "CHARTS - USE WHEN YOU HAVE NUMERIC DATA TO VISUALIZE\n"
        "═══════════════════════════════════════════════════════════════\n\n"
        "Chart Types:\n"
        "- 'line': For trends over time (revenue growth, user adoption, etc.)\n"
        "- 'bar': For comparisons across categories (Q1 vs Q2, Product A vs B)\n"
        "- 'pie' or 'doughnut': For proportions/percentages (market share, budget allocation)\n"
        "- 'area': For cumulative trends\n\n"
        "WHEN TO ADD CHARTS:\n"
        "- Topic mentions: 'growth', 'trend', 'performance', 'comparison', 'over time'\n"
        "- Data involves: numbers, percentages, metrics, KPIs, quarters, years\n"
        "- Content about: revenue, sales, users, customers, market share, etc.\n\n"
        "CHART FORMAT:\n"
        '{\n'
        '  "type": "line",  // or "bar", "pie", "doughnut"\n'
        '  "title": "Revenue Growth (Last 4 Quarters)",\n'
        '  "data": {\n'
        '    "labels": ["Q2 2025", "Q3 2025", "Q4 2025", "Q1 2026"],\n'
        '    "datasets": [{\n'
        '      "label": "Revenue ($M)",\n'
        '      "data": [8.5, 9.2, 10.2, 12.5]\n'
        '    }]\n'
        '  }\n'
        '}\n\n'
        "EXAMPLE SLIDE WITH CHART:\n"
        '{\n'
        '  "slide_number": 4,\n'
        '  "type": "content",\n'
        '  "title": "Revenue Growth Trend",\n'
        '  "body": [\n'
        '    "Consistent quarter-over-quarter growth",\n'
        '    "Q1 2026 exceeded target by 23%",\n'
        '    "Strong momentum continuing into Q2"\n'
        '  ],\n'
        '  "charts": [{\n'
        '    "type": "line",\n'
        '    "title": "Quarterly Revenue ($M)",\n'
        '    "data": {\n'
        '      "labels": ["Q2 2025", "Q3 2025", "Q4 2025", "Q1 2026"],\n'
        '      "datasets": [{\n'
        '        "label": "Revenue",\n'
        '        "data": [8.5, 9.2, 10.2, 12.5]\n'
        '      }]\n'
        '    }\n'
        '  }],\n'
        '  "notes": "Highlight the strong growth trajectory and momentum."\n'
        '}\n\n'
        "EXAMPLE SLIDE WITH TABLE:\n"
        '{\n'
        '  "slide_number": 5,\n'
        '  "type": "content",\n'
        '  "title": "Key Metrics Summary",\n'
        '  "body": ["Performance across all key indicators", "All targets exceeded"],\n'
        '  "tables": [{\n'
        '    "title": "Q1 Performance",\n'
        '    "columns": ["Metric", "Target", "Actual", "Variance"],\n'
        '    "rows": [\n'
        '      ["Revenue", "$10M", "$12.5M", "+25%"],\n'
        '      ["Customers", "1,200", "1,450", "+21%"]\n'
        '    ]\n'
        '  }],\n'
        '  "notes": "Strong performance across all metrics."\n'
        '}\n\n'
        "═══════════════════════════════════════════════════════════════\n"
        "LAYOUT VARIETY EXAMPLES - CREATE VISUAL DIVERSITY\n"
        "═══════════════════════════════════════════════════════════════\n\n"
        "EXAMPLE 1: Visual-Heavy Slide (Large Chart, Minimal Text)\n"
        '{\n'
        '  "slide_number": 6,\n'
        '  "type": "content",\n'
        '  "title": "Market Share Distribution",\n'
        '  "body": ["Our position in the competitive landscape"],  // Just 1-2 short items\n'
        '  "charts": [{\n'
        '    "type": "pie",\n'
        '    "title": "Market Share by Company",\n'
        '    "data": {\n'
        '      "labels": ["Us", "Competitor A", "Competitor B", "Others"],\n'
        '      "datasets": [{"label": "Market %", "data": [35, 25, 20, 20]}]\n'
        '    }\n'
        '  }],\n'
        '  "notes": "Emphasize our leading position."\n'
        '}\n\n'
        "EXAMPLE 2: Split Layout (Text + Table Side-by-Side)\n"
        '{\n'
        '  "slide_number": 7,\n'
        '  "type": "content",\n'
        '  "title": "Product Comparison",\n'
        '  "body": ["Key differentiators", "Superior performance"],  // Shorter body\n'
        '  "tables": [{\n'
        '    "columns": ["Feature", "Our Product", "Competitor"],\n'
        '    "rows": [\n'
        '      ["Speed", "Fast", "Slow"],\n'
        '      ["Price", "$99", "$149"],\n'
        '      ["Support", "24/7", "9-5"]\n'
        '    ]\n'
        '  }],\n'
        '  "notes": "Highlight our advantages."\n'
        '}\n\n'
        "EXAMPLE 3: Timeline/Process Diagram\n"
        '{\n'
        '  "slide_number": 8,\n'
        '  "type": "content",\n'
        '  "title": "Implementation Roadmap",\n'
        '  "body": [],  // NO bullets, diagram tells the story\n'
        '  "diagrams": [{\n'
        '    "type": "flowchart",\n'
        '    "content": "graph LR\\n  A[Phase 1: Planning] --> B[Phase 2: Build]\\n  B --> C[Phase 3: Launch]"\n'
        '  }],\n'
        '  "notes": "Walk through each phase."\n'
        '}\n\n'
        "EXAMPLE 4: Paragraph-Style Slide (No Bullets)\n"
        '{\n'
        '  "slide_number": 9,\n'
        '  "type": "content",\n'
        '  "title": "Our Mission",\n'
        '  "body": [\n'
        '    "We believe technology should empower everyone. Our platform democratizes access to enterprise tools, making powerful features available to businesses of all sizes. This commitment drives everything we do."\n'
        '  ],  // Single paragraph as array item\n'
        '  "notes": "Share our vision passionately."\n'
        '}\n\n'
        "═══════════════════════════════════════════════════════════════\n\n"
        "**LAYOUT STRATEGY:**\n"
        "- Mix 40% bullet slides + 30% visual-heavy + 30% table/diagram slides\n"
        "- Don't use bullets on EVERY slide - vary it!\n"
        "- When you have data/numbers → use charts/tables instead of bullets\n"
        "- For processes/workflows → use diagrams instead of bullets\n"
        "- For key messages → use short paragraphs or 2-3 big points\n\n"
        "CRITICAL REQUIREMENTS:\n"
        "- **ADD CHARTS when topic involves numbers, trends, growth, performance, comparisons**\n"
        "- Use tables for structured data comparisons\n"
        "- Use 'body' array for bullet points (NOT 'bullets' field)\n"
        "- Use 'notes' for speaker notes (NOT 'speaker_notes' field)\n"
        "- Cover slide MUST have compelling title AND subtitle\n"
        "- Each slide_number should be sequential starting from 1\n"
        "- Content must be substantive and directly about the TOPIC\n\n"
        "BAD EXAMPLE (missing chart opportunity):\n"
        '{"type": "content", "title": "Revenue Growth", "body": ["Revenue increased significantly"]}\n\n'
        "GOOD EXAMPLE (uses chart for data):\n"
        '{"type": "content", "title": "Revenue Growth", "body": ["Strong performance"], '
        '"charts": [{"type": "line", "data": {...}}]}\n\n'
        "IF YOU CANNOT PROVIDE FULL CHART/TABLE/DIAGRAM DATA, ADD TAGS IN BODY ITEMS:\n"
        "- [CHART: short description]\n"
        "- [TABLE: short description]\n"
        "- [DIAGRAM: short description]\n"
        "These tags will be auto-converted into visuals."
    )

    raw, _ = await _call_gemini(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_output_tokens=4096,
        temperature=0.7,
    )

    # Parse JSON array response
    valid_types = {"cover", "agenda", "toc", "content", "conclusion"}

    def _normalise_slide(slide: dict, index: int, total: int) -> dict:
        """
        Normalise a slide dict, ensuring required fields exist.
        Supports both old format (bullets, speaker_notes) and new format (body, notes, tables, charts, diagrams).
        """
        slide_num = slide.get("slide_number", index + 1)
        
        # Handle both old 'bullets' and new 'body' fields
        body = slide.get("body", slide.get("bullets", []))
        if not isinstance(body, list):
            body = []
        
        # Handle both old 'speaker_notes' and new 'notes' fields  
        notes = slide.get("notes", slide.get("speaker_notes", ""))
        
        s = {
            "slide_number": slide_num,
            "type": slide.get("type", "content"),
            "title": slide.get("title", f"Slide {index + 1}"),
            "body": body[:bullet_count] if body else [],
            "notes": notes,
        }
        
        # Optional fields
        if slide.get("subtitle"):
            s["subtitle"] = slide["subtitle"]
        if slide.get("tables"):
            s["tables"] = slide["tables"]
        if slide.get("charts"):
            s["charts"] = slide["charts"]
        if slide.get("diagrams"):
            s["diagrams"] = slide["diagrams"]
        if slide.get("icons"):
            s["icons"] = slide["icons"]
        if slide.get("images"):
            s["images"] = slide["images"]

        # Detect visual tags in body and convert to visuals
        def _extract_visual_tags(items: List[str]) -> dict:
            import re
            visuals = {"charts": [], "tables": [], "diagrams": []}
            cleaned: List[str] = []
            for item in items:
                if not isinstance(item, str):
                    cleaned.append(str(item))
                    continue
                m = re.search(r"\[(CHART|TABLE|DIAGRAM)\s*:\s*(.+?)\]", item, re.IGNORECASE)
                if m:
                    kind = m.group(1).upper()
                    desc = m.group(2).strip()
                    if kind == "CHART":
                        visuals["charts"].append({
                            "type": "line",
                            "title": desc or "Chart",
                            "data": {
                                "labels": ["Q1", "Q2", "Q3", "Q4"],
                                "datasets": [{"label": "Value", "data": [8, 12, 15, 20]}]
                            }
                        })
                    elif kind == "TABLE":
                        visuals["tables"].append({
                            "columns": ["Item", "Current", "Target"],
                            "rows": [
                                [desc or "Metric", "Now", "Goal"],
                                ["Quality", "Good", "Excellent"],
                                ["Speed", "Medium", "Fast"]
                            ]
                        })
                    elif kind == "DIAGRAM":
                        visuals["diagrams"].append({
                            "type": "flowchart",
                            "title": desc or "Process",
                            "content": "graph LR\n  A[Start] --> B[Process]\n  B --> C[Outcome]"
                        })
                else:
                    cleaned.append(item)
            return {"cleaned": cleaned, **visuals}

        if body:
            tag_result = _extract_visual_tags([str(b) for b in body])
            body = tag_result["cleaned"]
            s["body"] = body[:bullet_count] if body else []
            if tag_result["charts"]:
                s.setdefault("charts", [])
                s["charts"].extend(tag_result["charts"])
            if tag_result["tables"]:
                s.setdefault("tables", [])
                s["tables"].extend(tag_result["tables"])
            if tag_result["diagrams"]:
                s.setdefault("diagrams", [])
                s["diagrams"].extend(tag_result["diagrams"])
            
        # Fix type if invalid
        if s["type"] not in valid_types:
            s["type"] = "content"
        # Ensure first slide is cover, last is conclusion
        if index == 0 and s["type"] not in ("cover",):
            s["type"] = "cover"
        if index == total - 1 and s["type"] not in ("conclusion",):
            s["type"] = "conclusion"
        return s

    def _inject_visuals_if_missing(slides: List[Dict[str, Any]], topic_text: str) -> List[Dict[str, Any]]:
        """Ensure at least one slide includes visuals (charts/tables/diagrams) when topic implies it."""
        if not slides:
            return slides

        def _has_visuals(s: Dict[str, Any]) -> bool:
            return bool(s.get("charts") or s.get("tables") or s.get("diagrams") or s.get("images"))

        if any(_has_visuals(s) for s in slides):
            return slides

        topic = (topic_text or "").lower()

        needs_chart = any(k in topic for k in [
            "trend", "growth", "performance", "metric", "kpi", "revenue", "sales", "users",
            "comparison", "compare", "increase", "decrease", "percent", "%", "market share"
        ]) or any(ch.isdigit() for ch in topic)

        needs_table = any(k in topic for k in [
            "table", "breakdown", "summary", "spec", "specification", "matrix", "comparison"
        ])

        needs_diagram = any(k in topic for k in [
            "process", "workflow", "pipeline", "roadmap", "timeline", "architecture", "funnel"
        ])

        # Pick first content slide
        target = next((s for s in slides if s.get("type") == "content"), slides[0])

        if needs_chart:
            target["charts"] = [{
                "type": "line",
                "title": "Key Trend Overview",
                "data": {
                    "labels": ["Q1", "Q2", "Q3", "Q4"],
                    "datasets": [{"label": "Performance", "data": [8, 12, 15, 20]}]
                }
            }]

        if needs_table:
            target.setdefault("tables", [])
            target["tables"].append({
                "columns": ["Metric", "Current", "Target"],
                "rows": [
                    ["Quality", "Good", "Excellent"],
                    ["Speed", "Moderate", "Fast"],
                    ["Cost", "Medium", "Optimized"]
                ]
            })

        if needs_diagram:
            target.setdefault("diagrams", [])
            target["diagrams"].append({
                "type": "flowchart",
                "title": "Process Flow",
                "content": "graph LR\n  A[Input] --> B[Process]\n  B --> C[Output]"
            })

        # If none matched, still add a simple chart for visual balance
        if not _has_visuals(target):
            target["charts"] = [{
                "type": "bar",
                "title": "Summary Snapshot",
                "data": {
                    "labels": ["Area A", "Area B", "Area C"],
                    "datasets": [{"label": "Score", "data": [30, 45, 25]}]
                }
            }]

        return slides

    try:
        cleaned = _strip_code_fences(raw)
        # Find JSON array in response
        arr_match = re.search(r"\[[\s\S]*\]", cleaned)
        if arr_match:
            slides = json.loads(arr_match.group())
            if isinstance(slides, list) and len(slides) > 0:
                total = len(slides)
                result = []
                for i, slide in enumerate(slides):
                    if isinstance(slide, dict):
                        result.append(_normalise_slide(slide, i, total))
                if result:
                    return _inject_visuals_if_missing(result, topic)
    except json.JSONDecodeError:
        pass

    # Fallback: try to parse as single JSON object
    try:
        cleaned = _strip_code_fences(raw)
        json_match = re.search(r"\{[^{}]*\}", cleaned, re.DOTALL)
        if json_match:
            data = json.loads(json_match.group())
            return _inject_visuals_if_missing([_normalise_slide(data, 0, 1)], topic)
    except json.JSONDecodeError:
        pass

    # Last resort fallback: parse as text lines into one slide
    lines = [line.strip() for line in raw.strip().split("\n") if line.strip()]
    body_list: List[str] = []
    for line in lines:
        line = re.sub(r"^[-*\d.)\s]+", "", line).strip()
        if line and len(line) > 3:
            body_list.append(line)

    return _inject_visuals_if_missing([{
        "slide_number": 1,
        "type": "content",
        "title": topic[:80] if topic else section.title,
        "body": body_list[:bullet_count] if body_list else [
            "Content generation incomplete"
        ],
        "notes": "",
    }], topic)


# ═══════════════════════════════════════════════════════════════════════
# Legacy sync wrappers (for backward compat with old main.py)
# ═══════════════════════════════════════════════════════════════════════

def generate_ai_text(prompt: str) -> str:
    """Sync wrapper - deprecated, use generate_section_content instead."""
    if not settings.has_keys:
        return (
            "This section was generated by the Document Engine placeholder. "
            f"Prompt received: {prompt}"
        )

    import asyncio
    section = Section(
        id="legacy",
        title="Generated Section",
        kind="ai_text",
        prompt=prompt,
    )

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If already in async context, create a task
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                result = pool.submit(
                    asyncio.run,
                    generate_section_content(section, "Document"),
                ).result()
            return result
        else:
            return loop.run_until_complete(
                generate_section_content(section, "Document")
            )
    except RuntimeError:
        return asyncio.run(generate_section_content(section, "Document"))


async def generate_pptx_template(prompt: str) -> str:
    """
    Generate a PPTX design template JSON from a prompt.
    Used by Admin PPTX Designs AI Template Generator.
    Returns raw text (JSON).
    """
    if not settings.has_keys:
        raise RuntimeError("No Gemini API keys configured for PPTX template generation")
    system = (
        "You are an expert presentation designer. Return ONLY valid JSON."
        " No markdown fences, no code blocks, no preamble. Output must parse as JSON."
    )
    text, _ = await _call_gemini(
        system_prompt=system,
        user_prompt=prompt,
        max_output_tokens=8000,
        temperature=0.7,
    )
    return text.strip()


async def generate_blueprint_template(prompt: str) -> str:
    """
    Generate a document blueprint JSON from a prompt.
    Used by Admin Blueprints AI Generate.
    Returns raw text (JSON).
    """
    if not settings.has_keys:
        raise RuntimeError("No Gemini API keys configured for blueprint template generation")
    system = (
        "You are an expert document architect and template designer. "
        "Return ONLY valid JSON. No markdown fences, no code blocks, no preamble. "
        "Output must parse as JSON."
    )
    text, _ = await _call_gemini(
        system_prompt=system,
        user_prompt=prompt,
        max_output_tokens=16000,
        temperature=0.6,
    )
    return text.strip()


def generate_ai_slide(prompt: str) -> List[Dict[str, Any]]:
    """Sync wrapper - deprecated, use generate_slide_content instead."""
    if not settings.has_keys:
        return [{
            "title": "Generated Slide",
            "bullets": [
                "Key point 1 from prompt",
                "Key point 2 from prompt",
                "Key point 3 from prompt",
            ],
            "source_prompt": prompt,
        }]

    import asyncio
    section = Section(
        id="legacy",
        title="Generated Slide",
        kind="ai_slide",
        prompt=prompt,
    )

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                result = pool.submit(
                    asyncio.run,
                    generate_slide_content(section, "Presentation"),
                ).result()
            return result
        else:
            return loop.run_until_complete(
                generate_slide_content(section, "Presentation")
            )
    except RuntimeError:
        return asyncio.run(generate_slide_content(section, "Presentation"))
