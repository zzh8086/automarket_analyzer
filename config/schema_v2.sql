-- ============================================================
-- 澳洲/泰国新能源SUV用户洞察系统 — 数据库 Schema V2
-- ============================================================
-- 迁移方式: 全量重建 (DROP + CREATE + 重新导入)
-- 旧表: posts, post_topics, post_mentions, purchase_meta, posts_fts,
--       agg_brand_topic_sentiment
-- 新表: content_units, content_topics, content_mentions,
--       purchase_meta, vehicle_specs, vehicle_prices,
--       feature_aliases, feature_discussion_summary, content_fts
-- 删除: agg_brand_topic_sentiment (改为查询缓存)
-- ============================================================

-- ============================
-- 1. 核心内容表
-- ============================
CREATE TABLE content_units (
    id          INTEGER PRIMARY KEY,       -- 自增，替代旧 posts.id
    market      TEXT    NOT NULL,          -- 'au' | 'th'
    source_type TEXT    NOT NULL,          -- 'forum_post' | 'dealer_feedback' | 'chat_message' | 'youtube_comment'
    source_id   TEXT    NOT NULL,          -- 原始数据源唯一标识 (原 shortLink)
    content     TEXT    NOT NULL,          -- 正文全文 (多语言)
    content_tokenized TEXT,                -- AI分词后文本 (非英文场景; 英文留NULL)
    content_preview TEXT,                  -- 前200字符快照
    lang        TEXT    DEFAULT 'en',      -- 'en' | 'th' | 'mixed'
    author      TEXT,                      -- 作者/发言人 (脱敏后)
    date        DATE    NOT NULL,          -- ISO 8601 (YYYY-MM-DD)
    fetch_date  DATE,                      -- 数据抓取日期
    signal_score REAL   DEFAULT 0.5,       -- 信号分 (0-1, 综合评估)
    intent      TEXT,                      -- 统一意图枚举 (见下方注释)
    source_metadata JSON,                  -- 数据源特有字段 + AI提取结果
    UNIQUE(source_type, source_id)         -- 去重键
);

-- intent 枚举值 (V2 统一版):
--   awareness       — 刚知道品牌/车型
--   consideration   — 比较/做功课
--   evaluation      — 试驾/谈价格
--   purchase        — 刚下单/等交车
--   early_ownership — 提车3个月内
--   long_term_ownership — 一年以上
--   repurchase      — 回购/增购
--   complaint       — 投诉/吐槽
--   praise          — 赞赏/推荐
--   advice          — 给他人建议/经验分享
--   info_sharing    — 信息分享 (新闻/数据/政策)
--   speculation     — 推测/传言

-- source_metadata JSON 结构按 source_type 约定，详见
--   source_metadata_schemas.json

CREATE INDEX idx_cu_market ON content_units(market);
CREATE INDEX idx_cu_source_type ON content_units(source_type);
CREATE INDEX idx_cu_date ON content_units(date);
CREATE INDEX idx_cu_market_date ON content_units(market, date);
CREATE INDEX idx_cu_market_source ON content_units(market, source_type);
CREATE INDEX idx_cu_signal ON content_units(signal_score);

-- ============================
-- 2. 话题标签表
-- ============================
CREATE TABLE content_topics (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    content_unit_id  INTEGER NOT NULL REFERENCES content_units(id) ON DELETE CASCADE,
    tag              TEXT    NOT NULL,     -- 标签ID (见 tag_schema.json)
    sentiment        TEXT    NOT NULL,     -- positive | negative | neutral | mixed
    weight           TEXT    DEFAULT 'primary',  -- primary | secondary
    tag_source       TEXT    DEFAULT 'rule',     -- subratings | rule | ai | hybrid
    topic_metadata   JSON,                 -- 扩展字段:
                                           --   sentiment_targets: 情感指向的具体配置
                                           --   affected_features: 涉及的车辆配置项
                                           --   severity: safety | usability | cosmetic
                                           --   ai_confidence: AI判断置信度 (仅source=ai时)
    UNIQUE(content_unit_id, tag)
);

CREATE INDEX idx_ct_tag ON content_topics(tag);
CREATE INDEX idx_ct_sentiment ON content_topics(tag, sentiment);
CREATE INDEX idx_ct_cuid ON content_topics(content_unit_id);

-- ============================
-- 3. 车型提及表
-- ============================
CREATE TABLE content_mentions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    content_unit_id  INTEGER NOT NULL REFERENCES content_units(id) ON DELETE CASCADE,
    model_key        TEXT    NOT NULL,     -- 指向 vehicle_registry.json canonical
    relation         TEXT    DEFAULT 'reference',  -- favors | dismisses | cross_shopping
                                           -- | compared_against | mentioned
    mention_metadata JSON,                 -- 扩展字段:
                                           --   comparison_outcome: preferred | rejected | neutral
                                           --   win_reason: 取胜原因 (配置/价格/品牌等)
                                           --   win_reason_feature: 取胜的具体配置
                                           --   context_price_point: 用户提到的价位
    UNIQUE(content_unit_id, model_key)
);

CREATE INDEX idx_cm_model ON content_mentions(model_key);
CREATE INDEX idx_cm_cuid ON content_mentions(content_unit_id);

-- ============================
-- 4. 购买元数据 (仅 ProductReview)
-- ============================
CREATE TABLE purchase_meta (
    content_unit_id INTEGER PRIMARY KEY REFERENCES content_units(id) ON DELETE CASCADE,
    price_aud       REAL,
    badge           TEXT,
    condition       TEXT,
    year            TEXT
);

-- ============================
-- 5. 车型配置表 (从 Configdata/*.yaml 加载)
-- ============================
CREATE TABLE vehicle_specs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name  TEXT    NOT NULL,         -- 与 vehicle_registry.json 一致
    display_name    TEXT    NOT NULL,         -- 前端展示
    brand           TEXT    NOT NULL,
    category        TEXT    NOT NULL,         -- EV | PHEV | Hybrid | ICE
    segment         TEXT    NOT NULL,         -- compact_suv | mid_size_suv | large_suv | sedan | pickup
    market          TEXT    NOT NULL,         -- 'au' | 'th'
    market_position TEXT,                     -- 市场定位描述
    target_price_range_low  REAL,
    target_price_range_high REAL,
    notes           TEXT,                     -- 全系通用备注
    source_document TEXT,                     -- 数据来源 PDF 文件名 (如 'Zeekr 7x-brochure-200825-web.pdf')
    data_verified_by TEXT,                    -- 数据核实人
    last_verified_date DATE,                  -- 最后核实日期
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(canonical_name, market)
);

CREATE INDEX idx_vs_brand ON vehicle_specs(brand);
CREATE INDEX idx_vs_market ON vehicle_specs(market);
CREATE INDEX idx_vs_segment ON vehicle_specs(segment);

-- 版本/变体表 (1 vehicle_spec : N variants)
CREATE TABLE vehicle_variants (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    spec_id         INTEGER NOT NULL REFERENCES vehicle_specs(id) ON DELETE CASCADE,
    variant_name    TEXT    NOT NULL,         -- 'Premium RWD' | 'Long Range AWD' 等
    price_aud       REAL,                     -- 不含上路费指导价
    price_note      TEXT,                     -- 价格备注
    drivetrain      TEXT,                     -- RWD | FWD | AWD | 4WD
    battery_kwh     REAL,                     -- 可用电池容量
    range_wltp_km   REAL,                     -- WLTP 续航
    acceleration_0_100 REAL,                  -- 百公里加速 (秒)
    top_speed_kmh   REAL,
    dc_charge_kw    REAL,                     -- 最大快充功率
    seating         INTEGER DEFAULT 5,
    tow_capacity_kg REAL,                     -- 最大拖拽 (braked)
    ground_clearance_mm REAL,
    boot_space_l    REAL,
    launch_date     TEXT,                     -- 'YYYY-MM'
    facelift_date   TEXT,
    special_note    TEXT,                     -- 版本特殊说明
    features_standard JSON,                  -- 标配配置列表 (标准名数组)
    features_optional JSON,                  -- 选装配置 [{name, price_aud, includes:[]}]
    features_notable_missing JSON,           -- 本版本缺失的高频配置
    UNIQUE(spec_id, variant_name)
);

CREATE INDEX idx_vv_spec ON vehicle_variants(spec_id);
CREATE INDEX idx_vv_price ON vehicle_variants(price_aud);

-- ============================
-- 6. 价格历史表 (支持时间维度分析)
-- ============================
-- 不做原地更新, 每次价格变动追加新行
-- 查询当前价格: WHERE effective_to IS NULL
-- 查询某日期的价格: WHERE effective_from <= date AND (effective_to IS NULL OR effective_to >= date)
CREATE TABLE vehicle_prices (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    variant_id      INTEGER NOT NULL REFERENCES vehicle_variants(id) ON DELETE CASCADE,
    price_aud       REAL    NOT NULL,
    effective_from  DATE    NOT NULL,
    effective_to    DATE,                     -- NULL = 当前有效
    change_type     TEXT,                     -- 'price_cut' | 'price_hike' | 'facelift' | 'new_variant' | 'promotion'
    change_note     TEXT,
    source_url      TEXT
);

CREATE INDEX idx_vp_variant ON vehicle_prices(variant_id);
CREATE INDEX idx_vp_effective ON vehicle_prices(effective_from, effective_to);

-- ============================
-- 7. 配置功能别名表 (连接用户讨论 ↔ Configdata标准名)
-- ============================
-- 在 tag_posts.py 提取 sentiment_targets 时, 用此表做实体标准化
-- 例: 用户在帖子中写 "head-up display" → 标准化为 "hud"
CREATE TABLE feature_aliases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    feature_key TEXT NOT NULL,               -- 标准名 (如 'hud', 'ventilated_seats')
    alias       TEXT NOT NULL,               -- 别名 (如 'head-up display', 'HUD')
    lang        TEXT DEFAULT 'en',           -- 别名语言 'en' | 'th' | 'zh'
    is_primary  INTEGER DEFAULT 0,           -- 1=前端展示首选
    category    TEXT DEFAULT 'hardware',      -- hardware | experience | cost | service | brand
    UNIQUE(feature_key, alias)
);

CREATE INDEX idx_fa_feature ON feature_aliases(feature_key);
CREATE INDEX idx_fa_category ON feature_aliases(category);

-- 预置核心配置的英文别名 (从 vehicle_specs_schema.yaml 标准名列表提取)
INSERT INTO feature_aliases (feature_key, alias, is_primary) VALUES
    ('hud', 'HUD', 1),
    ('hud', 'head-up display', 0),
    ('hud', 'heads up display', 0),
    ('hud', 'head up display', 0),
    ('hud', 'AR-HUD', 0),
    ('ventilated_seats', 'ventilated seats', 1),
    ('ventilated_seats', 'seat ventilation', 0),
    ('ventilated_seats', 'cooled seats', 0),
    ('ventilated_seats', 'seat cooling', 0),
    ('ventilated_seats', 'ventilation', 0),
    ('surround_view_camera', '360 camera', 1),
    ('surround_view_camera', '360° camera', 0),
    ('surround_view_camera', 'surround view', 0),
    ('surround_view_camera', 'surround camera', 0),
    ('surround_view_camera', '360 view', 0),
    ('surround_view_camera', 'bird eye view', 0),
    ('power_sunshade', 'power sunshade', 1),
    ('power_sunshade', 'electric sunshade', 0),
    ('power_sunshade', 'sun blind', 0),
    ('power_sunshade', 'roof shade', 0),
    ('glass_roof', 'glass roof', 1),
    ('glass_roof', 'panoramic roof', 0),
    ('glass_roof', 'panoramic glass', 0),
    ('glass_roof', 'panoramic sunroof', 0),
    ('glass_roof', 'full glass roof', 0),
    ('adaptive_suspension', 'adaptive suspension', 1),
    ('adaptive_suspension', 'air suspension', 0),
    ('adaptive_suspension', 'adaptive dampers', 0),
    ('adaptive_suspension', 'CCD', 0),
    ('adaptive_suspension', 'adjustable suspension', 0),
    ('matrix_headlights', 'matrix headlights', 1),
    ('matrix_headlights', 'matrix LED', 0),
    ('matrix_headlights', 'adaptive headlights', 0),
    ('matrix_headlights', 'matrix light', 0),
    ('premium_audio', 'premium audio', 1),
    ('premium_audio', 'premium sound', 0),
    ('premium_audio', 'Bose', 0),
    ('premium_audio', 'Harman Kardon', 0),
    ('premium_audio', 'B&O', 0),
    ('premium_audio', 'Meridian', 0),
    ('premium_audio', 'Dynaudio', 0),
    ('premium_audio', 'upgraded audio', 0),
    ('premium_audio', 'upgraded sound', 0),
    ('wireless_apple_carplay', 'wireless CarPlay', 1),
    ('wireless_apple_carplay', 'wireless Apple CarPlay', 0),
    ('wireless_apple_carplay', 'CarPlay', 0),
    ('wireless_android_auto', 'wireless Android Auto', 1),
    ('wireless_android_auto', 'Android Auto', 0),
    ('heat_pump', 'heat pump', 1),
    ('heat_pump', 'heat pump system', 0),
    ('powered_tailgate', 'powered tailgate', 1),
    ('powered_tailgate', 'power tailgate', 0),
    ('powered_tailgate', 'electric tailgate', 0),
    ('powered_tailgate', 'automatic tailgate', 0),
    ('tow_bar', 'tow bar', 1),
    ('tow_bar', 'towbar', 0),
    ('tow_bar', 'tow hitch', 0),
    ('tow_bar', 'tow package', 0),
    ('tow_bar', 'towing', 0),
    ('acoustic_glass', 'acoustic glass', 1),
    ('acoustic_glass', 'double glazing', 0),
    ('acoustic_glass', 'laminated glass', 0),
    ('acoustic_glass', 'double-layer glass', 0);

-- ============================
-- 8. 配置×讨论量 关联汇总 (竞品对战台的"灵魂查询")
-- ============================
-- 这是一张计算缓存表, 把 feature_aliases + content_topics.topic_metadata
-- + vehicle_variants.features_standard/notable_missing 三路数据关联起来
-- 每次重打标后通过脚本刷新
CREATE TABLE feature_discussion_summary (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    feature_key     TEXT    NOT NULL,         -- canonical feature key
    display_name    TEXT,                     -- 前端展示名
    category        TEXT,                     -- hardware | experience | cost | service | brand
    topic_cluster_id INTEGER REFERENCES topic_clusters(id) ON DELETE SET NULL,
    cluster_slug    TEXT,                     -- topic_clusters.slug 快照, 方便 API 输出
    market          TEXT    NOT NULL,         -- 'au' | 'th'
    total_mentions  INTEGER DEFAULT 0,        -- 该 canonical feature 对应需求数
    positive_count  INTEGER DEFAULT 0,        -- 正面提及数
    negative_count  INTEGER DEFAULT 0,        -- 负面提及数
    neutral_count   INTEGER DEFAULT 0,        -- 中性提及数
    mixed_count     INTEGER DEFAULT 0,        -- 混合情感提及数
    negative_ratio  REAL    DEFAULT 0.0,      -- negative_count / total_mentions
    avg_importance  REAL    DEFAULT 0.0,      -- critical=1.0, high=0.7, medium=0.4, low=0
    top_brands_missing JSON,                  -- Phase 3 硬件缺口对标后填充
    top_brands_having JSON,                   -- 当前记录讨论该 feature 的 Top 品牌
    pain_score      REAL    DEFAULT 0.0,      -- 标准化痛点分数 [0,100]
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(feature_key, topic_cluster_id, market)
);

CREATE INDEX idx_fds_feature ON feature_discussion_summary(feature_key);
CREATE INDEX idx_fds_cluster ON feature_discussion_summary(topic_cluster_id);
CREATE INDEX idx_fds_market_pain ON feature_discussion_summary(market, pain_score DESC);

-- ============================
-- 9. FTS5 全文索引
-- ============================
-- tokenize='porter unicode61': 英文词干提取 + Unicode字符支持
-- 非英文 (泰语): 入库前由 AI 预分词后存入 content_tokenized,
--   搜索时对 content_tokenized 列做 LIKE 匹配或在应用层分词后查 FTS5
CREATE VIRTUAL TABLE content_fts USING fts5(
    content,
    content_tokenized,
    source_metadata,              -- JSON中的文本字段也可全文检索
    content='content_units',
    content_rowid='id',
    tokenize='porter unicode61'
);

-- FTS5 同步触发器
CREATE TRIGGER cu_ai AFTER INSERT ON content_units BEGIN
    INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
    VALUES (new.id, new.content, new.content_tokenized, new.source_metadata);
END;

CREATE TRIGGER cu_ad AFTER DELETE ON content_units BEGIN
    INSERT INTO content_fts(content_fts, rowid, content, content_tokenized, source_metadata)
    VALUES ('delete', old.id, old.content, old.content_tokenized, old.source_metadata);
END;

CREATE TRIGGER cu_au AFTER UPDATE ON content_units BEGIN
    INSERT INTO content_fts(content_fts, rowid, content, content_tokenized, source_metadata)
    VALUES ('delete', old.id, old.content, old.content_tokenized, old.source_metadata);
    INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
    VALUES (new.id, new.content, new.content_tokenized, new.source_metadata);
END;

-- ============================
-- 10. 分析缓存表 (替代 agg_brand_topic_sentiment)
-- ============================
-- 不再是"打标后全量重建"的预计算表，而是"按需查询+TTL缓存"
CREATE TABLE query_cache (
    cache_key   TEXT PRIMARY KEY,         -- MD5(query_signature)
    query_type  TEXT NOT NULL,            -- 'brand_topic_sentiment' | 'topic_trend' | 'brand_keywords' | ...
    params_json TEXT NOT NULL,            -- 查询参数的JSON (market, date_range, brands...)
    result_json TEXT NOT NULL,            -- 查询结果的JSON
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ttl_seconds INTEGER DEFAULT 3600,    -- 默认缓存1小时
    hit_count   INTEGER DEFAULT 1
);

CREATE INDEX idx_qc_type ON query_cache(query_type);
CREATE INDEX idx_qc_created ON query_cache(created_at);

-- ============================
-- 11. 统计表 (可选: 用于仪表盘快速加载)
-- ============================
-- 仅缓存高稳定性的全局统计, 每小时刷新一次
CREATE TABLE stats_snapshot (
    snapshot_key TEXT PRIMARY KEY,        -- 'home_kpi_au' | 'home_kpi_th' | 'topic_dist_au'
    market       TEXT NOT NULL,
    data_json    TEXT NOT NULL,
    updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================
-- 12. Schema 版本追踪表
-- ============================
-- 记录每次 schema 迁移的版本号和说明
-- 用于判断数据库当前处于哪个版本 (规则 DB2)
CREATE TABLE schema_version (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (datetime('now')),
    description TEXT
);

-- 当前版本
INSERT INTO schema_version (version, description) VALUES ('2.0', 'V2 schema: 11 tables, 18 tags, dual-market support');

-- ============================
-- 13. VOC 需求提取表 (V2.1)
-- ============================
-- 每条 AI 提取的用户需求语句, 是最小分析单元
-- 通过 topic_cluster_id 向上聚合到主题
CREATE TABLE need_statements (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    content_unit_id   INTEGER NOT NULL REFERENCES content_units(id) ON DELETE CASCADE,
    need_text         TEXT    NOT NULL,          -- 第一人称需求语句 (英文)
    need_category     TEXT    NOT NULL,          -- 19 标签之一
    affected_feature  TEXT,                      -- 标准配置名或 null
    canonical_feature TEXT,                      -- Phase 2: 头部 affected_feature 的 canonical key, 长尾保留 raw
    importance        TEXT    NOT NULL,          -- critical | high | medium | low
    satisfaction      TEXT    NOT NULL,          -- satisfied | neutral | dissatisfied | very_dissatisfied
    topic_cluster_id  INTEGER REFERENCES topic_clusters(id) ON DELETE SET NULL,
    extraction_method TEXT    NOT NULL DEFAULT 'ai',  -- 'ai' | 'gold' | 'manual'
    prompt_hash       TEXT,                      -- 提取所用的 prompt 版本 hash
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_ns_content ON need_statements(content_unit_id);
CREATE INDEX idx_ns_category ON need_statements(need_category);
CREATE INDEX idx_ns_cluster ON need_statements(topic_cluster_id);
CREATE INDEX idx_ns_canonical_feature ON need_statements(canonical_feature);

-- ============================
-- 14. 主题聚类表 (V2.1)
-- ============================
-- LLM 归纳后的业务主题, 每个主题聚合多条相关的 need_statements
-- 是 Quote Bank / 首页总览 / 竞品对战台 的主要展示单位
CREATE TABLE topic_clusters (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_label       TEXT    NOT NULL,          -- 5-10 词英文描述 (如 "HUD readability in bright sunlight")
    primary_category  TEXT    NOT NULL,          -- 主要对应的 19 标签
    description       TEXT,                      -- 1-2 句中文或英文主题说明
    need_count        INTEGER NOT NULL DEFAULT 0,
    sentiment_json    TEXT,                      -- JSON: {"positive":N, "negative":N, "neutral":N, "mixed":N}
    slug              TEXT,                      -- V2.2: 稳定语义键 (survives re-clustering/re-numbering), e.g. 'extreme_heat_climate'
    market            TEXT    NOT NULL DEFAULT 'au',  -- 'au' | 'th' | 'both'
    version           TEXT    NOT NULL DEFAULT '1.0', -- 聚类版本 (重聚类时递增)
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_tc_category ON topic_clusters(primary_category);
CREATE INDEX idx_tc_market ON topic_clusters(market);

-- V2.2: quality_flag 过滤索引 (消除质量过滤聚合的 ~3.8s 慢查询)
CREATE INDEX idx_cu_quality ON content_units(quality_flag);

-- 版本更新
INSERT INTO schema_version (version, description) VALUES ('2.1', 'V2.1: +need_statements +topic_clusters, topic-coverage evaluation framework');
INSERT INTO schema_version (version, description) VALUES ('2.2', 'V2.2: +topic_clusters.slug (stable key), +idx_cu_quality (C-6.5 contract gate)');
INSERT INTO schema_version (version, description) VALUES ('2.3', 'V2.3: Phase 2 canonical_feature mapping + feature_discussion_summary by cluster');
