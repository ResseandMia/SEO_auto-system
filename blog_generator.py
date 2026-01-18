# -*- coding: utf-8 -*-
"""
Blog Generator Module
从 Colab 脚本 100% 移植的 SEO 博客生成工作流
支持快速生成和分步生成模式
"""

import os
import re
import time
import json
import requests
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv
from cloud_database import CloudDatabase


# 确保环境变量已加载
load_dotenv()

# --- API 密钥配置 ---
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
REPHRASY_API_KEY = os.environ.get("REPHRASY_API_KEY", "")


# --- 核心工作流类 ---
class SEOBlogWorkflow:
    def __init__(self):
        self.tavily_api_key = TAVILY_API_KEY
        self.openrouter_api_key = OPENROUTER_API_KEY
        self.rephrasy_api_key = REPHRASY_API_KEY
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
        self.rephrasy_url = "https://v1-humanizer.rephrasy.ai/api"
        self.shopify_domain = os.environ.get("SHOPIFY_STORE", "").replace("https://", "").replace("/", "")

        # Load model settings from database
        self.model_research = self._load_model_setting("model_research", "google/gemini-2.5-pro")
        self.model_enrich = self._load_model_setting("model_enrich", "anthropic/claude-3.5-sonnet")
        self.model_product = self._load_model_setting("model_product", "google/gemini-2.5-pro")

    def _load_model_setting(self, key: str, default: str) -> str:
        """Load model setting from database or use default"""
        try:
            db = CloudDatabase()
            value = db.get_setting(key, default)
            return value if value else default
        except Exception as e:
            print(f"Warning: Could not load model setting {key} from database: {e}")
            return default

    def select_best_product(self, main_keyword: str, topic: str, catalog: List[Dict]) -> Optional[Dict]:
        """
        AI Smart Selection: Pick the best product from the catalog.
        """
        if not catalog:
            return None

        # Format catalog for prompt
        catalog_str = ""
        for p in catalog:
            catalog_str += f"- ID: {p['id']}, Title: {p['title']}, Tags: {p.get('tags', [])}\n"

        prompt = f"""Task: Select the most relevant product for a blog post about "{main_keyword}" (Topic: {topic}).

Available Products:
{catalog_str}

Instructions:
1. Analyze the keyword and topic.
2. Choose the single best product that solves a problem related to the keyword.
3. If NO product is relevant, return "null".
4. If a product is relevant, return its ID and a short reason.

Output Format (JSON only):
{{
    "selected_id": 123,
    "reason": "This product helps with..."
}}
"""
        messages = [{"role": "user", "content": prompt}]
        try:
            # Use configured product selection model
            response_text = self.call_openrouter_llm(self.model_product, messages, task_type="seo")

            # Clean json
            response_text = response_text.replace("```json", "").replace("```", "").strip()
            result = json.loads(response_text)

            if not result or not result.get("selected_id"):
                return None

            selected_id = result.get("selected_id")

            # Find product object
            for p in catalog:
                if p['id'] == selected_id:
                    # Construct URL with correct format: https://petzymart.com/collections/{collection}/products/{handle}
                    collection = p.get('collection', 'all')
                    handle = p['handle']

                    # Use the custom domain (petzymart.com) instead of myshopify.com
                    custom_domain = self.shopify_domain.replace('.myshopify.com', '')
                    if custom_domain == self.shopify_domain:  # If no myshopify.com in domain
                        custom_domain = self.shopify_domain

                    url = f"https://{custom_domain}/collections/{collection}/products/{handle}"

                    return {
                        "title": p['title'],
                        "url": url,
                        "content": f"Product: {p['title']}. Price: {p.get('price', 'Check website')}. Tags: {p.get('tags', [])}. Description: {p.get('description', '')[:500]}...",
                        "extract_success": True
                    }
            return None

        except Exception as e:
            print(f"Smart selection failed: {e}")
            return None

    def tavily_search(self, query: str, search_depth: str = "advanced",
                      topic: str = "general", max_results: int = 20) -> str:
        try:
            response = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self.tavily_api_key,
                    "query": query,
                    "search_depth": search_depth,
                    "topic": topic,
                    "max_results": max_results,
                    "include_raw_content": True
                },
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
            formatted_results = []
            for result in data.get('results', []):
                formatted_results.append(f"Title: {result.get('title', '')}\n"
                                         f"URL: {result.get('url', '')}\n"
                                         f"Content: {result.get('content', '')}\n"
                                         f"---")
            return "\n".join(formatted_results)
        except Exception as e:
            return f"Tavily搜索出错: {e}"

    def extract_product_info(self, url: str) -> Optional[Dict]:
        """使用Tavily Extract API提取产品信息"""
        extract_url = "https://api.tavily.com/extract"
        headers = {"Content-Type": "application/json"}
        payload = {
            "api_key": self.tavily_api_key,
            "urls": [url]
        }

        try:
            response = requests.post(extract_url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            if data.get("results") and len(data["results"]) > 0:
                result = data["results"][0]
                # 提取关键信息
                product_info = {
                    "url": url,
                    "title": result.get("title", ""),
                    "content": result.get("raw_content", "")[:1000],  # 限制长度
                    "extract_success": True
                }
                return product_info
            return None
        except Exception as e:
            print(f"产品信息提取错误: {e}")
            return None

    def call_openrouter_llm(self, model: str, messages: list,
                            temperature: float = 0.7, task_type: str = "general") -> str:
        token_limits = {
            "outline": 10000, "article": 20000,
            "rewrite": 20000, "seo": 1000,
            "restore_format": 20000
        }
        max_tokens = token_limits.get(task_type, 4000)
        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:3000",
            "X-Title": "SEO Blog Generator"
        }
        data = { "model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens }
        try:
            response = requests.post(f"{self.openrouter_base_url}/chat/completions", headers=headers, json=data, timeout=180)
            response.raise_for_status()
            result = response.json()
            return result['choices'][0]['message']['content']
        except Exception as e:
            return f"LLM调用出错: {e}"

    def generate_outline(self, main_keyword: str, secondary_keyword: str,
                         topic: str, wordcounts: int, specific: str,
                         main_search_results: str, secondary_search_results: str,
                         language: str, product_info: Optional[Dict] = None,
                         product_detail_level: str = "中等介绍") -> str:
        """生成文章大纲 - 包含产品推荐"""

        product_context = ""
        if product_info and product_info.get("extract_success"):
            detail_instructions = {
                "简短提及": "在文章中自然地简短提及产品，1-2句话即可",
                "中等介绍": "在相关章节中用3-4句话介绍产品的主要优势和特点",
                "详细介绍": "专门设置一个小节，用5-7句话详细介绍产品的功能、优势和适用场景"
            }

            product_context = f"""

## 产品推荐要求：
- 产品名称：{product_info.get('title', 'Unknown')}
- 产品URL：{product_info.get('url', '')}
- 产品信息：{product_info.get('content', '')[:500]}
- 推荐详细程度：{product_detail_level} - {detail_instructions.get(product_detail_level, detail_instructions['中等介绍'])}

**重要限制：**
1. 只能推荐上述提供的产品，不得编造或推荐任何其他产品
2. 不要在文章中推荐任何第三方品牌产品（如 Sherpa, Sleepypod, PetSafe 等）
3. 如果文章需要产品推荐区域，只使用上述提供的产品
4. 不要创建"推荐产品列表"或"最佳产品"的章节，除非只列出上述产品

请在大纲中合适的位置规划产品推荐内容，确保与文章主题自然融合。标注：[产品推荐：此处需要融入产品介绍和链接]
"""

        outline_prompt = f"""# 指令：创建以用户为中心的内容大纲

## 角色：
你是一位经验丰富的内容策略师和主题专家，专注于创作符合Google Helpful Content和E-E-A-T原则的高质量、高价值 {language} 内容。

## 核心任务：
为核心主题{main_keyword} 和 {secondary_keyword} 推断出的用户核心查询/主题]" 创建一份详细、实用且以用户为中心的 {language} 文章大纲。最终目标是创作出能真正帮助目标受众、解答他们疑问、提供独特价值，并让他们读后感到满意的内容。
这个文章的主题必须是：{topic}
这个文章的预估总字数应该是{wordcounts}

## 输入信息：
1.  **核心关键词：** `{main_keyword}`
2.  **次要关键词/相关概念：** `{secondary_keyword}` (用于拓宽和深化内容角度)
3.  **大致篇幅指导：** 文章旨在提供全面且深入的信息，预估篇幅约为 `{wordcounts}` 字。

你还需要遵循这个特殊要求：{specific}(如果特殊要求为空或者没有的情况下，忽略这一要求,如果这个需求不为空，以这个要求为最高需求，和其他指令冲突时以这个指令为准。

{product_context}

如果这个特殊要求里面的信息是关于某外汇交易商的页面信息，那么你需要设计让文章中出现至少3次的钩子，引导用户点击到对应交易商页面，这个页面的URL也会在这个特殊要求中

## 大纲核心要求 (深度融合 Helpful Content & E-E-A-T):

1.  **以用户为中心 & 满足核心意图 (People-First & Intent Fulfillment):**
    * **快速解答核心问题：** 大纲的开篇部分（如引言或第一主要章节）必须直接、清晰地回应用户最可能关心的核心问题（基于上述意图分析）。避免不必要的冗长引入。
    * **逻辑清晰的用户旅程：** 设计一个自然的、符合用户思考路径的内容流。结构应引导读者从基础认知到深入理解，最终有效满足其搜索意图，让用户读完感觉"问题解决了"。
    * **全面性与实质性内容 (Completeness & Substance):** 确保大纲覆盖了用户围绕该主题可能关心的所有关键方面，提供足够深入、实质性的信息，避免内容过于肤浅或遗漏关键点。

2.  **原创性 & 显著附加价值 (Originality & Significant Added Value):**
    * **超越参考，创造独特：** 大纲中必须明确规划出 **至少1-2个核心部分**，其目标是提供现有高排名内容（见下文参考）**所缺乏的独特价值**。这可以是：**原创的深入分析、独特的视角/观点、第一手经验的详细分享（非简单提及）、具体的案例研究、实用的、非泛泛而谈的操作步骤、或者对现有信息的批判性整合与提炼**。请在这些部分明确标注其【独特价值点】。
    * **避免同质化：** 除非能提供显著不同的解释、更深层次的洞察或更新的信息，否则应避免重复参考内容中已经泛滥且无新意的信息点。

3.  **体现E-E-A-T (Experience, Expertise, Authoritativeness, Trustworthiness):**
    * **经验 (Experience - E):** 在主题适用的情况下（例如产品使用、服务体验、问题解决过程、地点探访等），在大纲中明确规划出需要融入**具体、生动的第一手经验**的部分。标注：`[E-E-A-T提示：此处需融入详细的第一手经验]`。
    * **专业性 (Expertise - E):** 规划展示对主题**深度理解和专业知识**的部分，例如：深入的原理解释、对复杂概念的清晰拆解、专业的对比分析、行业背景或趋势解读等。
    * **权威性 (Authoritativeness - A):**

        * **关键事实与数据支撑：** 对于涉及事实、数据、统计的论点，在相应大纲节点下，简要列出需要包含的**核心事实或数据要点**（可从参考内容提炼，但鼓励验证其时效性或寻找更优来源）。标注：`[E-E-A-T提示：需包含事实/数据 - 说明具体内容，如：市场份额数据、关键统计年份等]`。
    * **可信度 (Trustworthiness - T):**
        * **准确、无误导的标题：** 大纲中的各级标题应清晰、准确地反映该部分内容，避免使用夸张、耸人听闻或与内容不符的标题（Clickbait）。
        * **信息呈现优化（图表/列表）：** 识别大纲中至少一个适合通过**图表、表格、项目列表或步骤列表**等可视化或结构化形式呈现复杂信息、对比数据或操作流程的部分，以提高清晰度和用户体验。标注：`[E-E-A-T提示：建议使用图表/表格/列表展示 - 说明展示内容]`。
4.  **避免"搜索引擎优先"的陷阱 (Avoid Search Engine-First Content):**
    * **自然融入关键词：** `{main_keyword}` 和 `{secondary_keyword}` 应在文中**自然、有意义地使用**，作为表达相关概念的一部分，特别是在标题和讨论核心主题的部分。**无需强制规定每个段落的出现次数**，重点是语义相关和阅读流畅性。确保整体内容紧密围绕这些核心概念展开即可（例如，全文自然出现5次以上通常是合理的，但不必刻意追求）。
    * **价值驱动的结构与深度：** 大纲的结构（章节数量、层级）和各部分的详略程度应由**内容的逻辑、用户需求和信息的重要性**决定，而非固定的段落数或字数分配。
## 输出格式要求：

1.  **文章标题 (Title):** 提供1-2个建议的 {language} 标题，要求：吸引点击 (High CTR)，准确反映核心内容和用户价值，自然包含核心关键词。
2.  **目标受众与语言风格 (Audience & Tone):** 基于之前的分析，用1-2句话明确描述目标受众画像，并据此建议最合适的语言风格（例如：面向初学者的通俗易懂、面向专业人士的严谨精确、友好对话式、客观中立的教学式等）。
3.  **内容大纲 (Outline):**
    * 使用层级清晰的Markdown格式（例如 H1, H2, H3...）。
    * **H1:** 应为最终采纳的文章标题。
    * **H2 (主要章节):** 每个H2下应有简短说明，阐述该章节的**核心目的 (Purpose)** 和**为用户提供的关键价值 (Value for User)**。
    * **H3 (及以下子节):** 具体的论点、信息点、步骤等。
    * **篇幅/重要性指导:** 在每个H2章节旁，用括号标注其大致重要性或建议的深度（例如：(核心章节，需深度阐述)、(关键补充，中等篇幅)、(背景信息，简要介绍)），替代固定字数。
    * **嵌入E-E-A-T提示:** 在大纲的相应位置，清晰地插入之前定义的各种 `[E-E-A-T提示：...]` 标注。
    * **确保逻辑流畅:** 整体结构应能有效引导用户，从引出问题到深入分析再到提供解决方案或结论。
4.  核心关键词等不需要进行特殊的样式处理，保持和正文一致就可以
5.  确保文章最后的链接只给到前文的推荐产品上，不要给其他网站任何链接。


你必须在大纲的每一大段中告知这段的具体写作需求。
你不需要在文章中增加FAQ的部分。
在每一大段之后告知这段要写预估多少字！

不需要考虑写meta description，不需要写meta title。

不要采用"I"作为第一人称，需要的时候采用"We"

思考每一段可以用什么样的格式展示更清晰易懂，避免让文章出现多段纯文字摞在一起的情况。
大纲要求文章每段可以多使用富文本格式，多使用富文本格式（如列表、表格、粗体、斜体）目的是易于读者阅读，结构清晰。


---

## 参考的高排名内容 (用于理解、补充和超越)：
`{main_search_results}`
`{secondary_search_results}`
**重要使用说明：** 这些内容仅供您**理解当前已存在的信息格局、识别用户可能未被满足的需求（信息缺口）、提取可验证的事实与数据、以及寻找可引用的权威来源**。您的核心任务是基于这些理解，**创造出更新颖、更深入、更实用、或提供更独特视角的内容**，从而实现显著的附加价值。**严禁直接复制、简单改写或仅仅对这些内容进行摘要总结。**

---
**请直接用 {language} 输出完整大纲，不要添加任何额外的解释或开场白。**"""
        messages = [{"role": "user", "content": outline_prompt}]
        return self.call_openrouter_llm("google/gemini-2.5-pro", messages, task_type="outline")

    def write_article(self, main_keyword: str, secondary_keyword: str, topic: str,
                     wordcounts: int, specific: str, outline: str,
                     main_search_results: str, secondary_search_results: str,
                     language: str, product_info: Optional[Dict] = None,
                     product_url: str = "", product_detail_level: str = "中等介绍") -> str:
        """根据大纲写作文章 - 包含产品推荐"""

        product_instructions = ""
        if product_info and product_info.get("extract_success"):
            product_instructions = f"""

## 产品推荐具体要求：
- 产品名称：{product_info.get('title', 'the product')}
- 产品URL：{product_url}
- 在文章中自然地融入产品推荐，使用Markdown锚文本格式
- 推荐详细程度：{product_detail_level}
- 确保产品推荐与文章内容自然衔接，不要显得突兀

**严格限制：**
- 只能推荐上述指定的产品，禁止编造或推荐任何其他品牌产品
- 不要创建"推荐产品列表"章节来列举其他品牌的产品
- 如果需要推荐区域，只推荐上述明确指定的产品
"""

        writing_prompt = f"""你为{main_keyword}关键词写SEO文章

你需要知道写到这个字数：{wordcounts}

不要超过这个字数的30%以上！！！！

你的写作风格是简练，高信息密度，具备第一手经验的行业专家。你输出{language}。你基本上写1-3句话就会分段，下一段再继续

你严格遵从这个大纲：{outline}同时 遵守特殊要求：{specific}

{product_instructions}

目前的这个关键词的排名靠前的内容供你参考:{main_search_results}{secondary_search_results}

把大纲中的属于你负责段落的事实性内容自然的融入。

注意保留大纲中要求你设置的外部链接

你输出的总字数应该在{wordcounts}左右。

遵从大纲中的语言风格进行写作。遵从大纲中对关键词出现次数的需求。

你输出干净的可以直接发布的文本，所有不要有任何不适合发布的解释性内容。

不要采用"I"作为第一人称，需要的时候采用"We"

输出Markdown格式

核心关键词等不需要进行特殊的样式处理，保持和正文一致就可以

如果有的数据非常适合使用图表展示，建立图表，否则就不要建立。

直接开始正文

并且每一段的H标签不要过长，最好控制在五个英文单词以内。

并且每一段的H标签不要过长，最好控制在五个英文单词以内。

不要在正文中使用加粗的markdown标记。

直接输出结果，不要添加任何的解释或说明。"""
        messages = [{"role": "user", "content": writing_prompt}]
        return self.call_openrouter_llm("google/gemini-2.5-pro", messages, task_type="article")

    def rewrite_content(self, content: str, main_keyword: str, secondary_keyword: str,
                       language: str, preserve_product_links: bool = True) -> str:
        """重写内容，优化可读性"""
        preserve_instructions = ""
        if preserve_product_links:
            preserve_instructions = "6. **Preserve all links."

        rewrite_prompt = f"""**Task: Rewrite the following text in {language}.**

Your main goal is to improve readability by using a mix of short and long sentences. Use clear, accessible vocabulary for a general audience.

**Original Text (in {language}):**
{content}

**Instructions:**
1.  **Output Language: Strictly use {language}.** Do not switch to English or any other language.
2.  **Preserve Structure:** Keep the original paragraph breaks.
3.  **Retain Keywords:** Keep the keywords "{main_keyword}" and "{secondary_keyword}" in the text.
4.  **Keep Elements:** Preserve any links and tables from the original text.
5.  **Format:** Output in clean Markdown format. Do not add headings (like H1, H2) or any special formatting (like bolding) to the keywords.
{preserve_instructions}

**Begin rewriting in {language} directly. Do not add any explanations or introductory phrases.**"""
        messages = [{"role": "user", "content": rewrite_prompt}]
        return self.call_openrouter_llm("anthropic/claude-sonnet-4", messages, task_type="rewrite")

    def rephrasy_humanize(self, text: str) -> str:
        """(新增) 使用Rephrasy进行反AI检测改写"""
        try:
            headers = {
                "Authorization": f"Bearer {self.rephrasy_api_key}",
                "Content-Type": "application/json"
            }
            data = {
                "text": text,
                "model": "undetectable",
                "words": True,
                "costs": True
            }
            print("   📡 调用Rephrasy API进行反AI检测改写...")
            response = requests.post(self.rephrasy_url, headers=headers, json=data, timeout=60)
            print(f"   📊 Rephrasy响应状态码: {response.status_code}")
            if response.status_code != 200:
                print(f"   ❌ Rephrasy HTTP错误: {response.status_code} - {response.text}")
                return text
            result = response.json()
            if 'output' in result and result.get('output'):
                print(f"   ✅ Rephrasy改写成功。")
                return result.get('output')
            else:
                error_msg = result.get('error', result.get('message', 'API返回意外格式'))
                print(f"   ❌ Rephrasy改写失败: {error_msg}")
                return text
        except Exception as e:
            print(f"   ❌ Rephrasy处理出错: {e}")
            return text

    def restore_formatting(self, original_formatted_text: str, humanized_plain_text: str,
                           main_keyword: str, secondary_keyword: str, specific: str = "",
                           preserve_product_links: bool = True) -> str:
        """(新增) 使用LLM恢复Rephrasy处理后的文本格式"""
        try:
            product_link_instructions = ""
            if preserve_product_links:
                product_link_instructions = "7. Preserve all product links from the original formatted text"

            formatting_prompt = f"""You are tasked with restoring the proper markdown formatting to a humanized text that has lost its formatting.

ORIGINAL FORMATTED TEXT (for reference):
{original_formatted_text}

HUMANIZED PLAIN TEXT (needs formatting):
{humanized_plain_text}

Your task:
1. Restore the exact markdown structure from the original text (H1, H2, H3 headers, lists, tables, etc.)
2. Maintain the humanized content but apply the original formatting pattern
3. Clean up any obvious garbled text or encoding issues
4. Preserve keywords: {main_keyword} and {secondary_keyword}
5. Ensure the content flows logically and maintains readability
6. Keep all external links if they exist in the original
{product_link_instructions}
8. Remove any obvious corrupted characters or gibberish
9. 如果这个文章是关于某外汇交易商的，那么需要你在正确的地方给这个交易商的名字做三个交易商为名字的锚文本，指向这个交易商在wikifx的网页（不是交易商的官方网站），这个网页URL在以下信息中，忽略以下信息中除了第一个出现的网址之外的信息，只使用其中提供的网页URL{specific}
注意，一定要有锚文本，而不是直接罗列网址！！！这个文章最后出现的链接数量为3，全部指向wikifx的对应交易商页面。
10. 标题的H标签必须是H1标签，如果不是也改成H1标签

Requirements:
- Output clean markdown format
- Include H1 title at the beginning
- First heading should be H1, followed by H2 sections
- Remove any corrupted or garbled text
- Maintain the humanized content's meaning while restoring structure
- Don't use special formatting for keywords - treat them as normal text

Output the properly formatted text without any explanations."""

            messages = [
                {"role": "system", "content": "You are an expert content formatter specializing in restoring markdown structure while preserving humanized content quality."},
                {"role": "user", "content": formatting_prompt}
            ]
            print("   🔧 使用 Gemini 2.5 Pro Preview 恢复格式...")
            # 使用与您第二个脚本中一致的模型进行格式恢复
            return self.call_openrouter_llm("google/gemini-2.5-pro-preview", messages, task_type="restore_format")
        except Exception as e:
            print(f"   ❌ 格式恢复失败: {e}")
            return humanized_plain_text

    def generate_seo_title_description(self, content: str, main_keyword: str, language: str) -> Dict[str, str]:
        """生成SEO标题和描述"""
        seo_prompt = f"""根据我给你的文章内容，输出 {language} 的SEO Title和Description。

要求：
- Title: 少于70字符，吸引人点击，必须包含关键词"{main_keyword}"
- Description: 少于170字符，准确描述文章内容，必须包含关键词"{main_keyword}"

请严格按照以下格式输出（不要添加任何其他内容）：

Title: [你的标题]
Description: [你的描述]

注意今年是2026年。

这是文章：{content[:1000]}..."""  # 限制内容长度避免超出token限制

        messages = [{"role": "user", "content": seo_prompt}]
        response = self.call_openrouter_llm("anthropic/claude-sonnet-4", messages, task_type="seo")

        # 解析响应文本为字典
        try:
            lines = response.strip().split('\n')
            seo_data = {}

            for line in lines:
                if line.startswith('Title:'):
                    seo_data['seo_title'] = line.replace('Title:', '').strip()
                elif line.startswith('Description:'):
                    seo_data['seo_description'] = line.replace('Description:', '').strip()

            # 确保两个字段都存在
            if 'seo_title' not in seo_data:
                seo_data['seo_title'] = f"{main_keyword} - {language} Guide"
            if 'seo_description' not in seo_data:
                seo_data['seo_description'] = f"Comprehensive guide about {main_keyword} in {language}"

            return seo_data
        except Exception as e:
            print(f"   ⚠️ 解析SEO数据失败: {e}")
            # 返回默认值
            return {
                'seo_title': f"{main_keyword} - {language} Guide",
                'seo_description': f"Comprehensive guide about {main_keyword} in {language}"
            }


# ============================================================
# 快速生成模式 - 100% 复制原版脚本执行逻辑
# ============================================================

def generate_blog_quick(keyword_data: Dict, language: str = "English",
                        use_rephrasy: bool = False,
                        product_detail_level: str = "中等介绍") -> Dict:
    """
    快速生成模式 - 一键完成所有步骤
    
    执行顺序（完全遵循原版脚本 process_single_row 逻辑）：
    1. 搜索主关键词 (tavily_search)
    2. 搜索次要关键词 (tavily_search)
    2.5. 提取产品信息（可选）(extract_product_info)
    3. 生成文章大纲 (generate_outline) - google/gemini-2.5-pro
    4. 撰写文章 (write_article) - google/gemini-2.5-pro
    5. 优化文章可读性 (rewrite_content) - anthropic/claude-sonnet-4
    6. [可选] Rephrasy反AI改写 (rephrasy_humanize)
       -> 格式恢复 (restore_formatting) - google/gemini-2.5-pro-preview
    7. 生成SEO元数据 (generate_seo_title_description) - anthropic/claude-sonnet-4
    """
    workflow = SEOBlogWorkflow()
    result = {
        "status": "processing",
        "steps_completed": [],
        "error": None
    }
    
    try:
        # Step 1: 搜索主关键词
        print(f"1. 搜索主关键词...")
        main_search_results = workflow.tavily_search(query=keyword_data['main_keyword'])
        time.sleep(2)
        result["steps_completed"].append("search_main")
        
        # Step 2: 搜索次要关键词
        print(f"2. 搜索次要关键词...")
        secondary_keyword = keyword_data.get('secondary_keyword', '') or keyword_data['main_keyword']
        secondary_search_results = workflow.tavily_search(query=secondary_keyword)
        time.sleep(2)
        result["steps_completed"].append("search_secondary")
        result["search_results"] = {"main": main_search_results[:3000], "secondary": secondary_search_results[:3000]}
        
        # Step 2.5: Product Context Logic (Manual Link OR Smart Selection)
        product_info = None
        product_url = keyword_data.get('product', '').strip() if keyword_data.get('product') else ''
        
        # A) Manual Product Link provided
        if product_url:
            print("2.5. Extracting product info (Manual Link)...")
            product_info = workflow.extract_product_info(product_url)
            if product_info:
                result['product_info'] = str(product_info)
                print(f"   ✅ Success (Manual): {product_info.get('title', 'Unknown')}")
            else:
                print(f"   ⚠️ Failed to extract manual link. Skipping.")
                
        # B) No Manual Link -> Try Smart Selection
        else:
            print("2.5. Attempting Smart Product Selection...")
            try:
                db = CloudDatabase()
                catalog = db.get_product_catalog()
                if catalog:
                    selected_product = workflow.select_best_product(
                        main_keyword=keyword_data['main_keyword'],
                        topic=keyword_data.get('topic', '') or keyword_data['main_keyword'],
                        catalog=catalog
                    )
                    
                    if selected_product:
                        product_info = selected_product
                        product_url = selected_product['url'] # Update for writer
                        result['product_info'] = f"Smart Selected: {product_info['title']}"
                        print(f"   🧠 Smart Selection Match: {product_info['title']}")
                    else:
                        print("   ⚠️ No relevant product found in catalog.")
                else:
                    print("   ⚠️ Catalog empty. Please sync products first.")
            except Exception as e:
                print(f"   ❌ Smart Selection Error: {e}")

        time.sleep(2)
        result["steps_completed"].append("product_extract")
        
        # Step 3: 生成文章大纲
        print("3. 生成文章大纲...")
        outline = workflow.generate_outline(
            main_keyword=keyword_data['main_keyword'],
            secondary_keyword=secondary_keyword,
            topic=keyword_data.get('topic', '') or keyword_data['main_keyword'],
            wordcounts=keyword_data.get('wordcounts', 2000) or 2000,
            specific=keyword_data.get('specific', '') or '',
            main_search_results=main_search_results,
            secondary_search_results=secondary_search_results,
            language=language,
            product_info=product_info,
            product_detail_level=product_detail_level
        )
        time.sleep(2)
        result["outline"] = outline
        result["steps_completed"].append("outline")
        
        # Step 4: 撰写文章
        print("4. 撰写文章...")
        article = workflow.write_article(
            main_keyword=keyword_data['main_keyword'],
            secondary_keyword=secondary_keyword,
            topic=keyword_data.get('topic', '') or keyword_data['main_keyword'],
            wordcounts=keyword_data.get('wordcounts', 2000) or 2000,
            specific=keyword_data.get('specific', '') or '',
            outline=outline,
            main_search_results=main_search_results,
            secondary_search_results=secondary_search_results,
            language=language,
            product_info=product_info,
            product_url=product_url,
            product_detail_level=product_detail_level
        )
        time.sleep(2)
        result["article"] = article
        result["steps_completed"].append("article")
        
        # Step 5: 优化文章可读性
        print("5. 优化文章可读性...")
        optimized_article = workflow.rewrite_content(
            content=article,
            main_keyword=keyword_data['main_keyword'],
            secondary_keyword=secondary_keyword,
            language=language,
            preserve_product_links=True
        )
        time.sleep(2)
        result["steps_completed"].append("rewrite")
        
        final_article = optimized_article
        
        # Step 6: Rephrasy 反AI改写（可选）
        if use_rephrasy:
            print("6. [启用Rephrasy流程] 开始反AI改写...")
            humanized_article = workflow.rephrasy_humanize(optimized_article)
            time.sleep(3)
            result["steps_completed"].append("rephrasy")
            
            if humanized_article.strip() != optimized_article.strip():
                # 格式恢复
                final_article = workflow.restore_formatting(
                    original_formatted_text=optimized_article,
                    humanized_plain_text=humanized_article,
                    main_keyword=keyword_data['main_keyword'],
                    secondary_keyword=secondary_keyword,
                    specific=keyword_data.get('specific', '') or '',
                    preserve_product_links=True
                )
                result["steps_completed"].append("restore_format")
            else:
                print("   ⚠️ Rephrasy未返回有效改写内容，跳过格式恢复。")
                final_article = optimized_article
            time.sleep(2)
        else:
            print("6. [禁用Rephrasy流程] 跳过反AI改写。")
        
        result["optimized_article"] = final_article
        
        # Step 7: 生成SEO元数据
        print("7. 生成SEO元数据...")
        seo_data = workflow.generate_seo_title_description(
            content=final_article,
            main_keyword=keyword_data['main_keyword'],
            language=language
        )
        result["seo_title"] = seo_data.get('seo_title', '')
        result["seo_description"] = seo_data.get('seo_description', '')
        result["steps_completed"].append("seo_meta")
        
        result["status"] = "completed"
        result["word_count"] = len(final_article.split())
        print(f"✅ 处理完成! 字数: {result['word_count']}")
        
    except Exception as e:
        print(f"❌ 处理失败: {e}")
        import traceback
        traceback.print_exc()
        result["status"] = "failed"
        result["error"] = str(e)
    
    return result


# ============================================================
# 分步生成模式
# ============================================================

def generate_outline_only(keyword_data: Dict, language: str = "English",
                          product_detail_level: str = "中等介绍") -> Dict:
    """分步生成 - 仅生成大纲"""
    workflow = SEOBlogWorkflow()
    
    try:
        # 搜索
        main_search = workflow.tavily_search(keyword_data['main_keyword'])
        time.sleep(2)
        secondary_keyword = keyword_data.get('secondary_keyword', '') or keyword_data['main_keyword']
        secondary_search = workflow.tavily_search(secondary_keyword)
        time.sleep(2)
        
        # 产品信息
        product_info = None
        product_url = keyword_data.get('product', '')
        if product_url:
            product_info = workflow.extract_product_info(product_url)
            time.sleep(2)
        
        # 生成大纲
        outline = workflow.generate_outline(
            main_keyword=keyword_data['main_keyword'],
            secondary_keyword=secondary_keyword,
            topic=keyword_data.get('topic', '') or keyword_data['main_keyword'],
            wordcounts=keyword_data.get('wordcounts', 2000) or 2000,
            specific=keyword_data.get('specific', '') or '',
            main_search_results=main_search,
            secondary_search_results=secondary_search,
            language=language,
            product_info=product_info,
            product_detail_level=product_detail_level
        )
        
        return {
            "status": "completed",
            "outline": outline,
            "search_results": {
                "main": main_search[:3000],
                "secondary": secondary_search[:3000]
            },
            "product_info": product_info
        }
    except Exception as e:
        return {"status": "failed", "error": str(e)}


def generate_article_from_outline(keyword_data: Dict, outline: str,
                                  search_results: Dict, language: str = "English",
                                  product_info: Dict = None) -> Dict:
    """分步生成 - 基于大纲写文章"""
    workflow = SEOBlogWorkflow()
    
    try:
        article = workflow.write_article(
            main_keyword=keyword_data['main_keyword'],
            secondary_keyword=keyword_data.get('secondary_keyword', '') or keyword_data['main_keyword'],
            topic=keyword_data.get('topic', '') or keyword_data['main_keyword'],
            wordcounts=keyword_data.get('wordcounts', 2000) or 2000,
            specific=keyword_data.get('specific', '') or '',
            outline=outline,
            main_search_results=search_results.get('main', ''),
            secondary_search_results=search_results.get('secondary', ''),
            language=language,
            product_info=product_info,
            product_url=keyword_data.get('product', '')
        )
        
        return {
            "status": "completed",
            "article": article,
            "word_count": len(article.split())
        }
    except Exception as e:
        return {"status": "failed", "error": str(e)}


def optimize_article(article: str, main_keyword: str, secondary_keyword: str,
                    language: str = "English", use_rephrasy: bool = False,
                    specific: str = "", preserve_product_links: bool = True) -> Dict:
    """分步生成 - 优化文章"""
    workflow = SEOBlogWorkflow()
    
    try:
        # Step 5: 优化文章可读性
        optimized = workflow.rewrite_content(
            content=article,
            main_keyword=main_keyword,
            secondary_keyword=secondary_keyword or main_keyword,
            language=language,
            preserve_product_links=preserve_product_links
        )
        time.sleep(2)
        
        final_article = optimized
        
        # Step 6: Rephrasy 反AI改写（可选）
        if use_rephrasy:
            humanized = workflow.rephrasy_humanize(optimized)
            time.sleep(3)
            
            if humanized.strip() != optimized.strip():
                final_article = workflow.restore_formatting(
                    original_formatted_text=optimized,
                    humanized_plain_text=humanized,
                    main_keyword=main_keyword,
                    secondary_keyword=secondary_keyword or main_keyword,
                    specific=specific,
                    preserve_product_links=preserve_product_links
                )
            else:
                final_article = optimized
            time.sleep(2)
        
        return {
            "status": "completed",
            "optimized_article": final_article,
            "word_count": len(final_article.split())
        }
    except Exception as e:
        return {"status": "failed", "error": str(e)}


def generate_seo_meta(content: str, main_keyword: str, language: str = "English") -> Dict:
    """分步生成 - 生成SEO元数据"""
    workflow = SEOBlogWorkflow()
    
    try:
        seo_data = workflow.generate_seo_title_description(content, main_keyword, language)
        return {
            "status": "completed",
            "seo_title": seo_data.get('seo_title', ''),
            "seo_description": seo_data.get('seo_description', '')
        }
    except Exception as e:
        return {"status": "failed", "error": str(e)}
