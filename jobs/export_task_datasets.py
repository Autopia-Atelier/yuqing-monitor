#!/usr/bin/env python3
import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import DeepSeekClient, load_deepseek_config
from collector.path_manager import resolve_legacy_output_base
from collector.storage import write_jsonl

NEGATIVE_TAGS = {
    "产品故障": ["崩溃", "宕机", "卡住", "卡顿", "报错", "异常", "闪退", "延迟", "故障", "bug"],
    "服务投诉": ["客服", "退款", "售后", "不回复", "踢皮球", "封号", "误封"],
    "信任风险": ["欺诈", "诈骗", "被骗", "勒索", "盗号", "违法", "侵权", "抄袭"],
    "体验负评": ["垃圾", "糟糕", "失望", "不推荐", "没用", "不好", "坑"],
}

SENTENCE_SPLIT = ["。", "！", "？", "\n", ";", "；"]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export LLM input / negative posts / hot posts from normalized JSONL")
    p.add_argument("--input-normalized", required=True, help="Normalized JSONL path")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/task", help="Task output base directory")
    p.add_argument("--top-hot", type=int, default=200, help="Top N hot posts to export")
    p.add_argument("--negative-threshold", type=float, default=0.55, help="Negative score threshold")
    p.add_argument("--use-deepseek", action="store_true", help="Use DeepSeek to refine sentiment")
    p.add_argument("--max-deepseek", type=int, default=100, help="Max records to call DeepSeek")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iter_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _safe_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _negative_features(text: str) -> Tuple[float, List[str]]:
    text = text or ""
    tags: List[str] = []
    score = 0.0
    for tag, words in NEGATIVE_TAGS.items():
        hit = False
        for w in words:
            if w in text:
                score += 0.12
                hit = True
        if hit:
            tags.append(tag)

    if "?" in text or "？" in text:
        score += 0.04
    return min(1.0, score), tags


def _split_sentences(text: str) -> List[str]:
    s = text
    for sep in SENTENCE_SPLIT:
        s = s.replace(sep, "\n")
    return [x.strip() for x in s.split("\n") if x.strip()]


def _extract_evidence(text: str, tags: List[str]) -> List[str]:
    if not text:
        return []
    words: List[str] = []
    for t in tags:
        words.extend(NEGATIVE_TAGS.get(t, []))

    out: List[str] = []
    for sentence in _split_sentences(text):
        if any(w in sentence for w in words):
            out.append(sentence[:140])
            if len(out) >= 3:
                break
    return out


def _engagement_score(engagement: Dict[str, Any]) -> float:
    views = _safe_int(engagement.get("views"))
    likes = _safe_int(engagement.get("likes"))
    comments = _safe_int(engagement.get("comments"))
    shares = _safe_int(engagement.get("shares"))
    collects = _safe_int(engagement.get("collects"))
    raw = views + likes * 1.2 + comments * 1.8 + shares * 2.0 + collects * 1.5
    return math.log(raw + 1.0)


def _risk_level(negative_score: float, engagement_score: float) -> str:
    v = negative_score * (1 + engagement_score / 6.0)
    if v >= 0.9:
        return "high"
    if v >= 0.55:
        return "medium"
    return "low"


def _deepseek_refine(client: DeepSeekClient, text: str) -> Optional[Dict[str, Any]]:
    prompt = (
        "请只返回JSON: "
        '{"label":"positive|neutral|negative","score":0~1,'
        '"reason_tags":["标签1","标签2"],"evidence_spans":["证据句"]}'
    )
    content = (text or "")[:4000]
    if not content.strip():
        return None
    result = client.classify_sentiment(prompt + "\n\n文本:\n" + content)
    if not isinstance(result, dict):
        return None
    return result


def main() -> int:
    args = parse_args()
    in_path = Path(args.input_normalized)
    if not in_path.exists():
        raise FileNotFoundError(f"Input not found: {in_path}")

    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    base = resolve_legacy_output_base(Path(args.output_dir), project=args.project)
    llm_dir = base / "llm_input" / day
    sentiment_dir = base / "sentiment" / day
    traffic_dir = base / "traffic" / day
    llm_dir.mkdir(parents=True, exist_ok=True)
    sentiment_dir.mkdir(parents=True, exist_ok=True)
    traffic_dir.mkdir(parents=True, exist_ok=True)

    llm_out = llm_dir / f"llm_input_{in_path.stem}.jsonl"
    neg_out = sentiment_dir / f"negative_posts_{in_path.stem}.jsonl"
    hot_out = traffic_dir / f"hot_posts_{in_path.stem}.jsonl"

    client: Optional[DeepSeekClient] = None
    if args.use_deepseek:
        try:
            client = DeepSeekClient(load_deepseek_config())
        except Exception:
            client = None

    llm_rows: List[Dict[str, Any]] = []
    neg_rows: List[Dict[str, Any]] = []
    hot_candidates: List[Tuple[float, Dict[str, Any]]] = []

    deepseek_used = 0
    for row in _iter_jsonl(in_path):
        doc_id = str(row.get("doc_id") or "")
        if not doc_id:
            continue

        engagement = row.get("engagement") if isinstance(row.get("engagement"), dict) else {}
        e_score = _engagement_score(engagement)
        title = str(row.get("title") or "")
        content = str(row.get("content_clean") or row.get("content_full") or "")
        text = (title + "\n" + content).strip()

        llm_rows.append(
            {
                "doc_id": doc_id,
                "url": row.get("url") or "",
                "source": row.get("source") or "",
                "published_at": row.get("published_at") or "",
                "title": title,
                "content_full": row.get("content_full") or "",
                "engagement": engagement,
            }
        )

        score, tags = _negative_features(text)
        evidence = _extract_evidence(text, tags)
        label = score >= args.negative_threshold
        method = "heuristic"

        if client and deepseek_used < args.max_deepseek and score >= 0.25:
            refined = _deepseek_refine(client, text)
            deepseek_used += 1
            if isinstance(refined, dict):
                d_label = str(refined.get("label") or "").lower()
                d_score = refined.get("score")
                if d_label in {"positive", "neutral", "negative"}:
                    method = "deepseek"
                    if d_label == "negative":
                        label = True
                        try:
                            score = max(score, float(d_score or 0.0))
                        except (TypeError, ValueError):
                            pass
                    elif d_label == "positive":
                        label = False
                        score = min(score, 0.35)

                if isinstance(refined.get("reason_tags"), list):
                    tags = [str(x) for x in refined.get("reason_tags")][:5] or tags
                if isinstance(refined.get("evidence_spans"), list):
                    evidence = [str(x)[:180] for x in refined.get("evidence_spans")][:3] or evidence

        if label:
            neg_rows.append(
                {
                    "doc_id": doc_id,
                    "url": row.get("url") or "",
                    "negative_label": True,
                    "negative_score": round(float(score), 4),
                    "risk_level": _risk_level(score, e_score),
                    "reason_tags": tags,
                    "evidence_spans": evidence,
                    "model_version": method,
                    "processed_at": _now_iso(),
                    "engagement": engagement,
                    "source": row.get("source") or "",
                    "title": title,
                }
            )

        hot_score = e_score + (0.4 if label else 0.0)
        hot_candidates.append(
            (
                hot_score,
                {
                    "doc_id": doc_id,
                    "url": row.get("url") or "",
                    "title": title,
                    "source": row.get("source") or "",
                    "published_at": row.get("published_at") or "",
                    "engagement": engagement,
                    "engagement_score": round(e_score, 4),
                    "negative_hint": bool(label),
                    "negative_score": round(float(score), 4),
                },
            )
        )

    hot_candidates.sort(key=lambda x: x[0], reverse=True)
    hot_rows = [item for _, item in hot_candidates[: max(1, args.top_hot)]]

    write_jsonl(llm_out, llm_rows)
    write_jsonl(neg_out, neg_rows)
    write_jsonl(hot_out, hot_rows)

    print(
        "input={} llm_input={} negative={} hot={} deepseek_used={} outputs=[{}, {}, {}]".format(
            in_path,
            len(llm_rows),
            len(neg_rows),
            len(hot_rows),
            deepseek_used,
            llm_out,
            neg_out,
            hot_out,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
