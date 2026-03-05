# Codex 调试执行规范（v1）

更新时间：2026-03-02  
适用：本仓库内所有由 Codex 执行的抓取、校验、导出、调试任务。

## 1. 目标
确保 Codex 后续调试时固定遵循同一套设置，不再出现：
- 路径散乱
- 命名不一致
- 只产出原始数据、不产出可视化校验报告

## 2. 强制规则（必须遵守）
1. 所有数据按项目写入 `data/projects/<project>/...`，禁止新任务继续写散到旧路径。
2. 每次完整性校验必须同时产出：
   - `*_raw.jsonl`（原始请求/响应证据）
   - `*_report.md`（人工可视化校验）
3. 每次任务结束必须写 `data/projects/<project>/_meta/runs.jsonl`。
4. 无 `raw.jsonl + report.md` 视为任务未完成。

## 3. 标准目录
```text
data/projects/<project>/
  _meta/
    project.yaml
    runs.jsonl
  raw/
  normalized/
  review/
  llm/
```

## 4. 标准命名
`{project}_{platform}_{entity}_{stage}_{run_id}.{ext}`

示例：
- `evomap_xhs_comments_l2_raw_20260302_073815.jsonl`
- `evomap_xhs_comments_l2_review_20260302_073815.md`

## 5. 已落地基础模块（Codex 应优先复用）
- `collector/path_manager.py`
  - `ensure_project_layout(project)`
  - `build_artifact_path(project, platform, entity, stage, run_id, ext)`
- `collector/run_index.py`
  - `append_run_record(project, record)`
  - `upsert_project_meta(project, meta)`

## 6. 评论完整性校验统一流程（必须按此顺序）
1. 先拉评论列表（分页）拿 `comment_id` 和 `sub_comment_count`。
2. 再按 `comment_id` 拉评论详情（分页）拿二级评论。
3. 用“应有（列表）vs 实得（详情）”对比完整性。
4. 输出 `raw.jsonl + report.md + summary.json`。

标准命令：
```bash
python3 jobs/validate_xhs_comment_completeness.py \
  --note-id <NOTE_ID> \
  --output-dir data/validation/results
```

## 7. Codex 执行提示词模板（建议）
```text
请按 docs/specs/Codex调试执行规范_v1.md 执行本次任务。
必须遵守项目化目录、统一命名、raw.jsonl+report.md 双产物要求，并在完成后写入 runs.jsonl。
```

## 8. 禁止事项
- 禁止只给口头结论，不产出文件。
- 禁止仅产出 `json` 不产出 `md`。
- 禁止跳过评论列表直接扫二级评论（完整性不可核验）。
