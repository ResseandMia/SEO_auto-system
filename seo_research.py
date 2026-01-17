"""
SEO Research Module
复制 n8n 工作流中的 AI Agent 逻辑
"""

import os
import json
import requests
from dotenv import load_dotenv

# 确保环境变量已加载
load_dotenv()

# 延迟初始化 OpenAI 客户端
_client = None

def get_openai_client():
    """延迟初始化 OpenAI 客户端，确保环境变量已加载"""
    global _client
    if _client is None:
        from openai import OpenAI
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY environment variable is not set")
        _client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key
        )
    return _client

TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY")


def tavily_search(query: str, max_results: int = 5) -> list:
    """调用 Tavily API 进行搜索"""
    if not TAVILY_API_KEY:
        print("Warning: TAVILY_API_KEY not set")
        return []
    
    try:
        response = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": TAVILY_API_KEY,
                "query": query,
                "search_depth": "advanced",
                "max_results": max_results
            },
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        return data.get("results", [])
    except Exception as e:
        print(f"Tavily search error: {e}")
        return []


def run_seo_research(keyword: str) -> dict:
    """
    SEO Research Agent - 执行关键词研究
    复制 n8n 节点: "SEO Research Agent"
    """
    
    # 执行三个搜索任务
    main_results = tavily_search(keyword)
    product_results = tavily_search(f"{keyword} best products")
    reddit_results = tavily_search(f"{keyword} reddit")
    
    # 合并搜索结果
    all_results = {
        "main_search": main_results,
        "product_search": product_results,
        "reddit_search": reddit_results
    }
    
    # AI 分析搜索结果
    prompt = f"""You are an SEO research agent for pet industry content.
Research the keyword using the search results provided.

Keyword: "{keyword}"

Search Results:
{json.dumps(all_results, indent=2, ensure_ascii=False)}

### Output JSON:

{{
  "main_keyword": "{keyword}",
  "search_intent": "primary intent type (informational/commercial/transactional) and user goal",
  "topic_summary": "2-3 sentence summary of the topic",
  "long_tail_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
  "semantic_subtopics": ["subtopic1", "subtopic2", "subtopic3", "subtopic4"],
  "people_also_ask": ["question1?", "question2?", "question3?", "question4?"],
  "top_competitors": ["domain1.com - strength", "domain2.com - strength"],
  "content_gaps": ["gap1", "gap2", "gap3"],
  "estimated_word_count": 2000,
  "suggested_format": "guide/how-to/listicle/comparison"
}}

### Word Count Guidelines:
- Quick how-to or listicle (5-7 items): 1200-1500
- Standard informational guide: 1800-2200
- Comprehensive ultimate guide: 2500-3000
- In-depth comparison or review: 2000-2500
- Commercial/product-focused: 1500-2000

Choose word count based on topic complexity and competitor content length.

Return ONLY valid JSON, no other text.
"""

    try:
        response = get_openai_client().chat.completions.create(
            model="anthropic/claude-sonnet-4",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        
        content = response.choices[0].message.content
        # 清理可能的 markdown 代码块
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()
        
        research_data = json.loads(content)
        return research_data
        
    except Exception as e:
        print(f"AI research error: {e}")
        return {
            "main_keyword": keyword,
            "error": str(e)
        }


def generate_content_brief(keyword: str, research_data: dict, product_link: str = None) -> dict:
    """
    Content Brief Generator - 生成内容简报
    复制 n8n 节点: "Generate Content Brief"
    """
    
    # 构建产品链接指令
    product_instruction = ""
    if product_link:
        product_instruction = f"""
   **Product to Promote:**
   - Product Link: {product_link}
   - Naturally integrate this product link into the content
   - Use contextually relevant anchor text"""
    
    prompt = f"""You are a content strategist for a pet products e-commerce brand.

Create a content brief based on this research data:

- Main Keyword: {research_data.get('main_keyword', keyword)}
- Search Intent: {research_data.get('search_intent', 'informational')}
- Topic Summary: {research_data.get('topic_summary', '')}
- Long-tail Keywords: {', '.join(research_data.get('long_tail_keywords', []))}
- Semantic Subtopics: {', '.join(research_data.get('semantic_subtopics', []))}
- People Also Ask: {', '.join(research_data.get('people_also_ask', []))}
- Competitors: {', '.join(research_data.get('top_competitors', []))}
- Content Gaps: {', '.join(research_data.get('content_gaps', []))}
- Estimated Word Count: {research_data.get('estimated_word_count', 2000)}
- Suggested Format: {research_data.get('suggested_format', 'guide')}

### Generate these 5 fields:

1. **main_keyword**: "{keyword}"

2. **secondary_keyword**: Pick ONE from long-tail keywords with commercial intent

3. **topic**: SEO blog title (50-70 chars, include main keyword, use engaging format)

4. **wordcounts**: NUMBER only, based on these rules:
   - Listicle (5-10 items): 1200-1500
   - How-to guide: 1500-2000
   - Informational guide: 1800-2200
   - Ultimate/comprehensive guide: 2500-3200
   - Product comparison: 2000-2500
   - Quick tips: 1000-1500
   Consider: topic complexity, competitor length, search intent depth

5. **specific**: Content instructions (DO NOT include outline or headings). Include:

   **Target Audience:**
   - Who is searching for this keyword
   - Their pain points and concerns
   - What solution they're looking for

   **Content Differentiation Strategy:**
   - Content gaps to exploit: [list from research]
   - Unique angles competitors miss
   - How to provide more value than existing content

   **Questions to Answer in Content:**
   - [List all People Also Ask questions]
   - Address these naturally throughout the article

   **Linking Instructions:**
   - Internal links: Use natural anchor text for product links. Suggested anchors: [3-5 keywords from long-tail list]
   - External links: Cite 2-3 authority sources (AKC, PetMD, AVMA, university vet schools)
{product_instruction}

   **Writing Style:**
   - Tone: Friendly, expert, empathetic pet owner perspective
   - Use real examples and scenarios
   - Include actionable tips
   - Avoid generic filler content

   **SEO Notes:**
   - Primary keyword placement: title, intro, conclusion
   - Secondary keyword: use 2-3 times naturally
   - Semantic keywords to include: [list relevant ones]

Output JSON only:
{{
  "main_keyword": "exact keyword",
  "secondary_keyword": "selected keyword",
  "topic": "Article Title",
  "wordcounts": 2000,
  "specific": "detailed instructions..."
}}

Return ONLY valid JSON, no other text.
"""

    try:
        response = get_openai_client().chat.completions.create(
            model="anthropic/claude-sonnet-4",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        
        content = response.choices[0].message.content
        # 清理可能的 markdown 代码块
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()
        
        brief_data = json.loads(content)
        return brief_data
        
    except Exception as e:
        print(f"AI brief generation error: {e}")
        return {
            "main_keyword": keyword,
            "error": str(e)
        }


def run_full_research(keyword: str, product_link: str = None) -> dict:
    """
    执行完整的研究流程：
    1. SEO Research
    2. Generate Content Brief
    """
    
    # Step 1: SEO Research
    research_data = run_seo_research(keyword)
    
    if "error" in research_data:
        return {"error": research_data["error"], "step": "research"}
    
    # Step 2: Generate Content Brief
    brief_data = generate_content_brief(keyword, research_data, product_link)
    
    if "error" in brief_data:
        return {"error": brief_data["error"], "step": "brief"}
    
    # 合并结果
    result = {
        "research": research_data,
        "brief": brief_data,
        "main_keyword": keyword,
        "secondary_keyword": brief_data.get("secondary_keyword", ""),
        "topic": brief_data.get("topic", ""),
        "wordcounts": brief_data.get("wordcounts", 0),
        "specific": brief_data.get("specific", ""),
        "product": product_link or ""
    }
    
    return result
