# UI 接口补全任务评估与流程清单 v1

更新时间：2026-03-02
评估对象：`网页.html`（当前预埋 `/dashboard/overview`、`/dashboard/top-risk`）
项目：`evomap`

## 1. 结论（先给结论）
- 可立即补全：总览页核心接口（`overview`、`top-risk`、`cost-summary`、`evidence-list`）。
- 可部分补全：风险监控/话题发现（受知乎评论接口空列表影响，需降级显示“仅正文链路”）。
- 暂不可完整补全：情感洞察精细维度（`dws_sentiment_result` 未落库）。

## 2. 当前数据能力盘点
基于 `data/projects/evomap/_meta/warehouse.sqlite`：
- `dwd_content=39`
- `dwd_comment=41`
- `dws_risk_result=39`
- `cfg_alert_rule=3`
- `dwd_alert_hit=0`
- `dwd_ticket_queue=0`
- `dwd_strategy_hit=78`

缺口（关键）：
- `dws_sentiment_result` 表不存在
- `ads_pulse_30m` 表不存在
- `ads_daily_report` 表不存在
- 知乎评论接口存在 `totals>0 && data=[]`，评论完整性不可达

## 3. UI 接口可补全矩阵

### A. 可立即补全（P0）
1. `GET /dashboard/overview`
- 来源：`dwd_content + dws_risk_result + costs.jsonl`
- 返回：`risk_index`、`risk_level`、`mention_count`、`negative_count`、`complaint_rate`、`latest_raw_file`、`latest_report_file`
- 状态：可做

2. `GET /dashboard/top-risk?limit=10`
- 来源：`dws_risk_result JOIN dwd_content`
- 返回：`text/title`、`risk_tags`、`engagement`、`platform`、`sentiment_score(可用risk_score替代)`
- 状态：可做

3. `GET /dashboard/cost-summary`
- 来源：`_meta/costs.jsonl + review/common/cost_report/*.json`
- 返回：`input_calls/cache_hits/billable_calls/cost_total/by_platform`
- 状态：可做

4. `GET /dashboard/evidence-list?limit=20`
- 来源：`normalized/*/evidence_pack/*.json`
- 返回：`trace_id/url/author/publish_time/content_excerpt/engagement`
- 状态：可做

### B. 部分补全（P1）
5. `GET /dashboard/risk-feed?status=open`
- 来源：`dws_risk_result + dwd_content + dwd_comment(可空)`
- 降级：若评论链缺失，仅返回正文风险项 + `comment_data_status=partial`
- 状态：可做（降级）

6. `GET /dashboard/topic-discovery`
- 来源：`dws_topic_result(当前由标签引擎落表) + cross_platform_chain`
- 降级：跨平台链路不足时仅展示单平台 topic 分布
- 状态：可做（降级）

7. `GET /dashboard/case-library`
- 来源：`review/*/evidence_pack/*.md` 与 `normalized/*/evidence_pack/*.json`
- 状态：可做

### C. 暂不可完整补全（P2，需先补数据层）
8. `GET /dashboard/sentiment-insights`
- 期望来源：`dws_sentiment_result`
- 当前：该表不存在，只能用 `risk_level` 间接替代，不满足“情感洞察”精度
- 状态：阻塞（需先建表并稳定写入）

9. `GET /dashboard/pulse-30m`
- 期望来源：`ads_pulse_30m`
- 当前：表不存在
- 状态：阻塞（需先建聚合表）

## 4. 任务评估（工作量/风险）

### P0（1 天内可交付）
- T1. 建立轻量 API 适配层（FastAPI/Flask 二选一）
- T2. 实现 `overview/top-risk/cost-summary/evidence-list`
- T3. 在 `网页.html` 将 `useMock=false` 联调
- 风险：低

### P1（1-2 天）
- T4. 实现 `risk-feed/topic-discovery/case-library` 降级策略
- T5. 接入 `ticket_queue/strategy_hit` 到监控页动作区
- 风险：中（受知乎评论缺失影响，但可降级）

### P2（2-3 天）
- T6. 补 `dws_sentiment_result` 落库链路
- T7. 补 `ads_pulse_30m` 聚合任务与回填
- T8. 完成 `sentiment-insights/pulse-30m` 真正接口
- 风险：中高（数据链路变更）

## 5. 开发流程清单（执行版）
- [ ] S1 定义 `dashboard_api_contract_v1.json`（字段、分页、错误码）
- [ ] S2 实现 `GET /dashboard/overview`
- [ ] S3 实现 `GET /dashboard/top-risk`
- [ ] S4 实现 `GET /dashboard/cost-summary`
- [ ] S5 实现 `GET /dashboard/evidence-list`
- [ ] S6 前端切换 `useMock=false` 并联调 P0 四接口
- [ ] S7 实现 `GET /dashboard/risk-feed`（含 `comment_data_status`）
- [ ] S8 实现 `GET /dashboard/topic-discovery`（含降级字段）
- [ ] S9 实现 `GET /dashboard/case-library`
- [ ] S10 新增情感落库任务（`dws_sentiment_result`）
- [ ] S11 新增 30m 聚合任务（`ads_pulse_30m`）
- [ ] S12 实现 `GET /dashboard/sentiment-insights`
- [ ] S13 实现 `GET /dashboard/pulse-30m`
- [ ] S14 端到端 smoke：`run_project_pipeline + dashboard_api_smoke`
- [ ] S15 更新 `docs/specs/系统级开发流程清单_v1.md` 对应项

## 6. 验收门槛（DoD）
- 接口层：P0 四接口响应时间 < 500ms（本地）
- 数据正确性：`top-risk` 前 10 与 `dws_risk_result` 排序一致
- 可追溯：每条风险项返回 `trace_id` 或可推导键
- 降级透明：评论缺失时显式返回 `partial/blocked`，不可静默成功
- 文档完整：接口 contract + smoke 报告 + 未完成风险登记

## 7. 建议的下一步（按顺序）
1. 先做 P0 接口（能让 UI 从 mock 切真实）
2. 再做 P1 降级接口（保证页面完整可看）
3. 最后补 P2 数据底座（提升准确性与趋势能力）
