#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.storage import build_output_path, write_jsonl
from collector.deepseek_client import DeepSeekClient, load_deepseek_config


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Analyze Xiaohongshu comment validation markdown via DeepSeek")
    p.add_argument("--input-md", required=True, help="Input validation markdown path")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/processed", help="Output directory for analyzed JSONL")
    p.add_argument("--use-deepseek", action="store_true", help="Use DeepSeek API if available")
    return p.parse_args()


def _parse_comment_rows(md_path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    in_table = False
    with md_path.open("r", encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if line.strip().startswith("| comment_id"):
                in_table = True
                continue
            if in_table:
                if not line.strip().startswith("|"):
                    in_table = False
                    continue
                parts = [p.strip() for p in line.strip().split("|")]
                if len(parts) < 10:
                    continue
                comment_id = parts[1].strip("`")
                expected_sub = parts[2]
                fetched_sub = parts[3]
                matched = parts[4]
                detail_ok = parts[5]
                like_count = parts[8]
                preview = parts[9]
                text = preview
                rows.append(
                    {
                        "comment_id": comment_id,
                        "expected_sub": expected_sub,
                        "fetched_sub": fetched_sub,
                        "matched": matched,
                        "detail_ok": detail_ok,
                        "like_count": like_count,
                        "text": text,
                    }
                )
    return rows


def main() -> int:
    args = parse_args()
    md_path = Path(args.input_md)
    out_path = build_output_path(Path(args.output_dir), project=args.project)

    client: Optional[DeepSeekClient] = None
    if args.use_deepseek:
        try:
            cfg = load_deepseek_config()
            client = DeepSeekClient(cfg)
        except Exception:
            client = None

    rows = _parse_comment_rows(md_path)
    results: List[Dict[str, Any]] = []
    pos = neu = neg = 0
    for r in rows:
        label = "neutral"
        score = 0.5
        method = "deepseek" if client else "heuristic"
        rhetoric = []
        stance = ""
        certainty = ""
        negflip = False
        if client:
            res = client.classify_rhetoric(r["text"])
            if isinstance(res, dict) and res.get("label") in {"positive", "neutral", "negative"}:
                label = str(res.get("label"))
                try:
                    score = float(res.get("score") or 0.5)
                except Exception:
                    score = 0.5
                rhetoric = res.get("rhetoric") or []
                stance = res.get("stance") or ""
                certainty = res.get("certainty") or ""
                negflip = bool(res.get("negation_flipped")) if res.get("negation_flipped") is not None else False
            else:
                method = "heuristic"
        if label == "positive":
            pos += 1
        elif label == "negative":
            neg += 1
        else:
            neu += 1
        results.append(
            {
                "comment_id": r["comment_id"],
                "matched": r["matched"],
                "detail_ok": r["detail_ok"],
                "like_count": r["like_count"],
                "sentiment_label": label,
                "sentiment_score": score,
                "sentiment_method": method,
                "rhetoric": rhetoric,
                "stance": stance,
                "certainty": certainty,
                "negation_flipped": negflip,
                "text": r["text"],
            }
        )

    write_jsonl(out_path, results)
    print("input={} comments={} output={}".format(md_path, len(results), out_path))
    print("summary positive={} neutral={} negative={}".format(pos, neu, neg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
