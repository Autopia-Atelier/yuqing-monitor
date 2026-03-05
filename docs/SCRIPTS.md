# 鑴氭湰璇存槑

## `jobs/collect_xhs_fulltext_pipeline.py`
- 鐩爣锛氭鏂囦紭鍏堟姄鍙栥€?- 杈撳叆锛歚keyword`锛堝彲浜や簰杈撳叆锛夈€侀〉鐮佽寖鍥淬€乣max_notes`銆?- 姝㈡崯鍙傛暟锛?  - `--max-empty-pages`锛氬嚭鐜拌繛缁┖椤靛悗鑷姩鍋滄锛堥粯璁?5锛? 涓哄叧闂級
  - `--max-fail-pages`锛氳繛缁け璐ラ〉杈惧埌闃堝€煎悗鍋滄锛堥粯璁?3锛? 涓哄叧闂級
- 娴佺▼锛氭悳绱?-> `note_id` 鍘婚噸 -> 璇︽儏琛ュ叏 -> 澶勭悊杈撳嚭銆?- 杈撳嚭锛歚collect_*.jsonl`銆乣*_detail.jsonl`銆乣*_processed.jsonl/json/md`銆?
## `jobs/collect_xhs_keyword_dedup.py`
- 鐩爣锛氬垎椤垫姄鍙栧苟鎸?`note_id` 鍘婚噸銆?- 杈撳叆锛歚keyword`銆乣page-start`銆乣page-end`銆?- 杈撳嚭锛氬垎椤靛師濮嬨€佸幓閲?JSON銆佸幓閲?JSONL銆?
## `jobs/collect_30m.py`
- 鐩爣锛氶€氱敤瀹氭椂閲囬泦锛堝惈浜屾璇勮鑳藉姏锛夈€?- 杈撳叆锛氬叧閿瘝鏂囦欢銆佸钩鍙般€佸垎椤点€佽瘎璁洪樁娈靛弬鏁般€?- 鐗规€э細澶辫触鍒嗙骇銆?02 鐔旀柇銆佽瘎璁哄洖閫€璺敱銆?
## `jobs/raw_jsonl_to_md.py`
- 鐩爣锛氬師濮?JSONL 杞?Markdown銆?- 璇存槑锛氫繚鐣欏師濮嬪搷搴旓紝涓嶅仛鎽樿鍒ゆ柇銆?
## `jobs/collect_zhihu.py`
- 鐩爣锛氳皟鐢?JustOneAPI 鐨勭煡涔庣鐐广€?- 妯″紡锛歚search`銆乣answer-list`銆乣column-article-list`銆乣column-article-detail`銆?
## `jobs/analyze_sentiment.py`
- 鐩爣锛氬鎶撳彇缁撴灉鍋氭儏鎰熸爣娉ㄣ€?- 妯″紡锛氬叧閿瘝瑙勫垯锛堥粯璁わ級鎴?DeepSeek锛堝彲閫夛級銆?
## `jobs/analyze_sentiment_md.py`
- 鐩爣锛氬澶勭悊杩囩殑 Markdown 甯栧瓙鍋氬缁磋涔夎瘑鍒紙鏁存鏂囨湰锛屼笉浠呮爣棰橈級銆?- 杈撳叆锛歚--input-md data/projects/<project>/raw/YYYYMMDD/collect_*_processed.md`锛宍--use-deepseek`锛堝惎鐢?DeepSeek锛?- 杈撳嚭锛歚data/projects/<project>/review/YYYYMMDD/collect_*.jsonl`
- 瀛楁锛歚sentiment_label`銆乣sentiment_score`銆乣sentiment_method`銆乣rhetoric[]`銆乣stance`銆乣certainty`銆乣negation_flipped`銆乣text`

## `jobs/analyze_comments_md.py`
- 鐩爣锛氳В鏋愨€滆瘎璁哄畬鏁存€ч獙璇佹姤鍛娾€滿arkdown涓殑璇勮棰勮锛屽苟鍋氳瘎璁鸿涔夎瘑鍒€?- 杈撳叆锛歚--input-md data/projects/<project>/review/validation/xhs_comment_validation_*_report.md`锛宍--use-deepseek`
- 杈撳嚭锛歚data/projects/<project>/review/YYYYMMDD/collect_*.jsonl`
- 瀛楁锛歚comment_id`銆乣matched`銆乣detail_ok`銆乣like_count`銆乣sentiment_label`銆乣sentiment_score`銆乣rhetoric[]`銆乣stance`銆乣certainty`銆乣negation_flipped`銆乣text`
## `jobs/normalize_posts.py`
- 鐩爣锛氬皢鎶撳彇/澶勭悊浜х墿缁熶竴鎴愭爣鍑嗗瓧娈碉紝渚夸簬涓嬫父浠诲姟鍔犲伐銆?- 杈撳叆锛歚--input-jsonl`锛堝缓璁紶 `collect_*_processed.jsonl`锛夈€?- 杈撳嚭锛歚data/projects/<project>/normalized/YYYYMMDD/normalize_<input_stem>.jsonl`銆?- 鍏抽敭瀛楁锛歚doc_id`銆乣url`銆乣content_full`銆乣content_clean`銆乣engagement`銆?
## `jobs/export_task_datasets.py`
- 鐩爣锛氫粠鏍囧噯鍖栦骇鐗╁鍑轰换鍔℃暟鎹泦銆?- 杈撳叆锛歚--input-normalized`锛坄normalize_*.jsonl`锛夈€?- 杈撳嚭锛?  - `data/projects/<project>/llm/llm_input/YYYYMMDD/llm_input_*.jsonl`
  - `data/projects/<project>/llm/sentiment/YYYYMMDD/negative_posts_*.jsonl`
  - `data/projects/<project>/llm/traffic/YYYYMMDD/hot_posts_*.jsonl`
- 鐗规€э細鍙€?`--use-deepseek` 瀵瑰€欓€夎礋闈㈠笘鍋氬鍒ゃ€?
