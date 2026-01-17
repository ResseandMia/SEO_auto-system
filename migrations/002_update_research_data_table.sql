-- Migration: 更新 research_data 表结构
-- 执行位置: Supabase Dashboard -> SQL Editor
-- 日期: 2026-01-17

-- 为 research_data 表添加完整的研究结果字段
ALTER TABLE research_data 
ADD COLUMN IF NOT EXISTS search_intent TEXT,
ADD COLUMN IF NOT EXISTS topic_summary TEXT,
ADD COLUMN IF NOT EXISTS long_tail_keywords TEXT[],
ADD COLUMN IF NOT EXISTS semantic_subtopics TEXT[],
ADD COLUMN IF NOT EXISTS people_also_ask TEXT[],
ADD COLUMN IF NOT EXISTS top_competitors TEXT[],
ADD COLUMN IF NOT EXISTS content_gaps TEXT[],
ADD COLUMN IF NOT EXISTS estimated_word_count INTEGER,
ADD COLUMN IF NOT EXISTS suggested_format TEXT,
ADD COLUMN IF NOT EXISTS research_status TEXT DEFAULT 'completed';

-- 添加 Content Brief 输出字段
ALTER TABLE research_data 
ADD COLUMN IF NOT EXISTS secondary_keyword TEXT,
ADD COLUMN IF NOT EXISTS topic TEXT,
ADD COLUMN IF NOT EXISTS wordcounts INTEGER,
ADD COLUMN IF NOT EXISTS specific TEXT;

-- 添加注释
COMMENT ON COLUMN research_data.search_intent IS '搜索意图分析';
COMMENT ON COLUMN research_data.topic_summary IS '主题摘要';
COMMENT ON COLUMN research_data.long_tail_keywords IS '长尾关键词列表';
COMMENT ON COLUMN research_data.semantic_subtopics IS '语义子主题';
COMMENT ON COLUMN research_data.people_also_ask IS '用户常问问题';
COMMENT ON COLUMN research_data.top_competitors IS '竞争对手分析';
COMMENT ON COLUMN research_data.content_gaps IS '内容空白点';
COMMENT ON COLUMN research_data.estimated_word_count IS '建议字数';
COMMENT ON COLUMN research_data.suggested_format IS '建议格式';
COMMENT ON COLUMN research_data.secondary_keyword IS '次要关键词';
COMMENT ON COLUMN research_data.topic IS 'SEO博客标题';
COMMENT ON COLUMN research_data.wordcounts IS '最终确定字数';
COMMENT ON COLUMN research_data.specific IS '详细内容指导';
