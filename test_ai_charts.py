#!/usr/bin/env python3
"""Test if AI actually generates charts for revenue prompts"""
import sys
import os
sys.path.insert(0, '/Users/tosinojo/Documents/GitHub/AsherStaffFE/doc_engine')

from app.ai_generator import generate_slide_content
from app.schemas import Section, GenerationContext

# Simulate the exact request from frontend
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

try:
    result = generate_slide_content(
        section=section,
        document_type="Business Presentation",
        blueprint=None,
        gen_context=gen_context,
        language="en"
    )
    
    print(f"✅ AI returned {len(result)} slides\n")
    
    # Check each slide for charts
    chart_count = 0
    table_count = 0
    
    for i, slide in enumerate(result, 1):
        slide_type = slide.get("type", "unknown")
        title = slide.get("title", "No title")
        has_charts = "charts" in slide and slide["charts"]
        has_tables = "tables" in slide and slide["tables"]
        
        if has_charts:
            chart_count += len(slide["charts"])
            print(f"📊 Slide {i} ({slide_type}): {title}")
            print(f"   ✅ HAS CHARTS: {len(slide['charts'])} chart(s)")
            for chart in slide["charts"]:
                print(f"      - {chart.get('type', '?')} chart: {chart.get('title', 'Untitled')}")
        
        if has_tables:
            table_count += len(slide["tables"])
            print(f"📋 Slide {i} ({slide_type}): {title}")
            print(f"   ✅ HAS TABLES: {len(slide['tables'])} table(s)")
    
    print(f"\n📈 Summary:")
    print(f"   Total slides: {len(result)}")
    print(f"   Charts: {chart_count}")
    print(f"   Tables: {table_count}")
    
    if chart_count == 0:
        print("\n❌ NO CHARTS GENERATED!")
        print("   Possible reasons:")
        print("   1. AI didn't detect numeric/trend data in prompt")
        print("   2. AI prompt instructions not clear enough")
        print("   3. AI model not following chart generation rules")
        
        print("\n📝 First slide content:")
        import json
        print(json.dumps(result[0] if result else {}, indent=2))
    else:
        print("\n✅ SUCCESS! AI is generating charts!")
        
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
