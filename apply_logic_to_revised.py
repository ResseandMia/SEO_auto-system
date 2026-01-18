
import sys
import os
import re
from datetime import datetime

# Mock Config
class Config:
    OPENROUTER_API_KEY = "mock"
    SHOPIFY_URL = "mock"

sys.path.append(os.getcwd())

# Mock modules if needed
sys.modules['config'] = type('module', (), {'Config': Config})

try:
    from content_enricher import ContentEnricher
except ImportError:
    pass

def process():
    enricher = ContentEnricher()
    
    # Path to the artifact
    input_path = r"C:\Users\Resse\.gemini\antigravity\brain\d2bc0306-1769-4182-944d-402fcbc01b3e\revised_content.html"
    output_path = r"C:\Users\Resse\.gemini\antigravity\brain\d2bc0306-1769-4182-944d-402fcbc01b3e\final_demo_article.html"
    
    if not os.path.exists(input_path):
        print(f"Error: Input file not found at {input_path}")
        return

    with open(input_path, 'r', encoding='utf-8') as f:
        html = f.read()
        
    print(f"Read {len(html)} bytes.")
    
    # 1. Fix Years
    html, fixes = enricher.fix_years(html)
    print(f"Fixed {len(fixes)} years.")
    
    # 2. Add Links
    # Assuming the article is about Cat Toys based on context
    product_url = "https://petzymart.com/collections/cat-toys"
    main_keyword = "Best Cat Toys" 
    
    html, added = enricher.add_internal_links(html, product_url, main_keyword)
    print(f"Added {added} links.")
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)
        
    print(f"Written to {output_path}")

if __name__ == "__main__":
    process()
