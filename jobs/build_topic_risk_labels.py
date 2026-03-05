#!/usr/bin/env python3
import argparse
import json
import math
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import DeepSeekClient, load_deepseek_config
from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build topic/risk labels from dwd_content with rule+LLM fusion.")
    p.add_argument("--project", required=True, help="Project name, e.g. evomap")
    p.add_argument("--platform", default="xiaohongshu", help="Platform name")
    p.add_argument("--db-path", default="", help="Optional sqlite db path override")
    p.add_argument("--taxonomy-path", default="config/risk_taxonomy.yaml", help="Taxonomy config path")
    p.add_argument("--run-id", default="", help="Optional run_id override")
    p.add_argument("--limit", type=int, default=200, help="Max content rows to score")
    p.add_argument("--use-deepseek", action="store_true", help="Use DeepSeek for semantic complement")
    p.add_argument(
        "--require-deepseek",
        action="store_true",
        help="Fail when DeepSeek is unavailable (only meaningful when --use-deepseek)",
    )
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_taxonomy(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8").strip()
    # This file uses JSON-compatible YAML to stay dependency-free.
    return json.loads(text)


def _normalize_text(title: str, content: str) -> str:
    return (f"{title}\n{content}" if title else content).strip().lower()


def _clip(val: float, min_v: float, max_v: float) -> float:
    return max(min_v, min(max_v, val))


def _risk_level(score: float, thresholds: Dict[str, Any]) -> str:
    l1 = float(thresholds.get("L1", 35))
    l2 = float(thresholds.get("L2", 60))
    l3 = float(thresholds.get("L3", 85))
    if score >= l3:
        return "L3"
    if score >= l2:
        return "L2"
    if score >= l1:
        return "L1"
    return "L0"


def _need_review(score: float, band: Dict[str, Any]) -> bool:
    lo = float(band.get("min", 50))
    hi = float(band.get("max", 70))
    return lo <= score <= hi


@dataclass
class ContentRow:
    platform: str
    content_id: str
    title: str
    content_text: str
    keyword_hit: str
    like_count: int
    comment_count: int
    collect_count: int
    view_count: int


def _fetch_rows(conn: sqlite3.Connection, platform: str, limit: int) -> List[ContentRow]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT platform, content_id, IFNULL(title,''), IFNULL(content_text,''), IFNULL(keyword_hit,''),
               IFNULL(like_count,0), IFNULL(comment_count,0), IFNULL(collect_count,0), IFNULL(view_count,0)
        FROM dwd_content
        WHERE platform = ?
        ORDER BY IFNULL(fetched_at, '') DESC
        LIMIT ?
        """,
        (platform, limit),
    )
    out: List[ContentRow] = []
    for row in cur.fetchall():
        out.append(
            ContentRow(
                platform=str(row[0] or ""),
                content_id=str(row[1] or ""),
                title=str(row[2] or ""),
                content_text=str(row[3] or ""),
                keyword_hit=str(row[4] or ""),
                like_count=int(row[5] or 0),
                comment_count=int(row[6] or 0),
                collect_count=int(row[7] or 0),
                view_count=int(row[8] or 0),
            )
        )
    return out


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dws_topic_result (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform TEXT NOT NULL,
          target_type TEXT NOT NULL,
          target_id TEXT NOT NULL,
          topic_label TEXT NOT NULL,
          confidence REAL,
          analyzed_at TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now')),
          UNIQUE(platform, target_type, target_id)
        );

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
        """
    )


def _upsert_topic(conn: sqlite3.Connection, rows: Iterable[Dict[str, Any]]) -> int:
    sql = """
    INSERT INTO dws_topic_result (platform, target_type, target_id, topic_label, confidence, analyzed_at)
    VALUES (?, 'content', ?, ?, ?, ?)
    ON CONFLICT(platform, target_type, target_id) DO UPDATE SET
      topic_label=excluded.topic_label,
      confidence=excluded.confidence,
      analyzed_at=excluded.analyzed_at
    """
    cur = conn.cursor()
    count = 0
    for r in rows:
        cur.execute(sql, (r["platform"], r["target_id"], r["topic_label"], r["confidence"], r["analyzed_at"]))
        count += 1
    conn.commit()
    return count


def _upsert_risk(conn: sqlite3.Connection, rows: Iterable[Dict[str, Any]]) -> int:
    sql = """
    INSERT INTO dws_risk_result (
      platform, target_type, target_id, risk_level, risk_score, need_review,
      rule_score, llm_score, reason_json, taxonomy_version, model_version, analyzed_at
    ) VALUES (?, 'content', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(platform, target_type, target_id) DO UPDATE SET
      risk_level=excluded.risk_level,
      risk_score=excluded.risk_score,
      need_review=excluded.need_review,
      rule_score=excluded.rule_score,
      llm_score=excluded.llm_score,
      reason_json=excluded.reason_json,
      taxonomy_version=excluded.taxonomy_version,
      model_version=excluded.model_version,
      analyzed_at=excluded.analyzed_at
    """
    cur = conn.cursor()
    count = 0
    for r in rows:
        cur.execute(
            sql,
            (
                r["platform"],
                r["target_id"],
                r["risk_level"],
                r["risk_score"],
                1 if r["need_review"] else 0,
                r["rule_score"],
                r["llm_score"],
                json.dumps(r["reason"], ensure_ascii=False),
                r["taxonomy_version"],
                r["model_version"],
                r["analyzed_at"],
            ),
        )
        count += 1
    conn.commit()
    return count


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")
    taxonomy_path = (ROOT_DIR / args.taxonomy_path).resolve()
    taxonomy = _load_taxonomy(taxonomy_path)

    llm_client: Optional[DeepSeekClient] = None
    model_version = "rules-only"
    if args.use_deepseek:
        try:
            cfg = load_deepseek_config()
            llm_client = DeepSeekClient(cfg)
            model_version = cfg.model
        except Exception:
            if args.require_deepseek:
                raise
            llm_client = None
            model_version = "rules-only(fallback)"

    conn = sqlite3.connect(str(db_path))
    _ensure_tables(conn)
    rows = _fetch_rows(conn, platform=args.platform.strip().lower(), limit=args.limit)

    topic_priority: List[str] = taxonomy.get("topic_priority", [])
    topic_keywords: Dict[str, List[str]] = taxonomy.get("topic_keywords", {})
    weights = taxonomy.get("weights", {})
    topic_weights = weights.get("topic", {})
    sentiment_weights = weights.get("sentiment", {})
    spread_cfg = weights.get("spread", {})
    trigger_cfg = weights.get("trigger_bonus", {})
    llm_cfg = weights.get("llm", {})
    thresholds = taxonomy.get("risk_level_thresholds", {})
    review_band = taxonomy.get("need_review_band", {})
    taxonomy_version = str(taxonomy.get("version", "v1"))

    topic_results: List[Dict[str, Any]] = []
    risk_results: List[Dict[str, Any]] = []
    evidence_rows: List[Dict[str, Any]] = []

    for r in rows:
        text = _normalize_text(r.title, r.content_text)
        hit_map: Dict[str, List[str]] = {}
        for topic, kws in topic_keywords.items():
            hits = [kw for kw in kws if kw and kw.lower() in text]
            if hits:
                hit_map[topic] = hits

        topic_label = "other"
        for topic in topic_priority:
            if topic in hit_map:
                topic_label = topic
                break
        topic_conf = 1.0 if topic_label != "other" else 0.2

        rule_topic_score = float(topic_weights.get(topic_label, topic_weights.get("other", 3)))
        engagement = max(0, r.like_count) + max(0, r.comment_count) + max(0, r.collect_count)
        divisor = max(1, int(spread_cfg.get("engagement_divisor", 20)))
        spread_points = _clip(math.log1p(engagement) * (10.0 / math.log1p(divisor)), 0.0, float(spread_cfg.get("max_points", 25)))

        sentiment_label = "neutral"
        llm_score = 0.0
        llm_reason = ""
        llm_confidence = 0.0
        if llm_client is not None:
            llm_resp = llm_client.classify_rhetoric((r.title + "\n" + r.content_text).strip()[:3500]) or {}
            sentiment_label = str(llm_resp.get("label") or "neutral").strip().lower()
            llm_confidence = float(llm_resp.get("score") or 0.0)
            llm_reason = str(llm_resp.get("reason") or "")
            sentiment_boost = float(llm_cfg.get(f"{sentiment_label}_boost", llm_cfg.get("neutral_boost", 0.35)))
            llm_score = _clip(llm_confidence * sentiment_boost * 100.0, 0.0, 30.0)

        sentiment_points = float(sentiment_weights.get(sentiment_label, sentiment_weights.get("neutral", 8)))

        trigger_bonus = 0.0
        trigger_hits = [kw for kw in trigger_cfg.get("critical_terms", []) if kw and kw.lower() in text]
        if trigger_hits:
            trigger_bonus = float(trigger_cfg.get("bonus_points", 20))

        rule_score = _clip(rule_topic_score + sentiment_points + spread_points + trigger_bonus, 0.0, 100.0)
        llm_ratio = float(llm_cfg.get("weight_ratio", 0.4)) if llm_client is not None else 0.0
        final_score = _clip(rule_score * (1.0 - llm_ratio) + llm_score * llm_ratio, 0.0, 100.0)
        risk_level = _risk_level(final_score, thresholds)
        need_review = _need_review(final_score, review_band)

        analyzed_at = _now_iso()
        topic_results.append(
            {
                "platform": r.platform,
                "target_id": r.content_id,
                "topic_label": topic_label,
                "confidence": topic_conf,
                "analyzed_at": analyzed_at,
            }
        )

        reason = {
            "topic_hits": hit_map,
            "trigger_hits": trigger_hits,
            "sentiment_label": sentiment_label,
            "llm_reason": llm_reason,
            "engagement": engagement,
            "rule_components": {
                "topic": rule_topic_score,
                "sentiment": sentiment_points,
                "spread": round(spread_points, 4),
                "trigger_bonus": trigger_bonus,
            },
        }
        risk_results.append(
            {
                "platform": r.platform,
                "target_id": r.content_id,
                "risk_level": risk_level,
                "risk_score": round(final_score, 4),
                "need_review": need_review,
                "rule_score": round(rule_score, 4),
                "llm_score": round(llm_score, 4),
                "reason": reason,
                "taxonomy_version": taxonomy_version,
                "model_version": model_version,
                "analyzed_at": analyzed_at,
            }
        )
        evidence_rows.append(
            {
                "content_id": r.content_id,
                "title": r.title,
                "topic_label": topic_label,
                "risk_level": risk_level,
                "risk_score": round(final_score, 4),
                "need_review": need_review,
                "rule_score": round(rule_score, 4),
                "llm_score": round(llm_score, 4),
                "reason": reason,
            }
        )

    topic_count = _upsert_topic(conn, topic_results)
    risk_count = _upsert_risk(conn, risk_results)
    conn.close()

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "db_path": str(db_path),
        "taxonomy_version": taxonomy_version,
        "model_version": model_version,
        "input_count": len(rows),
        "topic_upserted": topic_count,
        "risk_upserted": risk_count,
        "risk_level_distribution": dict(Counter(r["risk_level"] for r in risk_results)),
        "need_review_count": sum(1 for r in risk_results if r["need_review"]),
        "generated_at": _now_iso(),
    }

    summary_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="topic_risk",
        stage="review",
        run_id=run_id,
        ext="json",
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    evidence_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="topic_risk_evidence",
        stage="normalized",
        run_id=run_id,
        ext="jsonl",
    )
    write_jsonl(evidence_path, evidence_rows)

    top20 = sorted(evidence_rows, key=lambda x: float(x.get("risk_score", 0)), reverse=True)[:20]
    report_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="topic_risk_validation",
        stage="review",
        run_id=run_id,
        ext="md",
    )
    lines = [
        f"# 主题与风险标签报告（{run_id})",
        "",
        f"- project: `{args.project}`",
        f"- platform: `{args.platform}`",
        f"- taxonomy_version: `{taxonomy_version}`",
        f"- model_version: `{model_version}`",
        f"- input_count: {len(rows)}",
        f"- topic_upserted: {topic_count}",
        f"- risk_upserted: {risk_count}",
        f"- need_review_count: {summary['need_review_count']}",
        "",
        "## 风险分布",
    ]
    for k, v in sorted(summary["risk_level_distribution"].items()):
        lines.append(f"- {k}: {v}")
    lines.extend(["", "## Top 20 高风险样本（人工复核）"])
    for i, item in enumerate(top20, start=1):
        lines.append(
            f"{i}. `{item['content_id']}` | level={item['risk_level']} | "
            f"score={item['risk_score']} | topic={item['topic_label']} | "
            f"need_review={item['need_review']}"
        )
        title = item.get("title", "").strip() or "(empty)"
        lines.append(f"   - title: {title[:120]}")
        reason = item.get("reason", {})
        trigger_hits = reason.get("trigger_hits", [])
        if trigger_hits:
            lines.append(f"   - trigger_hits: {', '.join(trigger_hits)}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_topic_risk_labels",
            "status": "success",
            "platform": args.platform,
            "taxonomy_version": taxonomy_version,
            "model_version": model_version,
            "topic_upserted": topic_count,
            "risk_upserted": risk_count,
            "artifacts": {
                "summary_json": str(summary_path),
                "evidence_jsonl": str(evidence_path),
                "validation_report_md": str(report_path),
            },
        },
    )

    print(
        f"run_id={run_id} topic_upserted={topic_count} risk_upserted={risk_count} "
        f"summary={summary_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

