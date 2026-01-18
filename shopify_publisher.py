import os
import requests
import base64
from dotenv import load_dotenv

load_dotenv()

class ShopifyPublisher:
    def __init__(self):
        self.store_url = os.environ.get("SHOPIFY_STORE")
        self.access_token = os.environ.get("SHOPIFY_ACCESS_TOKEN")
        self.blog_id = os.environ.get("SHOPIFY_BLOG_ID")
        
        if self.store_url:
            self.store_url = self.store_url.replace("https://", "").replace("/", "")
            
        self.api_url = f"https://{self.store_url}/admin/api/2024-01"
        self.headers = {
            "X-Shopify-Access-Token": self.access_token,
            "Content-Type": "application/json"
        }

    def verify_credentials(self):
        if not self.store_url or not self.access_token or not self.blog_id:
            return False, "Missing .env configuration"
        
        # Test connection
        try:
            url = f"{self.api_url}/shop.json"
            response = requests.get(url, headers=self.headers)
            if response.status_code == 200:
                return True, "Connected to Shopify"
            else:
                return False, f"Connection failed: {response.text}"
        except Exception as e:
            return False, str(e)

    def publish_article(self, title, author, tags, body_html, image_url=None):
        """
        Create a new blog article in Shopify.
        """
        if not self.blog_id:
            return None, "Blog ID not configured"

        article_data = {
            "title": title,
            "author": author or "Admin",
            "tags": tags,
            "body_html": body_html,
            "published": True
        }

        # Add feature image if provided
        if image_url:
            article_data["image"] = {
                "src": image_url
            }

        payload = {
            "article": article_data
        }

        try:
            url = f"{self.api_url}/blogs/{self.blog_id}/articles.json"
            print(f"Post to: {url}")
            response = requests.post(url, json=payload, headers=self.headers)
            
            if response.status_code == 201:
                data = response.json().get("article", {})
                return {
                    "id": data.get("id"),
                    "handle": data.get("handle"),
                    "url": f"https://{self.store_url}/blogs/news/{data.get('handle')}", # Assuming 'news' handle for blog, but ideally verify
                    "admin_url": f"https://{self.store_url}/admin/blogs/{self.blog_id}/articles/{data.get('id')}"
                }, None
            else:
                return None, f"Shopify API Error {response.status_code}: {response.text}"

        except Exception as e:
            return None, f"Exception creating article: {str(e)}"

    def get_all_products(self):
        """
        Fetch all products from Shopify using pagination.
        """
        if not self.store_url or not self.access_token:
            return None, "Shopify credentials missing"

        all_products = []
        url = f"{self.api_url}/products.json?limit=250&status=active"
        
        try:
            while url:
                print(f"Fetching products from: {url}")
                response = requests.get(url, headers=self.headers)
                
                if response.status_code != 200:
                    return None, f"Error fetching products: {response.text}"
                
                data = response.json()
                products = data.get("products", [])
                all_products.extend(products)
                
                # Check for Link header pagination
                link_header = response.headers.get("Link")
                url = None # Reset
                if link_header:
                    links = link_header.split(", ")
                    for link in links:
                        if 'rel="next"' in link:
                            url = link[link.find("<")+1 : link.find(">")]
                            break
            
            return all_products, None

        except Exception as e:
            return None, f"Exception fetching products: {str(e)}"

if __name__ == "__main__":
    # Test
    publisher = ShopifyPublisher()
    valid, msg = publisher.verify_credentials()
    print(f"Verified: {valid} - {msg}")
