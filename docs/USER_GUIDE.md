# 椤圭洰鍔熻兘涓庝娇鐢ㄦ枃妗?
## 姒傝
- 鐩爣锛氶潰鍚戔€滆垎鎯呯洃鎺р€濆満鏅紝瀹屾垚灏忕孩涔︿笌鐭ヤ箮鐨勬暟鎹噰闆嗐€佹鏂囧鐞嗐€佽瘎璁哄畬鏁存€ф牎楠屻€佽涔夊垎鏋愶紙鎯呮劅/淇緸/绔嬪満锛夈€佹爣鍑嗗寲涓庝换鍔℃暟鎹鍑猴紝浠ュ強鍏ュ簱鍒版湰鍦?DWD銆?- 浠ｇ爜鍏ュ彛涓庤鏄庯細
  - 椤圭洰 README锛歔README.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/README.md)
  - 鑴氭湰鐩綍璇存槑锛歔docs/SCRIPTS.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/docs/SCRIPTS.md)
  - 娴佺▼璁捐锛歔docs/PIPELINES.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/docs/PIPELINES.md)
  - 鐜鍙橀噺锛歔docs/ENV.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/docs/ENV.md)
  - 鎵ц瑙勮寖涓庣害瀹氾細[AGENTS.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/AGENTS.md)

## 鍔熻兘娓呭崟
- 鏁版嵁閲囬泦
  - 鍏抽敭璇嶆绱笌 note_id 鍘婚噸锛堝皬绾功锛?  - 姝ｆ枃璇︽儏琛ュ叏涓庡師濮嬪搷搴旇惤鐩?  - 鐭ヤ箮鎺ュ彛瀹為獙閾捐矾锛圝ustOneAPI锛?- 璇勮瀹屾暣鎬ф牎楠?  - 涓€绾у垪琛ㄥ垎椤垫媺鍙栵紝浜岀骇鎸?comment_id 璇︽儏鎷夊彇锛屽榻?expected_sub / fetched_sub
  - 浜у嚭鍘熷 JSONL 涓庝汉宸ュ彲瑙嗗寲鎶ュ憡锛圡arkdown锛?- 鏍囧噯鍖栦笌浠诲姟瀵煎嚭
  - 鏍囧噯鍖栧瓧娈电粺涓€锛坉oc_id銆乽rl銆乧ontent_full銆乧ontent_clean銆乪ngagement锛?  - 瀵煎嚭 LLM 杈撳叆銆佽礋闈㈠笘瀛愩€佺儹搴﹀笘瀛?- 璇箟鍒嗘瀽锛圖eepSeek 鍙€夛級
  - 甯栧瓙锛氭儏鎰?+ 澶氱淮淇緸锛堝槻璁?闃撮槼鎬皵/璁藉埡/鎸囨帶/椋庨櫓鎻愮ず/鏍囬鍏氱瓑锛夈€佺珛鍦恒€佺‘瀹氭€с€佸惁瀹氬弽杞?  - 璇勮锛氬熀浜庤瘎璁哄畬鏁存€ф姤鍛婄殑 content_preview 鍋氬悓娆捐涔夊垎鏋?- 鍏ュ簱鍒版湰鍦?DWD锛圫QLite锛?  - dwd_content銆乨wd_comment 涓ゅ紶琛紝鎵挎帴甯栧瓙涓庤瘎璁烘暟鎹?- 涓婚鏍囩涓庨闄╁垎绾?  - 瑙勫垯涓诲垽 + DeepSeek 璇箟琛ュ垽涓ょ妯″紡

## 鐜鍑嗗
- 渚濊禆瀹夎
  ```bash
  cd /Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶
  python3 -m pip install -r requirements.txt
  cp .env.example .env
  ```
- 蹇呭～浠ょ墝
  - TIKHUB_TOKEN锛堝皬绾功閾捐矾锛?  - JUSTONEAPI_TOKEN锛堢煡涔庨摼璺級
  - DEEPSEEK_API_KEY锛堝惎鐢ㄨ涔夊垎鏋愭椂锛?- 鍙傝€冿細[ENV.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/docs/ENV.md)

## 蹇€熷紑濮嬶紙姝ｆ枃浼樺厛锛?```bash
# 1) 鍏抽敭璇嶆鏂囨姄鍙?python3 jobs/collect_xhs_fulltext_pipeline.py --keyword evomap --page-start 1 --page-end 3 --max-notes 50

# 2) 鏍囧噯鍖?python3 jobs/normalize_posts.py \
  --input-jsonl data/projects/<project>/raw/YYYYMMDD/collect_xxx_processed.jsonl \
  --output-dir data/projects/<project>/normalized \
  --source xiaohongshu

# 3) 浠诲姟鏁版嵁瀵煎嚭锛堝惈璐熼潰涓庣儹搴︼級
python3 jobs/export_task_datasets.py \
  --input-normalized data/projects/<project>/normalized/YYYYMMDD/normalize_collect_xxx_processed.jsonl \
  --output-dir data/projects/<project>/llm \
  --use-deepseek
```

## 璇勮瀹屾暣鎬ф牎楠屼笌璇箟
- 鏍￠獙鎶ュ憡绀轰緥锛?  - [xhs_comment_validation_...073603_report.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/data/projects/<project>/review/validation/xhs_comment_validation_699e0a06000000001b01d93e_20260302_073603_report.md)
  - [xhs_comment_validation_...073815_report.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/data/projects/<project>/review/validation/xhs_comment_validation_699e0a06000000001b01d93e_20260302_073815_report.md)
- 璇勮璇箟鍒嗘瀽锛圖eepSeek锛?  ```bash
  python3 jobs/analyze_comments_md.py \
    --input-md data/projects/<project>/review/validation/xhs_comment_validation_699e0a06000000001b01d93e_20260302_073603_report.md \
    --use-deepseek
  ```
- 杈撳嚭浜х墿绀轰緥锛?  - [collect_20260302_075614.jsonl](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/data/projects/<project>/review/20260302/collect_20260302_075614.jsonl)
  - [collect_20260302_075740.jsonl](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/data/projects/<project>/review/20260302/collect_20260302_075740.jsonl)

## 甯栧瓙璇箟鍒嗘瀽锛堟儏鎰?+ 淇緸锛?- 闈㈠悜鍘熷 JSONL 鐨勬儏鎰熷垎鏋?  ```bash
  python3 jobs/analyze_sentiment.py \
    --input-jsonl data/projects/<project>/raw/20260301/collect_20260301_081801.jsonl \
    --use-deepseek
  ```
- 闈㈠悜澶勭悊鍚?Markdown 鐨勫缁磋涔?  ```bash
  python3 jobs/analyze_sentiment_md.py \
    --input-md data/projects/<project>/raw/20260302/collect_20260302_052547_processed.md \
    --use-deepseek
  ```
- 杈撳嚭浜х墿绀轰緥锛?  - [collect_20260302_074149.jsonl](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/data/projects/<project>/review/20260302/collect_20260302_074149.jsonl)
- 瀛楁鍖呭惈锛?  - sentiment_label銆乻entiment_score銆乻entiment_method
  - rhetoric[]锛坰arcasm銆亂in_yang銆乻atire銆乺idicule銆乻ensational銆乤ccusation銆乺isk_alert銆乧lickbait銆乶eutral锛?  - stance锛坰upport/oppose/mixed/informational锛夈€乧ertainty锛坔igh/medium/low锛夈€乶egation_flipped

## 鍏ュ簱鍒?DWD锛圫QLite锛?```bash
python3 jobs/load_dwd_from_raw.py \
  --project evomap \
  --platform xiaohongshu \
  --post-input 'data/projects/<project>/raw/20260302/*processed.jsonl' \
  --post-input 'data/projects/<project>/raw/20260302/*detail.jsonl' \
  --comment-input 'data/projects/<project>/review/validation/xhs_comment_validation_*_raw.jsonl'
```
- 琛ㄥ畾涔夛細
  - dwd_content锛氭壙鎺ュ笘瀛愭爣鍑嗗寲涓庤涔夊瓧娈?  - dwd_comment锛氭壙鎺ヨ瘎璁烘牎楠屼笌璇箟瀛楁

## 涓婚鏍囩涓庨闄╁垎绾?```bash
# 瑙勫垯鐗?python3 jobs/build_topic_risk_labels.py \
  --project evomap \
  --platform xiaohongshu \
  --limit 200

# 瑙勫垯 + DeepSeek
python3 jobs/build_topic_risk_labels.py \
  --project evomap \
  --platform xiaohongshu \
  --limit 50 \
  --use-deepseek
```
- 浜х墿锛氭爣绛鹃泦鍚堜笌椋庨櫓绛夌骇锛堝彲杈撳嚭鍒?JSON/CSV锛夛紝鐢ㄤ簬鎶ヨ〃涓庡彲瑙嗗寲銆?
## 鏁版嵁浜х墿绾﹀畾
- 鐩綍锛?  - data/projects/<project>/raw锛氬師濮嬮噰闆嗕笌澶勭悊缁撴灉锛?.jsonl銆?.md锛?  - data/projects/<project>/review锛氬垎鏋愯緭鍑猴紙*.jsonl锛?  - data/projects/<project>/review/validation锛氳瘎璁哄畬鏁存€ф姤鍛婁笌鍘熷锛?_report.md銆?_raw.jsonl锛?  - data/projects/<project>/normalized銆乨ata/task锛氭爣鍑嗗寲涓庝换鍔″鍑?- 鍛藉悕锛?  - collect_YYYYMMDD_HHMMSS.jsonl/md 涓烘椂搴忎骇鐗╋紱鍒嗘瀽涓庡鍑洪伒寰悓鏃ョ洰褰曡惤鐩?
## 瑙勮寖涓庣害瀹氾紙Codex 鎵ц锛?- 鍙傝€冿細[AGENTS.md](file:///Users/Zhuanz1/Desktop/鑸嗘儏鐩戞帶/AGENTS.md)
  - 閲囬泦/璋冭瘯/鏍￠獙閬靛惊 docs/specs 瑙勮寖
  - 椤圭洰鍖栫洰褰曪細data/projects/<project>/...
  - 瀹屾暣鎬ф牎楠屽繀椤讳骇鍑?raw.jsonl + report.md + summary.json锛屽苟鍐欏叆 _meta/runs.jsonl
  - 璇勮閾捐矾锛氬厛鍒楄〃鍚庤鎯咃紝绂佹瓒婄骇
- 浼樺厛妯″潡锛?  - collector/path_manager.py銆乧ollector/run_index.py銆乯obs/validate_xhs_comment_completeness.py
  - 璇箟鍒嗘瀽妯″潡锛歫obs/analyze_sentiment.py銆乯obs/analyze_sentiment_md.py銆乯obs/analyze_comments_md.py

## 骞跺彂涓庣ǔ瀹氭€э紙DeepSeek锛?- 寤鸿涓哄椤圭洰杩愯惀閰嶇疆锛氭渶澶у苟鍙戙€侀檺娴侊紙RPS锛夈€侀噸璇曚笌閫€閬裤€佺啍鏂笌缂撳瓨
- 鏈€绠€鍙傛暟寤鸿锛堝弬鑰?.env锛夛細
  - DEEPSEEK_API_KEY锛堝繀濉級
  - DEEPSEEK_BASE_URL銆丏EEPSEEK_MODEL銆丏EEPSEEK_TIMEOUT
  - 鍙湪鏈嶅姟灞傚鍔狅細MAX_CONCURRENCY銆丷ATE_LIMIT_RPS銆丮AX_RETRIES銆丅ACKOFF_BASE銆丆ACHE_TTL
- 瀹㈡埛灞曠ず鎸囨爣锛堝缓璁帴鍏ワ級锛?  - 鎴愬姛/閿欒/閲嶈瘯鐜囥€佸熬寤惰繜銆佺啍鏂鏁般€侀檷绾у崰姣斻€佺紦瀛樺懡涓巼銆佸崟浣嶆牱鏈垚鏈?
## FAQ
- Q锛氭病鏈?DeepSeek 瀵嗛挜鑳借窇鍚楋紵
  - A锛氬彲浠ャ€傚垎鏋愯剼鏈嚜鍔ㄥ洖閫€鍚彂寮忚鍒欙紝浣嗗缓璁厤缃?DEEPSEEK_API_KEY 鑾峰彇鏇撮珮璐ㄩ噺鍒ゅ畾銆?- Q锛氬浣曡烦杞埌鍏蜂綋甯栧瓙锛?  - A锛氫娇鐢?note_id 鏋勯€狅細https://www.xiaohongshu.com/explore/{note_id}锛屾垨鍦ㄥ鐞嗕骇鐗╀腑鏌ユ壘澶栭摼瀛楁銆?- Q锛氬浣曞仛鍙鍖栵紵
  - A锛氬彲鍩轰簬 README 鐨勭ず渚嬩骇鐗╋紝璇诲彇 JSONL 涓庢姤鍛?Markdown锛屾寜鏈寚鍗楃殑瀛楁鏄犲皠鏋勫缓浠〃鐩樹笌鍒楄〃銆?

## 离线流程（无需真实接口）

```bash
python jobs/load_dwd_from_raw.py --project evomap --platform xiaohongshu
python jobs/run_project_pipeline.py --project evomap --cycles 1
python jobs/build_dashboard_snapshot.py --project evomap
```

网页默认优先读取：
- `data/projects/evomap/review/common/dashboard/dashboard_snapshot.json`
读取失败时回退 mock，不影响界面展示。
