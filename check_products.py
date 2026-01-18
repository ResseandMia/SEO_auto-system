import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

url = os.environ.get('SUPABASE_URL')
key = os.environ.get('SUPABASE_ANON_KEY')

print(f"Supabase URL: {url}")
print(f"Connecting to Supabase...")

supabase = create_client(url, key)

# Get products
response = supabase.table('products').select('id, title, handle, status, tags').limit(20).execute()

print(f"\n=== Products in Database ===")
print(f"Total: {len(response.data)}")

for p in response.data:
    handle = p.get('handle', 'N/A')
    title = p.get('title', 'N/A')
    status = p.get('status', 'N/A')
    product_id = p.get('id', 'N/A')
    tags = p.get('tags', [])

    # Generate URL
    shopify_domain = os.environ.get('SHOPIFY_STORE', '').replace('https://', '').replace('/', '')
    url = f"https://{shopify_domain}/products/{handle}"

    print(f"\nID: {product_id}")
    print(f"Title: {title}")
    print(f"Handle: {handle}")
    print(f"Status: {status}")
    print(f"URL: {url}")
    print(f"Tags: {tags}")
