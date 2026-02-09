#!/usr/bin/env python3
"""Test if AI generates charts - ASYNC version"""
import sys
import os
import asyncio
sys.path.insert(0, '/Users/tosinojo/Documents/GitHub/AsherStaffFE/doc_engine')

from app.ai_generator import generate_slide_content
from app.schemas import Section, GenerationContext

async def test_charts():
    section = Section(
        id="test",
        title="Slides",
        kind="ai_slide",
        prompt="Q1 2026 revenue growth with sales metrics",
        bulletCount=5
    )

    gen_context = GenerationContext(
        userOrgName="Test Org",
        userRole="Manager"
    )

    print("🧪 Testing AI chart generation...")
    print(f"Prompt: {section.prompt}\n")

    result = await generate_slide_content(
        section=section,
        document_type="Business Presentation",
        blueprint=None,
        gen_context=gen_context,
        language="en"
    )
    
    print(f"✅ AI returned {len(result)} slides\n")
    
    chart_count = 0
    table_count = 0
    
    for i, slide in enumerate(result, 1):
        title = slide.get("title", "No title")
        has_charts = "charts" in slide and slide["charts"]
        has_tables = "tables" in slide and slide["tables"]
        
        if has_charts:
            chart_count += len(slide["charts"])
            print(f"📊 Slide {i}: {title} - ✅ {len(slide['charts'])} chart(s)")
        if has_tables:
            table_count += len(slide["tables"])
            print(f"📋 Slide {i}: {title} - ✅ {len(slide['tables'])} table(s)")
    
    print(f"\n📈 RESULT: {chart_count} charts, {table_count} tables")
    
    if chart_count == 0:
        print("\n❌ NO CHARTS! AI not generating them.")
    else:
        print("\n✅ SUCCESS! Charts generated!")

if __name__ == "__main__":
    asyncio.run(test_charts())
