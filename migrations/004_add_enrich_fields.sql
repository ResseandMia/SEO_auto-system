-- Migration 004: Add enrich fields to research_data table
-- Purpose: Store enriched content data including HTML, images, videos, AI enhancements

-- Add enrich-related columns
ALTER TABLE research_data
ADD COLUMN IF NOT EXISTS enriched_html TEXT,
ADD COLUMN IF NOT EXISTS enriched_status VARCHAR(50) DEFAULT 'pending',
ADD COLUMN IF NOT EXISTS feature_image_url TEXT,
ADD COLUMN IF NOT EXISTS body_images JSONB,
ADD COLUMN IF NOT EXISTS youtube_videos JSONB,
ADD COLUMN IF NOT EXISTS ai_key_takeaways JSONB,
ADD COLUMN IF NOT EXISTS ai_faq JSONB,
ADD COLUMN IF NOT EXISTS ai_definitions JSONB,
ADD COLUMN IF NOT EXISTS content_analysis JSONB,
ADD COLUMN IF NOT EXISTS shopify_payload JSONB,
ADD COLUMN IF NOT EXISTS enriched_at TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS handle VARCHAR(255);

-- Add comment
COMMENT ON COLUMN research_data.enriched_html IS 'Final HTML content with all enrichments (images, videos, SEO elements)';
COMMENT ON COLUMN research_data.enriched_status IS 'Status of enrichment: pending, processing, completed, failed';
COMMENT ON COLUMN research_data.ai_key_takeaways IS 'AI-generated key takeaways array';
COMMENT ON COLUMN research_data.ai_faq IS 'AI-generated FAQ items array';
COMMENT ON COLUMN research_data.ai_definitions IS 'AI-generated definitions array';
COMMENT ON COLUMN research_data.content_analysis IS 'SEO/GEO content analysis results';
COMMENT ON COLUMN research_data.shopify_payload IS 'Ready-to-upload Shopify article payload';
