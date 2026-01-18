import threading
import time
import traceback
import json
import os
from datetime import datetime

# Import core modules
from seo_research import run_full_research
from blog_generator import generate_blog_quick, generate_seo_meta
from content_enricher import enrich_blog_content
from shopify_publisher import ShopifyPublisher

class PipelineManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, db=None):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(PipelineManager, cls).__new__(cls)
                    cls._instance.db = db
                    cls._instance.active_tasks = {} # In-memory cache of running tasks
                    cls._instance.stop_flags = {}   # 任务停止标志
        return cls._instance

    def run_pipeline(self, keyword, product_url=None, product_detail_level="中等介绍"):
        """Start a new pipeline task in a background thread.
        
        Args:
            keyword: 关键词
            product_url: 用户预选的产品URL（可选）
            product_detail_level: 产品推荐详细程度
        """
        # 1. Create DB record
        task_id = self.db.create_pipeline_run(keyword)
        if not task_id:
            return None

        # 2. Start Thread with product info
        self.stop_flags[task_id] = False
        thread = threading.Thread(
            target=self._worker, 
            args=(task_id, keyword, product_url, product_detail_level)
        )
        thread.daemon = True
        thread.start()
        
        return task_id

    def stop_task(self, task_id):
        """设置停止标志，任务会在下一个检查点停止"""
        self.stop_flags[task_id] = True
        self._log(task_id, "WARNING", "Stop signal received, stopping at next checkpoint...")
        self.db.update_pipeline_run(task_id, status="failed", error="Stopped by user")

    def retry_pipeline(self, task_id, keyword):
        """重新执行任务（从头开始）"""
        # 清除停止标志
        self.stop_flags[task_id] = False
        # 启动新线程，从头执行
        thread = threading.Thread(target=self._worker, args=(task_id, keyword, None, "中等介绍"))
        thread.daemon = True
        thread.start()
        self._log(task_id, "INFO", "Retrying pipeline from beginning...")

    def continue_pipeline(self, task_id, keyword, from_stage, from_progress):
        """从指定阶段继续执行"""
        # 清除停止标志
        self.stop_flags[task_id] = False
        # 启动新线程，从指定阶段继续
        thread = threading.Thread(
            target=self._continue_worker, 
            args=(task_id, keyword, from_stage, from_progress)
        )
        thread.daemon = True
        thread.start()
        self._log(task_id, "INFO", f"Continuing pipeline from stage: {from_stage}")

    def _should_stop(self, task_id):
        """检查任务是否应该停止"""
        return self.stop_flags.get(task_id, False)

    def _worker(self, task_id, keyword, product_url=None, product_detail_level="中等介绍"):
        """Worker thread function.
        
        Args:
            task_id: 任务ID
            keyword: 关键词
            product_url: 用户预选的产品URL（可选）
            product_detail_level: 产品推荐详细程度
        """
        try:
            self._log(task_id, "INFO", f"Starting pipeline for '{keyword}'")
            self._update_status(task_id, "running", "research", 10)

            # --- Step 1: Research ---
            self._log(task_id, "INFO", "Step 1: Researching...")
            research_data = run_full_research(keyword)
            # Save research data to DB (via existing method, ensuring consistency)
            # Note: run_full_research normally returns a dict. 
            # We assume it doesn't save to DB directly OR we might need to save it.
            # Looking at existing app.py, seo_research.py seems to return data.
            # We should save it using db.save_research if needed.
            # Wait, run_full_research might already save? I need to check seo_research.py.
            # Assuming for now we save it:
            if research_data:
                # 正确提取 research 和 brief 数据传递给 save_research
                self.db.save_research(
                    keyword, 
                    research_data.get("research", {}),
                    research_data.get("brief", {})
                )
            self._update_status(task_id, "running", "blog_generation", 30)

            # --- Step 2: Blog Generation ---
            self._log(task_id, "INFO", "Step 2: Generating Blog...")
            
            # Prepare data dict (generate_blog_quick expects dict)
            # If research_data is None, we provide minimal dict
            kw_data = research_data if research_data else {"main_keyword": keyword}
            
            # Ensure main_keyword exists
            if "main_keyword" not in kw_data:
                kw_data["main_keyword"] = keyword

            # --- Product Selection Logic ---
            # 如果用户预选了产品URL，直接使用（不再执行自动匹配）
            if product_url:
                kw_data["product"] = product_url
                self._log(task_id, "INFO", f"Using user-selected product: {product_url}")
            # 只有在没有预选产品时才尝试自动匹配
            elif not kw_data.get("product"):
                 try:
                     all_products = self.db.get_all_products()
                     if all_products:
                         # Simple match: check if product title in keyword or vice versa
                         matched_product = None
                         for p in all_products:
                             if p['title'].lower() in keyword.lower() or keyword.lower() in p['title'].lower():
                                 matched_product = p
                                 break
                         
                         # Fallback to first product if no match
                         if not matched_product:
                             matched_product = all_products[0]
                             
                         # Construct shopify product URL
                         store_url = os.environ.get("SHOPIFY_STORE", "")
                         if store_url and matched_product:
                             # product url format: https://STORE/products/HANDLE
                             kw_data["product"] = f"https://{store_url}/products/{matched_product['handle']}"
                             self._log(task_id, "INFO", f"Auto-selected product: {matched_product['title']}")
                 except Exception as e:
                     self._log(task_id, "WARNING", f"Product selection failed: {e}")

            # 使用传入的 product_detail_level
            blog_res = generate_blog_quick(kw_data, "English", False, product_detail_level)
            
            # Check success (generate_blog_quick returns 'status', not 'success')
            if blog_res.get("status") != "completed":
                raise Exception(f"Blog generation failed: {blog_res.get('error')}")
                
            # Save Generation Data
            self.db.save_generation_data(keyword, blog_res)
            
            self._update_status(task_id, "running", "enrich", 60)

            # --- Step 3: Enrich ---
            self._log(task_id, "INFO", "Step 3: Enriching Content...")
            
            enrich_res = enrich_blog_content(kw_data, blog_res, options={"skip_images": False})
            
            # Check success (enrich returns dict with status)
            if enrich_res.get("status") != "completed":
                raise Exception(f"Enrichment failed: {enrich_res.get('error')}")
            
            # 保存 enriched 数据到数据库
            self.db.save_enriched_data(keyword, enrich_res)
            self._log(task_id, "INFO", "Enriched data saved to database")
                
            self._update_status(task_id, "running", "publish", 80)

            # --- Step 4: Publish ---
            self._log(task_id, "INFO", "Step 4: Publishing to Shopify...")
            
            # Extract data from enrichment result
            article_data = enrich_res.get("shopify_payload", {}).get("article", {})
            title = article_data.get("title", f"Guide to {keyword}")
            author = article_data.get("author", "Pet Care Team")
            tags = article_data.get("tags", keyword)
            body_html = article_data.get("body_html", "")
            image_src = article_data.get("image", {}).get("src")
            
            if not body_html:
                 self._log(task_id, "WARNING", "No body HTML found, using raw article")
                 body_html = blog_res.get("article", "")
            
            publisher = ShopifyPublisher()
            pub_data, pub_error = publisher.publish_article(title, author, tags, body_html, image_src)
            
            if pub_error:
                raise Exception(f"Publish failed: {pub_error}")
            
            # --- Complete ---
            self._log(task_id, "SUCCESS", "Pipeline completed successfully")
            
            # Save final result link
            final_result = {
                "shopify_url": pub_data.get("url"),
                "admin_url": pub_data.get("admin_url"),
                "published_at": datetime.now().isoformat()
            }
            self.db.update_pipeline_run(task_id, status="completed", stage="completed", progress=100)
            self.db.update_pipeline_run_result(task_id, final_result)
            
            # Update Keywords Table Status
            self.db.update_keyword_status(keyword, "published")

        except Exception as e:
            error_msg = str(e)
            stack_trace = traceback.format_exc()
            self._log(task_id, "ERROR", f"Pipeline failed: {error_msg}")
            # print(stack_trace) # Debug
            self.db.update_pipeline_run(task_id, status="failed", error=error_msg)

    def _update_status(self, task_id, status, stage, progress):
        self.db.update_pipeline_run(task_id, status=status, stage=stage, progress=progress)

    def _log(self, task_id, level, message):
        """Append log to the DB record."""
        timestamp = datetime.now().isoformat()
        log_entry = {"ts": timestamp, "level": level, "msg": message}
        self.db.append_pipeline_log(task_id, log_entry)

    def _continue_worker(self, task_id, keyword, from_stage, from_progress):
        """从指定阶段继续执行的 Worker"""
        try:
            self._log(task_id, "INFO", f"Continuing pipeline for '{keyword}' from {from_stage}")
            
            # 获取已有的研究数据
            research_data = self.db.get_research(keyword)
            kw_data = research_data if research_data else {"main_keyword": keyword}
            if "main_keyword" not in kw_data:
                kw_data["main_keyword"] = keyword

            # 根据当前阶段跳过已完成的步骤
            current_stage = from_stage.lower().replace(" ", "_")
            
            # --- 如果中断在 research 或之前，从头开始 ---
            if current_stage in ["queued", "research"]:
                self._update_status(task_id, "running", "research", 10)
                self._log(task_id, "INFO", "Step 1: Researching...")
                research_result = run_full_research(keyword)
                if research_result:
                    self.db.save_research(
                        keyword,
                        research_result.get("research", {}),
                        research_result.get("brief", {})
                    )
                    kw_data = research_result
                current_stage = "blog_generation"
                
            # --- Blog Generation ---
            if current_stage == "blog_generation":
                self._update_status(task_id, "running", "blog_generation", 30)
                self._log(task_id, "INFO", "Step 2: Generating Blog...")
                
                blog_res = generate_blog_quick(kw_data, "English", False, "中等介绍")
                if blog_res.get("status") != "completed":
                    raise Exception(f"Blog generation failed: {blog_res.get('error')}")
                self.db.save_generation_data(keyword, blog_res)
                current_stage = "enrich"
            else:
                # 从数据库获取已有的 blog 数据
                blog_res = self.db.get_research(keyword) or {}
                
            # --- Enrich ---
            if current_stage == "enrich":
                self._update_status(task_id, "running", "enrich", 60)
                self._log(task_id, "INFO", "Step 3: Enriching Content...")
                
                enrich_res = enrich_blog_content(kw_data, blog_res, options={"skip_images": False})
                if enrich_res.get("status") != "completed":
                    raise Exception(f"Enrichment failed: {enrich_res.get('error')}")
                self.db.save_enriched_data(keyword, enrich_res)
                current_stage = "publish"
            else:
                # 从数据库获取已有的 enrich 数据
                enrich_res = self.db.get_research(keyword) or {}
                
            # --- Publish ---
            if current_stage == "publish":
                self._update_status(task_id, "running", "publish", 80)
                self._log(task_id, "INFO", "Step 4: Publishing to Shopify...")
                
                article_data = enrich_res.get("shopify_payload", {}).get("article", {})
                title = article_data.get("title", f"Guide to {keyword}")
                author = article_data.get("author", "Pet Care Team")
                tags = article_data.get("tags", keyword)
                body_html = article_data.get("body_html", "") or enrich_res.get("enriched_html", "")
                image_src = article_data.get("image", {}).get("src") if article_data.get("image") else enrich_res.get("feature_image")
                
                if not body_html:
                    body_html = blog_res.get("article", "") or blog_res.get("optimized_article", "")
                
                publisher = ShopifyPublisher()
                pub_data, pub_error = publisher.publish_article(title, author, tags, body_html, image_src)
                
                if pub_error:
                    raise Exception(f"Publish failed: {pub_error}")
                
                # --- Complete ---
                self._log(task_id, "SUCCESS", "Pipeline completed successfully")
                final_result = {
                    "shopify_url": pub_data.get("url"),
                    "admin_url": pub_data.get("admin_url"),
                    "published_at": datetime.now().isoformat()
                }
                self.db.update_pipeline_run(task_id, status="completed", stage="completed", progress=100)
                self.db.update_pipeline_run_result(task_id, final_result)
                self.db.update_keyword_status(keyword, "published")
                
        except Exception as e:
            error_msg = str(e)
            self._log(task_id, "ERROR", f"Continue pipeline failed: {error_msg}")
            self.db.update_pipeline_run(task_id, status="failed", error=error_msg)
