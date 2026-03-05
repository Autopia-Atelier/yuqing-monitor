from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_ROOT = ROOT_DIR / "data" / "projects"
HTML_FILE = ROOT_DIR / "网页.html"

app = FastAPI(title="舆情监控本地看板 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _platform_cn(name: str) -> str:
    mapping = {
        "xiaohongshu": "小红书",
        "zhihu": "知乎",
        "douyin": "抖音",
        "weibo": "微博",
    }
    return mapping.get((name or "").lower(), name or "-")


def _project_dir(project: str) -> Path:
    return DATA_ROOT / project


def _db_path(project: str) -> Path:
    return _project_dir(project) / "_meta" / "warehouse.sqlite"


def _latest_name_under(path: Path, pattern: str) -> str:
    if not path.exists():
        return "-"
    files = [p for p in path.rglob(pattern) if p.is_file()]
    if not files:
        return "-"
    return max(files, key=lambda p: p.stat().st_mtime).name


def _load_reason_json(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return {}


def _risk_level_by_index(index: float) -> str:
    if index >= 85:
        return "Critical Risk 极高风险"
    if index >= 70:
        return "High Risk 高风险"
    if index >= 50:
        return "Medium Risk 中风险"
    return "Low Risk 低风险"


def _open_db(project: str) -> sqlite3.Connection:
    db = _db_path(project)
    if not db.exists():
        raise HTTPException(status_code=404, detail=f"warehouse not found: {db}")
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/")
def dashboard_home() -> FileResponse:
    if not HTML_FILE.exists():
        raise HTTPException(status_code=404, detail="网页.html not found")
    return FileResponse(HTML_FILE)


@app.get("/api/v1/dashboard/overview")
def dashboard_overview(
    project: str = Query("evomap"),
    platform: str = Query("xiaohongshu"),
) -> dict[str, Any]:
    project = project.strip().lower()
    platform = platform.strip().lower()

    with _open_db(project) as conn:
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) AS c FROM dwd_content WHERE platform = ?", (platform,))
        mention_count = int(cur.fetchone()["c"] or 0)

        cur.execute(
            """
            SELECT risk_score, reason_json
            FROM dws_risk_result
            WHERE platform = ? AND target_type = 'content'
            """,
            (platform,),
        )
        rows = cur.fetchall()

    scores: list[float] = []
    sentiment_counter = {"positive": 0, "neutral": 0, "negative": 0}
    rhetoric_count = 0

    for row in rows:
        score = float(row["risk_score"] or 0)
        scores.append(score)
        reason = _load_reason_json(row["reason_json"])
        senti = str(reason.get("sentiment_label") or "").lower()
        if senti in sentiment_counter:
            sentiment_counter[senti] += 1

        trigger_hits = reason.get("trigger_hits") or []
        if isinstance(trigger_hits, list):
            rhetoric_count += len(trigger_hits)

    avg_risk = sum(scores) / len(scores) if scores else 0.0
    risk_index = round(max(0.0, min(100.0, avg_risk)), 1)

    negative_count = 0
    if rows:
        negative_count = sentiment_counter["negative"]
    else:
        negative_count = int(mention_count * 0.12)

    complaint_rate = (negative_count / mention_count * 100.0) if mention_count else 0.0

    total_sent = sum(sentiment_counter.values())
    if total_sent:
        positive_pct = sentiment_counter["positive"] * 100.0 / total_sent
        neutral_pct = sentiment_counter["neutral"] * 100.0 / total_sent
        negative_pct = sentiment_counter["negative"] * 100.0 / total_sent
    else:
        positive_pct, neutral_pct, negative_pct = (62.5, 25.0, 12.5)

    project_dir = _project_dir(project)
    latest_raw_file = _latest_name_under(project_dir / "raw" / platform, "*.jsonl")
    latest_report_file = _latest_name_under(project_dir / "review" / platform, "*.md")

    return {
        "risk_index": risk_index,
        "risk_level": _risk_level_by_index(risk_index),
        "mention_count": mention_count,
        "negative_count": negative_count,
        "rhetoric_count": rhetoric_count,
        "complaint_rate": round(complaint_rate, 1),
        "sentiment": {
            "positive": round(positive_pct, 1),
            "neutral": round(neutral_pct, 1),
            "negative": round(negative_pct, 1),
        },
        "source_state": "Local",
        "latest_raw_file": latest_raw_file,
        "latest_report_file": latest_report_file,
    }


@app.get("/api/v1/dashboard/top-risk")
def dashboard_top_risk(
    project: str = Query("evomap"),
    platform: str = Query("xiaohongshu"),
    limit: int = Query(10, ge=1, le=100),
) -> list[dict[str, Any]]:
    project = project.strip().lower()
    platform = platform.strip().lower()

    with _open_db(project) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
              c.title,
              c.content_text,
              c.like_count,
              c.comment_count,
              c.collect_count,
              r.risk_score,
              r.risk_level,
              r.reason_json
            FROM dws_risk_result r
            JOIN dwd_content c
              ON c.platform = r.platform
             AND c.content_id = r.target_id
            WHERE r.platform = ? AND r.target_type = 'content'
            ORDER BY r.risk_score DESC, c.fetched_at DESC
            LIMIT ?
            """,
            (platform, limit),
        )
        rows = cur.fetchall()

    result: list[dict[str, Any]] = []
    for row in rows:
        reason = _load_reason_json(row["reason_json"])
        topic_hits = reason.get("topic_hits") if isinstance(reason.get("topic_hits"), dict) else {}
        trigger_hits = reason.get("trigger_hits") if isinstance(reason.get("trigger_hits"), list) else []

        tags = []
        tags.extend([str(t) for t in trigger_hits if t])
        tags.extend([str(k) for k, v in topic_hits.items() if v])
        if not tags:
            tags.append(str(row["risk_level"] or "risk"))

        text = str(row["title"] or "").strip() or str(row["content_text"] or "").strip() or "-"
        engagement = int(row["like_count"] or 0) + int(row["comment_count"] or 0) + int(row["collect_count"] or 0)
        sentiment_score = max(0.0, min(1.0, float(row["risk_score"] or 0) / 100.0))

        result.append(
            {
                "text": text,
                "tags": tags[:4],
                "engagement": engagement,
                "platform": _platform_cn(platform),
                "sentiment_score": round(sentiment_score, 4),
            }
        )

    return result


@app.get("/api/v1/dashboard/cost-summary")
def dashboard_cost_summary(
    project: str = Query("evomap"),
) -> dict[str, Any]:
    project = project.strip().lower()
    costs_path = _project_dir(project) / "_meta" / "costs.jsonl"

    if not costs_path.exists():
        return {
            "input_calls": 0,
            "cache_hits": 0,
            "billable_calls": 0,
            "cost_total": 0.0,
            "by_platform": {},
            "source": "missing",
        }

    total_input = 0
    total_cache = 0
    total_billable = 0
    total_cost = 0.0
    by_platform: dict[str, dict[str, Any]] = {}

    with costs_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            platform = str(row.get("platform") or "unknown")
            input_calls = int(row.get("input_calls") or 0)
            cache_hits = int(row.get("cache_hits") or 0)
            billable_calls = int(row.get("billable_calls") or 0)
            cost_total = float(row.get("cost_total") or 0.0)

            total_input += input_calls
            total_cache += cache_hits
            total_billable += billable_calls
            total_cost += cost_total

            if platform not in by_platform:
                by_platform[platform] = {
                    "input_calls": 0,
                    "cache_hits": 0,
                    "billable_calls": 0,
                    "cost_total": 0.0,
                }
            by_platform[platform]["input_calls"] += input_calls
            by_platform[platform]["cache_hits"] += cache_hits
            by_platform[platform]["billable_calls"] += billable_calls
            by_platform[platform]["cost_total"] += cost_total

    return {
        "input_calls": total_input,
        "cache_hits": total_cache,
        "billable_calls": total_billable,
        "cost_total": round(total_cost, 6),
        "by_platform": by_platform,
        "source": costs_path.name,
    }


@app.get("/api/v1/dashboard/evidence-list")
def dashboard_evidence_list(
    project: str = Query("evomap"),
    platform: str = Query("xiaohongshu"),
    limit: int = Query(20, ge=1, le=100),
) -> list[dict[str, Any]]:
    project = project.strip().lower()
    platform = platform.strip().lower()

    with _open_db(project) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
              c.content_id,
              c.title,
              c.content_text,
              c.url,
              c.author_id,
              c.publish_time,
              c.like_count,
              c.comment_count,
              c.collect_count,
              r.analyzed_at,
              r.risk_score
            FROM dws_risk_result r
            JOIN dwd_content c
              ON c.platform = r.platform
             AND c.content_id = r.target_id
            WHERE r.platform = ? AND r.target_type = 'content'
            ORDER BY r.risk_score DESC, r.analyzed_at DESC
            LIMIT ?
            """,
            (platform, limit),
        )
        rows = cur.fetchall()

    out: list[dict[str, Any]] = []
    for row in rows:
        excerpt = str(row["content_text"] or row["title"] or "").strip()
        if len(excerpt) > 140:
            excerpt = excerpt[:140] + "..."
        out.append(
            {
                "trace_id": f"{platform}:{row['content_id']}:{row['analyzed_at']}",
                "url": row["url"] or "",
                "author": row["author_id"] or "",
                "publish_time": row["publish_time"] or "",
                "content_excerpt": excerpt,
                "engagement": int(row["like_count"] or 0)
                + int(row["comment_count"] or 0)
                + int(row["collect_count"] or 0),
            }
        )
    return out


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("ui.app:app", host="127.0.0.1", port=8080, reload=True)
