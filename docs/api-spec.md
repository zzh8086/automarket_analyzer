# API Specification — Premium SUV Market Insights V2.0

**Date**: 2026-06-01 | **Version**: 2.0 | **Framework**: FastAPI | **Endpoints**: 10

---

## 1. Overview

10 `/api/v2/*` REST endpoints serving the prototype-v7.html DataAdapter layer. All endpoints return JSON conforming to Pydantic `response_model` schemas, which double as the OpenAPI contract.

### 1.1 Global Query Rules (enforced in every endpoint)

| # | Rule | Why |
|---|------|-----|
| G1 | `WHERE quality_flag='normal'` on all `content_units` queries | 95,057 normal rows; excludes 926 deleted + 2,053 too_short |
| G2 | FTS5 search MUST `JOIN content_units … WHERE quality_flag='normal'` | `content_fts` contains all 98,036 rows (including 2,979 low-quality); FTS rebuild bypassed the INSERT trigger guard |
| G3 | Date ranges use half-open intervals: `date >= 'X' AND date < 'next_month_01'` | `date` column stores ISO datetime with `T…Z`; `BETWEEN` misses the last day of the month |
| G4 | Clusters identified externally by stable `slug`; numeric `id` (27–59) is internal only | `id` changes on re-clustering; `slug` is a V2.2 stable key |
| G5 | Platform filter: `json_extract(source_metadata, '$.source_platform')` | `source_type` is 100% `forum_post`, has no discriminative power |

### 1.2 Database

- **File**: `D:\ZZH\Analyzer\data\index.db` (SQLite, schema_version 2.3, ~228 MB)
- **Key tables**: `content_units` (95,057 normal), `content_topics` (245,931), `content_mentions` (49,034), `need_statements` (24,667), `topic_clusters` (33, id 27–59), `vehicle_specs` (8), `vehicle_variants` (28), `content_fts` (FTS5)
- **Connection**: Read-only via `web/database.py` → `query_db()`. Only `tag_posts.py` writes.

### 1.3 Startup

```bash
cd D:\ZZH\Analyzer
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
$PY -m uvicorn web.app:app --host 0.0.0.0 --port 8080
```

---

## 2. Endpoint Specifications

### 2.1 `GET /api/v2/overview`

Dashboard landing data: total posts, platform breakdown, tag sentiment summary, top brands, cluster count.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter (`au` only; `th` placeholder) |

**Response** (`OverviewResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `total_posts` | int | 95,057 (AU, quality_flag='normal') |
| `models_tracked` | int | 70 (distinct model_key with >=20 mentions) |
| `platforms` | string[] | `["Whirlpool","Reddit","ProductReview"]` |
| `clusters` | int | 33 |
| `tags` | TagSentiment[] | 19 tags, each with `{tag, positive, negative, neutral, mixed}` counts |
| `top_brands` | BrandCount[] | Top 8 models by mention count, each `{model, cnt}` |

**Response time**: ~3.6s (tag sentiment aggregation over 245K `content_topics` rows)

**Known issues**:
- `competition` tag NOT filtered by `tag_source` (`ai`/`hybrid`); rule-layer bare-keyword false positives inflate its counts (82% false positive rate). Fix planned C-8.
- Response time needs optimization (target <1s via `stats_snapshot` pre-aggregation, C-8).

---

### 2.2 `GET /api/v2/clusters`

Full list of 33 topic clusters with derived fields (sentiment, satisfaction, importance, trend, top brands).

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter |

**Response** (`ClustersResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `clusters` | ClusterData[] | Array of 33 cluster objects |

**ClusterData** fields:

| Field | Type | Description |
|-------|------|-------------|
| `id` | int | Internal numeric id (27–59) |
| `slug` | string | Stable external key (e.g. `"smooth_comfortable_ride_quality"`) |
| `topic_label` | string | Human-readable label |
| `primary_category` | string | Primary tag mapped to this cluster |
| `need_count` | int | Live COUNT from `need_statements` (not the stale denormalized column) |
| `sentiment` | SentimentDist | `{positive, negative, neutral, mixed}` — from `topic_clusters.sentiment_json` |
| `satisfaction` | SatisfactionDist | `{dissatisfied, neutral, satisfied}` — aggregated from `need_statements.satisfaction` (4→3 mapping: very_dissatisfied+dissatisfied → dissatisfied) |
| `importance_avg` | string | Bucket: `"critical"` (>=2.3) / `"high"` (>=1.6) / `"medium"` (>=0.9) / `"low"` |
| `trend` | TrendPoint[] | Monthly need count `[{month: "YYYY-MM", count: N}]` — real data from DB |
| `description` | string | LLM-generated cluster description |
| `top_features` | string[] | Top canonical feature keys from Phase 2 mapping |
| `features` | FeaturePain[] | Top feature-level pain rows for this cluster |
| `top_brands` | string[] | Top 3 brands by mention count within cluster |

**Response time**: ~1.1s (includes 3 sub-queries: derived agg + brands + trend)

---

### 2.3 `GET /api/v2/clusters/{slug}`

Single cluster detail with post-level sentiment and top 20 needs.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `slug` | string | **Yes** (path) | — | Stable cluster slug (not numeric id) |
| `market` | string | No | `"au"` | Market filter |

**Response** (`ClusterDetailResponse` — extends ClusterData):

| Additional Field | Type | Description |
|-----------------|------|-------------|
| `post_sentiment` | SentimentDist | Post-level sentiment from `content_topics` for all posts in this cluster |
| `top_needs` | ClusterQuote[] | Top 20 needs ordered by importance (critical→high→medium→low) |

**ClusterQuote** fields: `{id: int, text: string, date: string|null, signal_score: float|null}`

**Response time**: <0.5s | **404** if slug not found.

---

### 2.4 `GET /api/v2/clusters/{slug}/quotes`

Paginated quotes for a single cluster.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `slug` | string | **Yes** (path) | — | Cluster slug |
| `page` | int | No | `1` | Page number (>=1) |
| `size` | int | No | `5000` | Page size (1–5000) |
| `market` | string | No | `"au"` | Market filter |

**Response** (`QuotesPage`):

| Field | Type | Description |
|-------|------|-------------|
| `total` | int | Total quotes in this cluster (max 2,428) |
| `page` | int | Current page |
| `page_size` | int | Page size |
| `items` | Quote[] | Quote objects |

**Quote** fields: `{id, text, cluster_ids: [slug], tags: string[], brand: string|null, sentiment: string, source_platform: string, signal_score: float, date: "YYYY-MM-DD", permalink: null}`

**Sentiment priority**: negative > positive > mixed > neutral (from `content_topics` aggregation per need).

**Response time**: <0.5s | **404** if slug not found.

---

### 2.5 `GET /api/v2/quotes`

Main Quote Bank endpoint with 6 filter types + FTS full-text search. Returns all 24,667 needs across 33 clusters.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `cluster_slugs` | string | No | `""` | Comma-separated cluster slugs |
| `tag` | string | No | `""` | Filter by tag (e.g. `"ride_comfort"`) |
| `brand` | string | No | `""` | Filter by model_key (e.g. `"Tesla_Model_Y"`) |
| `sentiment` | string | No | `""` | Post-level sentiment (`positive`/`negative`/`neutral`/`mixed`) |
| `platform` | string | No | `""` | Source platform (`Whirlpool`/`Reddit`/`ProductReview`) |
| `q` | string | No | `""` | FTS5 search query (e.g. `"hud"` → 132 results) |
| `page` | int | No | `1` | Page number (>=1) |
| `size` | int | No | `5000` | Page size (1–5000) |
| `market` | string | No | `"au"` | Market filter |

**Response** (`QuotesPage`): same shape as endpoint 2.4. `cluster_ids` returns the slug(s) for each quote's cluster.

**FTS notes**: `content_fts MATCH` is JOINed with `content_units WHERE quality_flag='normal'` (per G2). All other filters stack with AND.

**Sentiment**: computed from `content_topics` per need, priority: negative > positive > mixed > neutral.

**Response time**: <1s (with FTS search) | **Max page size**: 5,000 (up from original 100, decision #63).

---

### 2.6 `GET /api/v2/painpoints`

Cluster-level pain scores plus Phase 2 feature-level pain overlay, sorted descending.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter |

**Response** (`PainPointsResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `granularity` | string | `"cluster+feature"` |
| `items` | PainPoint[] | 33 clusters sorted by pain descending |

**PainPoint** fields:

| Field | Type | Description |
|-------|------|-------------|
| `slug` | string | Cluster slug |
| `topic_label` | string | Human-readable label |
| `need_count` | int | Total needs in cluster |
| `neg_pct` | int | Negative sentiment % (0–100) |
| `pain` | int | `need_count × (neg_pct/100) × importance_weight` (critical=1.0, high=0.7, medium=0.4, low=0.2) |
| `importance_avg` | string | Importance bucket |
| `top_features` | string[] | Top canonical feature keys in this cluster |
| `top_brands` | string[] | Always `[]` (populated per-cluster at detail level) |
| `features` | FeaturePain[] | Top 5 feature-level pain rows for this cluster |

**FeaturePain** fields: `{canonical_key, display_name, category, pain_score, discussion_count, negative_ratio, avg_importance, top_brands}`.

**Phase 2 data coverage**: `canonical_feature` covers 8,550 / 23,227 affected_feature needs (36.8%); `feature_discussion_summary` has 335 cluster-feature rows.

**Response time**: ~0.2s

---

### 2.7 `GET /api/v2/brands/{key}/profile`

Brand profile. Currently returns a preset placeholder (persona 91% empty, sentiment_targets 14% — insufficient for real brand-own sentiment computation).

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `key` | string | **Yes** (path) | — | Brand key (e.g. `"tesla"`, `"bmw"`) |
| `market` | string | No | `"au"` | Market filter |

**Response** (`BrandProfileResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `is_preset` | bool | Always `true` (decision #43) |
| `tag_source` | string | `"preset"` |
| `data` | dict | `{brand_key, note}` — generic note; frontend falls back to static `BRAND_PROFILES` |

**Response time**: <0.5s | **Note**: Real brand-own sentiment computation deferred to C-8 (requires persona + sentiment_targets enhancement).

---

### 2.8 `GET /api/v2/vehicles`

Vehicle specs and variants derived from `content_mentions` (primary source) enriched with `vehicle_specs`/`vehicle_variants` (Configdata).

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter |

**Response** (`VehiclesResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `vehicles` | VehicleSpec[] | All tracked models (70), ordered by mention count |

**VehicleSpec** fields:

| Field | Type | Description |
|-------|------|-------------|
| `canonical` | string | Canonical model_key (e.g. `"Tesla_Model_Y"`) |
| `brand` | string | Brand name |
| `display` | string | Display name with spaces |
| `variants` | VehicleVariant[] | Configdata variants (empty if no specs) |
| `mention_count` | int | Total mentions in content |
| `has_specs` | bool | Whether Configdata specs exist |

**VehicleVariant** fields: `{name, price: float|null, drivetrain: string|null, range: int, battery: float, has: string[], miss: string[]}`

**Data coverage**: 8 vehicles have full specs (all EV), 28 variants. Remaining 62 are mention-only (no config table). Frontend shows config table only when `has_specs=true`.

**Response time**: <0.5s

---

### 2.9 `GET /api/v2/brand-cluster-matrix`

Brand × Cluster sentiment matrix. Each cell = posts mentioning brand X AND tagged with cluster's `primary_category`, aggregated sentiment counts.

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter |

**Response** (`BrandClusterMatrixResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `matrix` | BrandClusterCell[] | 2,269 cells (189 brands × 33 clusters), `HAVING COUNT(*) >= 3` |

**BrandClusterCell** fields: `{brand: string, cluster_slug: string, cluster_label: string, sentiment: SentimentDist}`

**Response time**: ~0.5s | **Sparsity**: matrix is naturally sparse (brands only appear in relevant clusters); no zero-fill for absent cells.

---

### 2.10 `GET /api/v2/market-lens`

Market Insights: driving conditions + service dimensions resolved to clusters via `market_lens_config.json` (server-side single source, decision #49).

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `market` | string | No | `"au"` | Market filter |

**Response** (`MarketLensResponse`):

| Field | Type | Description |
|-------|------|-------------|
| `market` | string | `"au"` |
| `data` | MarketLensData | `{conditions, services}` |

**MarketLensData**:

| Field | Type | Description |
|-------|------|-------------|
| `conditions` | dict[str, MarketLensCondition] | 4 driving conditions keyed by id |
| `services` | dict[str, MarketLensService] | 2 service dimensions keyed by id |

**MarketLensCondition** fields: `{label_en, label_zh, icon, clusters: ResolvedCluster[]}`

**MarketLensService** fields: `{label_en, label_zh, icon, desc_en, desc_zh, clusters: ResolvedCluster[]}`

**ResolvedCluster** fields: `{id, slug, topic_label, need_count, sentiment}` — lightweight, slug-resolved from the full cluster list.

**AU conditions**: `extreme_heat` (3 clusters), `coarse_chip_roads` (2), `towing` (3), `long_distance_touring` (3)
**AU services**: `buying` (5 clusters), `after_sales` (2)

**TH market**: returns empty `{conditions: {}, services: {}}` — data not yet ingested.

**Response time**: ~1s | **500** if `market_lens_config.json` missing.

---

## 3. DataAdapter ↔ API Mapping

Each `DataAdapter` method in `prototype-v7.html` maps 1:1 to an endpoint:

| DataAdapter Method | Endpoint | Returns |
|---|---|---|
| `getOverview(market)` | `GET /api/v2/overview?market=` | `OverviewResponse` |
| `getClusters(market)` | `GET /api/v2/clusters?market=` | `ClustersResponse` |
| `getClusterDetail(slug, market)` | `GET /api/v2/clusters/{slug}?market=` | `ClusterDetailResponse` |
| `getQuotes(filters)` | `GET /api/v2/quotes?...` | `QuotesPage` |
| `getPainPoints(market)` | `GET /api/v2/painpoints?market=` | `PainPointsResponse` |
| `getBrandProfile(key, market)` | `GET /api/v2/brands/{key}/profile?market=` | `BrandProfileResponse` |
| `getVehicles(market)` | `GET /api/v2/vehicles?market=` | `VehiclesResponse` |
| `getBrandClusterMatrix(market)` | `GET /api/v2/brand-cluster-matrix?market=` | `BrandClusterMatrixResponse` |
| `getMarketLens(market)` | `GET /api/v2/market-lens?market=` | `MarketLensResponse` |

The 10th DataAdapter method (`getClusterQuotes`) is served by endpoint 4 (`/clusters/{slug}/quotes`). The main quotes endpoint (5) handles multi-cluster + cross-filter queries for the Quote Bank.

Frontend `USE_MOCK` flag controls DataAdapter: `false` → real API fetch; `true` → local mock data (development/testing).

---

## 4. Contract Tests

**File**: `web/test_contract.py` | **Count**: 55 pytest items | **Status**: All green (C-7, 2026-05-30)

**Test categories**:

| Category | Count | What it validates |
|----------|-------|-------------------|
| HTTP 200 | 10 | Every endpoint returns 200 for valid params |
| Response model | 10 | Every response conforms to Pydantic `response_model` |
| DB invariants | ~15 | `total_posts` matches DB count; clusters use slug; `quality_flag` filter effective; FTS count matches direct query; date ranges correct |
| FTS consistency | ~5 | FTS search hit count = direct DB query with same filters |
| DataAdapter field sets | ~10 | Mock field keys are subset of API response keys (forward compatibility) |
| Edge cases | ~5 | 404 for unknown slug; empty filters; pagination bounds; TH market empty |

**Run**:
```bash
cd D:\ZZH\Analyzer
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
$PY -m pytest web/test_contract.py -v
```

---

## 5. Known Gaps

| # | Gap | Impact | Fix Plan |
|---|-----|--------|----------|
| GAP-1 | **`competition` tag not filtered by tag_source** in `/api/v2/overview` | `competition` counts are inflated by rule-layer bare-keyword false positives (82.3% of competition posts have <2 vehicle mentions). Overview tag sentiment for `competition` is unreliable. | C-8: add `AND ct.tag_source IN ('ai','hybrid')` for `competition` tag, or add >=2 mentions gate in rule layer |
| GAP-2 | **`/api/v2/brands/{key}/profile` returns preset placeholder** | Brand Drawer strengths/weaknesses cannot be computed from real data (persona 91% empty, sentiment_targets 14% coverage). Frontend falls back to static `BRAND_PROFILES` — UX works but data is not live. | C-8: enhance persona + sentiment_targets prompt quality; after data improvement, replace preset with real aggregation |
| GAP-3 | **`/api/v2/overview` response time 3.6s** | First-load dashboard is slow; tag sentiment aggregation scans 245K `content_topics` rows without pre-aggregation. | C-8: populate `stats_snapshot` table with pre-computed tag×sentiment counts; target <1s |

**Non-gaps (by design)**:
- Feature-level pain covers head canonical values only. Long-tail raw `affected_feature` values remain searchable in Quote Bank, but are not included in `feature_discussion_summary`.
- `brand-cluster-matrix` sparse: natural — brands only discussed in relevant topics. No zero-fill.
- TH market: returns empty/placeholder. Thai data not yet ingested.

---

## Appendix: Pydantic Model Index

| Model | Used By Endpoint(s) |
|-------|---------------------|
| `TagSentiment` | 1 |
| `BrandCount` | 1 |
| `SentimentDist` | 2, 3, 9, 10 |
| `SatisfactionDist` | 2, 3 |
| `TrendPoint` | 2, 3 |
| `ClusterData` | 2 |
| `ClusterDetailResponse` | 3 |
| `ClusterQuote` | 3 |
| `Quote` | 4, 5 |
| `QuotesPage` | 4, 5 |
| `PainPoint` | 6 |
| `PainPointsResponse` | 6 |
| `BrandProfileResponse` | 7 |
| `VehicleVariant` | 8 |
| `VehicleSpec` | 8 |
| `VehiclesResponse` | 8 |
| `BrandClusterCell` | 9 |
| `BrandClusterMatrixResponse` | 9 |
| `ResolvedCluster` | 10 |
| `MarketLensCondition` | 10 |
| `MarketLensService` | 10 |
| `MarketLensData` | 10 |
| `MarketLensResponse` | 10 |
| `OverviewResponse` | 1 |
| `ClustersResponse` | 2 |

All models defined in `web/app.py` lines 44–213.
