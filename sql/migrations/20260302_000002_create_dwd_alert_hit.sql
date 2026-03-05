-- SQLite migration: create cfg_alert_rule + dwd_alert_hit
CREATE TABLE IF NOT EXISTS cfg_alert_rule (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_name TEXT NOT NULL UNIQUE,
  platform TEXT NOT NULL DEFAULT '*',
  metric TEXT NOT NULL,
  operator TEXT NOT NULL,
  threshold REAL NOT NULL,
  window_size TEXT NOT NULL DEFAULT '30m',
  priority TEXT NOT NULL DEFAULT 'P2',
  version TEXT,
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dwd_alert_hit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,
  rule_name TEXT NOT NULL,
  rule_version TEXT,
  metric TEXT NOT NULL,
  metric_value REAL NOT NULL,
  threshold REAL NOT NULL,
  window_start TEXT NOT NULL,
  window_end TEXT NOT NULL,
  hit_status TEXT NOT NULL DEFAULT 'hit',
  source_refs_json TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
