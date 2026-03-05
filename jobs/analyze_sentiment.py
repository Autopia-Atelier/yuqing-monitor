#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.storage import build_output_path, write_jsonl
from collector.deepseek_client import DeepSeekClient, load_deepseek_config


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Sentiment analysis with DeepSeek and keyword fallback")
    p.add_argument("--input-jsonl", required=True, help="Input JSONL path from raw collector")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/processed", help="Output directory for analyzed JSONL")
    p.add_argument("--use-deepseek", action="store_true", help="Use DeepSeek API if available")
    p.add_argument("--max-records", type=int, default=0, help="Limit records from input JSONL, 0 means all")
    return p.parse_args()


def _heuristic(text: str) -> Tuple[str, float, List[str]]:
    negatives = ["垃圾", "糟糕", "不好", "失败", "卡住", "崩溃", "宕机", "卡顿", "不推荐", "不行", "坑", "被骗", "抄袭", "违法", "危险", "没用", "落后", "过时", "低效", "负面", "吐槽", "槽点", "失望", "担忧", "质疑", "不稳定", "延迟", "封禁", "退款无门"]
    positives = ["很好", "不错", "推荐", "牛", "封神", "成功", "稳定", "高效", "喜欢", "赞", "惊艳", "领先"]
    t = text.lower()
    hits: List[str] = []
    score = 0.5
    for w in negatives:
        if w in text:
            hits.append(w)
            score -= 0.2
    for w in positives:
        if w in text:
            hits.append(w)
            score += 0.2
    if score <= 0.3:
        return "negative", max(0.0, min(1.0, 1 - score)), hits
    if score >= 0.7:
        return "positive", max(0.0, min(1.0, score)), hits
    return "neutral", max(0.0, min(1.0, score)), hits


def _extract_xhs_notes(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    platform = record.get("platform")
    endpoint = record.get("endpoint")
    response = record.get("response", {})
    if platform != "xiaohongshu":
        return out
    if endpoint != "/api/v1/xiaohongshu/app_v2/search_notes":
        return out
    if not response.get("ok"):
        return out
    data = response.get("data", {})
    items = (
        data.get("data", {})
        .get("data", {})
        .get("items", [])
    )
    for it in items:
        if it.get("model_type") != "note":
            continue
        note = it.get("note", {})
        text = (note.get("title") or "") + "\n" + (note.get("desc") or "")
        if not text.strip():
            continue
        out.append(
            {
                "id": note.get("id"),
                "platform": platform,
                "endpoint": endpoint,
                "keyword": record.get("keyword"),
                "title": note.get("title"),
                "desc": note.get("desc"),
                "timestamp": note.get("timestamp"),
                "author": note.get("user", {}).get("nickname"),
                "liked_count": note.get("liked_count"),
                "comments_count": note.get("comments_count"),
                "shared_count": note.get("shared_count"),
                "collected_count": note.get("collected_count"),
                "text": text.strip(),
            }
        )
    return out


def main() -> int:
    args = parse_args()
    in_path = Path(args.input_jsonl)
    out_path = build_output_path(Path(args.output_dir), project=args.project)
    client: Optional[DeepSeekClient] = None
    if args.use_deepseek:
        try:
            cfg = load_deepseek_config()
            client = DeepSeekClient(cfg)
        except Exception:
            client = None
    analyzed: List[Dict[str, Any]] = []
    count = 0
    with in_path.open("r", encoding="utf-8") as f:
        for line in f:
            if args.max_records and count >= args.max_records:
                break
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            notes = _extract_xhs_notes(rec)
            for n in notes:
                text = n["text"]
                method = "heuristic"
                label, score, hits = _heuristic(text)
                if client:
                    r = client.classify_sentiment(text)
                    if isinstance(r, dict) and r.get("label") in {"positive", "neutral", "negative"}:
                        label = r.get("label")
                        score = float(r.get("score") or 0.5)
                        method = "deepseek"
                analyzed.append(
                    {
                        "id": n["id"],
                        "platform": n["platform"],
                        "keyword": n["keyword"],
                        "title": n["title"],
                        "desc": n["desc"],
                        "timestamp": n["timestamp"],
                        "author": n["author"],
                        "liked_count": n["liked_count"],
                        "comments_count": n["comments_count"],
                        "shared_count": n["shared_count"],
                        "collected_count": n["collected_count"],
                        "sentiment_label": label,
                        "sentiment_score": score,
                        "sentiment_method": method,
                        "matched_keywords": hits,
                    }
                )
            count += 1
    write_jsonl(out_path, analyzed)
    print("input={} records={} output={}".format(in_path, len(analyzed), out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
