-- Top risk content for dashboard drill-down (SQLite)
SELECT
  c.platform,
  c.content_id,
  c.title,
  c.url,
  c.author_id,
  c.publish_time,
  c.keyword_hit,
  r.risk_level,
  r.risk_score,
  r.need_review,
  c.like_count,
  c.comment_count,
  c.collect_count,
  c.view_count,
  r.analyzed_at
FROM dws_risk_result r
JOIN dwd_content c
  ON c.platform = r.platform
 AND c.content_id = r.target_id
WHERE r.target_type = 'content'
ORDER BY r.risk_score DESC, c.publish_time DESC
LIMIT 200;
