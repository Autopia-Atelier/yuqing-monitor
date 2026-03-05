-- 30m pulse dashboard query (SQLite)
WITH content_base AS (
  SELECT
    platform,
    COALESCE(keyword_hit, '') AS keyword,
    fetched_at,
    content_id,
    (COALESCE(like_count,0) + COALESCE(comment_count,0) + COALESCE(collect_count,0)) AS engagement
  FROM dwd_content
),
risk_base AS (
  SELECT platform, target_id, COALESCE(risk_level, 'L0') AS risk_level
  FROM dws_risk_result
  WHERE target_type = 'content'
)
SELECT
  strftime('%Y-%m-%d %H:', c.fetched_at) ||
  CASE WHEN CAST(strftime('%M', c.fetched_at) AS INTEGER) < 30 THEN '00:00' ELSE '30:00' END AS window_start,
  c.platform,
  c.keyword,
  COUNT(*) AS mention_count,
  SUM(CASE WHEN r.risk_level IN ('L2','L3') THEN 1 ELSE 0 END) AS negative_count,
  CASE WHEN COUNT(*) = 0 THEN 0.0 ELSE (1.0 * SUM(CASE WHEN r.risk_level IN ('L2','L3') THEN 1 ELSE 0 END) / COUNT(*)) END AS negative_ratio,
  SUM(c.engagement) AS engagement_sum
FROM content_base c
LEFT JOIN risk_base r
  ON r.platform = c.platform
 AND r.target_id = c.content_id
GROUP BY window_start, c.platform, c.keyword
ORDER BY window_start DESC, c.platform;
