# GitHub 入库整理说明

## 1. 当前可实现功能

- 数据采集：`jobs/collect_xhs_fulltext_pipeline.py`、`jobs/collect_xhs_keyword_dedup.py`、`jobs/collect_zhihu.py`、`jobs/collect_30m.py`
- 情感与语义分析：`jobs/analyze_sentiment.py`、`jobs/analyze_sentiment_md.py`、`jobs/analyze_comments_md.py`
- 数据标准化与任务集导出：`jobs/normalize_posts.py`、`jobs/export_task_datasets.py`
- 数仓与衍生构建：`jobs/load_dwd_from_raw.py`、`jobs/build_*` 系列脚本、`jobs/run_project_pipeline.py`
- 校验与回归：`jobs/validate_*` 系列脚本
- 展示层：`ui/app.py`（Streamlit）

## 2. 建议提交到公司仓库的内容

- `collector/`：采集与客户端封装
- `jobs/`：流程编排与任务脚本
- `config/`：规则与模板
- `sql/`：建表与查询
- `ui/`：前端展示
- `tests/`：自动化测试
- `docs/`：使用文档和规范
- `.env.example`、`requirements.txt`、`README.md`、`.gitignore`

## 3. 不建议提交的内容

- 本地环境：`venv/`、`.streamlit_home/`、`.streamlit_local/`
- 第三方 SDK 源码拷贝：`TikHub-API-Python-SDK-V2-main/`
- 运行产物：`data/projects/`、`data/tmp/`、`data/validation/`
- 本地数据库/缓存：`*.sqlite*`、`*.db`
- 临时文件：`response (1).json`、`网页.html`

## 4. 推荐提交流程

```bash
# 1) 先看将被提交的文件
git status

# 2) 仅添加需要进入仓库的源码与文档
git add collector jobs config sql ui tests docs .env.example requirements.txt README.md .gitignore

# 3) 再次确认
git status

# 4) 提交
git commit -m "chore: prepare repo structure for company github"
```

## 5. 迁移注意事项

- `.env` 不入库，只保留 `.env.example`
- 历史运行数据若需保留，建议单独放对象存储或内部数据仓，不放 Git
- 若后续要保留最小演示数据，建议单独创建 `samples/` 并脱敏
