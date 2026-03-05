# TikHub 小红书 & 知乎 API 端点文档（从 openapi.json 提取）

源：`https://api.tikhub.io/openapi.json`

## 全局鉴权
- Header: `Authorization: Bearer <token>`
- 绝大多数接口返回统一 `ResponseModel`，错误为 422 参数校验错误。

## 小红书（Xiaohongshu）
### `GET /api/v1/xiaohongshu/app/extract_share_info`
- 标签: `Xiaohongshu-App-API`
- 摘要: 提取分享链接信息/Extract share link info
- Query参数: `share_link`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_note_comments`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取笔记评论/Get note comments
- Query参数: `note_id`(必填){string}, `start`{string}, `sort_strategy`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_note_info`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取笔记信息 V1/Get note info V1
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_note_info_v2`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取笔记信息 V2 (蒲公英商家后台)/Get note info V2 (Pugongying Business Backend)
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_notes_by_topic`
- 标签: `Xiaohongshu-App-API`
- 摘要: [已弃用/Deprecated] 根据话题标签获取作品/Get notes by topic
- Query参数: `page_id`(必填){string}, `first_load_time`(必填){string}, `sort`{string}, `session_id`{string}, `last_note_ct`{string}, `last_note_id`{string}, `cursor_score`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_product_detail`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取商品详情/Get product detail
- Query参数: `sku_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_sub_comments`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取子评论/Get sub comments
- Query参数: `note_id`(必填){string}, `comment_id`(必填){string}, `start`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_user_id_and_xsec_token`
- 标签: `Xiaohongshu-App-API`
- 摘要: 从分享链接中提取用户ID和xsec_token/Extract user ID and xsec_token from share link
- Query参数: `share_link`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_user_info`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取用户信息/Get user info
- Query参数: `user_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_user_notes`
- 标签: `Xiaohongshu-App-API`
- 摘要: 获取用户作品列表/Get user notes
- Query参数: `user_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/get_video_note_info`
- 标签: `Xiaohongshu-App-API`
- 摘要: [已弃用/Deprecated] 获取视频笔记信息 V1/ Get video note info V1
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/search_notes`
- 标签: `Xiaohongshu-App-API`
- 摘要: 搜索笔记/Search notes
- Query参数: `keyword`(必填){string}, `page`(必填){integer}, `search_id`{string}, `session_id`{string}, `sort_type`{string}, `filter_note_type`{string}, `filter_note_time`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/search_notes_v2`
- 标签: `Xiaohongshu-App-API`
- 摘要: [已弃用/Deprecated] 搜索笔记 V2/Search notes V2
- Query参数: `keyword`(必填){string}, `page`{integer}, `sort`{string}, `noteType`{string}, `noteTime`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/search_products`
- 标签: `Xiaohongshu-App-API`
- 摘要: 搜索商品/Search products
- Query参数: `keyword`(必填){string}, `page`(必填){integer}, `search_id`{string}, `session_id`{string}, `sort`{string}, `scope`{string}, `service_guarantee`{string}, `min_price`{string}, `max_price`{string}, `super_promotion`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app/search_users`
- 标签: `Xiaohongshu-App-API`
- 摘要: [已弃用/Deprecated] 搜索用户/Search users
- Query参数: `keyword`(必填){string}, `page`(必填){integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_creator_hot_inspiration_feed`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取创作者热点灵感列表/Get creator hot inspiration feed
- Query参数: `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_creator_inspiration_feed`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取创作者推荐灵感列表/Get creator inspiration feed
- Query参数: `cursor`{string}, `tab`{integer}, `source`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_image_note_detail`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取图文笔记详情/Get image note detail
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_mixed_note_detail`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取首页推荐流笔记详情/Get mixed note detail from feed
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_note_comments`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取笔记评论列表/Get note comments
- Query参数: `note_id`{string}, `share_text`{string}, `cursor`{string}, `index`{integer}, `sort_strategy`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_note_sub_comments`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取笔记二级评论列表/Get note sub comments
- Query参数: `note_id`{string}, `share_text`{string}, `comment_id`(必填){string}, `cursor`{string}, `index`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_product_detail`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取商品详情/Get product detail
- Query参数: `sku_id`(必填){string}, `source`{string}, `pre_page`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_product_recommendations`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取商品推荐列表/Get product recommendations
- Query参数: `sku_id`(必填){string}, `cursor_score`{string}, `region`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_product_review_overview`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取商品评论总览/Get product review overview
- Query参数: `sku_id`(必填){string}, `tab`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_product_reviews`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取商品评论列表/Get product reviews
- Query参数: `sku_id`(必填){string}, `page`{integer}, `sort_strategy_type`{integer}, `share_pics_only`{integer}, `from_page`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_topic_feed`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取话题笔记列表/Get topic feed
- Query参数: `page_id`(必填){string}, `sort`{string}, `cursor_score`{string}, `last_note_id`{string}, `last_note_ct`{string}, `session_id`{string}, `first_load_time`{string}, `source`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_topic_info`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取话题详情/Get topic info
- Query参数: `page_id`(必填){string}, `source`{string}, `note_id`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_user_faved_notes`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取用户收藏笔记列表/Get user faved notes
- Query参数: `user_id`{string}, `share_text`{string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_user_info`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取用户信息/Get user info
- Query参数: `user_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_user_posted_notes`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取用户笔记列表/Get user posted notes
- Query参数: `user_id`{string}, `share_text`{string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/get_video_note_detail`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 获取视频笔记详情/Get video note detail
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/search_groups`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 搜索群聊/Search groups
- Query参数: `keyword`(必填){string}, `page_no`{integer}, `search_id`{string}, `source`{string}, `is_recommend`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/search_images`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 搜索图片/Search images
- Query参数: `keyword`(必填){string}, `page`{integer}, `search_id`{string}, `search_session_id`{string}, `word_request_id`{string}, `source`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/search_notes`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 搜索笔记/Search notes
- Query参数: `keyword`(必填){string}, `page`{integer}, `sort_type`{string}, `note_type`{string}, `time_filter`{string}, `search_id`{string}, `search_session_id`{string}, `source`{string}, `ai_mode`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/search_products`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 搜索商品/Search products
- Query参数: `keyword`(必填){string}, `page`{integer}, `search_id`{string}, `source`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/app_v2/search_users`
- 标签: `Xiaohongshu-App-V2-API`
- 摘要: 搜索用户/Search users
- Query参数: `keyword`(必填){string}, `page`{integer}, `search_id`{string}, `source`{string}
- Body: 无

### `POST /api/v1/xiaohongshu/web/get_home_recommend`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取首页推荐/Get home recommend
- Query参数: 无
- Body: application/json (必填); schema=#/components/schemas/GetHomeFeedRequest

### `GET /api/v1/xiaohongshu/web/get_note_comment_replies`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记评论回复 V1/Get note comment replies V1
- Query参数: `note_id`(必填){string}, `comment_id`(必填){string}, `lastCursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_note_comments`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记评论 V1/Get note comments V1
- Query参数: `note_id`(必填){string}, `lastCursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_note_id_and_xsec_token`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 通过分享链接获取小红书的Note ID 和 xsec_token/Get Xiaohongshu Note ID and xsec_token by share link
- Query参数: `share_text`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_note_info_v2`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记信息 V2/Get note info V2
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_note_info_v4`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记信息 V4/Get note info V4
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `POST /api/v1/xiaohongshu/web/get_note_info_v5`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记信息 V5 (自带Cookie)/Get note info V5 (Self-provided Cookie)
- Query参数: 无
- Body: application/json (必填); schema=#/components/schemas/GetNoteInfoV5Request

### `GET /api/v1/xiaohongshu/web/get_note_info_v7`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取笔记信息 V7/Get note info V7
- Query参数: `note_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_product_info`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取小红书商品信息/Get Xiaohongshu product info
- Query参数: `share_text`{string}, `item_id`{string}, `xsec_token`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_user_info`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取用户信息 V1/Get user info V1
- Query参数: `user_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_user_info_v2`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取用户信息 V2/Get user info V2
- Query参数: `user_id`{string}, `share_text`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_user_notes_v2`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取用户的笔记 V2/Get user notes V2
- Query参数: `user_id`(必填){string}, `lastCursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/get_visitor_cookie`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 获取游客Cookie/Get visitor cookie
- Query参数: `proxy`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/search_notes`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 搜索笔记/Search notes
- Query参数: `keyword`(必填){string}, `page`{integer}, `sort`{string}, `noteType`{string}, `noteTime`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/search_notes_v3`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 搜索笔记 V3/Search notes V3
- Query参数: `keyword`(必填){string}, `page`{integer}, `sort`{string}, `noteType`{string}, `noteTime`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web/search_users`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 搜索用户/Search users
- Query参数: `keyword`(必填){string}, `page`{integer}
- Body: 无

### `POST /api/v1/xiaohongshu/web/sign`
- 标签: `Xiaohongshu-Web-API`
- 摘要: 小红书Web签名/Xiaohongshu Web sign
- Query参数: 无
- Body: application/json (必填); schema=#/components/schemas/XhsWebSignRequestModel

### `GET /api/v1/xiaohongshu/web_v2/fetch_feed_notes`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取单一笔记和推荐笔记 V1 (已弃用)/Fetch one note and feed notes V1 (deprecated)
- Query参数: `note_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_feed_notes_v2`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取单一笔记和推荐笔记 V2/Fetch one note and feed notes V2(v2稳定, 推荐使用此接口)
- Query参数: `note_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_feed_notes_v3`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取单一笔记和推荐笔记 V3/Fetch one note and feed notes V3(通过短链获取笔记详情)
- Query参数: `short_url`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_feed_notes_v4`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取单一笔记和推荐笔记 V4 (互动量有延迟)/Fetch one note and feed notes V4 (interaction volume has a delay)
- Query参数: `note_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_feed_notes_v5`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取单一笔记和推荐笔记 V5 (互动量有缺失)/Fetch one note and feed notes V5 (interaction volume has a missing)
- Query参数: `note_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_follower_list`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取用户粉丝列表/Fetch follower list
- Query参数: `user_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_following_list`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取用户关注列表/Fetch following list
- Query参数: `user_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_home_notes`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取Web用户主页笔记/Fetch web user profile notes
- Query参数: `user_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_home_notes_app`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取App用户主页笔记/Fetch App user home notes
- Query参数: `user_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_hot_list`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取小红书热榜/Fetch Xiaohongshu hot list
- Query参数: 无
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_note_comments`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取笔记评论/Fetch note comments
- Query参数: `note_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_note_image`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取小红书笔记图片/Fetch Xiaohongshu note image
- Query参数: `note_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_product_list`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取小红书商品列表/Fetch Xiaohongshu product list
- Query参数: `user_id`(必填){string}, `page`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_search_notes`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取搜索笔记/Fetch search notes
- Query参数: `keywords`(必填){string}, `page`{integer}, `sort_type`{string}, `note_type`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_search_users`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取搜索用户/Fetch search users
- Query参数: `keywords`(必填){string}, `page`{integer}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_sub_comments`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取子评论/Fetch sub comments
- Query参数: `note_id`(必填){string}, `comment_id`(必填){string}, `cursor`{string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_user_info`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取用户信息/Fetch user info
- Query参数: `user_id`(必填){string}
- Body: 无

### `GET /api/v1/xiaohongshu/web_v2/fetch_user_info_app`
- 标签: `Xiaohongshu-Web-V2-API`
- 摘要: 获取App用户信息/Fetch App user info
- Query参数: `user_id`(必填){string}
- Body: 无


## 知乎（Zhihu）
### `GET /api/v1/zhihu/web/fetch_ai_search`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎AI搜索/Get Zhihu AI Search
- Query参数: `message_content`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_ai_search_result`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎AI搜索结果/Get Zhihu AI Search Result
- Query参数: `message_id`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_article_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎文章搜索V3/Get Zhihu Article Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}, `show_all_topics`{integer}, `search_source`{string}, `search_hash_id`{string}, `vertical`{string}, `sort`{string}, `time_interval`{string}, `vertical_info`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_article_detail`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎专栏文章详情/Get Zhihu Column Article Detail
- Query参数: `article_id`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_articles`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎专栏文章列表/Get Zhihu Column Articles
- Query参数: `column_id`(必填){string}, `limit`{string}, `offset`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_comment_config`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎专栏评论区配置/Get Zhihu Column Comment Config
- Query参数: `article_id`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_recommend`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎相似专栏推荐/Get Zhihu Similar Column Recommend
- Query参数: `article_id`(必填){string}, `limit`{string}, `offset`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_relationship`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎专栏文章互动关系/Get Zhihu Column Article Relationship
- Query参数: `article_id`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_column_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎专栏搜索V3/Get Zhihu Column Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}, `search_hash_id`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_comment_v5`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎评论区V5/Get Zhihu Comment V5
- Query参数: `answer_id`(必填){string}, `order_by`{string}, `limit`{string}, `offset`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_ebook_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎电子书搜索V3/Get Zhihu Ebook Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}, `search_hash_id`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_hot_list`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎首页热榜/Get Zhihu Hot List
- Query参数: `limit`{string}, `desktop`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_hot_recommend`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎首页推荐/Get Zhihu Hot Recommend
- Query参数: `offset`{string}, `page_number`{string}, `session_token`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_preset_search`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎搜索预设词/Get Zhihu Preset Search
- Query参数: 无
- Body: 无

### `GET /api/v1/zhihu/web/fetch_question_answers`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎问题回答列表/Get Zhihu Question Answers
- Query参数: `question_id`(必填){string}, `cursor`{string}, `limit`{integer}, `offset`{integer}, `order`{string}, `session_id`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_recommend_followees`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎推荐关注列表/Get Zhihu Recommend Followees
- Query参数: 无
- Body: 无

### `GET /api/v1/zhihu/web/fetch_salt_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎盐选内容搜索V3/Get Zhihu Salt Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}, `search_hash_id`{string}
- Body: 无

### `POST /api/v1/zhihu/web/fetch_scholar_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎论文搜索V3/Get Zhihu Scholar Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}
- Body: application/json; schema=inline

### `GET /api/v1/zhihu/web/fetch_search_recommend`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎搜索发现/Get Zhihu Search Recommend
- Query参数: 无
- Body: 无

### `GET /api/v1/zhihu/web/fetch_search_suggest`
- 标签: `Zhihu-Web-API`
- 摘要: 知乎搜索预测词/Get Zhihu Search Suggest
- Query参数: `keyword`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_sub_comment_v5`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎子评论区V5/Get Zhihu Sub Comment V5
- Query参数: `comment_id`(必填){string}, `order_by`{string}, `limit`{string}, `offset`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_topic_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎话题搜索V3/Get Zhihu Topic Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_follow_collections`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户关注的收藏/Get Zhihu User Follow Collections
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_follow_columns`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户订阅的专栏/Get Zhihu User Columns
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_follow_questions`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户关注的问题/Get Zhihu User Follow Questions
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_follow_topics`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户关注的话题/Get Zhihu User Follow Topics
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_followees`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户关注列表/Get Zhihu User Following
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_followers`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户粉丝列表/Get Zhihu User Followers
- Query参数: `user_url_token`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_info`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户信息/Get Zhihu User Info
- Query参数: `user_url_token`(必填){string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_user_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎用户搜索V3/Get Zhihu User Search V3
- Query参数: `keyword`(必填){string}, `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_video_list`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎首页视频榜/Get Zhihu Video List
- Query参数: `offset`{string}, `limit`{string}
- Body: 无

### `GET /api/v1/zhihu/web/fetch_video_search_v3`
- 标签: `Zhihu-Web-API`
- 摘要: 获取知乎视频搜索V3/Get Zhihu Video Search V3
- Query参数: `keyword`(必填){string}, `limit`{string}, `offset`{string}, `search_hash_id`{string}
- Body: 无

