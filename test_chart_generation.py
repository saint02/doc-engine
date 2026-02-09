#!/usr/bin/env python3
"""Quick test to verify AI generates charts for revenue prompts"""
import requests
import json

# Test the doc_engine generation
payload = {
    "prompt": "Q1 2026 revenue growth with sales metrics",
    "documentType": "slide_deck",
    "design": {
        "font": "Inter",
        "primaryColour": "#1a365d",
        "accentColour": "#2b6cb0"
    },
    "slideCount": 6
}

print("🧪 Testing chart generation...")
print(f"Prompt: {payload['prompt']}\n")

response = requests.post("http://localhost:8000/generate-document", json=payload)

if response.status_code == 200:
    result = response.json()
    html = result.get("documentHtml", "")
    
    # Check for chart elements
    has_canvas = '<canvas' in html
    has_chart_data = 'data-chart-type' in html
    has_chart_class = 'slide-chart' in html
    
    print("✅ Generation successful!")
    print(f"\n📊 Chart Detection:")
    print(f"  - Canvas elements: {'✅ YES' if has_canvas else '❌ NO'}")
    print(f"  - Chart data attributes: {'✅ YES' if has_chart_data else '❌ NO'}")
    print(f"  - Chart CSS classes: {'✅ YES' if has_chart_class else '❌ NO'}")
    
    # Count charts
    chart_count = html.count('<canvas')
    table_count = html.count('<table')
    
    print(f"\n📈 Visual Elements:")
    print(f"  - Charts: {chart_count}")
    print(f"  - Tables: {table_count}")
    
    if chart_count > 0:
        print("\n🎉 SUCCESS! Charts are being generated!")
    else:
        print("\n⚠️  WARNING: No charts found in output")
        print("\nFirst 500 chars of HTML:")
        print(html[:500])
        
else:
    print(f"❌ Error: {response.status_code}")
    print(response.text)
