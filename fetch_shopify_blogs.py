import requests
import os
from dotenv import load_dotenv

load_dotenv()

# 从环境变量读取敏感凭据（请勿硬编码）
API_KEY = os.environ.get("SHOPIFY_API_KEY", "")
ACCESS_TOKEN = os.environ.get("SHOPIFY_ACCESS_TOKEN", "")
STORE_URL = os.environ.get("SHOPIFY_STORE_URL", "").replace("https://", "").replace("http://", "")

def get_blogs():
    url = f"https://{STORE_URL}/admin/api/2024-01/blogs.json"
    
    # Try 1: X-Shopify-Access-Token
    print(f"👉 Trying X-Shopify-Access-Token with {url}...")
    headers = {
        "X-Shopify-Access-Token": ACCESS_TOKEN,
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            print("✅ Success with Token Header!")
            print_blogs(response.json())
            return
        else:
            print(f"❌ Token Header Failed: {response.status_code} - {response.text}")
            
    except Exception as e:
        print(f"❌ Exception: {e}")

    # Try 2: Basic Auth (API Key : Access Token)
    print(f"\n👉 Trying Basic Auth (API Key : Access Token)...")
    try:
        response = requests.get(url, auth=(API_KEY, ACCESS_TOKEN))
        if response.status_code == 200:
            print("✅ Success with Basic Auth!")
            print_blogs(response.json())
            return
        else:
             print(f"❌ Basic Auth Failed: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"❌ Exception 2: {e}")

def print_blogs(data):
    blogs = data.get("blogs", [])
    print(f"✅ Found {len(blogs)} blogs:")
    for b in blogs:
        print(f"   ID: {b['id']} | Title: {b['title']} | Handle: {b['handle']}")
    
    if blogs:
        print(f"\n💡 Suggested .env setting:\nSHOPIFY_BLOG_ID={blogs[0]['id']}")

if __name__ == "__main__":
    get_blogs()
