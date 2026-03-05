# 项目清单（当前）

## 主入口
- `jobs/collect_xhs_fulltext_pipeline.py`（推荐，正文优先）
- `jobs/collect_xhs_keyword_dedup.py`（分页去重）

## 其他脚本
- `jobs/collect_30m.py`（通用采集 + 评论二段）
- `jobs/collect_zhihu.py`（知乎抓取）
- `jobs/raw_jsonl_to_md.py`（原始转 MD）
- `jobs/analyze_sentiment.py`（情感分析）
- `jobs/load_dwd_from_raw.py`（raw 入库到 dwd_content/dwd_comment）
- `jobs/build_topic_risk_labels.py`（主题标签 + 风险分级，规则+DeepSeek双轨）

## 代码目录
- `collector/`：API 客户端、配置、通用加载器
- `jobs/`：任务脚本
- `config/`：关键词等配置
- `sql/`：建表 SQL
- `docs/`：工程文档

## 运行前必备
- `requirements.txt`
- `.env`（由 `.env.example` 复制）
