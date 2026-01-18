
import sys
import os
import re
from datetime import datetime

# Mock Config to avoid import errors
class Config:
    OPENROUTER_API_KEY = "mock_key"
    SHOPIFY_URL = "mock_url"

# Add current dir to sys.path
sys.path.append(os.getcwd())

# We need to ensure we can import ContentEnricher
# If content_enricher.py has imports that fail, we might need to mock them in sys.modules
# But let's try importing directly first.
try:
    from content_enricher import ContentEnricher
except ImportError:
    # If config import fails, mock it
    sys.modules['config'] = type('module', (), {'Config': Config})
    from content_enricher import ContentEnricher

def run_demo():
    enricher = ContentEnricher()
    
    # 1. Simulate "Bad" Content
    html_input = """
    <h2>Best Cat Toys 2024 Review</h2>
    <p>We tested the top products of 2022 and 2023 to bring you this list.</p>
    <p>If you need a reliable cat carrier for travel, check out our recommendations.</p>
    <p>Our interactive feather wand is perfect for energetic cats.</p>
    <p>This product is highly recommended by vets.</p>
    """
    
    product_url = "https://petzymart.com/products/example-product"
    main_keyword = "Best Cat Carrier 2024" # Scenario where keyword matches product type
    
    print("--- Original Content ---")
    print(html_input.strip())
    print("\n")
    
    # 2. Run Fix Years
    print("--- Running Fix Years ---")
    html_fixed, fixes = enricher.fix_years(html_input)
    if fixes:
        for fix in fixes:
            print(f"✅ {fix}")
    else:
        print("❌ No years fixed (Unexpected)")
        
    print(f"Result snippet: ...{html_fixed.split('</h2>')[0]}</h2>...")
    print("\n")
    
    # 3. Run Internal Linking
    print(f"--- Running Internal Linking (Target: '{main_keyword}') ---")
    # Note: main_keyword "Best Cat Carrier 2024" should trigger "Cat Carrier" match, 
    # but the text has "cat carrier". Let's see if it matches.
    
    html_linked, added = enricher.add_internal_links(html_fixed, product_url, main_keyword)
    
    if added > 0:
        print(f"✅ Added {added} internal links")
    else:
        print("❌ No links added")
        
    # Check if links are present
    if product_url in html_linked:
        print("Link found in HTML!")
        # Print lines with links
        for line in html_linked.split('\n'):
            if product_url in line:
                print(f"Linked Line: {line.strip()}")
                
    # 4. Check 'this product' fallback
    # The text has "This product is highly recommended". It should likely be linked if slot available.
    
    print("\n--- Final HTML Content ---")
    print(html_linked.strip())

if __name__ == "__main__":
    run_demo()
