# 鏁版嵁浜х墿绾﹀畾

## 鐩綍
- `data/projects/<project>/raw/YYYYMMDD/`锛氬師濮嬫姄鍙栦骇鐗?- `data/projects/<project>/review/YYYYMMDD/`锛氬鐞嗗悗浜х墿
- `data/projects/<project>/normalized/YYYYMMDD/`锛氭爣鍑嗗寲浜х墿锛堢粺涓€瀛楁锛?- `data/projects/<project>/llm/llm_input/YYYYMMDD/`锛歀LM 璇箟璇嗗埆杈撳叆闆?- `data/projects/<project>/llm/sentiment/YYYYMMDD/`锛氳礋闈㈠笘瀛愮粨鏋滈泦
- `data/projects/<project>/llm/traffic/YYYYMMDD/`锛氱儹搴?娴侀噺鍒嗘瀽缁撴灉闆?
## 甯歌鏂囦欢
- `collect_*.jsonl`锛氭煇娆℃姄鍙栫殑鍘熷璁板綍
- `collect_*_detail.jsonl`锛氳鎯呮姄鍙栧師濮嬭褰?- `collect_*_processed.jsonl`锛氬鐞嗗悗鐨勮寮忕粨鏋?- `collect_*_processed.json`锛氬鐞嗗悗姹囨€?- `collect_*_processed.md`锛氫究浜庨槄璇荤殑鏂囨湰瀵煎嚭
- `*_dedup.json` / `*_dedup.jsonl`锛氭寜 `note_id` 鍘婚噸缁撴灉

## 瀛楁寤鸿
- 鍘熷璁板綍淇濈暀锛歚endpoint`銆乣params`銆乣response`銆乣collected_at`
- 澶勭悊缁撴灉淇濈暀锛歚note_id`銆乣title`銆乣content_text`銆乣full_text_ready`銆佷簰鍔ㄥ瓧娈?- 鏍囧噯鍖栫粨鏋滀繚鐣欙細
  - `doc_id`銆乣source`銆乣platform_post_id`銆乣url`
  - `title`銆乣content_full`銆乣content_clean`銆乣published_at`
  - `engagement`锛坄views/likes/comments/shares/collects`锛?  - `crawl_id`銆乣ingested_at`
- 浠诲姟灞傚缓璁細
  - `llm_input`锛歚doc_id`銆乣url`銆乣title`銆乣content_full`銆乣engagement`
  - `negative_posts`锛歚negative_score`銆乣risk_level`銆乣reason_tags`銆乣evidence_spans`
  - `hot_posts`锛歚engagement_score`銆乣negative_hint`銆乣negative_score`

