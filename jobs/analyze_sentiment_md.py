#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.storage import build_output_path, write_jsonl
from collector.deepseek_client import DeepSeekClient, load_deepseek_config


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Sentiment analysis for processed Markdown using DeepSeek")
    p.add_argument("--input-md", required=True, help="Input processed markdown path")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/processed", help="Output directory for analyzed JSONL")
    p.add_argument("--use-deepseek", action="store_true", help="Use DeepSeek API if available")
    return p.parse_args()


def _parse_notes_from_md(md_path: Path) -> List[Dict[str, Any]]:
    notes: List[Dict[str, Any]] = []
    current: Dict[str, Any] = {}
    in_content = False
    content_lines: List[str] = []
    with md_path.open("r", encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if line.startswith("## "):
                if current and content_lines:
                    current["text"] = ((current.get("title") or "") + "\n" + "\n".join(content_lines)).strip()
                    notes.append(current)
                current = {}
                in_content = False
                content_lines = []
                parts = line.split()
                if len(parts) >= 2:
                    current["id"] = parts[1]
                continue
            if line.startswith("- title:"):
                current["title"] = line.split(":", 1)[1].strip()
                continue
            if line.strip() == "- content:" or line.strip() == "- content:":
                in_content = True
                content_lines = []
                continue
            if line.startswith("- ") and in_content:
                # next section starts (e.g., - full_text_ready), stop content capture
                in_content = False
                continue
            if in_content:
                content_lines.append(line)
        # flush last
        if current and content_lines:
            current["text"] = ((current.get("title") or "") + "\n" + "\n".join(content_lines)).strip()
            notes.append(current)
    return [n for n in notes if n.get("text")]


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

    notes = _parse_notes_from_md(md_path)
    results: List[Dict[str, Any]] = []
    pos = neu = neg = 0
    rhet_counts: Dict[str, int] = {}
    for n in notes:
        label = "neutral"
        score = 0.5
        method = "deepseek" if client else "heuristic"
        if client:
            res = client.classify_rhetoric(n["text"])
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
                rhetoric = []
                stance = ""
                certainty = ""
                negflip = False
        else:
            rhetoric = []
            stance = ""
            certainty = ""
            negflip = False
            method = "heuristic"
        if label == "positive":
            pos += 1
        elif label == "negative":
            neg += 1
        else:
            neu += 1
        for r in rhetoric:
            rhet_counts[r] = rhet_counts.get(r, 0) + 1
        results.append(
            {
                "id": n.get("id"),
                "title": n.get("title"),
                "sentiment_label": label,
                "sentiment_score": score,
                "sentiment_method": method,
                "rhetoric": rhetoric,
                "stance": stance,
                "certainty": certainty,
                "negation_flipped": negflip,
                "text": n.get("text"),
            }
        )

    write_jsonl(out_path, results)
    print("input={} notes={} output={}".format(md_path, len(results), out_path))
    print("summary positive={} neutral={} negative={}".format(pos, neu, neg))
    if rhet_counts:
        print("rhetoric_counts={}".format(rhet_counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
