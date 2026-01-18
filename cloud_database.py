import os
from typing import List
from supabase import create_client, Client

class CloudDatabase:
    def __init__(self):
        url: str = os.environ.get("SUPABASE_URL")
        key: str = os.environ.get("SUPABASE_ANON_KEY")
        if not url or not key:
            raise ValueError("Supabase URL and Key must be set in environment variables")
        self.supabase: Client = create_client(url, key)

    def get_keywords(self):
        """Fetch all keywords ordered by creation date with extended status."""
        try:
            # Join with research_data to get generation_status and enriched_status
            response = self.supabase.table("keywords").select("*, research_data(generation_status, enriched_status)").order("created_at", desc=True).execute()
            data = response.data
            
            # Flatten the nested research_data
            for item in data:
                # Default values
                item['generation_status'] = None
                item['enriched_status'] = None
                
                if item.get('research_data') and len(item['research_data']) > 0:
                    # research_data is a list because of the relationship
                    rd = item['research_data'][0]
                    item['generation_status'] = rd.get('generation_status')
                    item['enriched_status'] = rd.get('enriched_status')
                
                # Clean up the nested object (optional, but keeps payload clean)
                if 'research_data' in item:
                    del item['research_data']
                    
            return data
        except Exception as e:
            print(f"Error fetching keywords: {e}")
            return []

    def add_keyword(self, keyword, secondary_keyword=None, topic=None, wordcounts=None, specific=None, product=None):
        """Add a new keyword with 'seed' status and optional extended fields."""
        try:
            data = {
                "keyword": keyword, 
                "status": "seed", 
                "source": "manual",
                "secondary_keyword": secondary_keyword,
                "topic": topic,
                "wordcounts": wordcounts,
                "specific": specific,
                "product": product
            }
            # Remove None values to avoid overwriting with nulls
            data = {k: v for k, v in data.items() if v is not None}
            response = self.supabase.table("keywords").insert(data).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Error adding keyword: {e}")
            return None

    def update_keyword_data(self, keyword, data):
        """Update keyword with extended fields (secondary_keyword, topic, wordcounts, specific, product)."""
        try:
            # Filter allowed fields only
            allowed_fields = {'secondary_keyword', 'topic', 'wordcounts', 'specific', 'product', 'status'}
            filtered_data = {k: v for k, v in data.items() if k in allowed_fields}
            if not filtered_data:
                return False
            self.supabase.table("keywords").update(filtered_data).eq("keyword", keyword).execute()
            return True
        except Exception as e:
            print(f"Error updating keyword data: {e}")
            return False

    def delete_keyword(self, keyword):
        """Delete a keyword and cascading data."""
        try:
            self.supabase.table("keywords").delete().eq("keyword", keyword).execute()
            return True
        except Exception as e:
            print(f"Error deleting keyword: {e}")
            return False

    def update_keyword_status(self, keyword, status):
        """Update the status of a keyword."""
        try:
            self.supabase.table("keywords").update({"status": status}).eq("keyword", keyword).execute()
            return True
        except Exception as e:
            print(f"Error updating status: {e}")
            return False

    def save_research(self, keyword, research_data, brief_data=None):
        """Save complete research results and content brief."""
        try:
            # 构建数据对象，包含所有研究字段
            data = {
                "keyword": keyword,
                # 原有字段（保持兼容）
                "search_results": research_data,
                "ai_analysis": brief_data,
                # Research Agent 输出的详细字段
                "search_intent": research_data.get("search_intent", ""),
                "topic_summary": research_data.get("topic_summary", ""),
                "long_tail_keywords": research_data.get("long_tail_keywords", []),
                "semantic_subtopics": research_data.get("semantic_subtopics", []),
                "people_also_ask": research_data.get("people_also_ask", []),
                "top_competitors": research_data.get("top_competitors", []),
                "content_gaps": research_data.get("content_gaps", []),
                "estimated_word_count": research_data.get("estimated_word_count", 0),
                "suggested_format": research_data.get("suggested_format", ""),
                "research_status": "completed"
            }
            
            # 如果有 Content Brief 数据，也一并保存
            if brief_data:
                data["secondary_keyword"] = brief_data.get("secondary_keyword", "")
                data["topic"] = brief_data.get("topic", "")
                data["wordcounts"] = brief_data.get("wordcounts", 0)
                data["specific"] = brief_data.get("specific", "")
            
            # Check if exists, update or insert
            existing = self.supabase.table("research_data").select("id").eq("keyword", keyword).execute()
            if existing.data:
                self.supabase.table("research_data").update(data).eq("keyword", keyword).execute()
            else:
                self.supabase.table("research_data").insert(data).execute()
            return True
        except Exception as e:
            print(f"Error saving research: {e}")
            return False
            
    def save_generation_data(self, keyword, gen_data):
        """Save text generation results (outline, article, seo meta)."""
        try:
            # Map fields to DB columns
            data = {
                "keyword": keyword,
                "outline": gen_data.get("outline", ""),
                "article": gen_data.get("article", ""),
                "optimized_article": gen_data.get("optimized_article", ""),
                "seo_title": gen_data.get("seo_title", ""),
                "seo_description": gen_data.get("seo_description", ""),
                "generation_status": "article_written" if gen_data.get("success") else "failed"
            }
            
            # Upsert into research_data table (assuming it holds gen fields)
            existing = self.supabase.table("research_data").select("id").eq("keyword", keyword).execute()
            if existing.data:
                self.supabase.table("research_data").update(data).eq("keyword", keyword).execute()
            else:
                self.supabase.table("research_data").insert(data).execute()
            
            # Also update main status
            self.update_keyword_status(keyword, "generated")
            return True
        except Exception as e:
            print(f"Error saving generation data: {e}")
            return False

    def get_research(self, keyword):
        """Get research data for a keyword."""
        try:
            response = self.supabase.table("research_data").select("*").eq("keyword", keyword).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Error getting research: {e}")
            return None

    def save_brief(self, keyword, brief_content, metadata):
        """Save content brief."""
        try:
            data = {
                "keyword": keyword,
                "brief_content": brief_content,
                "metadata": metadata
            }
            existing = self.supabase.table("content_briefs").select("id").eq("keyword", keyword).execute()
            if existing.data:
                self.supabase.table("content_briefs").update(data).eq("keyword", keyword).execute()
            else:
                self.supabase.table("content_briefs").insert(data).execute()
            return True
        except Exception as e:
            print(f"Error saving brief: {e}")
            return False
            
    def get_brief(self, keyword):
        """Get brief for a keyword."""
        try:
            response = self.supabase.table("content_briefs").select("*").eq("keyword", keyword).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Error getting brief: {e}")
            return None

    def save_enriched_data(self, keyword, enrich_data):
        """Save enriched content data from content_enricher."""
        try:
            import json
            
            # 构建要保存的数据
            data = {
                "enriched_html": enrich_data.get("enriched_html", ""),
                "enriched_seo_title": enrich_data.get("enriched_seo_title", ""),
                "enriched_seo_description": enrich_data.get("enriched_seo_description", ""),
                "feature_image": enrich_data.get("feature_image", ""),
                "handle": enrich_data.get("handle", ""),
                "enriched_status": "completed" if enrich_data.get("status") == "completed" else "failed"
            }
            
            # 保存图片数据（转为 JSON 字符串存储）
            images = enrich_data.get("images", [])
            if images:
                data["enriched_images"] = json.dumps(images)
            
            # 保存视频数据
            videos = enrich_data.get("videos", {})
            if videos:
                data["enriched_videos"] = json.dumps(videos)
            
            # 保存 AI 增强内容（FAQ, Key Takeaways 等）
            ai_content = enrich_data.get("ai_content", {})
            if ai_content:
                data["ai_enhancements"] = json.dumps(ai_content)
            
            # Upsert to research_data table
            existing = self.supabase.table("research_data").select("id").eq("keyword", keyword).execute()
            if existing.data:
                self.supabase.table("research_data").update(data).eq("keyword", keyword).execute()
            else:
                data["keyword"] = keyword
                self.supabase.table("research_data").insert(data).execute()
            
            # 更新关键词状态为 enriched
            self.update_keyword_status(keyword, "enriched")
            
            return True
        except Exception as e:
            print(f"Error saving enriched data: {e}")
            return False

    def save_blog_result(self, keyword, enriched_html, youtube_data, shopify_url=None):
        """Save final blog result."""
        try:
            data = {
                "keyword": keyword,
                "enriched_content": enriched_html,
                "youtube_videos": youtube_data
            }
            if shopify_url:
                data["shopify_url"] = shopify_url
                data["published_at"] = "now()"
                
            existing = self.supabase.table("blog_results").select("id").eq("keyword", keyword).execute()
            if existing.data:
                self.supabase.table("blog_results").update(data).eq("keyword", keyword).execute()
            else:
                self.supabase.table("blog_results").insert(data).execute()
            return True
        except Exception as e:
            print(f"Error saving blog result: {e}")
            return False

    def save_publish_result(self, keyword, shopify_data):
        """Update database with publish success."""
        try:
            # 1. Update blog_results with shopify data
            data = {
                "shopify_url": shopify_data.get("url"),
                "shopify_payload": shopify_data, # Store full response data
                "published_at": "now()"
            }
            self.supabase.table("blog_results").update(data).eq("keyword", keyword).execute()
            
            # 2. Update keyword status to 'published'
            self.supabase.table("keywords").update({"status": "published"}).eq("keyword", keyword).execute()
            
            # 3. Update research_data publish_status if we decide to add it, 
            # but for now keyword.status is sufficient.
            
            return True
        except Exception as e:
            print(f"Error saving publish result: {e}")
            return False

    def get_settings(self):
        """Get all settings as a dictionary. Tries 'settings' table first, falls back to 'api_settings'."""
        try:
            # 尝试新表 settings
            response = self.supabase.table("settings").select("*").execute()
            settings = {}
            for item in response.data:
                settings[item.get('key', item.get('setting_key'))] = item.get('value', item.get('setting_value'))
            return settings
        except Exception as e1:
            print(f"Error getting settings from 'settings' table: {e1}, trying 'api_settings'...")
            try:
                # 回退到旧表 api_settings
                response = self.supabase.table("api_settings").select("*").execute()
                settings = {}
                for item in response.data:
                    settings[item['setting_key']] = item['setting_value']
                return settings
            except Exception as e2:
                print(f"Error getting settings from 'api_settings' table: {e2}")
                return {}

    
    # --- Pipeline Runs ---
    def create_pipeline_run(self, keyword):
        """Create a new pipeline run record."""
        try:
            data = {
                "keyword": keyword,
                "status": "pending",
                "stage": "queued",
                "progress": 0,
                "logs": []
            }
            response = self.supabase.table("pipeline_runs").insert(data).execute()
            return response.data[0]['id'] if response.data else None
        except Exception as e:
            print(f"Error creating pipeline run: {e}")
            return None

    def update_pipeline_run(self, run_id, status=None, stage=None, progress=None, error=None):
        """Update fields of a pipeline run."""
        try:
            update_data = {}
            if status: update_data['status'] = status
            if stage: update_data['stage'] = stage
            if progress is not None: update_data['progress'] = progress
            if error: update_data['error_message'] = error
            
            update_data['updated_at'] = 'now()'
            
            self.supabase.table("pipeline_runs").update(update_data).eq("id", run_id).execute()
        except Exception as e:
            print(f"Error updating pipeline run: {e}")

    def append_pipeline_log(self, run_id, log_entry):
        """Append a log entry to the logs array."""
        # Note: Supabase/PostgREST doesn't support 'array_append' via standard UPDATE easily without stored proc.
        # We might need to fetch, append, save. OR use a JSONB field.
        # Ideally, we fetch logs, append, update.
        try:
            # 1. Fetch current logs
            res = self.supabase.table("pipeline_runs").select("logs").eq("id", run_id).execute()
            if not res.data: return
            
            current_logs = res.data[0].get('logs') or []
            if isinstance(current_logs, str): # Handle if it comes back as string (unlikely for jsonb)
                try: current_logs = json.loads(current_logs)
                except: current_logs = []
            
            current_logs.append(log_entry)
            
            # 2. Update
            self.supabase.table("pipeline_runs").update({"logs": current_logs}).eq("id", run_id).execute()
        except Exception as e:
            print(f"Error appending log: {e}")

    def update_pipeline_run_result(self, run_id, result_data):
        """Update the result_data for a pipeline run."""
        try:
            self.supabase.table("pipeline_runs").update({"result_data": result_data}).eq("id", run_id).execute()
        except Exception as e:
            print(f"Error updating pipeline result: {e}")

    def get_pipeline_runs(self, limit=50):
        """Get recent pipeline runs."""
        try:
            res = self.supabase.table("pipeline_runs").select("*").order("created_at", desc=True).limit(limit).execute()
            return res.data
        except Exception as e:
            print(f"Error getting pipeline runs: {e}")
            return []

    def get_pipeline_run(self, run_id):
        """Get a single pipeline run by ID."""
        try:
            res = self.supabase.table("pipeline_runs").select("*").eq("id", run_id).execute()
            return res.data[0] if res.data else None
        except Exception as e:
            print(f"Error getting pipeline run: {e}")
            return None

    def reset_pipeline_run(self, run_id, stage="queued", progress=0):
        """Reset a pipeline run for retry."""
        try:
            data = {
                "status": "pending",
                "stage": stage,
                "progress": progress,
                "error_message": None,
                "updated_at": "now()"
            }
            self.supabase.table("pipeline_runs").update(data).eq("id", run_id).execute()
            return True
        except Exception as e:
            print(f"Error resetting pipeline run: {e}")
            return False

    def update_setting(self, key, value):
        """Update or insert a setting. Tries 'settings' table first, falls back to 'api_settings'."""
        try:
            # 尝试新表 settings
            existing = self.supabase.table("settings").select("*").eq("key", key).execute()
            if existing.data:
                self.supabase.table("settings").update({"value": value}).eq("key", key).execute()
            else:
                self.supabase.table("settings").insert({"key": key, "value": value}).execute()
            return True
        except Exception as e1:
            print(f"Error updating setting in 'settings' table: {e1}, trying 'api_settings'...")
            try:
                # 回退到旧表 api_settings
                existing = self.supabase.table("api_settings").select("id").eq("setting_key", key).execute()
                if existing.data:
                    self.supabase.table("api_settings").update({"setting_value": value}).eq("setting_key", key).execute()
                else:
                    self.supabase.table("api_settings").insert({"setting_key": key, "setting_value": value}).execute()
                return True
            except Exception as e2:
                print(f"Error updating setting in 'api_settings' table: {e2}")
                return False
            
    def get_stats(self):
        """Get dashboard stats."""
        try:
            keywords_resp = self.supabase.table("keywords").select("status", count="exact").execute()
            total = keywords_resp.count if keywords_resp.count else 0
            
            # Count by status - Supabase postgrest doesn't do group by easily in client, 
            # so we'll fetch all status (assuming list isn't huge) or make separate count queries.
            # For scalability, separate count queries are better.
            
            pending = self.supabase.table("keywords").select("*", count="exact").eq("status", "seed").execute().count
            researched = self.supabase.table("keywords").select("*", count="exact").eq("status", "researched").execute().count
            ready = self.supabase.table("keywords").select("*", count="exact").eq("status", "ready").execute().count
            published = self.supabase.table("keywords").select("*", count="exact").eq("status", "published").execute().count
            
            return {
                "total": total,
                "pending": pending,
                "researched": researched,
                "ready": ready,
                "published": published
            }
        except Exception as e:
            print(f"Error getting stats: {e}")
            # Return zeros on error
            return {
                "total": 0, "pending": 0, "researched": 0, "ready": 0, "published": 0
            }

    # --- Product Methods ---
    def save_product(self, product_data):
        """Upsert a product into the products table."""
        try:
            # Check if exists by shopify_id
            existing = self.supabase.table("products").select("id").eq("shopify_id", product_data['shopify_id']).execute()
            if existing.data:
                # Update
                self.supabase.table("products").update(product_data).eq("shopify_id", product_data['shopify_id']).execute()
            else:
                # Insert
                self.supabase.table("products").insert(product_data).execute()
            return True
        except Exception as e:
            print(f"Error saving product {product_data.get('title')}: {e}")
            return False

    def get_all_products(self):
        """Fetch all active products with full details."""
        try:
            response = self.supabase.table("products").select("*").eq("status", "active").order("title").execute()
            return response.data
        except Exception as e:
            print(f"Error fetching products: {e}")
            return []

    def get_product_catalog(self):
        """
        Get a lightweight catalog for AI context.
        Returns list of dicts: {'id': id, 'title': title, 'tags': tags, 'handle': handle, 'collection': collection}
        """
        try:
            response = self.supabase.table("products").select("id, title, handle, tags, price, collection").eq("status", "active").limit(100).execute() # Limit to prevent overflow
            return response.data
        except Exception as e:
            print(f"Error fetching catalog: {e}")
            return []

    def delete_products(self, product_ids: List[int]) -> int:
        """
        Delete products from the database by their IDs.

        Args:
            product_ids: List of product IDs to delete

        Returns:
            Number of products deleted
        """
        try:
            response = self.supabase.table("products").delete().in_("id", product_ids).execute()
            return len(response.data) if response.data else 0
        except Exception as e:
            print(f"Error deleting products: {e}")
            raise

    # ============================================================
    # Single Setting Helper
    # ============================================================

    def get_setting(self, key: str, default: str = "") -> str:
        """
        Get a specific setting value. Tries 'settings' table first, falls back to 'api_settings'.

        Args:
            key: Setting key
            default: Default value if not found

        Returns:
            Setting value or default
        """
        try:
            # 尝试新表 settings
            response = self.supabase.table("settings").select("*").eq("key", key).execute()
            if response.data:
                return response.data[0]['value']
        except Exception as e1:
            print(f"Error getting setting from 'settings' table: {e1}, trying 'api_settings'...")
            try:
                # 回退到旧表 api_settings
                response = self.supabase.table("api_settings").select("*").eq("setting_key", key).execute()
                if response.data:
                    return response.data[0]['setting_value']
            except Exception as e2:
                print(f"Error getting setting from 'api_settings' table: {e2}")
        return default

