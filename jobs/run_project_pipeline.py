#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


TASKS = [
    ("build_topic_risk_labels.py", ["--platform", "xiaohongshu"]),
    ("build_alert_hits.py", ["--platform", "xiaohongshu"]),
    ("build_propagation_chain.py", ["--platform", "xiaohongshu"]),
    ("build_cross_platform_chain.py", []),
    ("build_ticket_queue.py", []),
    ("build_strategy_hits.py", ["--platform", "xiaohongshu"]),
    ("build_evidence_pack.py", ["--platform", "xiaohongshu"]),
    ("build_overseas_endorsement_timeline.py", []),
    ("build_campaign_impact_report.py", ["--platform", "xiaohongshu"]),
    ("build_cost_report.py", []),
]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run project pipeline end-to-end")
    p.add_argument("--project", required=True)
    p.add_argument("--cycles", type=int, default=2)
    p.add_argument("--run-id", default="")
    p.add_argument("--provider", default="", choices=["", "http", "sdk"], help="Optional TikHub provider override")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run(cmd: List[str], provider: str) -> Dict[str, str]:
    env = None
    if provider:
        env = dict(**os.environ)
        env["TIKHUB_PROVIDER"] = provider
        if provider == "sdk":
            env["TIKHUB_SDK_ENABLED"] = "1"
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True, env=env)
    return {
        "cmd": " ".join(cmd),
        "returncode": str(proc.returncode),
        "stdout": (proc.stdout or "").strip(),
        "stderr": (proc.stderr or "").strip(),
    }


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    ensure_project_layout(args.project)

    cycle_results = []
    for cycle in range(1, max(1, args.cycles) + 1):
        task_results = []
        for script, extra in TASKS:
            cmd = [sys.executable, f"jobs/{script}", "--project", args.project] + extra
            r = _run(cmd, args.provider)
            r["script"] = script
            r["cycle"] = str(cycle)
            task_results.append(r)
        cycle_results.append({"cycle": cycle, "tasks": task_results})

    all_tasks = [t for c in cycle_results for t in c["tasks"]]
    ok = all(str(t["returncode"]) == "0" for t in all_tasks)

    summary = {
        "run_id": run_id,
        "project": args.project,
        "cycles": args.cycles,
        "success": ok,
        "task_total": len(all_tasks),
        "task_failed": sum(1 for t in all_tasks if str(t["returncode"]) != "0"),
        "generated_at": _now_iso(),
    }

    raw_path = build_artifact_path(args.project, "common", "e2e_smoke", "raw", run_id, "jsonl")
    write_jsonl(raw_path, all_tasks)

    summary_path = build_artifact_path(args.project, "common", "e2e_smoke", "review", run_id, "json")
    summary_path.write_text(json.dumps({"summary": summary, "cycles": cycle_results}, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(args.project, "common", "e2e_smoke", "review", run_id, "md")
    lines = [
        "# E2E Smoke 报告",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{args.project}`",
        f"- cycles: {args.cycles}",
        f"- success: {ok}",
        f"- task_total: {summary['task_total']}",
        f"- task_failed: {summary['task_failed']}",
        "",
    ]
    for c in cycle_results:
        lines.append(f"## Cycle {c['cycle']}")
        for t in c["tasks"]:
            status = "OK" if str(t["returncode"]) == "0" else "FAIL"
            lines.append(f"- [{status}] `{t['script']}` rc={t['returncode']}")
            if t["stdout"]:
                lines.append(f"  - stdout: {t['stdout'][:220]}")
            if t["stderr"]:
                lines.append(f"  - stderr: {t['stderr'][:220]}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "run_project_pipeline",
            "status": "success" if ok else "partial_failed",
            "platform": "common",
            "cycles": args.cycles,
            "task_total": summary["task_total"],
            "task_failed": summary["task_failed"],
            "artifacts": {
                "raw_jsonl": str(raw_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )

    print(f"run_id={run_id} success={ok} report={report_path}")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
