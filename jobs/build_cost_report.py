#!/usr/bin/env python3
import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build project/run/platform cost report from runs + raw request artifacts")
    p.add_argument("--project", required=True)
    p.add_argument("--run-id", default="")
    p.add_argument("--unit-price-usd", type=float, default=0.002)
    return p.parse_args()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _iter_json(path: Path) -> Iterable[Dict[str, Any]]:
    if not path.exists():
        return []
    if path.suffix == ".jsonl":
        rows = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    v = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(v, dict):
                    rows.append(v)
        return rows
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        return [obj]
    return []


def _collect_raw_artifact_paths(run: Dict[str, Any], project_root: Path) -> List[Path]:
    out: List[Path] = []
    artifacts = run.get("artifacts")
    if not isinstance(artifacts, dict):
        return out
    for _, v in artifacts.items():
        if not isinstance(v, str):
            continue
        if "raw" not in v:
            continue
        p = Path(v)
        if not p.is_absolute():
            p = project_root / p
        out.append(p)
    return out


def _run_cost(run: Dict[str, Any], project_root: Path, unit_price: float) -> Dict[str, Any]:
    calls = 0
    cache_hits = 0
    request_ids: List[str] = []
    endpoint_counter: Counter[str] = Counter()

    for p in _collect_raw_artifact_paths(run, project_root):
        for row in _iter_json(p):
            endpoint = str(row.get("endpoint") or row.get("url") or "")
            if endpoint:
                calls += 1
                endpoint_counter[endpoint] += 1

            request_id = ""
            if isinstance(row.get("response"), dict):
                d = row["response"].get("data")
                if isinstance(d, dict):
                    request_id = str(d.get("request_id") or "")
                    if d.get("cache_url"):
                        cache_hits += 1
            if not request_id:
                request_id = str(row.get("request_id") or "")
            if request_id:
                request_ids.append(request_id)

    billable = max(0, calls - cache_hits)
    return {
        "run_id": str(run.get("run_id") or ""),
        "task": str(run.get("task") or run.get("pipeline") or ""),
        "platform": str(run.get("platform") or "common"),
        "input_calls": calls,
        "cache_hits": cache_hits,
        "billable_calls": billable,
        "cost_total": round(billable * unit_price, 6),
        "endpoints": dict(endpoint_counter),
        "request_ids": request_ids[:200],
        "recorded_at": str(run.get("recorded_at") or ""),
    }


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)

    runs_path = paths.meta / "runs.jsonl"
    runs: List[Dict[str, Any]] = []
    if runs_path.exists():
        with runs_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    runs.append(row)

    cost_rows = [_run_cost(r, ROOT_DIR, args.unit_price_usd) for r in runs if str(r.get("run_id") or "")]
    cost_rows = [r for r in cost_rows if r["input_calls"] > 0]

    cost_meta_path = paths.meta / "costs.jsonl"
    write_jsonl(cost_meta_path, cost_rows)

    by_platform: Dict[str, Dict[str, float]] = defaultdict(lambda: {"input_calls": 0, "cache_hits": 0, "billable_calls": 0, "cost_total": 0.0})
    for r in cost_rows:
        p = r["platform"]
        by_platform[p]["input_calls"] += r["input_calls"]
        by_platform[p]["cache_hits"] += r["cache_hits"]
        by_platform[p]["billable_calls"] += r["billable_calls"]
        by_platform[p]["cost_total"] += r["cost_total"]

    today = _now().date()
    week_ago = today - timedelta(days=7)
    month_ago = today - timedelta(days=30)

    def _in_days(ts: str, start_date) -> bool:
        try:
            d = datetime.fromisoformat(ts.replace("Z", "+00:00")).date()
        except Exception:
            return False
        return d >= start_date

    def _agg(start_date):
        rows = [r for r in cost_rows if _in_days(r.get("recorded_at", ""), start_date)]
        return {
            "run_count": len(rows),
            "billable_calls": sum(int(r["billable_calls"]) for r in rows),
            "cost_total": round(sum(float(r["cost_total"]) for r in rows), 6),
        }

    summary = {
        "run_id": run_id,
        "project": args.project,
        "unit_price_usd": args.unit_price_usd,
        "run_count_with_raw": len(cost_rows),
        "total_input_calls": sum(int(r["input_calls"]) for r in cost_rows),
        "total_cache_hits": sum(int(r["cache_hits"]) for r in cost_rows),
        "total_billable_calls": sum(int(r["billable_calls"]) for r in cost_rows),
        "total_cost_usd": round(sum(float(r["cost_total"]) for r in cost_rows), 6),
        "by_platform": by_platform,
        "daily": _agg(today),
        "weekly": _agg(week_ago),
        "monthly": _agg(month_ago),
        "generated_at": _now_iso(),
    }

    summary_path = build_artifact_path(args.project, "common", "cost_report", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=dict), encoding="utf-8")

    report_path = build_artifact_path(args.project, "common", "cost_report", "review", run_id, "md")
    lines = [
        "# 项目调用成本报告",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{args.project}`",
        f"- unit_price_usd: {args.unit_price_usd}",
        f"- total_input_calls: {summary['total_input_calls']}",
        f"- total_cache_hits: {summary['total_cache_hits']}",
        f"- total_billable_calls: {summary['total_billable_calls']}",
        f"- total_cost_usd: {summary['total_cost_usd']}",
        "",
        "## 按平台",
    ]
    for p, v in sorted(by_platform.items()):
        lines.append(
            f"- {p}: input={int(v['input_calls'])}, cache={int(v['cache_hits'])}, billable={int(v['billable_calls'])}, cost={round(float(v['cost_total']), 6)}"
        )
    lines.extend([
        "",
        "## 最近周期",
        f"- daily: {json.dumps(summary['daily'], ensure_ascii=False)}",
        f"- weekly: {json.dumps(summary['weekly'], ensure_ascii=False)}",
        f"- monthly: {json.dumps(summary['monthly'], ensure_ascii=False)}",
    ])
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_cost_report",
            "status": "success",
            "platform": "common",
            "total_billable_calls": summary["total_billable_calls"],
            "total_cost_usd": summary["total_cost_usd"],
            "artifacts": {
                "costs_jsonl": str(cost_meta_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} total_cost_usd={summary['total_cost_usd']} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
