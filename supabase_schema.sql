-- 1. Keywords table (core entity)
CREATE TABLE keywords (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword TEXT NOT NULL UNIQUE,
    status TEXT DEFAULT 'seed',  -- seed, researched, ready, published
    source TEXT DEFAULT 'manual',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Research data (linked to keywords)
CREATE TABLE research_data (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword TEXT REFERENCES keywords(keyword) ON DELETE CASCADE,
    search_results JSONB,        -- Tavily raw results
    ai_analysis JSONB,           -- OpenRouter analysis output
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Content briefs (linked to keywords)
CREATE TABLE content_briefs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword TEXT REFERENCES keywords(keyword) ON DELETE CASCADE,
    brief_content TEXT,          -- Markdown content brief
    metadata JSONB,              -- Title, meta description, etc.
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Blog results (final output)
CREATE TABLE blog_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword TEXT REFERENCES keywords(keyword) ON DELETE CASCADE,
    enriched_content TEXT,       -- Final HTML
    youtube_videos JSONB,        -- Video data array
    shopify_url TEXT,            -- Published URL
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. API settings (optional cloud storage for keys or preferences)
CREATE TABLE api_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    setting_key TEXT UNIQUE NOT NULL,
    setting_value TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_keywords_status ON keywords(status);
CREATE INDEX idx_research_keyword ON research_data(keyword);
CREATE INDEX idx_briefs_keyword ON content_briefs(keyword);
CREATE INDEX idx_results_keyword ON blog_results(keyword);
