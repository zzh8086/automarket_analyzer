# Data Sources

**Project**: Premium SUV User Insight System (V3)  
**Market**: Australia (active), Thailand (pending)  
**Last Updated**: 2026-06-01

---

## 1. Current Data (Australia)

Three platform sources, all `source_type=forum_post`, 52 JSON files in `Originaldata/`.

| Platform | source_type | JSON Files | Posts | content_units |
|---|---|---|---|---|
| **Whirlpool** (forums.whirlpool.net.au) | `forum_post` | ~20 | ~40,000 | ~63,000 |
| **Reddit** (r/AustralianEV, r/CarsAustralia) | `forum_post` | ~18 | ~30,000 | ~34,000 |
| **ProductReview** (productreview.com.au) | `forum_post` | ~14 | ~15,000 | ~864 |
| **Total** | | **52** | **~85,000** | **98,036** |

Key notes:
- 98,036 total `content_units` after splitting threads into individual analysis units.
- ProductReview only 864 rows (0.9% of corpus) -- insufficient as a standalone anchor for structured insights.
- Platform distribution: Whirlpool 62,961 (64.2%), Reddit 34,211 (34.9%), ProductReview 864 (0.9%).
- Quality flags: `normal`=95,057, `deleted`=926, `too_short`=2,053. All queries exclude non-normal by default.

---

## 2. Data Format

### 2.1 Originaldata/ JSON Structure

Each JSON file contains an array of thread/post objects. Common fields across all platforms:

| Field | Type | Description |
|---|---|---|
| `source_id` | string | Unique ID within the platform (thread URL + floor) |
| `source_type` | string | Always `forum_post` for current data |
| `content_text` | text | Full post/comment body (plain text, HTML stripped) |
| `created_at` | text | ISO 8601 timestamp (YYYY-MM-DD HH:MM:SS) |
| `thread_title` | string | Thread title (Whirlpool/Reddit) or product name (ProductReview) |
| `floor` | int | Position in thread (1=OP) |
| `is_op` | bool | Whether the post is the original poster |

Platform-specific fields stored in `source_metadata` JSON column:

| Platform | Extra Fields |
|---|---|
| Whirlpool | `thread_url`, `parent_author`, `parent_floor`, `shortLink` |
| Reddit | `thread_url`, `parent_author`, `parent_floor`, `subreddit` |
| ProductReview | `sub_ratings` (Value for Money / Ride Quality / etc.), `purchase_verified`, `purchase_meta` |

### 2.2 source_metadata JSON Schemas

Four `source_type` variants defined in `source_metadata_schemas.json` (V2):

| source_type | Status | Required Fields | Key Extra Fields |
|---|---|---|---|
| `forum_post` | **Active** (100% of current data) | `source_platform`, `thread_title` | `thread_url`, `floor`, `is_op`, `parent_author`, `parent_floor`, `sub_ratings`, `purchase_verified` |
| `dealer_feedback` | Reserved (Thailand) | `dealer_name`, `region`, `feedback_type` | `customer_profile`, `follow_up_status`, `reported_by`, `urgency`, `affected_models` |
| `chat_message` | Reserved (Thailand) | `group_name`, `platform`, `speaker_id` | `reply_to_message_id`, `context_before/after`, `message_type`, `thread_topic`, `reactions` |
| `youtube_comment` | Reserved (Thailand) | `video_title`, `video_url` | `video_channel`, `video_publish_date`, `comment_like_count`, `reply_count`, `parent_comment_id` |

Common B2 extension fields (all `source_type`s):

| JSON Field | Description | Coverage |
|---|---|---|
| `extracted_needs` | VOC need statements [{need_text, importance, satisfaction}] | 18,376 posts have needs |
| `sentiment_targets` | [{feature, sentiment, reason, severity}] | AI layer: 69.8%; overall: 13.8% |
| `inferred_profile` | {usage, budget_sensitivity, ev_experience, region} | 9% non-empty (91% empty {}) |
| `emergent_topics` | AI-detected topics outside the 19-tag system | Low coverage |
| `prompt_hash` | Tagging prompt version hash | 100% |
| `model_version` | DeepSeek model version | 100% |

### 2.3 Key Database Columns (content_units)

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `source_id` | TEXT | Platform-unique identifier |
| `source_type` | TEXT | `forum_post` / `dealer_feedback` / `chat_message` / `youtube_comment` |
| `content_text` | TEXT | Full post body |
| `created_at` | TEXT | ISO 8601 timestamp |
| `market` | TEXT | `au` / `th` (currently 100% `au`) |
| `platform` | TEXT | `Whirlpool` / `Reddit` / `ProductReview` |
| `intent` | TEXT | 12-value enum (see Intent section) |
| `signal_score` | REAL | [0,1] value range; formula: upvotes/50 * 0.3 + len/1000 * 0.2 + OP * 0.1, * source_weight/0.85; avg=0.134, max=0.66 |
| `source_metadata` | JSON | Platform-specific + B2 extension fields |
| `quality_flag` | TEXT | `normal` (95,057) / `deleted` (926) / `too_short` (2,053) |

---

## 3. Configdata (Vehicle Specs)

### 3.1 Overview

8 vehicles / 28 variants, manually curated from official brochure PDFs, stored in YAML format under `Configdata/`, loaded into `vehicle_specs` + `vehicle_variants` tables via `load_configdata.py`.

| # | Vehicle | Brand | Category | Variants | Price Range (AUD) |
|---|---|---|---|---|---|
| 1 | Tesla Model Y | Tesla | EV | 4 | $58,900–$89,400 |
| 2 | Zeekr 7X | Zeekr | EV | 3 | $57,900–$72,900 |
| 3 | Hyundai IONIQ 5 (2026) | Hyundai | EV | 4 | $76,200–$115,000 |
| 4 | Hyundai IONIQ 5 (2025) | Hyundai | EV | 6 | $69,800–$91,300 |
| 5 | BYD Sealion 7 | BYD | EV | 3 | $48,990–$63,990 |
| 6 | Kia EV6 | Kia | EV | 4 | $72,660–$99,660 |
| 7 | XPENG G6 | XPENG | EV | 2 | $54,800–$59,800 |
| 8 | BMW iX1 | BMW | EV | 2 | $77,900–$79,900 |

All 8 vehicles are EV, mid-size or compact SUV. ICE/Hybrid/PHEV competitor specs are pending manual entry (13 additional brands in `vehicle_registry.json`).

### 3.2 Format Spec

`vehicle_specs_schema.yaml` defines:
- **YAML structure**: `vehicles[]` with `canonical_name`, `display_name`, `brand`, `category`, `segment`, `market_position`, `target_price_range_aud`, `variants[]`, `notes`.
- **Variant fields**: `name`, `price_aud`, `drivetrain`, `battery_kwh`, `range_wltp_km`, `acceleration_0_100`, `features_standard[]`, `features_optional[]`, `features_notable_missing[]`, `launch_date`, `facelift_date`.
- **STANDARD_FEATURES**: 56 standard configuration names across 8 categories (Driving Assist, Cockpit Display, Seats, Climate, Glass/Roof, Lighting, Audio, Chassis, Towing, Convenience, Safety).
- **feature_aliases**: `vehicle_specs_schema.yaml` still defines the original 63 hardware aliases for 14 core standard keys. The live DB additionally contains Phase 2 experience/cost/service aliases; see Section 5.4 for current counts.

---

## 4. Tagged Data

### 4.1 TaggedData/ Directory

52 JSON files under `TaggedData/`, mirroring `Originaldata/` with additional `tags` fields added by `tag_posts.py`. Each content unit in the JSON carries:
- `tags[]` -- array of {`tag` (19 tags), `sentiment` (positive/negative/neutral/mixed), `weight` (primary/secondary), `tag_source` (subratings/rule/ai/hybrid), `topic_metadata` JSON}
- `intent` -- 12-value intent enum
- `signal_score` -- [0,1] float
- `source_metadata` -- enriched with B2 extension fields

### 4.2 Processing Pipeline

```
Originaldata/*.json
  -> tag_posts.py
    -> Rule layer: keyword matching -> content_topics (tag + sentiment)
    -> Sentiment layer: sentiment_patterns (95+ + 105-) -> overwrite rule sentiment
    -> AI layer: DeepSeek V4 -> supplemental tags + content_mentions + intent + signal_score + B2 extensions
    -> Write layer: content_units + content_topics + content_mentions + content_fts
  -> TaggedData/*.json (with tags)
  -> index.db (SQLite V2.3)
```

### 4.3 Tag Sources

| Source | Method | Use |
|---|---|---|
| `subratings` | ProductReview structured sub-ratings mapped to tags | 8/8 dimensions mapped (V3) |
| `rule` | Keyword matching from `tag_rules.json` (21 rules + sentiment patterns) | Baseline; always runs first |
| `ai` | DeepSeek V4 LLM classification | Supplements rule layer; records `prompt_hash` + `model_version` |
| `hybrid` | Combined rule + AI result | Marks tags verified by both sources |

---

## 5. Database (index.db)

### 5.1 Overview

SQLite V2.3, single-file, ~228 MB. Schema DDL: `config/schema_v2.sql`. Architecture: Core + JSON Extension + Bridge (see `docs/architecture.md` Section 3).

### 5.2 Tables

| # | Table | Rows | Description |
|---|---|---|---|
| 1 | `content_units` | 98,036 | Core content table; all data sources unified. `quality_flag`='normal'=95,057 |
| 2 | `content_topics` | 245,931 | Tag assignments (19 tags); `topic_metadata` JSON with `sentiment_targets` |
| 3 | `content_mentions` | 49,034 | Vehicle mentions; `mention_metadata` JSON with `comparison_outcome`/`win_reason` |
| 4 | `purchase_meta` | 402 | ProductReview purchase metadata (price/version/new-used) |
| 5 | `vehicle_specs` | 8 | Vehicle metadata imported from Configdata YAML |
| 6 | `vehicle_variants` | 28 | Variant config details (`features_standard`/`optional`/`notable_missing`) |
| 7 | `vehicle_prices` | 0 | Price history, append-only (pending C-9 manual entry) |
| 8 | `feature_aliases` | 284 | Feature name standardization mapping: original hardware aliases plus Phase 2 experience/cost/service aliases |
| 9 | `feature_discussion_summary` | 335 | Phase 2 canonical feature x cluster pain summary cache |
| 10 | `need_statements` | 24,667 | VOC need extractions from C-6; 100% assigned to 33 `topic_clusters`; 8,550 rows have `canonical_feature` |
| 11 | `topic_clusters` | 33 | LLM-clustered business themes (V2.1); `sentiment_json` (positive/negative/neutral/mixed); `slug` column (V2.2 stable external key) |
| 12 | `content_fts` | 98,036 | FTS5 full-text index (porter tokenizer + 3 sync triggers). Contains 2,979 low-quality rows -- queries must JOIN `quality_flag='normal'` |
| 13 | `query_cache` | 0 | Query cache layer (TTL 1h) |
| 14 | `stats_snapshot` | 0 | Pre-computed statistics cache |
| 15 | `schema_version` | 2 | Latest version = '2.3' |

FTS5 shadow tables: `content_fts_data`, `content_fts_idx`, `content_fts_docsize`, `content_fts_config`.

### 5.3 Key Indexes

- `idx_cu_quality` on `content_units(quality_flag)` -- quality-filtered aggregation speedup (3,761ms -> 611ms, C-6.5)
- `idx_cu_market` on `content_units(market)`
- `idx_cu_created` on `content_units(created_at)`
- `idx_ns_canonical_feature` on `need_statements(canonical_feature)` -- Phase 2 feature pain aggregation
- `idx_fds_feature`, `idx_fds_cluster`, `idx_fds_market_pain` on `feature_discussion_summary` -- `/api/v2/painpoints` feature overlay
- 16 indexes total (Phase 0 restoration, 2026-05-28)
- `UNIQUE(source_type, source_id)` deduplication constraint (C-8 table rebuild pending)

### 5.4 Phase 2 Canonical Feature Layer

Phase 2 adds a two-layer feature architecture:

| Layer | Data | Purpose |
|---|---|---|
| canonical | `need_statements.canonical_feature`, `feature_aliases`, `feature_discussion_summary` | Structured ranking for high-frequency experience/cost/service pain points |
| raw | `need_statements.affected_feature` | Long-tail values remain searchable but are not included in feature summary rows |

Current metrics:
- `config/feature_canonical_map.json`: 50 canonical keys, 225 aliases.
- `canonical_feature` coverage: 8,550 / 23,227 needs with `affected_feature` = 36.8%.
- `feature_discussion_summary`: 335 cluster-feature rows.
- `/api/v2/painpoints` returns `granularity="cluster+feature"` with feature-level pain rows.

---

## 6. Pending Data (Thailand)

| # | Data Source | source_type | Format | Difficulty |
|---|---|---|---|---|
| 1 | Dealer CRM feedback | `dealer_feedback` | CSV / manual entry | Low (uniform structure) |
| 2 | LINE / WhatsApp group chats | `chat_message` | Chat export | Medium (multi-turn context) |
| 3 | YouTube video comments | `youtube_comment` | API crawl / CSV import | Medium (high noise) |
| 4 | Pantip forum | `forum_post` | Crawler (same as AU pattern) | Low |

**Current status**: Zero data. Both `th_conditions` and `th_policy` tags exist in schema but have no posts. All `market='th'` infrastructure is pre-built and tested; data ingestion is the sole blocker.

---

## 7. Future Data Sources (Strategic P1-P5)

From the 2026-05-30 strategic review, prioritizing sources that fix known biases and strengthen specific analysis goals:

| Priority | Data Source | Strengthens | Rationale |
|---|---|---|---|
| **P1** | Google Maps dealer reviews | #I Purchase Channel, #J After-sales | Only public source that can correct forum selection bias; star ratings + text, naturally attributed to dealers |
| **P2** | YouTube car review comments | #3 Purchase preferences (real user voice) | High sentiment density in comment sections; `source_type=youtube_comment` already reserved |
| **P3** | AU auto media comments (CarExpert / Drive / WhichCar) | #4 Competition, #G Brand perception, #H Feature gaps | Professional context with concentrated competitor discussion |
| **P4** | Brand App Store / Google Play reviews | tech_software / OTA | Software experience specific feedback |
| **P5** | Expand ProductReview + parse subRatings | #J Structured satisfaction scores | Current 864 rows insufficient; subRatings table is 0 rows |
| - | Brand owner forums / FB Groups | Brand-own sentiment (Decision #43) | Caution: ToS / compliance |

---

## 8. Data Constraints

1. **`Originaldata/` is READ-ONLY** (Rule D1). All processing writes to `TaggedData/` and `index.db` only.
2. **100% `forum_post` source_type**. The `dealer_feedback` / `chat_message` / `youtube_comment` schemas and signal_score weights exist as architectural reserves, unused until Thailand data arrives.
3. **100% `market='au'`**. Thailand data is zero. The TH tags (`th_conditions`, `th_policy`), TH market switcher, and TH vehicle entries are pre-built infrastructure.
4. **No dealer_feedback anchor for #I/#J service insights**. Current after-sales and purchase-channel insights come entirely from forums, introducing selection bias (forums amplify negative sentiment).
5. **ProductReview 864 rows (0.9% of corpus)**. Cannot serve as a standalone structured-sentiment anchor. `subRatings` table is 0 rows (not yet loaded).
6. **ICE data is ~13% of corpus** (via cross-mentions in EV threads). Dedicated ICE model discussion data requires additional crawling.
7. **`vehicle_prices`=0**. Price-function trade-off (#E) and full hardware gap benchmarking remain blocked until price history is entered. Phase 2 feature-level pain is available for experience/cost/service canonical features.
8. **`content_fts` includes 2,979 low-quality rows** (deleted + too_short). All FTS searches must JOIN `content_units ON rowid WHERE quality_flag='normal'`.
9. **`competition` tag 82.3% false-positive** (rule-layer bare keyword hits on posts mentioning <2 vehicles). C-7 queries are not yet filtering by `tag_source IN ('ai','hybrid')` for competition tag (risk #19, C-8 fix pending).
10. **`persona` field 91% empty `{}`**. User profile inference (B2.3) not yet functioning. Cluster-centric strategy mitigates this for current L1+L2 analysis.
