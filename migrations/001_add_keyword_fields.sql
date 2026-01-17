-- Migration: 添加关键词扩展字段
-- 执行位置: Supabase Dashboard -> SQL Editor
-- 日期: 2026-01-17

-- 为 keywords 表添加新字段
ALTER TABLE keywords 
ADD COLUMN IF NOT EXISTS secondary_keyword TEXT,
ADD COLUMN IF NOT EXISTS topic TEXT,
ADD COLUMN IF NOT EXISTS wordcounts INTEGER,
ADD COLUMN IF NOT EXISTS specific TEXT,
ADD COLUMN IF NOT EXISTS product TEXT;

-- 添加注释（可选，但有助于文档化）
COMMENT ON COLUMN keywords.secondary_keyword IS '次要关键词';
COMMENT ON COLUMN keywords.topic IS '主题分类';
COMMENT ON COLUMN keywords.wordcounts IS '建议字数';
COMMENT ON COLUMN keywords.specific IS '特定要求或说明';
COMMENT ON COLUMN keywords.product IS '相关产品链接';
