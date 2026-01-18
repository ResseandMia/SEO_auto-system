# -*- coding: utf-8 -*-
"""
Content Enricher Module
内容丰富化处理模块 - 从n8n工作流移植

功能：
1. Markdown → HTML 排版
2. NanoBanana 图片生成
3. YouTube 视频搜索
4. SEO/GEO 分析优化
5. AI 内容增强
6. 最终组装
"""

import os
import re
import time
import json
import requests
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# --- API 配置 ---
NANOBANANA_API_KEY = os.environ.get("NANOBANANA_API_KEY", "")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
SHOPIFY_ACCESS_TOKEN = os.environ.get("SHOPIFY_ACCESS_TOKEN", "")
SHOPIFY_STORE_URL = os.environ.get("SHOPIFY_STORE_URL", "")

# 本地图片存储目录
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads", "images")
os.makedirs(UPLOAD_DIR, exist_ok=True)


class ContentEnricher:
    """内容丰富化处理器"""
    
    def __init__(self):
        self.nanobanana_key = NANOBANANA_API_KEY
        self.youtube_key = YOUTUBE_API_KEY
        self.openrouter_key = OPENROUTER_API_KEY
        self.shopify_token = SHOPIFY_ACCESS_TOKEN
        self.shopify_url = SHOPIFY_STORE_URL
        # 外链验证缓存
        self._link_cache = {}
    
    # ============================================================
    # 0. 外链验证
    # ============================================================
    
    def verify_external_link(self, url: str, timeout: int = 5) -> bool:
        """验证外部链接是否有效（非404）
        
        Args:
            url: 要验证的URL
            timeout: 超时时间（秒）
        
        Returns:
            True 如果链接有效，False 如果是404或无法访问
        """
        # 跳过内部链接（产品链接等）
        if not url or not url.startswith('http'):
            return True
        
        # 检查缓存
        if url in self._link_cache:
            return self._link_cache[url]
        
        try:
            # 使用 HEAD 请求（更快，不下载内容）
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.head(url, headers=headers, timeout=timeout, allow_redirects=True)
            is_valid = response.status_code < 400
            self._link_cache[url] = is_valid
            return is_valid
        except Exception:
            # 网络错误，假设链接无效
            self._link_cache[url] = False
            return False
    
    def clean_invalid_links(self, html: str) -> str:
        """清理HTML中的无效外链
        
        将404链接转换为纯文本，保留锚文本但移除链接
        """
        # 匹配所有外部链接
        pattern = r'<a\s+[^>]*href=["\']?(https?://[^"\'>\s]+)["\']?[^>]*>([^<]+)</a>'
        
        def replace_if_invalid(match):
            url = match.group(1)
            anchor_text = match.group(2)
            
            # 跳过内部链接（Shopify产品链接）
            if self.shopify_url and self.shopify_url in url:
                return match.group(0)
            
            # 验证链接
            if self.verify_external_link(url):
                return match.group(0)  # 保留有效链接
            else:
                # 无效链接：保留文本，移除链接
                print(f"  ⚠️ 移除无效链接: {url}")
                return anchor_text
        
        return re.sub(pattern, replace_if_invalid, html, flags=re.IGNORECASE)
    
    # ============================================================
    # 1. Markdown → HTML 排版
    # ============================================================
    
    def generate_unique_handle(self, keyword: str, topic: str, row_index: int = 0) -> str:
        """生成唯一的 Handle"""
        base_handle = (keyword or topic or 'article') \
            .lower() \
            .replace(' ', '-')
        # 移除非法字符
        base_handle = re.sub(r'[^a-z0-9\u4e00-\u9fa5-]+', '-', base_handle)
        base_handle = re.sub(r'^-|-$', '', base_handle)[:80]
        
        now = datetime.now()
        timestamp = now.strftime('%m%d-%H%M%S')
        return f"{base_handle}-{timestamp}-r{row_index}"
    
    def convert_markdown_table_to_html(self, text: str) -> str:
        """将Markdown表格转换为HTML"""
        lines = text.split('\n')
        result = []
        in_table = False
        table_rows = []
        
        for line in lines:
            line = line.strip()
            is_table_row = bool(re.match(r'^\|.*\|$', line)) or (line.count('|') >= 2)
            is_separator = bool(re.match(r'^\|?\s*[-:]+[-|\s:]*$', line))
            
            if is_table_row:
                if not in_table:
                    in_table = True
                    table_rows = []
                if not is_separator:
                    table_rows.append(line)
            else:
                if in_table and table_rows:
                    result.append(self._table_rows_to_html(table_rows))
                    table_rows = []
                    in_table = False
                result.append(line)
        
        if in_table and table_rows:
            result.append(self._table_rows_to_html(table_rows))
        
        return '\n'.join(result)
    
    def _table_rows_to_html(self, rows: List[str]) -> str:
        """将表格行转换为HTML"""
        if not rows:
            return ''
        
        html = '<table style="width:100%; border-collapse:collapse; margin:20px 0;">\n'
        
        for index, row in enumerate(rows):
            cells = [c.strip() for c in row.split('|') if c.strip()]
            if not cells:
                continue
            
            if index == 0:
                html += '  <thead><tr style="background: #4CAF50; color: white;">\n'
                for cell in cells:
                    html += f'    <th style="padding:12px; border:1px solid #ddd;">{cell}</th>\n'
                html += '  </tr></thead>\n  <tbody>\n'
            else:
                html += '  <tr>\n'
                for cell in cells:
                    html += f'    <td style="padding:12px; border:1px solid #ddd;">{cell}</td>\n'
                html += '  </tr>\n'
        
        html += '  </tbody>\n</table>'
        return html
    
    def remove_redundant_h1(self, content: str, seo_title: str) -> str:
        """移除与SEO标题重复的H1"""
        if not seo_title:
            return content
        
        h1_match = re.match(r'^#\s+(.+?)(\n|$)', content)
        if h1_match:
            clean1 = re.sub(r'[^a-z0-9\u4e00-\u9fa5]', '', seo_title.lower())
            clean2 = re.sub(r'[^a-z0-9\u4e00-\u9fa5]', '', h1_match.group(1).lower())
            if clean1 in clean2 or clean2 in clean1:
                content = re.sub(r'^#\s+.+?\n', '', content)
        return content
    
    def markdown_to_html(self, content: str, seo_title: str) -> str:
        """将Markdown转换为HTML"""
        # 移除重复H1
        content = self.remove_redundant_h1(content, seo_title)
        
        # 标题降级
        content = re.sub(r'^#### (.+)$', r'<h5>\1</h5>', content, flags=re.MULTILINE)
        content = re.sub(r'^### (.+)$', r'<h4>\1</h4>', content, flags=re.MULTILINE)
        content = re.sub(r'^## (.+)$', r'<h3>\1</h3>', content, flags=re.MULTILINE)
        content = re.sub(r'^# (.+)$', r'<h2>\1</h2>', content, flags=re.MULTILINE)
        
        # 表格转换
        content = self.convert_markdown_table_to_html(content)
        
        # 代码块处理
        code_blocks = []
        def save_code_block(match):
            code_blocks.append(f'<pre style="background:#f4f4f4;padding:15px;border-radius:5px;"><code>{match.group(2).strip()}</code></pre>')
            return f'__CB{len(code_blocks) - 1}__'
        content = re.sub(r'```(\w*)\n([\s\S]*?)```', save_code_block, content)
        
        # 内联代码
        content = re.sub(r'`([^`]+)`', r'<code style="background:#f4f4f4;padding:2px 6px;">\1</code>', content)
        
        # 格式化
        content = re.sub(r'\*\*\*(.+?)\*\*\*', r'<strong><em>\1</em></strong>', content)
        content = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', content)
        
        # 图片和链接
        content = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', r'<figure><img src="\2" alt="\1" style="max-width:100%;"></figure>', content)
        content = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2" target="_blank">\1</a>', content)
        
        # 列表处理
        lines = content.split('\n')
        processed = []
        list_buf = []
        list_type = None
        
        for line in lines:
            # Checklist items (convert [ ] to checkbox visually)
            checklist_unchecked = re.match(r'^[-*]\s+\[ \]\s*(.+)$', line)
            checklist_checked = re.match(r'^[-*]\s+\[x\]\s*(.+)$', line, re.IGNORECASE)
            bullet = re.match(r'^[-*]\s+(.+)$', line)
            number = re.match(r'^\d+\.\s+(.+)$', line)
            
            if checklist_unchecked:
                if list_type != 'ul':
                    if list_buf:
                        processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
                    list_buf = []
                    list_type = 'ul'
                list_buf.append(f'<li><strong>☐</strong> {checklist_unchecked.group(1)}</li>')
            elif checklist_checked:
                if list_type != 'ul':
                    if list_buf:
                        processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
                    list_buf = []
                    list_type = 'ul'
                list_buf.append(f'<li><strong>☑</strong> {checklist_checked.group(1)}</li>')
            elif bullet:
                if list_type != 'ul':
                    if list_buf:
                        processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
                    list_buf = []
                    list_type = 'ul'
                list_buf.append(f'<li>{bullet.group(1)}</li>')
            elif number:
                if list_type != 'ol':
                    if list_buf:
                        processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
                    list_buf = []
                    list_type = 'ol'
                list_buf.append(f'<li>{number.group(1)}</li>')
            else:
                if list_buf:
                    processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
                    list_buf = []
                    list_type = None
                processed.append(line)
        
        if list_buf:
            processed.append(f'<{list_type}>{"".join(list_buf)}</{list_type}>')
        
        content = '\n'.join(processed)
        
        # 引用块
        content = re.sub(r'^>\s*(.+)$', r'<blockquote style="border-left:4px solid #ddd;padding-left:15px;color:#666;">\1</blockquote>', content, flags=re.MULTILINE)
        
        # 分隔线
        content = re.sub(r'^[-*]{3,}$', '<hr>', content, flags=re.MULTILINE)
        
        # 段落
        paragraphs = re.split(r'\n\n+', content)
        new_paragraphs = []
        for p in paragraphs:
            p = p.strip()
            if not p:
                continue
            if re.match(r'^<(h[1-6]|ul|ol|p|div|blockquote|figure|pre|hr|table)', p, re.IGNORECASE):
                new_paragraphs.append(p)
            elif re.match(r'^__CB\d+__$', p):
                new_paragraphs.append(p)
            else:
                new_paragraphs.append(f'<p style="margin: 15px 0; line-height: 1.8;">{p.replace(chr(10), "<br>")}</p>')
        
        content = '\n\n'.join(new_paragraphs)
        
        # 恢复代码块
        for i, code in enumerate(code_blocks):
            content = content.replace(f'__CB{i}__', code)
        
        # 清理多余换行
        content = re.sub(r'\n{3,}', '\n\n', content).strip()
        
        return content
    
    # ============================================================
    # 2. 图片生成 (NanoBanana Pro)
    # ============================================================
    
    def generate_image_prompts(self, topic: str, main_keyword: str, article_content: str, seo_title: str) -> List[Dict]:
        """
        生成高级图片提示词 - 使用 LLM 根据文章内容生成 3 个 UGC 风格提示词
        
        Style: Shot on iPhone, authentic moment, UGC aesthetic
        """
        print("   🎨 正在生成高级图片提示词 (AI-Powered)...")
        
        prompt_template = f"""# Role
You are an expert visual prompt engineer for pet blog content, creating AI image prompts with authentic iPhone UGC aesthetic.

# Input
Article Title: {seo_title}
Main Keyword: {main_keyword}
Article Content:
\"\"\"{article_content[:3000]}...\"\"\" (truncated for context)

# CRITICAL: Content Analysis First
Before generating prompts, you MUST identify:
1. **Primary Subject**: What specific pet topic? (e.g., "cat in carrier", "dog with harness", "kitten training")
2. **Key Object/Product**: What item is central? (e.g., "soft-sided carrier", "travel crate", "pet sling")
3. **Core Activity/Scenario**: What action is being discussed? (e.g., "traveling with pet", "carrier training", "vet visit preparation")

Your prompts MUST directly feature these identified elements. Generic pet images are NOT acceptable.

# Task
Generate exactly 3 image prompts in this STRICT order:
1. **Feature Image** - Hero image showing the PRIMARY SUBJECT + KEY OBJECT from article
2. **Body Image 1** - Illustrates a specific technique or step mentioned in the article
3. **Body Image 2** - Shows a real-world application scenario from the article

# Style Requirements
MANDATORY keywords to include in every prompt:
- "Shot on iPhone, candid photo, authentic moment, natural home lighting, amateur photography, snapshot, casual photography, 4k, slight grain"

Scene characteristics:
- Spontaneous, unposed moments as if taken by real pet owners
- Natural home environments with simple, uncluttered backgrounds
- Warm, relatable lifestyle aesthetic (NOT professional studio quality)

# ABSOLUTE PROHIBITIONS
EVERY prompt MUST end with this exact negative prompt string:
", no text, no words, no logos, no brand names, no watermarks, no timestamps, no product packaging, no collage, no graphic overlays, no studio lighting"

# Output Format
Return ONLY a raw JSON array. No markdown, no explanation, no code blocks.

CRITICAL JSON RULES:
- Each "prompt" value must be ONE continuous line (no line breaks)
- All text in English only
- Exactly 3 objects
- MUST include specific elements from the article (pet type, carrier type, specific scenario)

Schema:
[
  {{
    "type": "feature",
    "prompt": "<complete image generation prompt as single line>",
    "alt": "<SEO alt text including main keyword, 50-100 characters>"
  }},
  {{
    "type": "body",
    "prompt": "<complete image generation prompt as single line>",
    "alt": "<SEO alt text including topic, 50-100 characters>"
  }},
  {{
    "type": "body",
    "prompt": "<complete image generation prompt as single line>",
    "alt": "<SEO alt text, 50-100 characters>"
  }}
]"""

        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.openrouter_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "openai/gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt_template}],
                    "temperature": 0.5,
                    "max_tokens": 1000
                },
                timeout=45
            )
            response.raise_for_status()
            content = response.json()['choices'][0]['message']['content'].strip()
            print(f"   🔍 LLM原始响应: {repr(content)[:500]}...")
            
            # 使用正则提取JSON数组，增强鲁棒性
            try:
                import re
                json_match = re.search(r'\[\s*\{.*\}\s*\]', content, re.DOTALL)
                if json_match:
                    content = json_match.group(0)
                else:
                    # 尝试清理 Markdown
                    if "```" in content:
                        content = content.replace("```json", "").replace("```", "")
                
                prompts = json.loads(content)
            except json.JSONDecodeError as je:
                print(f"   ⚠️ JSON解析错误: {je}\n   原始内容: {content[:200]}...")
                raise je
            
            print(f"   ✅ 生成了 {len(prompts)} 个图片提示词")
            return prompts
            
        except Exception as e:
            print(f"   ⚠️ 图片提示词生成失败，回退到默认逻辑: {e}")
            # Fallback
            return [
                {
                    "type": "feature",
                    "prompt": f"Professional high-quality blog image about {main_keyword}. Shot on iPhone, authentic moment, natural home lighting. {main_keyword} in a real home environment. No text overlay.",
                    "alt": f"{main_keyword} illustration - feature"
                },
                {
                    "type": "body",
                    "prompt": f"Authentic photo about {topic}. Shot on iPhone, candid photography. {topic} real world scenario. clear and educational. No text.",
                    "alt": f"{topic} illustration - usage"
                }
            ]
    
    def generate_image(self, prompt: str, ratio: str = "16:9", size: str = "1K") -> Optional[Dict]:
        """调用NanoBanana API生成图片"""
        if not self.nanobanana_key:
            print("   ⚠️ NanoBanana API Key 未配置")
            return None
        
        try:
            url = "https://api.wuyinkeji.com/api/img/nanoBanana-pro"
            # NOTE: 根据API文档，只需要 key 和 prompt 参数
            # ratio 和 size 参数可能需要不同的参数名或通过其他方式设置
            payload = {
                "key": self.nanobanana_key,
                "prompt": prompt
            }
            
            print(f"   📡 调用NanoBanana API生成图片...")
            print(f"   📝 Prompt: {prompt[:100]}...")
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            
            result = response.json()
            print(f"   📥 API响应: code={result.get('code')}, msg={result.get('msg')}")
            
            if result.get("code") == 200 and result.get("data", {}).get("id"):
                task_id = result["data"]["id"]
                print(f"   ✅ 图片生成任务已提交，任务ID: {task_id}")
                return {"task_id": str(task_id), "status": "pending"}
            else:
                print(f"   ❌ 图片生成失败: {result.get('msg', 'Unknown error')}")
                return None
                
        except Exception as e:
            print(f"   ❌ 调用NanoBanana API出错: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def get_image_result(self, task_id: str, max_retries: int = 30, retry_interval: int = 5) -> Optional[str]:
        """轮询获取图片生成结果"""
        if not self.nanobanana_key:
            return None
        
        url = f"https://api.wuyinkeji.com/api/img/drawDetail?key={self.nanobanana_key}&id={task_id}"
        
        for i in range(max_retries):
            try:
                response = requests.get(url, timeout=30)
                response.raise_for_status()
                result = response.json()
                
                print(f"   🔄 轮询图片状态 ({i+1}/{max_retries}): code={result.get('code')}")
                
                if result.get("code") == 200:
                    data = result.get("data", {})
                    status = data.get("status")
                    
                    # status=2 表示成功，status=3 表示失败
                    if status == 2 or status == "success":
                        # API 返回的是 image_url 字段
                        image_url = data.get("image_url") or data.get("url") or data.get("image", {}).get("url")
                        if image_url:
                            print(f"   ✅ 图片生成完成: {image_url[:80]}...")
                            return image_url
                        else:
                            print(f"   ⚠️ status=2 但没有找到 image_url，data keys: {list(data.keys())}")
                    elif status == 3 or status == "failed":
                        fail_reason = data.get("fail_reason", "未知原因")
                        print(f"   ❌ 图片生成失败: {fail_reason}")
                        return None
                    else:
                        print(f"   ⏳ 等待图片生成... status={status} ({i+1}/{max_retries})")
                else:
                    print(f"   ⚠️ API返回错误: code={result.get('code')}, msg={result.get('msg')}")
                
                time.sleep(retry_interval)
                
            except Exception as e:
                print(f"   ⚠️ 查询图片状态出错: {e}")
                time.sleep(retry_interval)
        
        print("   ❌ 图片生成超时")
        return None
    
    def download_and_save_image(self, image_url: str, filename: str) -> Optional[str]:
        """下载图片并保存到本地"""
        try:
            response = requests.get(image_url, timeout=60)
            response.raise_for_status()
            
            filepath = os.path.join(UPLOAD_DIR, filename)
            with open(filepath, 'wb') as f:
                f.write(response.content)
            
            print(f"   💾 图片已保存到: {filepath}")
            return filepath
            
        except Exception as e:
            print(f"   ❌ 下载图片失败: {e}")
            return None
    
    def upload_image_to_shopify(self, image_path: str, alt_text: str = "") -> Optional[str]:
        """上传图片到Shopify获取CDN URL"""
        if not self.shopify_token or not self.shopify_url:
            print("   ⚠️ Shopify配置未完成，使用原始URL")
            return None
        
        # TODO: 实现Shopify Files API上传
        # 这需要Shopify GraphQL API
        # 暂时返回None，后续实现
        return None
    
    def generate_all_images(self, topic: str, main_keyword: str, article_content: str, seo_title: str) -> List[Dict]:
        """生成所有需要的图片"""
        prompts = self.generate_image_prompts(topic, main_keyword, article_content, seo_title)
        results = []
        
        for prompt_data in prompts:
            print(f"   🎨 生成{prompt_data['type']}图片...")
            
            # 生成图片
            task = self.generate_image(
                prompt=prompt_data["prompt"],
                ratio=prompt_data.get("ratio", "16:9"),
                size=prompt_data.get("size", "1K")
            )
            
            if task and task.get("task_id"):
                # 等待结果
                image_url = self.get_image_result(task["task_id"])
                
                if image_url:
                    # 下载保存
                    filename = f"{main_keyword.replace(' ', '_')}_{prompt_data['type']}_{int(time.time())}.jpg"
                    local_path = self.download_and_save_image(image_url, filename)
                    
                    # 尝试上传Shopify
                    shopify_url = self.upload_image_to_shopify(local_path, prompt_data["alt"])
                    
                    results.append({
                        "type": prompt_data["type"],
                        "url": shopify_url or image_url,  # 优先使用Shopify URL
                        "local_path": local_path,
                        "alt": prompt_data["alt"],
                        "status": "success"
                    })
                else:
                    results.append({
                        "type": prompt_data["type"],
                        "url": None,
                        "alt": prompt_data["alt"],
                        "status": "failed"
                    })
            else:
                results.append({
                    "type": prompt_data["type"],
                    "url": None,
                    "alt": prompt_data["alt"],
                    "status": "failed"
                })
            
            time.sleep(2)
        
        return results
    
    # ============================================================
    # 3. YouTube 视频搜索
    # ============================================================
    
    def generate_youtube_query(self, main_keyword: str, topic_summary: str = "") -> str:
        """使用AI生成YouTube搜索关键词"""
        prompt = f"""Generate ONE optimized YouTube search query to find a helpful video for embedding in a blog post.

Main Keyword: "{main_keyword}"
Topic Summary: "{topic_summary}"

Requirements:
- Query MUST include the core product/topic name
- Target: reviews, guides, tutorials, comparisons, demonstrations
- Prefer educational content over entertainment
- Keep concise (5-10 words max)

Return ONLY the search query string. No quotes, no explanation."""

        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.openrouter_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "google/gemini-2.5-pro",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 100
                },
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            query = result['choices'][0]['message']['content'].strip().strip('"\'')
            
            # 强制检查：如果查询中不包含主关键词的关键部分，则强制添加
            # 防止生成如 "How to stop it" 这种太宽泛的查询
            main_words = [w.lower() for w in main_keyword.split() if len(w) > 3]
            query_lower = query.lower()
            
            # 如果主关键词中有长词没有出现在查询中，则认为查询太宽泛
            is_broad = False
            for word in main_words:
                if word not in query_lower:
                    is_broad = True
                    break
            
            if is_broad:
                print(f"   ⚠️ AI生成的查询 '{query}' 可能太宽泛，添加主关键词")
                query = f"{main_keyword} {query}"
                
            print(f"   🔍 最终搜索词: {query}")
            return query
        except Exception as e:
            print(f"   ⚠️ 生成搜索词失败，使用主关键词: {e}")
            return f"{main_keyword} review guide"
    
    def search_youtube(self, query: str, max_results: int = 15) -> List[Dict]:
        """搜索YouTube视频"""
        if not self.youtube_key:
            print("   ⚠️ YouTube API Key 未配置")
            return []
        
        try:
            url = "https://www.googleapis.com/youtube/v3/search"
            params = {
                "part": "snippet",
                "maxResults": max_results,
                "q": query,
                "type": "video",
                "videoEmbeddable": "true",
                "videoDuration": "medium",
                "relevanceLanguage": "en",
                "safeSearch": "strict",
                "key": self.youtube_key
            }
            
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            return data.get("items", [])
            
        except Exception as e:
            print(f"   ❌ YouTube搜索失败: {e}")
            return []
    
    def filter_videos(self, videos: List[Dict], main_keyword: str, topic_summary: str = "") -> List[Dict]:
        """
        智能筛选视频 - 完全移植n8n Smart Filter v2逻辑
        
        评分规则：
        1. 主题相关性：每个匹配词 +25，无匹配 -100
        2. 内容类型：review +40, tutorial +35, guide +30, comparison +30, best +20
        3. 负面信号：娱乐 -50, reaction -50, clickbait -40, 无关内容 -80
        4. 频道质量：权威频道 +25
        5. 时效性：2023+ +15, 2021+ +10, <2018 -10
        6. 描述质量：>150字符 +10, <30字符 -15
        
        筛选条件：score >= 30 且 matchedTerms > 0
        """
        # 提取核心词汇（排除停用词）
        stop_words = ['the', 'a', 'an', 'is', 'are', 'for', 'to', 'of', 'and', 'or', 
                      'in', 'on', 'with', 'how', 'what', 'why', 'best', 'top', 'guide', 'tips']
        combined = f"{main_keyword} {topic_summary}".lower()
        core_terms = [w for w in combined.split() if len(w) > 2 and w not in stop_words]
        core_terms = list(set(core_terms))
        
        print(f"   🔍 核心匹配词: {core_terms}")
        
        # 无关内容关键词（扩展版 - 包含游戏、动漫等）
        irrelevant_terms = [
            'rat', 'mouse', 'snake', 'spider', 'car crash', 'gun', 'bullet', 'knife',
            'game', 'gaming', 'anime', 'manga', 'minecraft', 'fortnite', 'genshin',
            'gameplay', 'walkthrough', 'playthrough', 'twitch', 'streamer',
            'movie', 'trailer', 'episode', 'season', 'netflix', 'asmr'
        ]
        
        scored_items = []
        
        for item in videos:
            snippet = item.get("snippet", {})
            title = snippet.get("title", "").lower()
            description = snippet.get("description", "").lower()
            channel_title = snippet.get("channelTitle", "").lower()
            published_at = snippet.get("publishedAt", "")
            
            try:
                publish_year = int(published_at[:4]) if published_at else 2020
            except:
                publish_year = 2020
            
            full_text = f"{title} {description}"
            
            score = 0
            reasons = []
            matched_terms = []
            
            # ========== 1. 主题相关性检查（最重要！）==========
            for term in core_terms:
                if term in full_text:
                    score += 25
                    matched_terms.append(term)
            
            if not matched_terms:
                score -= 100
                reasons.append('❌ No topic relevance')
            else:
                reasons.append(f'✅ Matched: {", ".join(matched_terms)}')
            
            # ========== 2. 内容类型评分 ==========
            if 'review' in title:
                score += 40
                reasons.append('+review')
            if 'how to' in title or 'tutorial' in title:
                score += 35
                reasons.append('+tutorial')
            if 'guide' in title or 'tips' in title:
                score += 30
                reasons.append('+guide')
            if 'comparison' in title or 'vs' in title:
                score += 30
                reasons.append('+comparison')
            if 'best' in title and matched_terms:
                score += 20
                reasons.append('+best')
            
            # ========== 3. 负面信号（降权）==========
            # 娱乐/搞笑内容
            if any(w in title for w in ['funny', 'fail', 'hilarious']):
                score -= 50
                reasons.append('-entertainment')
            if any(w in title for w in ['reaction', 'prank']):
                score -= 50
                reasons.append('-reaction')
            # Clickbait
            if "you won't believe" in title or 'shocking' in title:
                score -= 40
                reasons.append('-clickbait')
            # 完全无关的内容（n8n核心逻辑）
            has_irrelevant = any(term in full_text for term in irrelevant_terms)
            has_core_match = any(term in full_text for term in core_terms)
            if has_irrelevant and not has_core_match:
                score -= 80
                reasons.append('-irrelevant content')
            
            # ========== 4. 频道质量 ==========
            quality_indicators = ['vet', 'doctor', 'expert', 'official', 'professional', 'certified']
            if any(ind in channel_title for ind in quality_indicators):
                score += 25
                reasons.append('+authority channel')
            
            # ========== 5. 时效性 ==========
            if publish_year >= 2023:
                score += 15
                reasons.append('+recent')
            elif publish_year >= 2021:
                score += 10
            elif publish_year < 2018:
                score -= 10
                reasons.append('-old')
            
            # ========== 6. 描述质量 ==========
            if len(description) > 150:
                score += 10
            if len(description) < 30:
                score -= 15
                reasons.append('-poor description')
            
            video_id = item.get("id", {}).get("videoId", "")
            
            scored_items.append({
                "video_id": video_id,
                "title": snippet.get("title", ""),
                "channel": snippet.get("channelTitle", ""),
                "description": description[:200],
                "thumbnail": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                "score": score,
                "reasons": reasons,
                "matched_terms": matched_terms
            })
        
        # 按分数排序
        scored_items.sort(key=lambda x: x["score"], reverse=True)
        
        # 筛选：score >= 50 且至少匹配2个核心词（更严格的标准）
        qualified = [v for v in scored_items if v["score"] >= 50 and len(v["matched_terms"]) >= 2]
        
        # 打印详细调试信息
        print(f"   📊 视频筛选结果: {len(qualified)}/{len(scored_items)} 符合条件")
        if qualified:
            for v in qualified[:2]:
                print(f"      ✅ {v['title'][:50]}...")
                print(f"         score: {v['score']}, matched: {v['matched_terms']}")
        else:
            print("      ⚠️ 没有符合条件的视频")
            # 显示前3个被拒绝的视频及原因
            for v in scored_items[:3]:
                print(f"      ❌ {v['title'][:40]}... (score: {v['score']})")
                print(f"         reasons: {v['reasons']}")
        
        return qualified[:2]  # 最多返回2个视频
    
    def generate_video_embed_html(self, video_id: str, title: str, position: str = "primary") -> str:
        """生成视频嵌入HTML"""
        safe_title = title.replace('"', '&quot;')
        label = "🎬 Related Video" if position == "primary" else "📺 More Recommendations"
        
        return f'''
<!-- Video: {position} -->
<div class="video-section video-{position}" style="margin: 35px 0;">
  <p style="font-weight: 600; color: #333; margin-bottom: 12px; font-size: 1.1em;">{label}</p>
  <div class="video-container" style="position: relative; padding-bottom: 56.25%; height: 0; overflow: hidden; max-width: 100%; border-radius: 12px; box-shadow: 0 4px 15px rgba(0,0,0,0.1);">
    <iframe 
      src="https://www.youtube.com/embed/{video_id}?rel=0" 
      style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0; border-radius: 12px;" 
      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
      allowfullscreen
      title="{safe_title}"
    ></iframe>
  </div>
</div>'''
    
    def search_and_filter_videos(self, main_keyword: str, topic_summary: str = "") -> Dict:
        """搜索并筛选视频"""
        print("   🔍 开始YouTube视频搜索...")
        
        # 生成搜索词
        query = self.generate_youtube_query(main_keyword, topic_summary)
        
        # 搜索
        videos = self.search_youtube(query)
        
        if not videos:
            return {"has_video": False, "videos": [], "video_count": 0}
        
        # 筛选
        filtered = self.filter_videos(videos, main_keyword, topic_summary)
        
        if not filtered:
            return {"has_video": False, "videos": [], "video_count": 0}
        
        result = {"has_video": True, "videos": [], "video_count": len(filtered)}
        
        for i, video in enumerate(filtered):
            position = "primary" if i == 0 else "secondary"
            embed_code = self.generate_video_embed_html(video["video_id"], video["title"], position)
            
            result["videos"].append({
                "id": video["video_id"],
                "title": video["title"],
                "channel": video["channel"],
                "thumbnail": video["thumbnail"],
                "score": video["score"],
                "embed_code": embed_code
            })
            
            print(f"   ✅ 找到{position}视频: {video['title'][:50]}... (得分: {video['score']})")
        
        return result
    
    # ============================================================
    # 4. 内容组装
    # ============================================================
    
    def generate_image_html(self, image: Dict, position: str = "") -> str:
        """生成图片HTML"""
        if not image or not image.get("url"):
            return ""
        
        alt_text = (image.get("alt", "Blog image")).replace('"', '&quot;')
        
        return f'''
<!-- Image: {position} -->
<figure style="margin: 30px 0; text-align: center;">
  <img 
    src="{image['url']}" 
    alt="{alt_text}" 
    style="max-width: 100%; height: auto; border-radius: 12px; box-shadow: 0 4px 15px rgba(0,0,0,0.08);" 
    loading="lazy"
  >
  <figcaption style="margin-top: 12px; font-size: 0.9em; color: #666; font-style: italic;">{alt_text}</figcaption>
</figure>
'''
    
    def assemble_html_with_media(self, html: str, images: List[Dict], videos: Dict) -> str:
        """组装HTML，智能插入图片和视频"""
        # 分割HTML为块
        segments = re.split(r'(</p>|</h[2-4]>)', html, flags=re.IGNORECASE)
        
        blocks = []
        i = 0
        while i < len(segments):
            content = segments[i] if i < len(segments) else ''
            close_tag = segments[i + 1] if i + 1 < len(segments) else ''
            blocks.append({"content": content, "close_tag": close_tag})
            i += 2
        
        total_blocks = len(blocks)
        
        if total_blocks < 3:
            # 文章太短，直接追加
            for img in images:
                if img.get("status") == "success":
                    html += self.generate_image_html(img, "body")
            
            if videos.get("has_video"):
                for v in videos.get("videos", []):
                    html += v.get("embed_code", "")
            
            return html
        
        # 计算插入位置
        insertions = []
        
        # 获取所有可以插入的图片（包含 feature 和 body）
        # 按照 generate_image_prompts 的生成顺序：Feature, Body1, Body 2
        valid_images = [img for img in images if img.get("status") == "success"]
        num_images = len(valid_images)
        
        if num_images > 0:
            # 动态计算分布位置
            # 例如：1张(50%), 2张(25%, 65%), 3张(20%, 50%, 80%)
            if num_images == 1:
                 positions = [0.5]
            elif num_images == 2:
                 positions = [0.25, 0.65]
            elif num_images >= 3:
                 # 对于3张图片，Feature Image (index 0) 放在开头或前20%
                 # Body 1 (index 1) 放在中间
                 # Body 2 (index 2) 放在后面
                 positions = [0.15, 0.50, 0.85]
            
            for idx, img in enumerate(valid_images):
                if idx < len(positions):
                    # 转换百分比为 block index
                    pos_idx = int(total_blocks * positions[idx])
                    # 确保不越界且不重叠（简单处理）
                    pos_idx = min(total_blocks - 1, max(1, pos_idx))
                    
                    # 为 Feature Image 添加特殊类名区分
                    img_style = "feature" if img.get("type") == "feature" else f"body-{idx}"
                    insertions.append({"pos": pos_idx, "html": self.generate_image_html(img, img_style)})
    
        # 添加视频
        if videos.get("has_video"):
            video_list = videos.get("videos", [])
            # 视频位置插空：放在图片之间
            # 假设3张图：15%, 50%, 85%。视频可以在 35%, 70%
            vid_positions = [0.35, 0.70]
            
            for idx, vid in enumerate(video_list):
                if idx < len(vid_positions):
                    pos_idx = int(total_blocks * vid_positions[idx])
                    pos_idx = min(total_blocks - 1, max(1, pos_idx))
                    insertions.append({"pos": pos_idx, "html": vid.get("embed_code", "")})
        
        # 从后往前插入
        insertions.sort(key=lambda x: x["pos"], reverse=True)
        
        for ins in insertions:
            pos = ins["pos"]
            if pos < len(blocks):
                blocks[pos]["close_tag"] += ins["html"]
        
        # 重组HTML
        return ''.join([b["content"] + b["close_tag"] for b in blocks])
    
    # ============================================================
    # 5. SEO/GEO 分析优化
    # ============================================================
    
    def analyze_content(self, html: str) -> Dict:
        """分析内容"""
        # 简单的内链统计（统计相对路径或已知域名的链接）
        internal_links = len(re.findall(r'href="(/|https?://(?!www\.google|www\.youtube|en\.wikipedia)[^"]+)"', html))
        external_links = len(re.findall(r'href="https?://(www\.google|www\.youtube|en\.wikipedia|.*\.gov|.*\.edu)[^"]*"', html))
        
        return {
            "has_key_takeaways": "Key Takeaways" in html or "关键要点" in html,
            "has_faq": "Frequently Asked Questions" in html or "FAQ" in html or "常见问题" in html,
            "has_definition_box": "What is" in html and "📖" in html,
            "has_cta_box": ("Ready to Help" in html) or ("Shop" in html and "btn" in html),
            "has_author_bio": "About the Author" in html or "PetzyMart Team" in html,
            "internal_link_count": internal_links,
            "external_link_count": external_links,
            "has_comparison_table": "<table" in html and "<th" in html,
            "word_count": len(re.sub(r'<[^>]*>', '', html).split())
        }
    
    def fix_years(self, html: str) -> Tuple[str, List[str]]:
        """修复过时年份与未来年份"""
        current_year = datetime.now().year
        fixes = []
        
        # 1. 修复未来年份 (Year+1 ~ Year+9)
        # 例如当前2026，修复2027-2035
        def fix_future(match):
            year = int(match.group(1))
            if year > current_year:
                fixes.append(f"Fixed future year: {year} -> {current_year}")
                return str(current_year)
            return match.group(0)
        
        # 匹配 202x, 203x ...
        html = re.sub(r'\b(20[2-9]\d)\b', fix_future, html)
        
        # 2. 修复过时年份 (2020 ~ CurrentYear-1)
        # 例如当前2026，修复 2020, 2021, 2022, 2023, 2024, 2025
        def fix_old(match):
            year = int(match.group(1))
            # 逻辑：如果年份在 2019 < year < current_year，且后面没有跟着月份范围（避免修改 "2020-2025" 这种范围的起始）
            if 2019 < year < current_year:
                fixes.append(f"Fixed old year: {year} -> {current_year}")
                return str(current_year)
            return match.group(0)
        
        # 使用宽泛的正则匹配 2020-2029，然后在函数内判断数值
        html = re.sub(r'\b(202\d)\b(?!\s*[-–]\s*\d{4})', fix_old, html)
        
        return html, fixes
    
    def add_internal_links(self, html: str, product_url: str, main_keyword: str = "",
                          additional_products: List[Dict] = None) -> Tuple[str, int]:
        """
        添加内链到产品

        Args:
            html: HTML内容
            product_url: 主要产品URL
            main_keyword: 主关键词
            additional_products: 额外的产品列表 [{"url": "...", "title": "..."}, ...]
                           当用户没有指定产品时，用于智能选择相关产品

        Returns:
            (修改后的HTML, 添加的链接数量)
        """
        # 构建可用的产品URL列表
        available_urls = []

        if product_url and product_url.startswith("http"):
            available_urls.append(product_url)

        # 添加额外产品的URL
        if additional_products:
            for p in additional_products:
                url = p.get("url", "")
                if url and url.startswith("http") and url not in available_urls:
                    available_urls.append(url)

        # 如果没有任何有效URL，返回原HTML
        if not available_urls:
            print("   ⚠️ No valid product URLs available for internal linking")
            return html, 0

        print(f"   🔗 Available product URLs for internal linking: {len(available_urls)}")

        # 计算当前已有的内链数量
        current_count = 0
        for url in available_urls:
            current_count += len(re.findall(r'href="' + re.escape(url), html, re.IGNORECASE))

        target_count = 4

        if current_count >= target_count:
            return html, 0

        links_to_add = target_count - current_count
        added = 0

        # 动态构建关键词模式
        patterns = []

        # 辅助函数：生成正则
        def make_pattern(text):
            return (fr'\b({re.escape(text)})\b(?![^<]*</a>)', text)

        if main_keyword:
            # 1. 精确匹配主关键词 (e.g., "best cat toys")
            patterns.append(make_pattern(main_keyword))

            # 2. 核心词提取 (移除 best, top, review, guide, for, 2024 等修饰词)
            core_words = re.sub(r'\b(best|top|review|guide|vs|for|in|\d{4})\b', '', main_keyword, flags=re.IGNORECASE).strip()
            core_words = re.sub(r'\s+', ' ', core_words)
            if len(core_words) > 3 and core_words.lower() != main_keyword.lower():
                patterns.append(make_pattern(core_words))

            # 3. 单复数变体 (简单处理: 加s)
            if core_words and not core_words.endswith('s'):
                patterns.append(make_pattern(core_words + 's'))

        # 4. 通用产品相关词
        patterns.append(make_pattern("this product"))
        patterns.append(make_pattern("our recommendation"))

        print(f"   🔍 Linking Patterns: {[p[1] for p in patterns]}")

        # 为每个关键词匹配一个可用的产品URL
        url_index = 0

        for pattern, anchor in patterns:
            if added >= links_to_add:
                break

            # 查找并替换（每次只替换1个，循环尝试不同关键词）
            if re.search(pattern, html, re.IGNORECASE):
                # 循环使用可用的产品URL
                target_url = available_urls[url_index % len(available_urls)]
                url_index += 1

                def repl(match):
                    return f'<a href="{target_url}">{match.group(1)}</a>'

                new_html, count = re.subn(pattern, repl, html, count=1, flags=re.IGNORECASE)
                if count > 0:
                    html = new_html
                    added += count
                    print(f"   ✅ Linked '{anchor}' -> {target_url}")

        return html, added
    
    def generate_cta_box(self, product_url: str, product_name: str = "our product") -> str:
        """生成CTA Box - 只有在提供有效产品URL时才生成"""
        if not product_url or not product_url.startswith("http"):
            return ""  # 没有有效URL时不返回CTA

        return f'''
<!-- CTA Box -->
<div style="background: linear-gradient(135deg, #e3f2fd 0%, #bbdefb 100%); border: 2px solid #2196F3; padding: 25px; margin: 30px 0; border-radius: 10px; text-align: center;">
  <h3 style="margin-top: 0; color: #1565c0;">🛍️ Ready to Help Your Pet?</h3>
  <p style="margin-bottom: 15px;">Discover how the right product can transform your pet's comfort and wellbeing.</p>
  <a href="{product_url}" style="display: inline-block; background: #4CAF50; color: white; padding: 12px 30px; border-radius: 25px; text-decoration: none; font-weight: bold;">Shop Now →</a>
</div>
'''
    
    def generate_author_bio(self) -> str:
        """生成作者简介"""
        return '''
<!-- Author Bio -->
<div style="background: #f5f5f5; padding: 20px; margin-top: 30px; border-radius: 8px; display: flex; align-items: center; gap: 15px;">
  <div style="width: 60px; height: 60px; background: #4CAF50; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 24px; flex-shrink: 0;">🐾</div>
  <div>
    <strong style="color: #333;">About the Author</strong><br>
    <span style="color: #666; font-size: 14px;">Our team combines years of pet parenting experience with expert guidance to help you give your furry family members the best care possible.</span>
  </div>
</div>
'''
    
    # ============================================================
    # 6. AI 增强
    # ============================================================
    
    def generate_ai_enhancements(self, content: str, main_keyword: str, language: str = "English") -> Dict:
        """生成AI增强内容"""
        # 提取纯文本
        plain_text = re.sub(r'<[^>]+>', ' ', content)
        plain_text = re.sub(r'\s+', ' ', plain_text).strip()[:8000]
        
        prompt = f"""You are a SEO/GEO content optimization specialist.

## Article Context
Main Keyword: {main_keyword}

## Article Content (excerpt)
{plain_text[:4000]}

## Your Task
Generate SEO/GEO optimization elements in JSON format:

### 1. Key Takeaways (4-5 points)
- Include at least ONE statistic with source
- Action-oriented language

### 2. FAQ (5-6 questions)
- Match natural search queries (How/What/Why/Can/Is)
- First sentence = direct, extractable answer
- 2-3 sentences per answer

### 3. Definitions (2-3 terms)
- Technical terms from the article
- Simple, clear explanations

Output ONLY valid JSON in this format:
{{
  "key_takeaways": [
    {{"point": "...", "has_stat": true/false}}
  ],
  "faq": [
    {{"question": "...?", "answer": "..."}}
  ],
  "definitions": [
    {{"term": "...", "definition": "..."}}
  ]
}}"""

        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.openrouter_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "anthropic/claude-sonnet-4",
                    "messages": [
                        {"role": "system", "content": "You are a SEO/GEO content optimization specialist. Always respond in valid JSON format only."},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.7,
                    "max_tokens": 4000
                },
                timeout=120
            )
            response.raise_for_status()
            result = response.json()
            content = result['choices'][0]['message']['content']
            
            # 解析JSON
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                return json.loads(json_match.group())
            
            return {"key_takeaways": [], "faq": [], "definitions": []}
            
        except Exception as e:
            print(f"   ❌ AI增强生成失败: {e}")
            return {"key_takeaways": [], "faq": [], "definitions": []}
    
    # ============================================================
    # 7. 最终组装
    # ============================================================
    
    def generate_key_takeaways_html(self, takeaways: List[Dict]) -> str:
        """生成Key Takeaways HTML"""
        if not takeaways:
            return ""
        
        bullets = '\n    '.join([
            f'<li>{"<strong>" + t["point"] + "</strong>" if t.get("has_stat") else t["point"]}</li>'
            for t in takeaways
        ])
        
        return f'''
<!-- Key Takeaways -->
<div style="background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%); border-left: 4px solid #4CAF50; padding: 20px; margin: 20px 0; border-radius: 8px;">
  <h3 style="margin-top: 0; color: #2e7d32;">📋 Key Takeaways</h3>
  <ul style="margin-bottom: 0; line-height: 1.8;">
    {bullets}
  </ul>
</div>
'''
    
    def generate_faq_html(self, faq_items: List[Dict]) -> str:
        """生成FAQ HTML"""
        if not faq_items:
            return ""
        
        questions = '\n'.join([
            f'''<div style="margin-bottom: 20px;">
<h3 style="color: #1a73e8; margin-bottom: 8px;">Q: {f["question"]}</h3>
<p style="margin: 0; line-height: 1.7;"><strong>A:</strong> {f["answer"]}</p>
</div>'''
            for f in faq_items
        ])
        
        return f'''
<!-- FAQ Section -->
<div style="background: #fff; border: 1px solid #e0e0e0; padding: 25px; margin: 30px 0; border-radius: 10px;">
  <h2 style="margin-top: 0;">❓ Frequently Asked Questions</h2>
  {questions}
</div>
'''
    
    def generate_definitions_html(self, definitions: List[Dict]) -> str:
        """生成定义HTML"""
        if not definitions:
            return ""
        
        return '\n'.join([
            f'''
<!-- Definition: {d["term"]} -->
<div style="background: #f8f9fa; border: 1px solid #dee2e6; padding: 15px; margin: 15px 0; border-radius: 6px;">
  <strong>📖 What is {d["term"]}?</strong><br>
  <span style="color: #495057;">{d["definition"]}</span>
</div>
'''
            for d in definitions
        ])
    
    def generate_faq_schema(self, faq_items: List[Dict]) -> str:
        """生成FAQ Schema JSON-LD"""
        if not faq_items:
            return ""
        
        schema = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": f["question"],
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": re.sub(r'<[^>]*>', '', f["answer"])
                    }
                }
                for f in faq_items
            ]
        }
        
        return f'''
<!-- FAQ Schema -->
<script type="application/ld+json">
{json.dumps(schema, indent=2)}
</script>
'''
    
    def final_seo_assembly(self, html: str, ai_content: Dict, analysis: Dict,
                           cta_box: str, author_bio: str, product_url: str) -> str:
        """最终SEO组装"""
        # 清理 AI 生成的占位符文本（如 "[Link to product page]" 和图片占位符）
        placeholder_patterns = [
            r'\[Link to product page\]',
            r'\[link to product page\]',
            r'\[Product Link\]',
            r'\[product link\]',
            r'\[Insert product link\]',
            r'\[链接到产品页面\]',
            r'\[产品链接\]',
            r':\s*\[Link to product page\]',  # 冒号后面的占位符
            # 图片占位符 - 清除所有 *[Image of ...]* 格式
            r'\*\[Image of [^\]]+\]\*',
            r'\[Image of [^\]]+\]',
            # 视频占位符
            r'\[Video: [^\]]+\]',
        ]
        for pattern in placeholder_patterns:
            # 如果有有效的产品URL，替换为链接；否则删除
            if product_url and product_url.startswith("http") and "Link to product" in pattern:
                html = re.sub(pattern, f'<a href="{product_url}">View Product</a>', html, flags=re.IGNORECASE)
            else:
                html = re.sub(pattern, '', html, flags=re.IGNORECASE)

        # 分割HTML为块
        segments = re.split(r'(</p>|</h[2-4]>)', html, flags=re.IGNORECASE)

        blocks = []
        i = 0
        while i < len(segments):
            content = segments[i] if i < len(segments) else ''
            close_tag = segments[i + 1] if i + 1 < len(segments) else ''
            blocks.append({"content": content, "close_tag": close_tag})
            i += 2

        total_blocks = len(blocks)

        # 计算插入位置
        key_takeaways_pos = min(3, int(total_blocks * 0.05))
        definitions_pos = int(total_blocks * 0.25)
        cta_pos = int(total_blocks * 0.85)

        insertions = []

        # Key Takeaways
        if not analysis.get("has_key_takeaways") and ai_content.get("key_takeaways"):
            insertions.append({
                "pos": key_takeaways_pos,
                "html": self.generate_key_takeaways_html(ai_content["key_takeaways"])
            })

        # Definitions
        if not analysis.get("has_definition_box") and ai_content.get("definitions"):
            insertions.append({
                "pos": definitions_pos,
                "html": self.generate_definitions_html(ai_content["definitions"])
            })

        # CTA Box
        if not analysis.get("has_cta_box") and cta_box:
            insertions.append({"pos": cta_pos, "html": cta_box})

        # 从后往前插入 Key Takeaways, Definitions, CTA（FAQ 单独处理）
        insertions.sort(key=lambda x: x["pos"], reverse=True)

        for ins in insertions:
            pos = ins["pos"]
            if pos < len(blocks):
                blocks[pos]["close_tag"] += ins["html"]

        html = ''.join([b["content"] + b["close_tag"] for b in blocks])

        # 添加 FAQ（在 Author Bio 之前，文章末尾）
        if not analysis.get("has_faq") and ai_content.get("faq"):
            html += self.generate_faq_html(ai_content["faq"])

        # 添加 Author Bio
        if not analysis.get("has_author_bio"):
            html += author_bio

        # 添加FAQ Schema
        faq_schema = self.generate_faq_schema(ai_content.get("faq", []))
        if faq_schema:
            html += faq_schema

        # 清理无效外链（404检测）
        html = self.clean_invalid_links(html)

        return html


# ============================================================
# 主入口函数
# ============================================================

def enrich_blog_content(keyword_data: Dict, blog_content: Dict, 
                        options: Dict = None) -> Dict:
    """
    丰富化博客内容
    
    参数:
        keyword_data: 关键词数据 (main_keyword, secondary_keyword, product, etc.)
        blog_content: 博客内容 (optimized_article, seo_title, seo_description, outline)
        options: 选项 (skip_images, skip_videos, etc.)
    
    返回:
        enriched_data: 丰富化后的数据
    """
    options = options or {}
    enricher = ContentEnricher()
    result = {
        "status": "processing",
        "steps_completed": [],
        "error": None
    }
    
    try:
        main_keyword = keyword_data.get("main_keyword", "")
        topic = keyword_data.get("topic", main_keyword)
        product_url = keyword_data.get("product", "")
        
        article = blog_content.get("optimized_article", "") or blog_content.get("article", "")
        seo_title = blog_content.get("seo_title", "")
        seo_description = blog_content.get("seo_description", "")
        
        print("=" * 60)
        print(f"🚀 开始丰富化处理: {main_keyword}")
        print("=" * 60)
        
        # Step 1: Markdown → HTML
        print("\n📝 Step 1: Markdown转HTML...")
        html = enricher.markdown_to_html(article, seo_title)
        handle = enricher.generate_unique_handle(main_keyword, topic)
        result["handle"] = handle
        result["steps_completed"].append("markdown_to_html")
        
        # Step 2: 图片生成
        images = []
        if not options.get("skip_images"):
            print("\n🎨 Step 2: 生成配图 (AI-Powered)...")
            images = enricher.generate_all_images(topic, main_keyword, article, seo_title)
            result["images"] = images
            result["steps_completed"].append("generate_images")
        else:
            print("\n⏭️ Step 2: 跳过图片生成")
        
        # Step 3: 视频搜索
        videos = {"has_video": False, "videos": []}
        if not options.get("skip_videos"):
            print("\n🎬 Step 3: 搜索YouTube视频...")
            topic_summary = keyword_data.get("topic_summary", "")
            videos = enricher.search_and_filter_videos(main_keyword, topic_summary)
            result["videos"] = videos
            result["steps_completed"].append("search_videos")
        else:
            print("\n⏭️ Step 3: 跳过视频搜索")
        
        # Step 4: 组装媒体
        print("\n🔧 Step 4: 组装媒体内容...")
        html = enricher.assemble_html_with_media(html, images, videos)
        result["steps_completed"].append("assemble_media")
        
        # Step 5: SEO/GEO分析
        print("\n🎯 Step 5: SEO/GEO分析优化...")
        analysis = enricher.analyze_content(html)
        
        # 年份修复
        html, year_fixes = enricher.fix_years(html)

        # 内链补充 - 智能选择相关产品
        additional_products = []

        # 如果没有指定产品URL，尝试从数据库智能选择相关产品
        if not product_url or not product_url.startswith("http"):
            print("\n   🧠 尝试智能选择相关产品用于内链...")
            try:
                from cloud_database import CloudDatabase
                db = CloudDatabase()
                catalog = db.get_product_catalog()

                if catalog and len(catalog) > 0:
                    # 使用 AI 从目录中选择 1-2 个最相关的产品
                    import json
                    prompt = f"""Task: Select 1-2 most relevant products for internal linking in a blog about "{main_keyword}".

Available Products:
{chr(10).join([f"- ID: {p['id']}, Title: {p['title']}, Handle: {p.get('handle', '')}, Tags: {p.get('tags', [])}, Collection: {p.get('collection', 'all')}" for p in catalog[:20]])}

Instructions:
1. Select 1-2 products that are MOST relevant to "{main_keyword}"
2. Return ONLY valid JSON array
3. Each product must have: {{"id": 123, "reason": "relevant because..."}}

Output Format (JSON only):
[
  {{"id": 123, "reason": "..."}},
  {{"id": 456, "reason": "..."}}
]"""

                    messages = [{"role": "user", "content": prompt}]
                    try:
                        # 使用快速模型进行选择
                        import requests
                        response = requests.post(
                            "https://openrouter.ai/api/v1/chat/completions",
                            headers={
                                "Authorization": f"Bearer {enricher.openrouter_key}",
                                "Content-Type": "application/json"
                            },
                            json={
                                "model": "google/gemini-2.5-pro",
                                "messages": messages,
                                "temperature": 0.3,
                                "max_tokens": 500
                            },
                            timeout=30
                        )
                        response.raise_for_status()
                        result = response.json()
                        content = result['choices'][0]['message']['content'].strip()

                        # 清理并解析JSON
                        content = content.replace("```json", "").replace("```", "").strip()
                        selections = json.loads(content)

                        # 构建产品URL
                        shopify_domain = os.environ.get("SHOPIFY_STORE", "").replace("https://", "").replace("/", "")
                        custom_domain = shopify_domain.replace('.myshopify.com', '')

                        for sel in selections[:2]:  # 最多2个产品
                            prod_id = sel.get("id")
                            for p in catalog:
                                if p['id'] == prod_id:
                                    collection = p.get('collection', 'all')
                                    handle = p['handle']
                                    url = f"https://{custom_domain}/collections/{collection}/products/{handle}"
                                    additional_products.append({
                                        "url": url,
                                        "title": p['title']
                                    })
                                    print(f"   ✅ Selected: {p['title']} -> {url}")
                                    break

                    except Exception as e:
                        print(f"   ⚠️ AI selection failed: {e}")

            except Exception as e:
                print(f"   ⚠️ Could not fetch product catalog: {e}")

        html, links_added = enricher.add_internal_links(html, product_url, main_keyword, additional_products)
        
        analysis["year_fixes"] = year_fixes
        analysis["links_added"] = links_added
        result["content_analysis"] = analysis
        result["steps_completed"].append("seo_analysis")
        
        # Step 6: AI增强
        print("\n🤖 Step 6: AI内容增强...")
        ai_content = enricher.generate_ai_enhancements(html, main_keyword)
        result["ai_content"] = ai_content
        result["steps_completed"].append("ai_enhancement")
        
        # Step 7: 最终组装
        print("\n📦 Step 7: 最终SEO组装...")
        # 只在有有效产品URL时生成CTA（避免空链接或无效链接）
        has_valid_product_url = product_url and product_url.startswith("http")
        cta_box = enricher.generate_cta_box(product_url) if (has_valid_product_url and not analysis.get("has_cta_box")) else ""
        author_bio = enricher.generate_author_bio() if not analysis.get("has_author_bio") else ""
        
        enriched_html = enricher.final_seo_assembly(
            html, ai_content, analysis, cta_box, author_bio, product_url
        )
        result["steps_completed"].append("final_assembly")
        
        # 获取封面图片
        feature_image = next((img for img in images if img.get("type") == "feature" and img.get("status") == "success"), None)
        
        # 构建最终结果
        result["status"] = "completed"
        result["enriched_html"] = enriched_html
        result["enriched_seo_title"] = seo_title
        result["enriched_seo_description"] = seo_description
        result["feature_image"] = feature_image.get("url") if feature_image else None
        result["word_count"] = len(re.sub(r'<[^>]*>', '', enriched_html).split())
        
        # 生成Shopify Payload (暂不上传)
        result["shopify_payload"] = {
            "article": {
                "title": seo_title,
                "body_html": enriched_html,
                "summary_html": f"<p>{seo_description}</p>",
                "handle": handle,
                "author": "Pet Care Team",
                "tags": f"{main_keyword}, {keyword_data.get('secondary_keyword', '')}".strip(', '),
                "published": False,
                "image": {"src": feature_image.get("url")} if feature_image else None
            }
        }
        
        print("\n" + "=" * 60)
        print(f"✅ 丰富化处理完成!")
        print(f"   - 字数: {result['word_count']}")
        print(f"   - 图片: {len([img for img in images if img.get('status') == 'success'])} 张")
        print(f"   - 视频: {videos.get('video_count', 0)} 个")
        print(f"   - AI增强: Key Takeaways {len(ai_content.get('key_takeaways', []))}, FAQ {len(ai_content.get('faq', []))}")
        print("=" * 60)
        
    except Exception as e:
        print(f"❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()
        result["status"] = "failed"
        result["error"] = str(e)
    
    return result
