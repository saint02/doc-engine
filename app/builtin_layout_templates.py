"""
Built-in Slide Layout Templates

These templates define the structure and visual arrangement of slides.
AI generates content that fits within these pre-defined structures.

Source of truth for layout templates — used by doc_engine for slide generation.
"""

from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# CONTENT SLIDE LAYOUTS (7 templates)
# ---------------------------------------------------------------------------

CONTENT_LAYOUTS: List[Dict[str, Any]] = [
    {
        "id": "content_traditional_bullets",
        "name": "Traditional Bullets",
        "description": "Classic single-column layout with title and bullet points",
        "slideType": "content",
        "structure": {
            "layout": "single_column",
            "columns": [
                {
                    "width": "100%",
                    "alignment": "left",
                    "contentTypes": ["title", "bullets"],
                    "maxBullets": 7,
                },
            ],
        },
        "aiInstructions": "Generate 5-7 concise bullet points. Each bullet should be a complete thought but brief (10-15 words max).",
        "htmlTemplate": """<div class="slide-layout-traditional">
  <h2 class="slide-title">{{title}}</h2>
  <ul class="slide-bullets">
    {{#each bullets}}
    <li>{{this}}</li>
    {{/each}}
  </ul>
</div>""",
        "tags": ["classic", "simple", "bullets"],
    },
    {
        "id": "content_split_text_left_visual_right",
        "name": "Split: Text Left, Visual Right",
        "description": "50-50 split with bullet points on left, chart/diagram on right",
        "slideType": "content",
        "structure": {
            "layout": "two_column",
            "columns": [
                {
                    "width": "48%",
                    "alignment": "left",
                    "contentTypes": ["title", "bullets"],
                    "maxBullets": 4,
                },
                {
                    "width": "48%",
                    "alignment": "right",
                    "contentTypes": ["chart", "diagram", "image"],
                    "required": True,
                },
            ],
        },
        "aiInstructions": "Generate 3-4 concise bullet points for the left side (8-12 words each). Also specify what type of visual should go on the right: either a chart (with type and data), a diagram (with Mermaid syntax), or an image description.",
        "htmlTemplate": """<div class="slide-layout-split">
  <div class="split-left">
    <h2 class="slide-title">{{title}}</h2>
    <ul class="slide-bullets">
      {{#each bullets}}
      <li>{{this}}</li>
      {{/each}}
    </ul>
  </div>
  <div class="split-right">
    {{#if chart}}
    <div class="slide-chart">{{chart}}</div>
    {{/if}}
    {{#if diagram}}
    <div class="slide-diagram">{{diagram}}</div>
    {{/if}}
    {{#if image}}
    <div class="slide-image">{{image}}</div>
    {{/if}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-split { display: flex; gap: 2rem; align-items: center; }\n.split-left { flex: 1; }\n.split-right { flex: 1; display: flex; align-items: center; justify-content: center; }",
        "tags": ["split", "visual", "balanced", "data"],
    },
    {
        "id": "content_split_visual_left_text_right",
        "name": "Split: Visual Left, Text Right",
        "description": "Large visual on left, bullet points on right",
        "slideType": "content",
        "structure": {
            "layout": "two_column",
            "columns": [
                {
                    "width": "48%",
                    "alignment": "left",
                    "contentTypes": ["chart", "diagram", "image"],
                    "required": True,
                },
                {
                    "width": "48%",
                    "alignment": "right",
                    "contentTypes": ["title", "bullets"],
                    "maxBullets": 4,
                },
            ],
        },
        "aiInstructions": "Generate a chart/diagram/image for the left side. Then create 3-4 bullet points (8-12 words each) that explain or elaborate on the visual.",
        "htmlTemplate": """<div class="slide-layout-split">
  <div class="split-left">
    {{#if chart}}
    <div class="slide-chart">{{chart}}</div>
    {{/if}}
    {{#if diagram}}
    <div class="slide-diagram">{{diagram}}</div>
    {{/if}}
    {{#if image}}
    <div class="slide-image">{{image}}</div>
    {{/if}}
  </div>
  <div class="split-right">
    <h2 class="slide-title">{{title}}</h2>
    <ul class="slide-bullets">
      {{#each bullets}}
      <li>{{this}}</li>
      {{/each}}
    </ul>
  </div>
</div>""",
        "cssStyles": ".slide-layout-split { display: flex; gap: 2rem; align-items: center; }\n.split-left { flex: 1; display: flex; align-items: center; justify-content: center; }\n.split-right { flex: 1; }",
        "tags": ["split", "visual", "balanced", "reversed"],
    },
    {
        "id": "content_visual_heavy",
        "name": "Visual Heavy",
        "description": "Large chart/diagram with minimal text (1-2 lines)",
        "slideType": "content",
        "structure": {
            "layout": "single_column",
            "columns": [
                {
                    "width": "100%",
                    "alignment": "center",
                    "contentTypes": ["title", "paragraph", "chart", "diagram"],
                    "maxParagraphWords": 25,
                },
            ],
        },
        "aiInstructions": "Generate only 1-2 sentences (max 25 words total) that introduce or summarize the key insight. Then specify a large, detailed chart or diagram that tells the main story.",
        "htmlTemplate": """<div class="slide-layout-visual-heavy">
  <h2 class="slide-title">{{title}}</h2>
  {{#if description}}
  <p class="slide-description">{{description}}</p>
  {{/if}}
  <div class="large-visual">
    {{#if chart}}
    <div class="slide-chart">{{chart}}</div>
    {{/if}}
    {{#if diagram}}
    <div class="slide-diagram">{{diagram}}</div>
    {{/if}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-visual-heavy { text-align: center; }\n.large-visual { margin-top: 1rem; height: 400px; display: flex; align-items: center; justify-content: center; }",
        "tags": ["visual", "chart", "minimal-text", "data-driven"],
    },
    {
        "id": "content_card_grid_6",
        "name": "Card Grid (6 cards)",
        "description": "6 cards in a 3x2 grid with icon, heading, and description",
        "slideType": "content",
        "structure": {
            "layout": "card_grid",
            "grid": {"rows": 2, "columns": 3, "cardCount": 6},
            "cardStructure": {
                "icon": True,
                "heading": True,
                "description": True,
                "maxDescriptionWords": 15,
            },
        },
        "aiInstructions": "Generate exactly 6 items. Each item needs: (1) icon name from Lucide icons (e.g., 'CheckCircle', 'TrendingUp', 'Users'), (2) short heading (2-4 words), (3) description (10-15 words).",
        "htmlTemplate": """<div class="slide-layout-card-grid">
  <h2 class="slide-title">{{title}}</h2>
  <div class="card-grid cards-6">
    {{#each cards}}
    <div class="card">
      <div class="card-icon" data-icon="{{icon}}"></div>
      <h3 class="card-heading">{{heading}}</h3>
      <p class="card-description">{{description}}</p>
    </div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".card-grid { display: grid; gap: 1.5rem; margin-top: 1.5rem; }\n.cards-6 { grid-template-columns: repeat(3, 1fr); grid-template-rows: repeat(2, 1fr); }\n.card { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; padding: 1.5rem; text-align: center; }\n.card-icon { font-size: 2rem; margin-bottom: 0.75rem; }\n.card-heading { font-size: 1.1rem; font-weight: 600; margin-bottom: 0.5rem; }\n.card-description { font-size: 0.9rem; opacity: 0.85; }",
        "tags": ["grid", "cards", "features", "benefits"],
    },
    {
        "id": "content_card_grid_4",
        "name": "Card Grid (4 cards)",
        "description": "4 larger cards in a 2x2 grid with more detail",
        "slideType": "content",
        "structure": {
            "layout": "card_grid",
            "grid": {"rows": 2, "columns": 2, "cardCount": 4},
            "cardStructure": {
                "icon": True,
                "heading": True,
                "description": True,
                "maxDescriptionWords": 25,
            },
        },
        "aiInstructions": "Generate exactly 4 items. Each item needs: (1) icon name from Lucide icons, (2) heading (3-6 words), (3) description (20-25 words with more detail).",
        "htmlTemplate": """<div class="slide-layout-card-grid">
  <h2 class="slide-title">{{title}}</h2>
  <div class="card-grid cards-4">
    {{#each cards}}
    <div class="card">
      <div class="card-icon" data-icon="{{icon}}"></div>
      <h3 class="card-heading">{{heading}}</h3>
      <p class="card-description">{{description}}</p>
    </div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".card-grid { display: grid; gap: 2rem; margin-top: 1.5rem; }\n.cards-4 { grid-template-columns: repeat(2, 1fr); grid-template-rows: repeat(2, 1fr); }\n.card { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; padding: 2rem; text-align: center; }\n.card-icon { font-size: 2.5rem; margin-bottom: 1rem; }\n.card-heading { font-size: 1.25rem; font-weight: 600; margin-bottom: 0.75rem; }\n.card-description { font-size: 0.95rem; opacity: 0.85; line-height: 1.5; }",
        "tags": ["grid", "cards", "detailed", "quadrants"],
    },
    {
        "id": "content_three_column",
        "name": "Three Column",
        "description": "Three equal columns with heading and bullets/paragraph",
        "slideType": "content",
        "structure": {
            "layout": "three_column",
            "columns": [
                {"width": "31%", "alignment": "left", "contentTypes": ["bullets", "paragraph"], "maxBullets": 3, "maxParagraphWords": 40},
                {"width": "31%", "alignment": "left", "contentTypes": ["bullets", "paragraph"], "maxBullets": 3, "maxParagraphWords": 40},
                {"width": "31%", "alignment": "left", "contentTypes": ["bullets", "paragraph"], "maxBullets": 3, "maxParagraphWords": 40},
            ],
        },
        "aiInstructions": "Generate content for 3 columns. Each column needs a heading (2-4 words) and either 2-3 bullets OR a short paragraph (30-40 words). Keep columns balanced in length.",
        "htmlTemplate": """<div class="slide-layout-three-column">
  <h2 class="slide-title">{{title}}</h2>
  <div class="three-columns">
    {{#each columns}}
    <div class="column">
      <h3 class="column-heading">{{heading}}</h3>
      {{#if bullets}}
      <ul class="column-bullets">
        {{#each bullets}}
        <li>{{this}}</li>
        {{/each}}
      </ul>
      {{/if}}
      {{#if paragraph}}
      <p class="column-paragraph">{{paragraph}}</p>
      {{/if}}
    </div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".three-columns { display: grid; grid-template-columns: repeat(3, 1fr); gap: 2rem; margin-top: 1.5rem; }\n.column { background: rgba(255,255,255,0.03); border-left: 3px solid var(--accent-color); padding: 1.5rem; }\n.column-heading { font-size: 1.1rem; font-weight: 600; margin-bottom: 0.75rem; }\n.column-bullets { font-size: 0.9rem; line-height: 1.6; }\n.column-paragraph { font-size: 0.9rem; line-height: 1.6; opacity: 0.9; }",
        "tags": ["columns", "comparison", "balanced"],
    },
]

# ---------------------------------------------------------------------------
# COVER SLIDE LAYOUTS (3 templates)
# ---------------------------------------------------------------------------

COVER_LAYOUTS: List[Dict[str, Any]] = [
    {
        "id": "cover_centered_title",
        "name": "Centered Title",
        "description": "Classic cover slide with centered title and subtitle",
        "slideType": "cover",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "center", "contentTypes": ["title", "subtitle"]},
            ],
        },
        "aiInstructions": "Generate a compelling presentation title (5-8 words) and a descriptive subtitle (8-12 words) that clarifies the topic or value proposition.",
        "htmlTemplate": """<div class="slide-layout-cover-centered">
  <h1 class="cover-title">{{title}}</h1>
  {{#if subtitle}}
  <p class="cover-subtitle">{{subtitle}}</p>
  {{/if}}
</div>""",
        "cssStyles": ".slide-layout-cover-centered { display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100%; text-align: center; }\n.cover-title { font-size: 3rem; font-weight: 700; margin-bottom: 1rem; }\n.cover-subtitle { font-size: 1.5rem; opacity: 0.9; max-width: 70%; }",
        "tags": ["classic", "centered", "simple"],
    },
    {
        "id": "cover_left_aligned_visual",
        "name": "Left Aligned with Visual",
        "description": "Title/subtitle on left, visual/logo on right",
        "slideType": "cover",
        "structure": {
            "layout": "two_column",
            "columns": [
                {"width": "55%", "alignment": "left", "contentTypes": ["title", "subtitle"]},
                {"width": "40%", "alignment": "right", "contentTypes": ["image", "diagram"]},
            ],
        },
        "aiInstructions": "Generate a title (5-8 words) and subtitle (10-15 words). Optionally suggest an image or diagram for the right side (e.g., company logo, product image, or simple diagram).",
        "htmlTemplate": """<div class="slide-layout-cover-split">
  <div class="cover-text">
    <h1 class="cover-title">{{title}}</h1>
    {{#if subtitle}}
    <p class="cover-subtitle">{{subtitle}}</p>
    {{/if}}
  </div>
  <div class="cover-visual">
    {{#if image}}
    <div class="cover-image">{{image}}</div>
    {{/if}}
    {{#if diagram}}
    <div class="cover-diagram">{{diagram}}</div>
    {{/if}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-cover-split { display: flex; align-items: center; justify-content: space-between; height: 100%; gap: 3rem; }\n.cover-text { flex: 1; }\n.cover-title { font-size: 2.75rem; font-weight: 700; margin-bottom: 1rem; }\n.cover-subtitle { font-size: 1.4rem; opacity: 0.9; line-height: 1.5; }\n.cover-visual { flex: 0 0 40%; display: flex; align-items: center; justify-content: center; }",
        "tags": ["split", "visual", "modern"],
    },
    {
        "id": "cover_full_bleed_visual",
        "name": "Full Bleed Visual",
        "description": "Background image/gradient with overlay text",
        "slideType": "cover",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "center", "contentTypes": ["title", "subtitle", "image"]},
            ],
        },
        "aiInstructions": "Generate a short, impactful title (3-6 words) and optional subtitle (6-10 words). The text will overlay a full-screen background visual.",
        "htmlTemplate": """<div class="slide-layout-cover-full-bleed">
  <div class="cover-overlay">
    <h1 class="cover-title">{{title}}</h1>
    {{#if subtitle}}
    <p class="cover-subtitle">{{subtitle}}</p>
    {{/if}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-cover-full-bleed { position: relative; display: flex; align-items: center; justify-content: center; height: 100%; }\n.cover-overlay { position: relative; z-index: 2; text-align: center; padding: 2rem; background: rgba(0,0,0,0.5); border-radius: 16px; }\n.cover-title { font-size: 3.5rem; font-weight: 700; color: white; margin-bottom: 1rem; }\n.cover-subtitle { font-size: 1.6rem; color: rgba(255,255,255,0.95); }",
        "tags": ["visual", "overlay", "impactful"],
    },
]

# ---------------------------------------------------------------------------
# AGENDA SLIDE LAYOUTS (2 templates)
# ---------------------------------------------------------------------------

AGENDA_LAYOUTS: List[Dict[str, Any]] = [
    {
        "id": "agenda_numbered_list",
        "name": "Numbered List",
        "description": "Simple numbered agenda with items",
        "slideType": "agenda",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "left", "contentTypes": ["title", "bullets"], "maxBullets": 8},
            ],
        },
        "aiInstructions": "Generate 4-8 agenda items. Each item should be a section title or topic (3-6 words). These will be displayed as a numbered list.",
        "htmlTemplate": """<div class="slide-layout-agenda-list">
  <h2 class="slide-title">{{title}}</h2>
  <ol class="agenda-items">
    {{#each bullets}}
    <li class="agenda-item">{{this}}</li>
    {{/each}}
  </ol>
</div>""",
        "cssStyles": ".agenda-items { font-size: 1.3rem; line-height: 2; margin-top: 2rem; }\n.agenda-item { padding: 0.5rem 0; }",
        "tags": ["simple", "numbered", "traditional"],
    },
    {
        "id": "agenda_timeline",
        "name": "Timeline Agenda",
        "description": "Visual timeline with agenda points",
        "slideType": "agenda",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "left", "contentTypes": ["title", "bullets"], "maxBullets": 6},
            ],
        },
        "aiInstructions": "Generate 4-6 agenda items. Each item should be a section title (3-6 words). These will be displayed as connected timeline points.",
        "htmlTemplate": """<div class="slide-layout-agenda-timeline">
  <h2 class="slide-title">{{title}}</h2>
  <div class="timeline">
    {{#each bullets}}
    <div class="timeline-item">
      <div class="timeline-marker"></div>
      <div class="timeline-content">{{this}}</div>
    </div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".timeline { margin-top: 2rem; position: relative; padding-left: 3rem; }\n.timeline::before { content: ''; position: absolute; left: 0.75rem; top: 0; bottom: 0; width: 3px; background: var(--accent-color); opacity: 0.3; }\n.timeline-item { display: flex; align-items: center; margin-bottom: 1.5rem; }\n.timeline-marker { width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--accent-color); border: 3px solid white; position: absolute; left: 0; }\n.timeline-content { font-size: 1.2rem; font-weight: 500; }",
        "tags": ["timeline", "visual", "connected"],
    },
]

# ---------------------------------------------------------------------------
# CONCLUSION SLIDE LAYOUTS (2 templates)
# ---------------------------------------------------------------------------

CONCLUSION_LAYOUTS: List[Dict[str, Any]] = [
    {
        "id": "conclusion_key_takeaways",
        "name": "Key Takeaways",
        "description": "3-4 large, prominent takeaway points",
        "slideType": "conclusion",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "center", "contentTypes": ["title", "bullets"], "maxBullets": 4},
            ],
        },
        "aiInstructions": "Generate 3-4 key takeaway points. Each should be a concise, memorable statement (8-15 words) that summarizes a major insight or conclusion.",
        "htmlTemplate": """<div class="slide-layout-conclusion-takeaways">
  <h2 class="slide-title">{{title}}</h2>
  <div class="takeaways">
    {{#each bullets}}
    <div class="takeaway-item">
      <div class="takeaway-icon">✓</div>
      <div class="takeaway-text">{{this}}</div>
    </div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-conclusion-takeaways { text-align: center; }\n.takeaways { margin-top: 2rem; display: flex; flex-direction: column; gap: 1.5rem; }\n.takeaway-item { display: flex; align-items: center; justify-content: center; gap: 1rem; background: rgba(255,255,255,0.05); padding: 1.5rem 2rem; border-radius: 12px; }\n.takeaway-icon { font-size: 2rem; color: var(--accent-color); }\n.takeaway-text { font-size: 1.3rem; font-weight: 500; }",
        "tags": ["takeaways", "summary", "impactful"],
    },
    {
        "id": "conclusion_call_to_action",
        "name": "Call to Action",
        "description": "Single CTA with contact information",
        "slideType": "conclusion",
        "structure": {
            "layout": "single_column",
            "columns": [
                {"width": "100%", "alignment": "center", "contentTypes": ["title", "subtitle", "bullets"], "maxBullets": 3},
            ],
        },
        "aiInstructions": "Generate a CTA title (3-6 words, e.g., 'Get Started Today'), a subtitle/description (10-15 words), and 2-3 lines of contact info or next steps (email, phone, website, or action items).",
        "htmlTemplate": """<div class="slide-layout-conclusion-cta">
  <h2 class="cta-title">{{title}}</h2>
  {{#if subtitle}}
  <p class="cta-subtitle">{{subtitle}}</p>
  {{/if}}
  <div class="cta-contact">
    {{#each bullets}}
    <div class="contact-item">{{this}}</div>
    {{/each}}
  </div>
</div>""",
        "cssStyles": ".slide-layout-conclusion-cta { text-align: center; display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100%; }\n.cta-title { font-size: 2.5rem; font-weight: 700; margin-bottom: 1rem; }\n.cta-subtitle { font-size: 1.3rem; opacity: 0.9; margin-bottom: 2rem; max-width: 70%; }\n.cta-contact { display: flex; flex-direction: column; gap: 0.75rem; }\n.contact-item { font-size: 1.2rem; font-weight: 500; }",
        "tags": ["cta", "contact", "action"],
    },
]

# ---------------------------------------------------------------------------
# EXPORT ALL LAYOUTS
# ---------------------------------------------------------------------------

ALL_LAYOUTS: List[Dict[str, Any]] = [
    *CONTENT_LAYOUTS,
    *COVER_LAYOUTS,
    *AGENDA_LAYOUTS,
    *CONCLUSION_LAYOUTS,
]

LAYOUTS_BY_TYPE: Dict[str, List[Dict[str, Any]]] = {
    "content": CONTENT_LAYOUTS,
    "cover": COVER_LAYOUTS,
    "agenda": AGENDA_LAYOUTS,
    "conclusion": CONCLUSION_LAYOUTS,
}


def get_layouts_as_design_format() -> Dict[str, List[Dict[str, Any]]]:
    """Return layouts in the format expected by design JSON: { cover: [...], content: [...], agenda: [...], conclusion: [...] }."""
    return {
        "cover": COVER_LAYOUTS,
        "content": CONTENT_LAYOUTS,
        "agenda": AGENDA_LAYOUTS,
        "conclusion": CONCLUSION_LAYOUTS,
    }
