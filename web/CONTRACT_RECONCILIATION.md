# DataAdapter ↔ DB 契约对账表（C-6.5 gate 产物）

**目的**：C-7 写 `app.py` + Pydantic `response_model` 时逐条对照本表，避免"边写边返工"。
**真相源**：`web/static/prototype-v7.html` 的 `DataAdapter`（10 方法）定义前端期望结构；本表标注每个字段在 V2.3 DB（`index.db`，schema_version 2.3）中的处置。
**生成日期**：2026-05-29。**Phase 2 增补**：2026-06-01，canonical + raw feature layer 已实现。

## 处置类型

- **SQL** — DB 直接可算，C-7 写查询即可。
- **降级** — 数据不足，用替代字段/口径（已在前端标注）。
- **标记** — 暂无真实数据，前端已加"示例/预设/主题级"角标，C-7 接 API 时替换。
- **推迟** — 留 C-8/C-9（数据层补全后）。

## 全局口径（所有端点统一）

| 约束 | 规则 | 原因（实测） |
|---|---|---|
| 质量过滤 | 所有计数/搜索 `WHERE quality_flag='normal'`（=95,057） | content_units 含 deleted 926 + too_short 2,053 |
| FTS 搜索 | `content_fts MATCH ? ` **必须** `JOIN content_units ... WHERE quality_flag='normal'` | content_fts=98,036=全量，含 2,979 脏行（未排除） |
| 日期范围 | 用半开区间 `date >= 'X' AND date < '次月01'`，**不要 BETWEEN** | date 是带 `T…Z` 的 datetime，BETWEEN 漏当月最后一天 |
| cluster 标识 | 对外用 `slug`（稳定），数字 id 仅内部用 | id=27-59，重聚类会变；slug 是 V2.2 稳定键 |
| source 维度 | 平台筛选用 `json_extract(source_metadata,'$.source_platform')` | source_type 100% forum_post，无区分力 |
| 性能 | overview / brand×cluster 矩阵预聚合入 `stats_snapshot`（现 0 行） | 矩阵+情感 4 路 JOIN 实测 503ms；带质量过滤聚合 611ms |

## 方法 × 字段对账

### `getOverview(market)`
| 字段 | 处置 | C-7 实现 |
|---|---|---|
| total_posts | SQL | `COUNT(*) WHERE quality_flag='normal' AND market=?`（au=95,057） |
| models_tracked | 降级 | distinct model_key with ≥20 mentions（au=70）；前端已改 43→70。无依据的"43/28"弃用 |
| platforms | SQL | `GROUP BY json_extract(source_metadata,'$.source_platform')`（Whirlpool 62,591 / Reddit 31,602 / ProductReview 864） |
| clusters / tags / top_brands | SQL | 见下各方法 |

### `getClusters(market)` / `getClusterDetail(id, market)`
| 字段 | 处置 | C-7 实现 |
|---|---|---|
| id / topic_label / primary_category / need_count / description | SQL | 直读 topic_clusters（au 33 行，id 27-59） |
| **slug** | SQL | V2.2 新列，对外主键 |
| sentiment{positive,negative,neutral,mixed} | SQL | topic_clusters.sentiment_json（4 维齐全） |
| satisfaction{dissatisfied,neutral,satisfied} | SQL+降级 | need_statements 聚合，**4→3 映射**：very_dissatisfied+dissatisfied → dissatisfied |
| importance_avg | SQL | 加权 `critical×3+high×2+medium×1+low×0 / COUNT` → 分桶（≥2.3 critical / ≥1.6 high / ≥0.9 medium） |
| top_brands[3] | SQL | need_statements→content_mentions JOIN，按 COUNT 取 top3（model_key 去下划线显示） |
| trend[6] | **推迟 C-7** | 真实月度聚合 `need_statements ns JOIN content_units cu ON … GROUP BY substr(cu.date,1,7)`；前端当前为占位+"示例"角标 |
| top_features | SQL（Phase 2） | 从 `feature_discussion_summary` 按 cluster 取 top canonical feature keys |
| features | SQL（Phase 2） | `FeaturePain[]`：canonical_key/display_name/category/pain_score/discussion_count/negative_ratio/avg_importance/top_brands |

### `getQuotes(filters)` / `searchQuotes(query, filters)`
| 项 | 处置 | C-7 实现 |
|---|---|---|
| 数据源 | SQL | need_statements→content_units（或 content_topics→content_units）；**必须分页**（单 cluster 最多 2,428 needs） |
| filters.clusterIds | SQL | 按 need_statements.topic_cluster_id（前端已传真实 id；mock quote cluster_ids 已重映射 27-59） |
| filters.tag | SQL | content_topics.tag |
| filters.brand | SQL | content_mentions.model_key |
| filters.sentiment | SQL | content_topics.sentiment（或 quote 级） |
| **filters.source** | 改口径 | 前端已从 source_type 改为 **source_platform**（Whirlpool/Reddit/ProductReview） |
| filters.search | SQL | content_fts MATCH + quality_flag JOIN |
| signal_score | SQL | [0,1] 值域（avg 0.134），前端按 ≤1 显示为百分比 |

### `getVehicles(market)`
| 项 | 处置 | C-7 实现 |
|---|---|---|
| specs / variants(has/miss) | SQL | vehicle_specs(8) / vehicle_variants(28)。**仅 8 款全 EV**；无 spec 的竞品车 → 抽屉只展示讨论/情感，不展示配置表（避免空表） |

### `getBrandProfile(brandKey, market)`
| 项 | 处置 | C-7 实现 |
|---|---|---|
| liked/disliked/neg_pct/quote | **保留预设 + 标记** | persona 8-13%、sentiment_targets ~14%，无法真算品牌自有情感（决策 43）。前端已加"预设"角标。C-8 增强 persona/sentiment_targets 后再数据化 |

### `getPainPoints(market)`
| 项 | 处置 | C-7 实现 |
|---|---|---|
| pain | SQL（cluster 级） | `need_count × 负面率 × importance_weight`（critical 1.0/high 0.7/medium 0.4） |
| granularity | SQL/API（Phase 2） | 返回 `cluster+feature` |
| top_features / features | SQL（Phase 2） | 读取 `feature_discussion_summary`，每个 cluster 返回 top 5 feature-level pain rows |

### `getTrend(market)`
| 项 | 处置 | C-7 实现 |
|---|---|---|
| trend | **推迟 C-7** | 同 getClusters.trend；当前前端占位+角标 |

## 真实数据无法支撑、已显式标记的前端视图（C-7 对接时保持标记或替换）

| 视图 | 状态 | 去向 |
|---|---|---|
| Need Trend 折线 | 占位 + "示例"角标 | C-7 真实月度聚合 |
| Brand×Need 矩阵情感 | "示例"角标（cluster 级情感冒充 brand×cluster） | C-7 真实 mentions×topics JOIN |
| Battlecard feature pain 角标 | Phase 2 已恢复真实 feature-level pain | `feature_discussion_summary`（体验/成本/服务 canonical features） |
| Config Value Map | 改名"配置丰富度 vs 标价" + 角标（X=标价非愿付） | C-9 vehicle_prices + 愿付分析 |
| Brand Profiles 优劣势 | "预设"角标 | C-8 persona/sentiment_targets 增强 |
| 整个 TH 市场 | 全局"数据未接入"横幅 | 泰国数据接入 |

## C-7 建议端点（按 10 方法收敛，避免过度拆分）

```
GET /api/v2/overview?market=au
GET /api/v2/clusters?market=au                 # 含衍生字段，一次返回避免 N+1
GET /api/v2/clusters/{slug}                     # 用 slug 不用数字 id
GET /api/v2/clusters/{slug}/quotes?page=&size=  # 必须分页
GET /api/v2/quotes?cluster_slugs=&tag=&brand=&sentiment=&platform=&q=&page=
GET /api/v2/painpoints?market=au
GET /api/v2/brands/{key}/profile               # 响应标注 tag_source/数据可信度（A2）
GET /api/v2/vehicles?market=au
GET /api/v2/brand-cluster-matrix?market=au     # 预聚合入 stats_snapshot
GET /api/v2/market-lens?market=au              # 读 market_lens_config.json + slug 解析
```

**先做契约测试**：用 Pydantic 定义 response_model → 生成 OpenAPI → 脚本断言 mock 字段集 ⊆ API 字段集。这能在写代码前暴露剩余 gap。
