# EvoMap 灏忕孩涔?E2E 浣跨敤鏂囨。锛堢渷 Token 鐗堬級

鐩爣锛氫竴娆℃祦绋嬪畬鎴?1. 鍏抽敭璇嶆悳绱㈠苟鎶撳彇甯栧瓙姝ｆ枃  
2. 鎷夊彇璇勮锛堜竴绾?浜岀骇锛? 
3. 骞跺彂 DeepSeek 鍒嗘瀽  
4. 浜у嚭椤圭洰绾ф姤鍛婏紙`data/projects/evomap/review/...`锛?
---

## 0. 鍓嶇疆鏉′欢

- 宸查厤缃?`.env`锛?  - `TIKHUB_TOKEN`
  - `DEEPSEEK_API_KEY`
- 杩愯鐩綍锛氫粨搴撴牴鐩綍锛坄鑸嗘儏鐩戞帶/鑸嗘儏鐩戞帶`锛?
---

## 1. 姝ｆ枃鎶撳彇锛堣嚜鍔ㄦ鎹燂紝閬垮厤鐧借€楋級

```powershell
python jobs/collect_xhs_fulltext_pipeline.py `
  --keyword evomap `
  --page-start 1 `
  --page-end 200 `
  --max-notes 10000 `
  --max-empty-pages 5 `
  --max-fail-pages 3
```

璇存槑锛?- `--max-empty-pages 5`锛氬嚭鐜拌繛缁?5 椤电┖缁撴灉鍚庤嚜鍔ㄥ仠姝€?- `--max-fail-pages 3`锛氳繛缁?3 椤佃姹傚け璐ュ悗鑷姩鍋滄銆?- 杩欎袱涓弬鏁版槸鏈浼樺寲閲嶇偣锛岀敤浜庨槻姝⑩€滄壂寰堝鏃犳晥椤碘€濄€?
浜х墿绀轰緥锛?- `data/projects/<project>/raw/YYYYMMDD/collect_YYYYMMDD_HHMMSS_processed.jsonl`
- `data/projects/<project>/raw/YYYYMMDD/collect_YYYYMMDD_HHMMSS_processed.md`

---

## 2. 甯栧瓙姝ｆ枃 DeepSeek 鍒嗘瀽

```powershell
python jobs/analyze_sentiment_md.py `
  --input-md data/projects/<project>/raw/YYYYMMDD/collect_YYYYMMDD_HHMMSS_processed.md `
  --use-deepseek
```

浜х墿锛?- `data/projects/<project>/review/YYYYMMDD/collect_*.jsonl`

---

## 3. 璇勮鎶撳彇 + 骞跺彂 DeepSeek锛堟寜甯栧瓙鎵归噺锛?
涓嬮潰鑴氭湰浼氾細
- 浠?`*_processed.jsonl` 璇诲彇 note_id
- 瀵规瘡涓?note_id 鎵ц璇勮瀹屾暣鎬ф姄鍙?- 瀵硅瘎璁哄仛骞跺彂 DeepSeek 鍒嗘瀽

```powershell
$processed = "data/projects/<project>/raw/YYYYMMDD/collect_YYYYMMDD_HHMMSS_processed.jsonl"
$noteIds = Get-Content $processed -Encoding UTF8 | ForEach-Object {
  $o = $_ | ConvertFrom-Json
  $o.note_id
} | Where-Object { $_ -and $_.Trim() -ne "" } | Select-Object -Unique

foreach ($nid in $noteIds) {
  python jobs/validate_xhs_comment_completeness.py --note-id $nid --output-dir data/projects/<project>/review/validation

  $raw = Get-ChildItem data/projects/<project>/review/validation -Filter "xhs_comment_validation_${nid}_*_raw.jsonl" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1 -ExpandProperty FullName

  if ($raw) {
    python jobs/analyze_note_comments_sentiment.py `
      --note-id $nid `
      --raw-jsonl $raw `
      --output-dir data/projects/<project>/review/comment_sentiment `
      --workers 8 `
      --retries 1
  }
}
```

璇勮鍒嗘瀽浜х墿锛?- `data/projects/<project>/review/comment_sentiment/note_<note_id>_comment_sentiment_<run_id>_report.md`

---

## 4. 鍏ュ簱鍒伴」鐩?DWD锛堝唴瀹?+ 璇勮锛?
```powershell
python jobs/load_dwd_from_raw.py `
  --project evomap `
  --platform xiaohongshu `
  --post-input "data/projects/<project>/raw/YYYYMMDD/collect_YYYYMMDD_HHMMSS_processed.jsonl" `
  --comment-input "data/projects/<project>/review/validation/xhs_comment_validation_*_raw.jsonl"
```

---

## 5. 鐢熸垚鏈€缁堥」鐩骇鎶ュ憡锛堜綘瑕佺殑璺緞椋庢牸锛?
```powershell
python jobs/evaluate_sentiment_dwd.py `
  --project evomap `
  --platform xiaohongshu `
  --content-limit 1000 `
  --comment-limit 5000 `
  --workers 8 `
  --retries 1
```

杈撳嚭璺緞妯″紡锛?- `data/projects/evomap/review/xiaohongshu/sentiment_eval_validation/YYYYMMDD/evomap_xiaohongshu_sentiment_eval_validation_review_<run_id>.md`

杩欏氨鏄綘缁欏嚭鐨勭洰鏍囪矾寰勯鏍硷紝渚嬪锛?- `data/projects/evomap/review/xiaohongshu/sentiment_eval_validation/20260302/evomap_xiaohongshu_sentiment_eval_validation_review_20260302_091135.md`

---

## 鎺ㄨ崘鎵ц绛栫暐锛堥伩鍏嶆氮璐癸級

1. 鍏堣窇 1-10 椤靛皬鏍锋湰锛岀‘璁ゆ帴鍙ｇ姸鎬佸啀鎵╁ぇ鑼冨洿銆? 
2. 姝ｆ枃鎶撳彇濮嬬粓寮€鍚?`--max-empty-pages` 涓?`--max-fail-pages`銆? 
3. 璇勮榛樿鍙窇褰撴棩鏂版姄鐨?note_id锛屼笉鍥炴壂鍘嗗彶鍏ㄩ噺銆? 
4. DeepSeek 鐢ㄥ苟鍙戜絾闄愬埗 `workers`锛堝缓璁?6-10锛夛紝閬垮厤鐬椂澶辫触閲嶈瘯鏀惧ぇ鎴愭湰銆?

