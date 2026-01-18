import os
from flask import Flask, render_template, request, jsonify, send_file
import pandas as pd
import io
from dotenv import load_dotenv
from cloud_database import CloudDatabase
from seo_research import run_full_research
from blog_generator import (
    generate_blog_quick,
    generate_outline_only,
    generate_article_from_outline,
    optimize_article,
    generate_seo_meta
)
from content_enricher import enrich_blog_content
from shopify_publisher import ShopifyPublisher

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Initialize Database
try:
    db = CloudDatabase()
    print("Database connection initialized.")
except Exception as e:
    print(f"Warning: Database connection failed. {e}")
    db = None

# ============================================
# 公开页面路由（无需登录）
# ============================================

@app.route('/')
def landing():
    """Landing Page - 营销首页"""
    return render_template('landing.html')

@app.route('/login')
def login_page():
    """登录页"""
    return render_template('login.html')

@app.route('/signup')
def signup_page():
    """注册页"""
    return render_template('signup.html')

# ============================================
# 应用页面路由（需登录保护）
# ============================================

@app.route('/dashboard')
def dashboard():
    """仪表盘 - 原首页"""
    return render_template('index.html')

@app.route('/keywords')
def keywords_page():
    return render_template('keywords.html')

@app.route('/tasks')
def tasks_page():
    return render_template('tasks.html')

@app.route('/settings')
def settings_page():
    return render_template('settings.html')

@app.route('/library')
def library_page():
    return render_template('library.html')

@app.route('/workflow')
def workflow_page():
    return render_template('workflow.html')

# ============================================
# 认证 API 端点
# ============================================

@app.route('/api/auth/config', methods=['GET'])
def auth_config():
    """返回前端 Supabase 配置（仅公开信息）"""
    return jsonify({
        "url": os.environ.get("SUPABASE_URL", ""),
        "anon_key": os.environ.get("SUPABASE_ANON_KEY", "")
    })

@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    """后备登录 API（当前端 Supabase 不可用时）"""
    data = request.json
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({"success": False, "error": "Email and password required"}), 400
    
    # NOTE: 这是一个简化的后备方案
    # 实际生产环境应该通过 Supabase Admin API 验证
    # 此处仅作演示，直接允许登录
    return jsonify({
        "success": True,
        "message": "Login successful",
        "redirect": "/dashboard"
    })

@app.route('/api/auth/signup', methods=['POST'])
def auth_signup():
    """后备注册 API（当前端 Supabase 不可用时）"""
    data = request.json
    fullname = data.get('fullname')
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({"success": False, "error": "Email and password required"}), 400
    
    # NOTE: 这是一个简化的后备方案
    # 实际生产环境应该通过 Supabase Admin API 创建用户
    return jsonify({
        "success": True,
        "message": "Account created successfully"
    })

# --- API Endpoints ---

@app.route('/api/health', methods=['GET'])
def health_check():
    health = {
        "supabase": db is not None,
        "anthropic": False, # Deprecated logic, remove or update
        "openrouter": bool(os.environ.get("OPENROUTER_API_KEY")), # Check environment
        "tavily": bool(os.environ.get("TAVILY_API_KEY")),
        "youtube": bool(os.environ.get("YOUTUBE_API_KEY")),
        "shopify": bool(os.environ.get("SHOPIFY_ACCESS_TOKEN"))
    }
    return jsonify(health)

@app.route('/api/stats', methods=['GET'])
def get_stats():
    if not db:
        return jsonify({"error": "Database not connected"}), 500
    stats = db.get_stats()
    return jsonify(stats)

@app.route('/api/keywords', methods=['GET'])
def list_keywords():
    if not db:
        return jsonify([]), 500
    keywords = db.get_keywords()
    return jsonify(keywords)

@app.route('/api/keywords/export', methods=['GET'])

def export_keywords():
    if not db:
        return jsonify({"error": "Database not connected"}), 500
    
    try:
        # Get ids from query param
        ids_param = request.args.get('ids')
        selected_ids = []
        if ids_param:
            selected_ids = ids_param.split(',')
            
        # Get all keywords
        keywords = db.get_keywords()
        
        if not keywords:
            return jsonify({"error": "No keywords to export"}), 404
            
        # Create DataFrame
        df = pd.DataFrame(keywords)
        
        # Filter if IDs provided
        if selected_ids:
            # Check if we should filter by 'id' or 'keyword' depending on what matches
            # We'll try to match 'id' string first, then 'keyword' string
            if 'id' in df.columns:
                 # Ensure IDs are strings for comparison
                 df['id'] = df['id'].astype(str)
                 # Filter
                 mask = df['id'].isin(selected_ids)
                 # If no matches, maybe they passed keywords?
                 if not mask.any() and 'keyword' in df.columns:
                     mask = df['keyword'].isin(selected_ids)
                 
                 df = df[mask]
            elif 'keyword' in df.columns:
                 df = df[df['keyword'].isin(selected_ids)]
        
        if df.empty:
             return jsonify({"error": "No matching data to export"}), 404
             
        # Cleanup columns (remove internal metadata if desired, but keep simple for now)
        # Convert timezone-aware datetimes to timezone-naive if they exist, as Excel doesn't like tz-aware
        for col in df.select_dtypes(include=['datetime64[ns, UTC]', 'datetime64[ns]']).columns:
            df[col] = df[col].dt.tz_localize(None)
        
        # Map to user-requested export format
        # User wants: main_keyword, secondary_keyword, topic, wordcounts, specific, product
        # These now map directly to database columns (with keyword -> main_keyword)
        export_df = pd.DataFrame({
            'main_keyword': df['keyword'] if 'keyword' in df.columns else '',
            'secondary_keyword': df['secondary_keyword'] if 'secondary_keyword' in df.columns else '',
            'topic': df['topic'] if 'topic' in df.columns else '',
            'wordcounts': df['wordcounts'] if 'wordcounts' in df.columns else '',
            'specific': df['specific'] if 'specific' in df.columns else '',
            'product': df['product'] if 'product' in df.columns else ''
        })
            
        # Create a BytesIO buffer
        output = io.BytesIO()
        
        # Writer to Excel
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            export_df.to_excel(writer, index=False, sheet_name='Keywords')
            
        output.seek(0)
        
        # 生成带日期的文件名
        from datetime import datetime
        date_str = datetime.now().strftime('%Y%m%d')
        filename = f'{date_str}_content brief.xlsx'
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
            
    except Exception as e:
        print(f"Export error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/research/export', methods=['GET'])
def export_research_data():
    """导出研究数据到 Excel"""
    if not db:
        return jsonify({"error": "Database not connected"}), 500
    
    try:
        # 获取选定的关键词（可选过滤）
        keywords_param = request.args.get('keywords')
        selected_keywords = []
        if keywords_param:
            selected_keywords = keywords_param.split(',')
        
        # 获取研究数据
        response = db.supabase.table("research_data").select("*").execute()
        research_list = response.data if response.data else []
        
        if not research_list:
            return jsonify({"error": "No research data to export"}), 404
        
        # 创建 DataFrame
        df = pd.DataFrame(research_list)
        
        # 如果有选定的关键词，进行过滤
        if selected_keywords and 'keyword' in df.columns:
            df = df[df['keyword'].isin(selected_keywords)]
        
        if df.empty:
            return jsonify({"error": "No matching research data to export"}), 404
        
        # 选择要导出的所有 research_data 表字段
        export_columns = {
            # Research Agent 输出字段
            'keyword': 'main_keyword',
            'search_intent': 'search_intent',
            'topic_summary': 'topic_summary',
            'long_tail_keywords': 'long_tail_keywords',
            'semantic_subtopics': 'semantic_subtopics',
            'people_also_ask': 'people_also_ask',
            'top_competitors': 'top_competitors',
            'content_gaps': 'content_gaps',
            'estimated_word_count': 'estimated_word_count',
            'suggested_format': 'suggested_format',
            'research_status': 'research_status',
            # Content Brief 输出字段
            'secondary_keyword': 'secondary_keyword',
            'topic': 'topic',
            'wordcounts': 'wordcounts',
            'specific': 'specific'
        }
        
        # 构建导出数据
        export_data = {}
        for db_col, export_col in export_columns.items():
            if db_col in df.columns:
                # 数组类型转换为逗号分隔字符串
                if df[db_col].dtype == 'object':
                    export_data[export_col] = df[db_col].apply(
                        lambda x: ', '.join(x) if isinstance(x, list) else (x if x is not None else '')
                    )
                else:
                    export_data[export_col] = df[db_col].fillna('')
            else:
                export_data[export_col] = ''
        
        export_df = pd.DataFrame(export_data)
        
        # 创建 BytesIO buffer
        output = io.BytesIO()
        
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            export_df.to_excel(writer, index=False, sheet_name='Research Data')
        
        output.seek(0)
        
        # 生成带日期的文件名
        from datetime import datetime
        date_str = datetime.now().strftime('%Y%m%d')
        filename = f'{date_str}_research data.xlsx'
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        print(f"Research export error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/keywords', methods=['POST'])
def add_keyword():
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
    data = request.json
    keyword_input = data.get('keyword')
    product_url = data.get('product')  # Get optional product URL

    if not keyword_input:
        return jsonify({"success": False, "error": "No keyword provided"}), 400

    keywords_to_add = []
    if isinstance(keyword_input, str):
        # Support comma separated string or newline separated
        if ',' in keyword_input:
            keywords_to_add = [k.strip() for k in keyword_input.split(',')]
        elif '\n' in keyword_input:
             keywords_to_add = [k.strip() for k in keyword_input.split('\n')]
        else:
            keywords_to_add = [keyword_input.strip()]
    elif isinstance(keyword_input, list):
        keywords_to_add = [k.strip() for k in keyword_input if k]

    results = []
    for kw in keywords_to_add:
        if kw:
            if db.add_keyword(kw, product=product_url):
                results.append(kw)

    if results:
        return jsonify({"success": True, "count": len(results), "added": results})
    else:
        return jsonify({"success": False, "error": "Failed to add keywords"}), 500

@app.route('/api/keywords/<kw>', methods=['DELETE'])
def delete_keyword(kw):
    if not db: 
        return jsonify({"success": False}), 500
    success = db.delete_keyword(kw)
    return jsonify({"success": success})


@app.route('/api/keywords/<kw>/research', methods=['POST'])
def research_keyword(kw):
    """执行关键词研究并生成内容简报"""
    if not db:
        return jsonify({"success": False, "error": "Database not connected"}), 500
    
    try:
        # 获取可选的产品链接
        data = request.json or {}
        product_link = data.get('product_link', '')
        
        # 执行完整研究流程
        result = run_full_research(kw, product_link)
        
        if "error" in result:
            return jsonify({
                "success": False, 
                "error": result["error"],
                "step": result.get("step", "unknown")
            }), 500
        
        # 保存结果到数据库
        keyword_data = {
            "secondary_keyword": result.get("secondary_keyword", ""),
            "topic": result.get("topic", ""),
            "wordcounts": result.get("wordcounts", 0),
            "specific": result.get("specific", ""),
            "product": result.get("product", ""),
            "status": "researched"
        }
        
        db.update_keyword_data(kw, keyword_data)
        
        # 保存完整研究数据
        if result.get("research"):
            db.save_research(kw, result["research"], result.get("brief", {}))
        
        return jsonify({
            "success": True,
            "keyword": kw,
            "result": result
        })
        
    except Exception as e:
        print(f"Research error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/settings', methods=['GET', 'POST'])
def manage_settings():
    """API to get or update dynamic settings from DB"""
    if not db:
        return jsonify({"error": "Database error"}), 500

    if request.method == 'GET':
        settings = db.get_settings()
        return jsonify(settings)

    if request.method == 'POST':
        data = request.json
        success_all = True
        for key, value in data.items():
            if not db.update_setting(key, value):
                success_all = False
        return jsonify({"success": success_all})


@app.route('/api/settings/models', methods=['POST'])
def save_model_settings():
    """API to save AI model preferences"""
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500

    data = request.json

    # Save model settings
    model_settings = {
        'model_research': data.get('model_research', 'google/gemini-2.5-pro'),
        'model_enrich': data.get('model_enrich', 'anthropic/claude-3.5-sonnet'),
        'model_product': data.get('model_product', 'google/gemini-2.5-pro')
    }

    try:
        for key, value in model_settings.items():
            if not db.update_setting(key, value):
                return jsonify({"success": False, "error": f"Failed to save {key}"}), 500

        return jsonify({"success": True, "message": "Model preferences saved successfully"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/settings/shopify', methods=['POST'])
def save_shopify_settings():
    """API to save Shopify configuration"""
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500

    data = request.json

    # Save Shopify settings
    shopify_settings = {
        'shopify_api_key': data.get('shopify_api_key', ''),
        'shopify_access_token': data.get('shopify_access_token', ''),
        'shopify_store_url': data.get('shopify_store_url', ''),
        'shopify_blog_id': data.get('shopify_blog_id', '')
    }

    try:
        for key, value in shopify_settings.items():
            if value:  # Only save if value is not empty
                if not db.update_setting(key, value):
                    return jsonify({"success": False, "error": f"Failed to save {key}"}), 500

        return jsonify({"success": True, "message": "Shopify settings saved successfully"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# Placeholder API endpoints for future phases
# --- Helper Functions ---
import requests
from openai import OpenAI

def get_openrouter_client():
    """Initialize OpenRouter client with API key from env or settings."""
    # Priority: Env Var > Database Setting (not implemented yet for key, usually env is safer)
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        return None
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )

def perform_tavily_search(query):
    """Execute Tavily search."""
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("Tavily API Key missing")
    
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "advanced",
        "max_results": 10,
        "include_answer": True
    }
    try:
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"Tavily Error: {e}")
        return None

def analyze_with_ai(context, prompt_template, model="anthropic/claude-3-haiku"):
    """Generic AI analysis function."""
    client = get_openrouter_client()
    if not client:
        raise ValueError("OpenRouter API Key missing")
        
    try:
        completion = client.chat.completions.create(
            extra_headers={
                "HTTP-Referer": "https://seodashboard.local", 
                "X-Title": "SEO Dashboard"
            },
            model=model,
            messages=[
                {"role": "user", "content": prompt_template.format(context=context)}
            ]
        )
        return completion.choices[0].message.content
    except Exception as e:
        print(f"AI Error: {e}")
        return None

# --- API Endpoints Implementation ---

@app.route('/api/research', methods=['POST'])
def run_research():
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
        
    data = request.json
    keyword = data.get('keyword')
    model = data.get('model') # Optional: Allow frontend to specific model
    
    # Get default model from settings or env if not provided
    if not model:
        # Try to get from DB settings, fallback to hardcoded
        settings = db.get_settings()
        model = settings.get('model_research', 'anthropic/claude-3-sonnet')

    if not keyword:
        return jsonify({"success": False, "error": "Keyword required"}), 400

    # 1. Tavily Search
    try:
        tavily_results = perform_tavily_search(keyword)
        if not tavily_results:
             return jsonify({"success": False, "error": "Search failed"}), 500
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 500

    # 2. AI Analysis
    prompt = """
    Analyze these search results for the keyword: '{keyword}'.
    
    Search Results:
    {context}
    
    Provide a JSON response with the following structure (do not include markdown formatting, just raw JSON):
    {{
        "intent": "informational/transactional/etc",
        "themes": ["theme 1", "theme 2", ...],
        "competitors": ["comp 1", "comp 2", ...],
        "angle": "recommended content angle",
        "word_count": "target word count range"
    }}
    """
    
    # Format context string from search results
    context_str = str(tavily_results.get('results', []))
    final_prompt = prompt.replace("{keyword}", keyword)
    
    try:
        analysis_content = analyze_with_ai(context_str, final_prompt, model=model)
        # Attempt to parse JSON if AI returned string
        import json
        try:
             # Cleanup if AI wrapped in ```json ... ```
            clean_content = analysis_content.replace("```json", "").replace("```", "").strip()
            analysis_json = json.loads(clean_content)
        except:
            analysis_json = {"raw_text": analysis_content} # Fallback
            
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 500

    # 3. Save to DB
    success = db.save_research(keyword, tavily_results, analysis_json)
    if success:
        db.update_keyword_status(keyword, 'researched')
        return jsonify({"success": True, "data": {"search": tavily_results, "analysis": analysis_json}})
    else:
        return jsonify({"success": False, "error": "Failed to save results"}), 500

@app.route('/api/research/<kw>', methods=['GET'])
def get_research(kw):
    if not db:
        return jsonify({"error": "Database error"}), 500
    research = db.get_research(kw)
    if research:
        return jsonify(research)
    return jsonify({"error": "Research not found"}), 404


@app.route('/api/brief', methods=['POST'])
def generate_brief():
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
        
    data = request.json
    keyword = data.get('keyword')
    model = data.get('model')
    
    if not model:
        settings = db.get_settings()
        model = settings.get('model_research', 'anthropic/claude-3-haiku') # Use faster model for brief maybe?
        
    if not keyword:
        return jsonify({"success": False, "error": "Keyword required"}), 400
        
    # 1. Get Research Data
    research_data = db.get_research(keyword)
    if not research_data:
        return jsonify({"success": False, "error": "Research data not found. Run research first."}), 404
        
    # 2. AI Generation
    prompt = """
    Create a comprehensive content brief for the keyword '{keyword}'.
    
    Research Data:
    {context}
    
    include:
    - H1 Title (60 chars max)
    - Meta Description (155 chars)
    - Outline with H2/H3 headers
    - Key points per section
    - Internal linking opportunities
    - Call to Action (CTA)
    
    Output strictly in Markdown format.
    """
    
    context_str = f"Search Results: {research_data.get('search_results')}\nAnalysis: {research_data.get('ai_analysis')}"
    final_prompt = prompt.replace("{keyword}", keyword)
    
    brief_content = analyze_with_ai(context_str, final_prompt, model=model)
    if not brief_content:
        return jsonify({"success": False, "error": "AI generation failed"}), 500
        
    # 3. Save
    # Extract metadata (simple regex or AI parsing, here simplifed)
    metadata = {"generated_by": model}
    success = db.save_brief(keyword, brief_content, metadata)
    
    if success:
        return jsonify({"success": True, "data": {"brief": brief_content}})
    else:
        return jsonify({"success": False, "error": "Failed to save brief"}), 500

@app.route('/api/brief/<kw>', methods=['GET'])
def get_brief(kw):
    if not db:
        return jsonify({"error": "Database error"}), 500
    brief = db.get_brief(kw)
    if brief:
        return jsonify(brief)
    return jsonify({"error": "Brief not found"}), 404

def perform_youtube_search(query):
    """Search YouTube videos."""
    api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key:
        return []
        
    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "key": api_key,
        "q": query,
        "part": "snippet",
        "type": "video",
        "maxResults": 3,
        "videoDuration": "medium" 
    }
    
    try:
        resp = requests.get(url, params=params)
        if resp.status_code == 200:
            return resp.json().get('items', [])
        return []
    except Exception as e:
        print(f"YouTube Error: {e}")
        return []

@app.route('/api/enrich', methods=['POST'])
def enrich_content():
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
        
    data = request.json
    keyword = data.get('keyword')
    content = data.get('content')
    model = data.get('model')
    
    if not model:
        settings = db.get_settings()
        model = settings.get('model_enrich', 'anthropic/claude-3-opus') # Higher quality
        
    if not keyword or not content:
        return jsonify({"success": False, "error": "Keyword and content required"}), 400

    # 1. YouTube Search
    videos = perform_youtube_search(keyword)
    
    # 2. AI Enrichment
    prompt = """
    Enhance this blog content for SEO and readability. 
    Keyword: {keyword}
    
    Content:
    {context}
    
    Tasks:
    1. Add a 'Key Takeaways' section at the top.
    2. Add an FAQ section with proper Schema.org markup (JSON-LD) wrapped in <script> tags.
    3. Add definition boxes for technical terms if present.
    4. Suggest where to embed these videos: {videos}
    
    Output the full enriched HTML content (body only).
    """
    
    video_titles = [v['snippet']['title'] for v in videos] if videos else "No videos found"
    prompt_with_videos = prompt.replace("{videos}", str(video_titles)).replace("{keyword}", keyword)
    
    enriched_html = analyze_with_ai(content, prompt_with_videos, model=model)
    if not enriched_html:
        return jsonify({"success": False, "error": "AI enrichment failed"}), 500
        
    # 3. Save
    success = db.save_blog_result(keyword, enriched_html, videos)
    if success:
        db.update_keyword_status(keyword, 'ready')
        return jsonify({"success": True, "data": {"html": enriched_html, "videos": videos}})
    else:
        return jsonify({"success": False, "error": "Failed to save result"}), 500

@app.route('/api/publish', methods=['POST'])
def publish_shopify():
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
        
    data = request.json
    keyword = data.get('keyword')
    
    if not keyword:
         return jsonify({"success": False, "error": "Keyword required"}), 400
         
    # Get enriched content
    # Note: DB schema for blog_results stores enriched_content
    # Ideally we should fetch it first. Since `cloud_database.py` doesn't have explicit `get_blog_result`, let's add logic or query directly.
    # Wait, `cloud_database.py` HAS `save_blog_result` but misses `get_blog_result`. 
    # Let's fix this ad-hoc by adding a raw query or assuming the user provides content?
    # Actually, usually publish takes the content from the DB.
    
    # Let's fetch the latest blog result for kw
    try:
        res = db.supabase.table("blog_results").select("*").eq("keyword", keyword).execute()
        if not res.data:
             return jsonify({"success": False, "error": "No blog content found"}), 404
        blog_data = res.data[0]
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
        
    enriched_html = blog_data.get('enriched_content')
    title = f"Guide to {keyword}" # Simplification, ideally title is in metadata or research
    
    # Shopify API
    store = os.environ.get("SHOPIFY_STORE")
    token = os.environ.get("SHOPIFY_ACCESS_TOKEN")
    blog_id = os.environ.get("SHOPIFY_BLOG_ID")
    
    if not (store and token and blog_id):
        return jsonify({"success": False, "error": "Shopify credentials missing"}), 400
        
    url = f"https://{store}/admin/api/2024-01/blogs/{blog_id}/articles.json"
    headers = {
        "X-Shopify-Access-Token": token,
        "Content-Type": "application/json"
    }
    payload = {
        "article": {
            "title": title,
            "body_html": enriched_html,
            "published": True
        }
    }
    
    try:
        resp = requests.post(url, json=payload, headers=headers)
        if resp.status_code == 201:
            article = resp.json().get('article')
            shopify_url = f"https://{store}/blogs/news/{article['handle']}" # logic assumption
            
            # Update DB
            db.save_blog_result(keyword, enriched_html, blog_data.get('youtube_videos'), shopify_url=shopify_url)
            db.update_keyword_status(keyword, 'published')
            
            return jsonify({"success": True, "url": shopify_url})
        else:
            return jsonify({"success": False, "error": f"Shopify Error: {resp.text}"}), 500
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ============================================
# Blog Generation API Endpoints
# ============================================

@app.route('/api/blog/generate-quick', methods=['POST'])
def blog_generate_quick():
    """快速生成模式 - 一键完成所有步骤"""
    data = request.json
    keyword = data.get('keyword')
    language = data.get('language', 'English')
    use_rephrasy = data.get('use_rephrasy', False)
    product_detail_level = data.get('product_detail_level', '中等介绍')
    
    if not keyword:
        return jsonify({"success": False, "error": "No keyword provided"}), 400
    
    # 从数据库获取关键词数据
    if db:
        research = db.get_research(keyword)
        if research:
            keyword_data = {
                'main_keyword': keyword,
                'secondary_keyword': research.get('secondary_keyword', ''),
                'topic': research.get('topic', ''),
                'wordcounts': research.get('wordcounts', 2000),
                'specific': research.get('specific', ''),
                'product': research.get('product', '') or data.get('product', '')
            }
        else:
            keyword_data = {
                'main_keyword': keyword,
                'secondary_keyword': data.get('secondary_keyword', ''),
                'topic': data.get('topic', keyword),
                'wordcounts': data.get('wordcounts', 2000),
                'specific': data.get('specific', ''),
                'product': data.get('product', '')
            }
    else:
        keyword_data = data
    
    # 生成博客
    result = generate_blog_quick(keyword_data, language, use_rephrasy, product_detail_level)
    
    # 保存结果到数据库
    if result.get('status') == 'completed' and db:
        try:
            db.supabase.table("research_data").update({
                "outline": result.get('outline', ''),
                "article": result.get('article', ''),
                "optimized_article": result.get('optimized_article', ''),
                "seo_title": result.get('seo_title', ''),
                "seo_description": result.get('seo_description', ''),
                "generation_status": "completed"
            }).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save blog result error: {e}")
    
    return jsonify({"success": result.get('status') == 'completed', **result})


@app.route('/api/blog/generate-outline', methods=['POST'])
def blog_generate_outline():
    """分步生成 - 步骤1: 生成大纲"""
    data = request.json
    keyword = data.get('keyword')
    language = data.get('language', 'English')
    product_detail_level = data.get('product_detail_level', '中等介绍')
    
    if not keyword:
        return jsonify({"success": False, "error": "No keyword provided"}), 400
    
    # 从数据库获取关键词数据
    keyword_data = {'main_keyword': keyword}
    if db:
        research = db.get_research(keyword)
        if research:
            keyword_data = {
                'main_keyword': keyword,
                'secondary_keyword': research.get('secondary_keyword', ''),
                'topic': research.get('topic', ''),
                'wordcounts': research.get('wordcounts', 2000),
                'specific': research.get('specific', ''),
                'product': research.get('product', '') or data.get('product', '')
            }
    
    result = generate_outline_only(keyword_data, language, product_detail_level)
    
    # 保存大纲到数据库
    if result.get('status') == 'completed' and db:
        try:
            db.supabase.table("research_data").update({
                "outline": result.get('outline', ''),
                "generation_status": "outline_generated"
            }).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save outline error: {e}")
    
    return jsonify({"success": result.get('status') == 'completed', **result})


@app.route('/api/blog/generate-article', methods=['POST'])
def blog_generate_article():
    """分步生成 - 步骤2: 基于大纲写文章"""
    data = request.json
    keyword = data.get('keyword')
    outline = data.get('outline')
    language = data.get('language', 'English')
    search_results = data.get('search_results', {'main': '', 'secondary': ''})
    product_info = data.get('product_info')
    
    if not keyword or not outline:
        return jsonify({"success": False, "error": "Keyword and outline required"}), 400
    
    # 从数据库获取关键词数据
    keyword_data = {'main_keyword': keyword}
    if db:
        research = db.get_research(keyword)
        if research:
            keyword_data = {
                'main_keyword': keyword,
                'secondary_keyword': research.get('secondary_keyword', ''),
                'topic': research.get('topic', ''),
                'wordcounts': research.get('wordcounts', 2000),
                'specific': research.get('specific', ''),
                'product': research.get('product', '')
            }
    
    result = generate_article_from_outline(keyword_data, outline, search_results, language, product_info)
    
    # 保存文章到数据库
    if result.get('status') == 'completed' and db:
        try:
            db.supabase.table("research_data").update({
                "article": result.get('article', ''),
                "generation_status": "article_written"
            }).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save article error: {e}")
    
    return jsonify({"success": result.get('status') == 'completed', **result})


@app.route('/api/blog/optimize', methods=['POST'])
def blog_optimize():
    """分步生成 - 步骤3: 优化文章"""
    data = request.json
    keyword = data.get('keyword')
    article = data.get('article')
    language = data.get('language', 'English')
    use_rephrasy = data.get('use_rephrasy', False)
    
    if not keyword or not article:
        return jsonify({"success": False, "error": "Keyword and article required"}), 400
    
    # 获取次要关键词
    secondary_keyword = data.get('secondary_keyword', '')
    if db and not secondary_keyword:
        research = db.get_research(keyword)
        if research:
            secondary_keyword = research.get('secondary_keyword', '')
    
    result = optimize_article(article, keyword, secondary_keyword, language, use_rephrasy)
    
    # 保存优化后文章
    if result.get('status') == 'completed' and db:
        try:
            db.supabase.table("research_data").update({
                "optimized_article": result.get('optimized_article', ''),
                "generation_status": "optimized"
            }).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save optimized article error: {e}")
    
    return jsonify({"success": result.get('status') == 'completed', **result})


@app.route('/api/blog/seo-meta', methods=['POST'])
def blog_seo_meta():
    """分步生成 - 步骤4: 生成SEO元数据"""
    data = request.json
    keyword = data.get('keyword')
    content = data.get('content')
    language = data.get('language', 'English')
    
    if not keyword or not content:
        return jsonify({"success": False, "error": "Keyword and content required"}), 400
    
    result = generate_seo_meta(content, keyword, language)
    
    # 保存SEO元数据
    if result.get('status') == 'completed' and db:
        try:
            db.supabase.table("research_data").update({
                "seo_title": result.get('seo_title', ''),
                "seo_description": result.get('seo_description', ''),
                "generation_status": "completed"
            }).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save SEO meta error: {e}")
    
    return jsonify({"success": result.get('status') == 'completed', **result})


@app.route('/api/keywords/<keyword>/publish', methods=['POST'])
def publish_keyword(keyword):
    """Publish enriched content to Shopify."""
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500

    try:
        # Get Enriched Data
        research = db.get_research(keyword)
        if not research:
             return jsonify({"success": False, "error": "Keyword data not found"}), 404
             
        # Check if enriched
        enriched_html = research.get('enriched_html')
        if not enriched_html:
             return jsonify({"success": False, "error": "Content not enriched yet. Please run Enrich first."}), 400
             
        # Prepare data
        title = research.get('seo_title') or research.get('topic') or keyword.title()
        
        # Tags: keyword, secondary, topic
        tags_list = [keyword]
        if research.get('secondary_keyword'):
            tags_list.append(research.get('secondary_keyword'))
        if research.get('topic'):
             tags_list.append(research.get('topic'))
        tags = ", ".join(set(tags_list)) # dedupe
        
        image_url = research.get('feature_image_url')
        
        # Publish
        publisher = ShopifyPublisher()
        valid, msg = publisher.verify_credentials()
        if not valid:
             return jsonify({"success": False, "error": f"Shopify Auth Error: {msg}. Check .env."}), 500
             
        result, error = publisher.publish_article(
            title=title,
            author="SEO AI", 
            tags=tags,
            body_html=enriched_html,
            image_url=image_url
        )
        
        if error:
             return jsonify({"success": False, "error": f"Shopify Publish Failed: {error}"}), 500
             
        # Save success
        db.save_publish_result(keyword, result)
        
        return jsonify({"success": True, "data": result})

    except Exception as e:
        print(f"Publish error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/products/sync', methods=['POST'])
def sync_products():
    """Sync products from Shopify to Database."""
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
    
    try:
        publisher = ShopifyPublisher()
        valid, msg = publisher.verify_credentials()
        if not valid:
            return jsonify({"success": False, "error": f"Shopify Auth Error: {msg}"}), 500
            
        products, error = publisher.get_all_products()
        if error:
            return jsonify({"success": False, "error": error}), 500
            
        count = 0
        for p in products:
            # Map Shopify data to DB schema
            image_url = p['images'][0]['src'] if p.get('images') else None
            
            product_data = {
                "shopify_id": p['id'],
                "title": p['title'],
                "handle": p['handle'],
                "description": p['body_html'], # Raw HTML
                "price": p['variants'][0]['price'] if p.get('variants') else 0,
                "image_url": image_url,
                "product_type": p.get('product_type'),
                "tags": p.get('tags', '').split(', ') if p.get('tags') else [],
                "status": "active"
            }
            if db.save_product(product_data):
                count += 1
                
        return jsonify({"success": True, "count": count, "total_found": len(products)})

    except Exception as e:
        print(f"Sync error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/products', methods=['GET'])
def get_products():
    if not db: return jsonify([]), 500
    products = db.get_all_products()
    return jsonify(products)


@app.route('/api/products/delete', methods=['POST'])
def delete_products():
    """
    Delete products from the library
    Expects: { "product_ids": [id1, id2, ...] }
    """
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500

    data = request.json
    product_ids = data.get('product_ids', [])

    if not product_ids:
        return jsonify({"success": False, "error": "No product IDs provided"}), 400

    try:
        deleted_count = db.delete_products(product_ids)
        return jsonify({
            "success": True,
            "deleted_count": deleted_count
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# =============================================================================
# Enrich API Endpoints
# =============================================================================

@app.route('/api/keywords/<keyword>/enrich', methods=['POST'])
def enrich_keyword_content(keyword):
    """
    丰富化博客内容
    输入: Blog Content (optimized_article, seo_title, etc.)
    输出: enriched_html, images, videos, AI enhancements
    """
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
    
    data = request.json or {}
    options = {
        "skip_images": data.get("skip_images", False),
        "skip_videos": data.get("skip_videos", False)
    }
    
    # 获取关键词研究数据和博客内容
    research = db.get_research(keyword)
    if not research:
        return jsonify({"success": False, "error": "Keyword not found"}), 404
    
    # 检查是否有博客内容
    article = research.get('optimized_article') or research.get('article')
    if not article:
        return jsonify({"success": False, "error": "No blog content found. Please generate blog first."}), 400
    
    # 准备关键词数据
    keyword_data = {
        "main_keyword": keyword,
        "secondary_keyword": research.get('secondary_keyword', ''),
        "topic": research.get('topic', keyword),
        "topic_summary": research.get('topic_summary', ''),
        "product": research.get('product', '') or data.get('product_url', '')
    }
    
    # 准备博客内容数据
    blog_content = {
        "optimized_article": article,
        "seo_title": research.get('seo_title', ''),
        "seo_description": research.get('seo_description', ''),
        "outline": research.get('outline', '')
    }
    
    # 执行丰富化处理
    result = enrich_blog_content(keyword_data, blog_content, options)
    
    # 保存结果到数据库
    if result.get('status') == 'completed':
        try:
            import json
            update_data = {
                "enriched_html": result.get('enriched_html', ''),
                "enriched_status": "completed",
                "feature_image_url": result.get('feature_image'),
                "body_images": json.dumps(result.get('images', [])),
                "youtube_videos": json.dumps(result.get('videos', {})),
                "ai_key_takeaways": json.dumps(result.get('ai_content', {}).get('key_takeaways', [])),
                "ai_faq": json.dumps(result.get('ai_content', {}).get('faq', [])),
                "ai_definitions": json.dumps(result.get('ai_content', {}).get('definitions', [])),
                "content_analysis": json.dumps(result.get('content_analysis', {})),
                "shopify_payload": json.dumps(result.get('shopify_payload', {})),
                "handle": result.get('handle', '')
            }
            db.supabase.table("research_data").update(update_data).eq("keyword", keyword).execute()
        except Exception as e:
            print(f"Save enrich result error: {e}")
    
    return jsonify({
        "success": result.get('status') == 'completed',
        **result
    })


@app.route('/api/keywords/<keyword>/enrich-status', methods=['GET'])
def get_enrich_status(keyword):
    """获取丰富化处理状态"""
    if not db:
        return jsonify({"success": False, "error": "Database error"}), 500
    
    research = db.get_research(keyword)
    if not research:
        return jsonify({"success": False, "error": "Keyword not found"}), 404
    
    return jsonify({
        "success": True,
        "enriched_status": research.get('enriched_status', 'pending'),
        "has_enriched_html": bool(research.get('enriched_html')),
        "has_images": bool(research.get('body_images')),
        "has_videos": bool(research.get('youtube_videos')),
        "has_ai_content": bool(research.get('ai_key_takeaways') or research.get('ai_faq'))
    })

# --- Pipeline API ---
from pipeline_manager import PipelineManager
pipeline_mgr = PipelineManager(db)

@app.route('/api/pipeline/start', methods=['POST'])
def start_pipeline():
    """启动 Auto-Pilot Pipeline.
    
    Request body:
        - keywords: 关键词列表，可以是：
            - 纯字符串列表: ["keyword1", "keyword2"]
            - 或对象列表: [{"keyword": "kw1", "product_url": "https://...", "detail_level": "简短提及"}]
    """
    try:
        data = request.json
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        keywords = data.get('keywords', [])
        if not keywords:
            return jsonify({"error": "No keywords provided"}), 400
            
        task_ids = []
        for item in keywords:
            # 支持两种格式：纯字符串或包含产品信息的对象
            if isinstance(item, str):
                kw = item
                product_url = None
                detail_level = "中等介绍"
            else:
                kw = item.get('keyword', item.get('main_keyword', ''))
                product_url = item.get('product_url', item.get('product'))
                detail_level = item.get('detail_level', '中等介绍')
            
            if not kw:
                continue
                
            task_id = pipeline_mgr.run_pipeline(kw, product_url, detail_level)
            if task_id:
                task_ids.append(task_id)
                
        return jsonify({"success": True, "task_ids": task_ids, "message": f"Started {len(task_ids)} tasks"})
    except Exception as e:
        print(f"Error starting pipeline: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/pipeline/tasks', methods=['GET'])
def get_pipeline_tasks():
    try:
        tasks = db.get_pipeline_runs(limit=20)
        return jsonify(tasks)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/pipeline/<task_id>/stop', methods=['POST'])
def stop_pipeline_task(task_id):
    """停止正在运行的任务"""
    try:
        # 设置停止标志
        pipeline_mgr.stop_task(task_id)
        return jsonify({"success": True, "message": "Task stop signal sent"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/pipeline/<task_id>/retry', methods=['POST'])
def retry_pipeline_task(task_id):
    """重新执行失败的任务（从头开始）"""
    try:
        # 获取任务信息
        task = db.get_pipeline_run(task_id)
        if not task:
            return jsonify({"error": "Task not found"}), 404
        
        keyword = task.get('keyword')
        if not keyword:
            return jsonify({"error": "No keyword found for this task"}), 400
        
        # 重置任务状态
        db.reset_pipeline_run(task_id, stage="queued", progress=0)
        
        # 启动新的 worker
        pipeline_mgr.retry_pipeline(task_id, keyword)
        
        return jsonify({"success": True, "message": "Task retry started"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/pipeline/<task_id>/continue', methods=['POST'])
def continue_pipeline_task(task_id):
    """从中断点继续执行任务"""
    try:
        # 获取任务信息
        task = db.get_pipeline_run(task_id)
        if not task:
            return jsonify({"error": "Task not found"}), 404
        
        keyword = task.get('keyword')
        current_stage = task.get('stage', 'queued')
        current_progress = task.get('progress', 0)
        
        if not keyword:
            return jsonify({"error": "No keyword found for this task"}), 400
        
        # 更新状态为 running
        db.update_pipeline_run(task_id, status="running")
        
        # 从当前 stage 继续执行
        pipeline_mgr.continue_pipeline(task_id, keyword, current_stage, current_progress)
        
        return jsonify({"success": True, "message": f"Task continuing from {current_stage}"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Run App
import os
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
