# 舆情监控（XHS / Zhihu）

用于关键词驱动的舆情采集、清洗、分析、入库与看板展示。  
当前项目以小红书链路为主，知乎链路可独立运行验证。

## 核心能力

- 采集：关键词检索、去重、详情补全、评论采集
- 分析：情感分析、多维语义标签、风险主题识别
- 数仓：原始数据装载到本地 DWD（SQLite），并构建衍生结果
- 交付：报告生成、看板快照、Streamlit 展示页

## 快速开始

```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

在 `.env` 中配置至少一个可用 token：

- `TIKHUB_TOKEN`（小红书）
- `JUSTONEAPI_TOKEN`（知乎）

## 常用命令

```bash
# 1) 小红书全文优先采集
python jobs/collect_xhs_fulltext_pipeline.py --keyword evomap --page-start 1 --page-end 3 --max-notes 50

# 2) 标准化
python jobs/normalize_posts.py --input-jsonl data/projects/<project>/raw/YYYYMMDD/collect_xxx_processed.jsonl --output-dir data/projects/<project>/normalized --source xiaohongshu

# 3) 导出任务数据集
python jobs/export_task_datasets.py --input-normalized data/projects/<project>/normalized/YYYYMMDD/normalize_collect_xxx_processed.jsonl --output-dir data/projects/<project>/llm --use-deepseek

# 4) 入库到 DWD
python jobs/load_dwd_from_raw.py --project evomap --platform xiaohongshu

# 5) 运行项目流水线
python jobs/run_project_pipeline.py --project evomap --cycles 1
```

## 目录说明

- `collector/`：平台客户端、路径和存储封装
- `jobs/`：采集、分析、构建、校验脚本
- `config/`：风险规则、策略模板、关键词种子
- `sql/`：建表、迁移与查询
- `ui/`：Streamlit 页面
- `docs/`：用户文档与实现说明
- `tests/`：测试用例

## GitHub 入库建议

请先阅读：

- `docs/GITHUB_PREP.md`

该文档包含可提交范围、应忽略内容和建议提交流程。
