import os
from supabase import create_client, Client

class CloudDatabase:
    def __init__(self):
        url: str = os.environ.get("SUPABASE_URL")
        key: str = os.environ.get("SUPABASE_ANON_KEY")
        if not url or not key:
            raise ValueError("Supabase URL and Key must be set in environment variables")
        self.supabase: Client = create_client(url, key)

    def get_keywords(self):
        """Fetch all keywords ordered by creation date."""
        try:
            response = self.supabase.table("keywords").select("*").order("created_at", desc=True).execute()
            return response.data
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

    def get_settings(self):
        """Get all settings as a dictionary."""
        try:
            response = self.supabase.table("api_settings").select("*").execute()
            settings = {}
            for item in response.data:
                settings[item['setting_key']] = item['setting_value']
            return settings
        except Exception as e:
            print(f"Error getting settings: {e}")
            return {}

    def update_setting(self, key, value):
        """Update or insert a setting."""
        try:
            # Upsert logic
            existing = self.supabase.table("api_settings").select("id").eq("setting_key", key).execute()
            if existing.data:
                self.supabase.table("api_settings").update({"setting_value": value}).eq("setting_key", key).execute()
            else:
                self.supabase.table("api_settings").insert({"setting_key": key, "setting_value": value}).execute()
            return True
        except Exception as e:
            print(f"Error updating setting: {e}")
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
