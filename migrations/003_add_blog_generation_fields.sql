-- Migration: 添加博客生成相关字段到 research_data 表
-- 执行位置: Supabase Dashboard -> SQL Editor
-- 日期: 2026-01-17

-- 为 research_data 表添加博客生成字段
ALTER TABLE research_data 
ADD COLUMN IF NOT EXISTS outline TEXT,
ADD COLUMN IF NOT EXISTS article TEXT,
ADD COLUMN IF NOT EXISTS optimized_article TEXT,
ADD COLUMN IF NOT EXISTS seo_title TEXT,
ADD COLUMN IF NOT EXISTS seo_description TEXT,
ADD COLUMN IF NOT EXISTS generation_status TEXT DEFAULT 'pending';

-- 添加注释
COMMENT ON COLUMN research_data.outline IS '文章大纲';
COMMENT ON COLUMN research_data.article IS '原始文章';
COMMENT ON COLUMN research_data.optimized_article IS '优化后文章';
COMMENT ON COLUMN research_data.seo_title IS 'SEO标题';
COMMENT ON COLUMN research_data.seo_description IS 'SEO描述';
COMMENT ON COLUMN research_data.generation_status IS '生成状态: pending/outline_generated/article_written/optimized/completed';
