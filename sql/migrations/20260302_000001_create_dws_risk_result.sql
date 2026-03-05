-- SQLite migration: create dws_risk_result
CREATE TABLE IF NOT EXISTS dws_risk_result (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,
  target_type TEXT NOT NULL,
  target_id TEXT NOT NULL,
  risk_level TEXT NOT NULL,
  risk_score REAL NOT NULL,
  need_review INTEGER NOT NULL DEFAULT 0,
  rule_score REAL NOT NULL DEFAULT 0,
  llm_score REAL NOT NULL DEFAULT 0,
  reason_json TEXT,
  taxonomy_version TEXT,
  model_version TEXT,
  analyzed_at TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, target_type, target_id)
);
