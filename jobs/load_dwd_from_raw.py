#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import now_run_id, ensure_project_layout, build_artifact_path
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Load raw JSONL artifacts into local DWD tables (dwd_content / dwd_comment)"
    )
    p.add_argument("--project", required=True, help="Project name, e.g. evomap")
    p.add_argument("--platform", default="xiaohongshu", help="Platform name, default: xiaohongshu")
    p.add_argument(
        "--post-input",
        action="append",
        default=[],
        help="Glob pattern for post raw jsonl (repeatable). Default: data/projects/<project>/raw/**/*.jsonl",
    )
    p.add_argument(
        "--comment-input",
        action="append",
        default=[],
        help="Glob pattern for comment raw jsonl (repeatable). Default: data/projects/<project>/review/**/_raw.jsonl",
    )
    p.add_argument("--keyword", default="", help="Fallback keyword_hit when source row has no keyword")
    p.add_argument("--run-id", default="", help="Optional run_id override")
    p.add_argument("--db-path", default="", help="Optional sqlite path override")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _to_iso(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        ts = float(v)
        if ts > 10_000_000_000:
            ts = ts / 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    s = str(v).strip()
    if not s:
        return None
    if s.isdigit():
        ts = float(s)
        if ts > 10_000_000_000:
            ts = ts / 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    return s


def _clean_text(v: Any) -> str:
    if v is None:
        return ""
    return str(v).replace("\r\n", "\n").replace("\r", "\n").strip()


def _iter_jsonl(path: Path) -> Iterator[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                yield row


def _resolve_globs(patterns: Sequence[str], fallback: Sequence[str]) -> List[Path]:
    active = list(patterns) if patterns else list(fallback)
    found: List[Path] = []
    for pattern in active:
        p = pattern.strip()
        if not p:
            continue
        for path in ROOT_DIR.glob(p):
            if path.is_file():
                found.append(path)
    uniq = sorted(set(found))
    return uniq


def _extract_note_from_response_payload(row: Dict[str, Any]) -> Tuple[Optional[str], Dict[str, Any]]:
    response = row.get("response")
    if not isinstance(response, dict):
        return None, {}
    api_data = response.get("data")
    if not isinstance(api_data, dict):
        return None, {}
    candidates: List[Any] = [api_data]
    data = api_data.get("data")
    if data is not None:
        candidates.append(data)
    if isinstance(data, dict):
        nested = data.get("data")
        if nested is not None:
            candidates.append(nested)

    for candidate in candidates:
        if not isinstance(candidate, list) or not candidate:
            continue
        first = candidate[0] if isinstance(candidate[0], dict) else {}
        if isinstance(first.get("note_list"), list) and first["note_list"]:
            note = first["note_list"][0]
            if isinstance(note, dict):
                return str(first.get("id") or note.get("id") or "").strip(), note
        return str(first.get("id") or "").strip(), first
    return None, {}


def _extract_content_row(
    row: Dict[str, Any],
    platform: str,
    keyword_fallback: str,
    source_file: Path,
) -> Optional[Dict[str, Any]]:
    note_id = str(row.get("note_id") or row.get("id") or "").strip()

    title = _clean_text(row.get("title"))
    content_text = _clean_text(row.get("full_desc") or row.get("content_text") or row.get("desc"))
    author_id = _clean_text(row.get("author_id"))
    url = _clean_text(row.get("url") or row.get("note_url"))
    publish_time = _to_iso(row.get("publish_time") or row.get("time"))
    like_count = _safe_int(row.get("like_count") or row.get("liked_count"))
    comment_count = _safe_int(row.get("comment_count") or row.get("comments_count"))
    collect_count = _safe_int(row.get("collect_count") or row.get("collected_count"))
    view_count = _safe_int(row.get("view_count"))
    keyword_hit = _clean_text(row.get("keyword") or keyword_fallback)
    fetched_at = _to_iso(row.get("collected_at")) or _now_iso()

    if (not note_id) or (not content_text and "response" in row):
        response_note_id, note = _extract_note_from_response_payload(row)
        if note:
            note_id = note_id or response_note_id or str(row.get("note_id") or "").strip()
            title = title or _clean_text(note.get("title"))
            content_text = content_text or _clean_text(note.get("desc"))
            if not author_id:
                user = note.get("user")
                if isinstance(user, dict):
                    author_id = _clean_text(user.get("userid") or user.get("id"))
            if not publish_time:
                publish_time = _to_iso(note.get("time"))
            like_count = like_count or _safe_int(note.get("liked_count"))
            comment_count = comment_count or _safe_int(note.get("comments_count"))
            collect_count = collect_count or _safe_int(note.get("collected_count"))
            view_count = view_count or _safe_int(note.get("view_count"))
            if not url:
                share_info = note.get("share_info")
                if isinstance(share_info, dict):
                    url = _clean_text(share_info.get("link"))
                if not url:
                    mini = note.get("mini_program_info")
                    if isinstance(mini, dict):
                        url = _clean_text(mini.get("webpage_url"))

    if not note_id:
        return None
    if not content_text:
        return None
    if not url:
        url = f"https://www.xiaohongshu.com/explore/{note_id}"

    return {
        "platform": platform,
        "content_id": note_id,
        "content_type": "note",
        "title": title,
        "content_text": content_text,
        "author_id": author_id,
        "url": url,
        "publish_time": publish_time,
        "like_count": like_count,
        "comment_count": comment_count,
        "collect_count": collect_count,
        "view_count": view_count,
        "keyword_hit": keyword_hit,
        "fetched_at": fetched_at,
        "source_file": str(source_file),
    }


def _extract_comments_from_record(
    row: Dict[str, Any],
    platform: str,
    source_file: Path,
) -> List[Dict[str, Any]]:
    response = row.get("response")
    if not isinstance(response, dict):
        return []
    api_data = response.get("data")
    if not isinstance(api_data, dict):
        return []
    comments: Optional[List[Dict[str, Any]]] = None
    for layer in (api_data, api_data.get("data") if isinstance(api_data, dict) else None):
        if not isinstance(layer, dict):
            continue
        direct = layer.get("comments")
        if isinstance(direct, list):
            comments = direct
            break
        nested = layer.get("data")
        if isinstance(nested, dict):
            nested_comments = nested.get("comments")
            if isinstance(nested_comments, list):
                comments = nested_comments
                break
    if comments is None:
        return []

    note_id = _clean_text(row.get("note_id"))
    phase = _clean_text(row.get("phase")).lower()
    fetched_at = _to_iso(row.get("collected_at")) or _now_iso()

    out: List[Dict[str, Any]] = []

    def push_comment(item: Dict[str, Any], parent_comment_id: Optional[str]) -> None:
        cid = _clean_text(item.get("id"))
        if not cid:
            return
        user = item.get("user")
        author_id = ""
        if isinstance(user, dict):
            author_id = _clean_text(user.get("userid") or user.get("id"))
        time_iso = _to_iso(item.get("time"))
        if not time_iso:
            time_iso = _to_iso(item.get("create_time"))
        target = item.get("target_comment")
        derived_parent = parent_comment_id
        if isinstance(target, dict):
            target_id = _clean_text(target.get("id"))
            if target_id:
                derived_parent = target_id
        out.append(
            {
                "platform": platform,
                "content_id": note_id,
                "comment_id": cid,
                "parent_comment_id": derived_parent,
                "comment_text": _clean_text(item.get("content")),
                "author_id": author_id,
                "like_count": _safe_int(item.get("like_count")),
                "publish_time": time_iso,
                "fetched_at": fetched_at,
                "source_file": str(source_file),
            }
        )

    for c in comments:
        if not isinstance(c, dict):
            continue
        top_id = _clean_text(c.get("id"))
        default_parent: Optional[str] = None
        if phase == "detail":
            default_parent = _clean_text(row.get("comment_id")) or None
        push_comment(c, default_parent)
        sub_comments = c.get("sub_comments")
        if isinstance(sub_comments, list):
            for sc in sub_comments:
                if isinstance(sc, dict):
                    push_comment(sc, top_id or default_parent)
    return out


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dwd_content (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform TEXT NOT NULL,
          content_id TEXT NOT NULL,
          content_type TEXT NOT NULL,
          title TEXT,
          content_text TEXT,
          author_id TEXT,
          url TEXT,
          publish_time TEXT,
          like_count INTEGER NOT NULL DEFAULT 0,
          comment_count INTEGER NOT NULL DEFAULT 0,
          collect_count INTEGER NOT NULL DEFAULT 0,
          view_count INTEGER NOT NULL DEFAULT 0,
          keyword_hit TEXT,
          fetched_at TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now')),
          updated_at TEXT NOT NULL DEFAULT (datetime('now')),
          UNIQUE(platform, content_id)
        );

        CREATE TABLE IF NOT EXISTS dwd_comment (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform TEXT NOT NULL,
          content_id TEXT NOT NULL,
          comment_id TEXT NOT NULL,
          parent_comment_id TEXT,
          comment_text TEXT,
          author_id TEXT,
          like_count INTEGER NOT NULL DEFAULT 0,
          publish_time TEXT,
          fetched_at TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now')),
          updated_at TEXT NOT NULL DEFAULT (datetime('now')),
          UNIQUE(platform, comment_id)
        );

        CREATE INDEX IF NOT EXISTS idx_dwd_content_publish_time
          ON dwd_content (publish_time DESC);
        CREATE INDEX IF NOT EXISTS idx_dwd_comment_content_id
          ON dwd_comment (content_id);
        """
    )


def _upsert_content(conn: sqlite3.Connection, rows: Iterable[Dict[str, Any]]) -> int:
    sql = """
    INSERT INTO dwd_content (
      platform, content_id, content_type, title, content_text, author_id, url, publish_time,
      like_count, comment_count, collect_count, view_count, keyword_hit, fetched_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(platform, content_id) DO UPDATE SET
      content_type=excluded.content_type,
      title=CASE
        WHEN IFNULL(LENGTH(excluded.title), 0) > IFNULL(LENGTH(dwd_content.title), 0) THEN excluded.title
        ELSE dwd_content.title
      END,
      content_text=CASE
        WHEN IFNULL(LENGTH(excluded.content_text), 0) > IFNULL(LENGTH(dwd_content.content_text), 0) THEN excluded.content_text
        ELSE dwd_content.content_text
      END,
      author_id=COALESCE(NULLIF(excluded.author_id, ''), dwd_content.author_id),
      url=COALESCE(NULLIF(excluded.url, ''), dwd_content.url),
      publish_time=COALESCE(excluded.publish_time, dwd_content.publish_time),
      like_count=MAX(dwd_content.like_count, excluded.like_count),
      comment_count=MAX(dwd_content.comment_count, excluded.comment_count),
      collect_count=MAX(dwd_content.collect_count, excluded.collect_count),
      view_count=MAX(dwd_content.view_count, excluded.view_count),
      keyword_hit=COALESCE(NULLIF(excluded.keyword_hit, ''), dwd_content.keyword_hit),
      fetched_at=excluded.fetched_at,
      updated_at=excluded.updated_at
    """
    cur = conn.cursor()
    count = 0
    now = _now_iso()
    for r in rows:
        cur.execute(
            sql,
            (
                r["platform"],
                r["content_id"],
                r["content_type"],
                r["title"],
                r["content_text"],
                r["author_id"],
                r["url"],
                r["publish_time"],
                r["like_count"],
                r["comment_count"],
                r["collect_count"],
                r["view_count"],
                r["keyword_hit"],
                r["fetched_at"],
                now,
            ),
        )
        count += 1
    conn.commit()
    return count


def _upsert_comment(conn: sqlite3.Connection, rows: Iterable[Dict[str, Any]]) -> int:
    sql = """
    INSERT INTO dwd_comment (
      platform, content_id, comment_id, parent_comment_id, comment_text, author_id,
      like_count, publish_time, fetched_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(platform, comment_id) DO UPDATE SET
      content_id=excluded.content_id,
      parent_comment_id=COALESCE(excluded.parent_comment_id, dwd_comment.parent_comment_id),
      comment_text=CASE
        WHEN IFNULL(LENGTH(excluded.comment_text), 0) > IFNULL(LENGTH(dwd_comment.comment_text), 0) THEN excluded.comment_text
        ELSE dwd_comment.comment_text
      END,
      author_id=COALESCE(NULLIF(excluded.author_id, ''), dwd_comment.author_id),
      like_count=MAX(dwd_comment.like_count, excluded.like_count),
      publish_time=COALESCE(excluded.publish_time, dwd_comment.publish_time),
      fetched_at=excluded.fetched_at,
      updated_at=excluded.updated_at
    """
    cur = conn.cursor()
    count = 0
    now = _now_iso()
    for r in rows:
        cur.execute(
            sql,
            (
                r["platform"],
                r["content_id"],
                r["comment_id"],
                r["parent_comment_id"],
                r["comment_text"],
                r["author_id"],
                r["like_count"],
                r["publish_time"],
                r["fetched_at"],
                now,
            ),
        )
        count += 1
    conn.commit()
    return count


def _count_table(conn: sqlite3.Connection, table: str) -> int:
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(1) FROM {table}")
    row = cur.fetchone()
    return int(row[0] if row else 0)


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    project_paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path).expanduser() if args.db_path else (project_paths.meta / "warehouse.sqlite")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    default_post_glob = f"data/projects/{project_paths.project}/raw/**/*.jsonl"
    default_comment_glob = f"data/projects/{project_paths.project}/review/**/*_raw.jsonl"
    post_files = _resolve_globs(args.post_input, fallback=[default_post_glob])
    comment_files = _resolve_globs(args.comment_input, fallback=[default_comment_glob])

    platform = args.platform.strip().lower() or "xiaohongshu"

    content_rows: List[Dict[str, Any]] = []
    for path in post_files:
        for row in _iter_jsonl(path):
            normalized = _extract_content_row(row, platform=platform, keyword_fallback=args.keyword, source_file=path)
            if normalized is not None:
                content_rows.append(normalized)

    comment_rows: List[Dict[str, Any]] = []
    for path in comment_files:
        for row in _iter_jsonl(path):
            comment_rows.extend(_extract_comments_from_record(row, platform=platform, source_file=path))

    # Dedup before DB upsert to reduce writes.
    content_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in content_rows:
        key = (r["platform"], r["content_id"])
        cur = content_by_key.get(key)
        if cur is None:
            content_by_key[key] = r
            continue
        if len(r["content_text"]) > len(cur["content_text"]):
            content_by_key[key] = r

    comment_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in comment_rows:
        key = (r["platform"], r["comment_id"])
        cur = comment_by_key.get(key)
        if cur is None:
            comment_by_key[key] = r
            continue
        if len(r["comment_text"]) > len(cur["comment_text"]):
            comment_by_key[key] = r

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    _ensure_schema(conn)
    upserted_content = _upsert_content(conn, content_by_key.values())
    upserted_comment = _upsert_comment(conn, comment_by_key.values())
    content_total = _count_table(conn, "dwd_content")
    comment_total = _count_table(conn, "dwd_comment")
    conn.close()

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": platform,
        "db_path": str(db_path),
        "post_input_files": [str(p) for p in post_files],
        "comment_input_files": [str(p) for p in comment_files],
        "post_input_file_count": len(post_files),
        "comment_input_file_count": len(comment_files),
        "content_extracted": len(content_rows),
        "comment_extracted": len(comment_rows),
        "content_upserted": upserted_content,
        "comment_upserted": upserted_comment,
        "dwd_content_total": content_total,
        "dwd_comment_total": comment_total,
        "generated_at": _now_iso(),
    }

    summary_path = build_artifact_path(
        project=args.project,
        platform=platform,
        entity="dwd_load",
        stage="review",
        run_id=run_id,
        ext="json",
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(
        project=args.project,
        platform=platform,
        entity="dwd_load",
        stage="review",
        run_id=run_id,
        ext="md",
    )
    report = [
        f"# DWD 入库报告（{run_id}）",
        "",
        f"- project: `{args.project}`",
        f"- platform: `{platform}`",
        f"- db_path: `{db_path}`",
        f"- post_input_files: {len(post_files)}",
        f"- comment_input_files: {len(comment_files)}",
        f"- content_extracted: {len(content_rows)}",
        f"- comment_extracted: {len(comment_rows)}",
        f"- content_upserted: {upserted_content}",
        f"- comment_upserted: {upserted_comment}",
        f"- dwd_content_total: {content_total}",
        f"- dwd_comment_total: {comment_total}",
    ]
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")

    evidence_path = build_artifact_path(
        project=args.project,
        platform=platform,
        entity="dwd_load_evidence",
        stage="raw",
        run_id=run_id,
        ext="jsonl",
    )
    evidence_rows = [{"type": "content", **r} for r in content_by_key.values()]
    evidence_rows.extend({"type": "comment", **r} for r in comment_by_key.values())
    write_jsonl(evidence_path, evidence_rows)

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "load_dwd_from_raw",
            "status": "success",
            "platform": platform,
            "db_path": str(db_path),
            "content_upserted": upserted_content,
            "comment_upserted": upserted_comment,
            "artifacts": {
                "summary_json": str(summary_path),
                "report_md": str(report_path),
                "evidence_raw_jsonl": str(evidence_path),
            },
        },
    )

    print(
        f"run_id={run_id} db={db_path} content_upserted={upserted_content} "
        f"comment_upserted={upserted_comment} summary={summary_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
