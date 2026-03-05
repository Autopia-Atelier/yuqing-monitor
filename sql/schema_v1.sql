-- 舆情监控系统 Schema v1
-- Target: PostgreSQL 14+

BEGIN;

SET TIME ZONE 'UTC';

-- 统一更新时间触发器
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 关键词维表
CREATE TABLE IF NOT EXISTS dim_keyword (
  id BIGSERIAL PRIMARY KEY,
  keyword TEXT NOT NULL,
  keyword_type TEXT NOT NULL CHECK (keyword_type IN ('brand', 'product', 'alias', 'competitor', 'risk')),
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (keyword, keyword_type)
);

CREATE TRIGGER trg_dim_keyword_updated_at
BEFORE UPDATE ON dim_keyword
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- 原始内容落盘表（ODS）
CREATE TABLE IF NOT EXISTS ods_raw_content (
  id BIGSERIAL PRIMARY KEY,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  raw_id TEXT,
  raw_payload JSONB NOT NULL,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ods_raw_content_platform_fetched_at
  ON ods_raw_content (platform, fetched_at DESC);

-- 标准化内容事实表（DWD）
CREATE TABLE IF NOT EXISTS dwd_content (
  id BIGSERIAL PRIMARY KEY,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  content_id TEXT NOT NULL,
  content_type TEXT NOT NULL,
  title TEXT,
  content_text TEXT,
  author_id TEXT,
  url TEXT,
  publish_time TIMESTAMPTZ,
  like_count BIGINT NOT NULL DEFAULT 0,
  comment_count BIGINT NOT NULL DEFAULT 0,
  collect_count BIGINT NOT NULL DEFAULT 0,
  view_count BIGINT NOT NULL DEFAULT 0,
  keyword_hit TEXT,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_dwd_content_platform_content_id UNIQUE (platform, content_id)
);

CREATE INDEX IF NOT EXISTS idx_dwd_content_publish_time
  ON dwd_content (publish_time DESC);
CREATE INDEX IF NOT EXISTS idx_dwd_content_platform_keyword_hit
  ON dwd_content (platform, keyword_hit);
CREATE INDEX IF NOT EXISTS idx_dwd_content_engagement
  ON dwd_content ((like_count + comment_count + collect_count) DESC);

CREATE TRIGGER trg_dwd_content_updated_at
BEFORE UPDATE ON dwd_content
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- 标准化评论事实表（DWD）
CREATE TABLE IF NOT EXISTS dwd_comment (
  id BIGSERIAL PRIMARY KEY,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  content_id TEXT NOT NULL,
  comment_id TEXT NOT NULL,
  parent_comment_id TEXT,
  comment_text TEXT,
  author_id TEXT,
  like_count BIGINT NOT NULL DEFAULT 0,
  publish_time TIMESTAMPTZ,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_dwd_comment_platform_comment_id UNIQUE (platform, comment_id)
);

CREATE INDEX IF NOT EXISTS idx_dwd_comment_content_id
  ON dwd_comment (content_id);
CREATE INDEX IF NOT EXISTS idx_dwd_comment_publish_time
  ON dwd_comment (publish_time DESC);

CREATE TRIGGER trg_dwd_comment_updated_at
BEFORE UPDATE ON dwd_comment
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- 情绪分析结果表
CREATE TABLE IF NOT EXISTS dws_sentiment_result (
  id BIGSERIAL PRIMARY KEY,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  target_type TEXT NOT NULL CHECK (target_type IN ('content', 'comment')),
  target_id TEXT NOT NULL,
  sentiment_label TEXT NOT NULL CHECK (sentiment_label IN ('positive', 'neutral', 'negative')),
  sentiment_score NUMERIC(6,5),
  sentiment_reason TEXT,
  model_version TEXT,
  analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_dws_sentiment_target UNIQUE (platform, target_type, target_id)
);

CREATE INDEX IF NOT EXISTS idx_dws_sentiment_label_time
  ON dws_sentiment_result (sentiment_label, analyzed_at DESC);

-- 主题分类结果表
CREATE TABLE IF NOT EXISTS dws_topic_result (
  id BIGSERIAL PRIMARY KEY,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  target_type TEXT NOT NULL CHECK (target_type IN ('content', 'comment')),
  target_id TEXT NOT NULL,
  topic_label TEXT NOT NULL,
  confidence NUMERIC(6,5),
  analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_dws_topic_target UNIQUE (platform, target_type, target_id)
);

CREATE INDEX IF NOT EXISTS idx_dws_topic_label_time
  ON dws_topic_result (topic_label, analyzed_at DESC);

-- 30 分钟脉冲聚合指标（ADS）
CREATE TABLE IF NOT EXISTS ads_pulse_30m (
  id BIGSERIAL PRIMARY KEY,
  window_start TIMESTAMPTZ NOT NULL,
  window_end TIMESTAMPTZ NOT NULL,
  platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu', 'zhihu')),
  keyword TEXT NOT NULL,
  mention_count BIGINT NOT NULL DEFAULT 0,
  negative_count BIGINT NOT NULL DEFAULT 0,
  negative_ratio NUMERIC(8,5) NOT NULL DEFAULT 0,
  engagement_sum BIGINT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_ads_pulse_30m UNIQUE (window_start, platform, keyword),
  CONSTRAINT chk_ads_pulse_30m_window CHECK (window_end > window_start),
  CONSTRAINT chk_ads_pulse_30m_negative_ratio CHECK (negative_ratio >= 0 AND negative_ratio <= 1)
);

CREATE INDEX IF NOT EXISTS idx_ads_pulse_30m_window
  ON ads_pulse_30m (window_start DESC, platform);

CREATE TRIGGER trg_ads_pulse_30m_updated_at
BEFORE UPDATE ON ads_pulse_30m
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- 日报产出表
CREATE TABLE IF NOT EXISTS ads_daily_report (
  id BIGSERIAL PRIMARY KEY,
  report_date DATE NOT NULL,
  report_markdown TEXT NOT NULL,
  report_json JSONB,
  generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_ads_daily_report_date UNIQUE (report_date)
);

-- 告警规则配置（预留）
CREATE TABLE IF NOT EXISTS cfg_alert_rule (
  id BIGSERIAL PRIMARY KEY,
  rule_name TEXT NOT NULL UNIQUE,
  metric TEXT NOT NULL,
  operator TEXT NOT NULL CHECK (operator IN ('>', '>=', '<', '<=', '=', '!=')),
  threshold NUMERIC(18,6) NOT NULL,
  window_size TEXT NOT NULL CHECK (window_size IN ('30m', '2h', '24h')),
  channel TEXT,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_cfg_alert_rule_updated_at
BEFORE UPDATE ON cfg_alert_rule
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- 告警命中记录（预留）
CREATE TABLE IF NOT EXISTS dwd_alert_hit (
  id BIGSERIAL PRIMARY KEY,
  rule_id BIGINT NOT NULL REFERENCES cfg_alert_rule(id) ON DELETE CASCADE,
  hit_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  metric_value NUMERIC(18,6) NOT NULL,
  window_start TIMESTAMPTZ NOT NULL,
  window_end TIMESTAMPTZ NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'ignored', 'failed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT chk_dwd_alert_hit_window CHECK (window_end > window_start)
);

CREATE INDEX IF NOT EXISTS idx_dwd_alert_hit_rule_hit_time
  ON dwd_alert_hit (rule_id, hit_time DESC);

COMMIT;
