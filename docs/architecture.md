# 中高端SUV用户洞察系统 — 架构文档 (V2.3)

- **更新日期**: 2026-06-01
- **面向受众**: AI / 开发者 (技术精度, 中英混合)
- **同步来源**: CLAUDE.md §关键技术决策 + PROJECT.md §四~§六+§七 战略评审

---

## 1. System Architecture Overview

```
[Data Sources] → [Tagging Pipeline] → [SQLite V2.3] → [FastAPI V2.0] → [SPA Frontend]
    ↑ 3 platforms        ↑ tag_posts.py      ↑ 13 tables       ↑ 10 endpoints   ↑ prototype-v7.html
```

**分析框架 (三层深度)**:

| 层次 | 状态 | 方法 | 可交付分析目标 |
|------|------|------|--------------|
| L1 Describe (What) | ✅ 生产就绪 | tag计数 + sentiment分布, 规则层+AI打标, 19 tags全覆盖 | #1 产品优缺点, #2 用车场景, #4 品牌定性 |
| L2 Explain (Why) | ✅ 生产就绪 | Quote Bank + cluster-centric定性, VOC主题覆盖率≈90%, sentiment_targets AI层69.8% | #I 购车渠道, #J 售后服务 (定性) |
| L3 Predict (What if) | ✅ 部分解冻/重定向 | 原目标: 硬件配置缺口对标; Phase 2 已重定向为体验/成本/服务痛点优先级排序 | #B 部分可用、#H 重定向可用；#E 仍待价格数据 |

**输出框架 (四段论)**:
```
用户说 → 这意味着 → 竞品怎么做 → 建议配置
(Quote)  (分析)      (对标表)      (R&D input)
```
当前L1+L2产出前三段定性结论；第四段"建议配置"已可输出 Phase 2 feature-level 痛点优先级。硬件配置缺口和价格-功能置换仍待 Phase 3 价格/配置数据补全。

**用户工作流**: 监控模式(首页) → 调查模式(竞品对战台→品牌抽屉→Quote Bank) → 输出模式(导出Markdown)

---

## 2. Data Pipeline

```
Originaldata/52 JSON (170MB, read-only)
  │ 3 sources: Whirlpool(~40K) + Reddit(~30K) + ProductReview(~15K)
  │
  ▼
tag_posts.py (V3 prompt, single write-entry to DB)
  ├─ [Stage 1] Rule Layer: 21 keyword rules from tag_rules.json → content_topics (tag + sentiment)
  ├─ [Stage 2] Sentiment Layer: 95 positive + 105 negative sentiment_patterns → override rule sentiment
  ├─ [Stage 3] AI Layer: DeepSeek V4 (OpenAI SDK, timeout=120s) → supplement tags + content_mentions + intent
  │     + extracted_needs + sentiment_targets + persona + emergent_topics
  ├─ [Stage 4] Hybrid Merge: rule/ai disagreement → tag_source='hybrid', priority: ai > rule
  ├─ [Stage 5] Write Layer: content_units + content_topics + content_mentions + content_fts (triggers)
  │
  ▼
TaggedData/*.json (with tags field, overwritten per-file)
  │
  ▼
build_index_db() → index.db (SQLite V2.3, ~228 MB)
  │  98,036 content_units (quality_flag='normal': 95,057)
  │  245,931 content_topics; 49,034 content_mentions; 24,667 need_statements
  │  33 topic_clusters (id 27-59, slug-stable)
  │  Phase 2 feature map: 50 canonical keys, 8,550 mapped needs, 335 summary rows
  │  FTS5 (porter tokenizer, 3 sync triggers)
  │
  ▼
Web API → FastAPI V2.0 → 10 /api/v2/* endpoints → read-only DB connection
  │
  ▼
Frontend SPA → DataAdapter (Repository Pattern) → 10 async fetch methods → prototype-v7.html
```

### Pipeline Key Behaviors

| 属性 | 值 |
|------|-----|
| 去重键 | `UNIQUE(source_type, source_id)` per content_units; `UNIQUE(content_unit_id, tag)` per content_topics |
| 增量处理 | `tag_posts.py` 默认只处理未打标新文件 (check TaggedData/*.json existence) |
| 全量重打 | `--force-all` 自动备份 index.db → archive/ 后处理全部52文件 (11-15h) |
| 单文件重打 | `--force <filename.json>` 处理指定文件后重建DB |
| 断点续传 | AI batch 每50帖 checkpoint + 进度打印 (决策 #30) |
| 失败日志 | AI调用失败 → `ai_errors.log` (非静默跳过, 决策 #14) |
| prompt追溯 | 每次打标记录 `prompt_hash` + `model_version` → source_metadata |

---

## 3. Database Schema (V2.3)

**架构模式**: Core + JSON Extension + Bridge (三层)

| 层 | 说明 | 示例 |
|----|------|------|
| Core | 所有数据源公共字段 | content_units.id, market, source_type, date, content, signal_score |
| JSON Extension | 数据源特有字段打包装入JSON列 | source_metadata, topic_metadata, mention_metadata |
| Bridge | 连接用户讨论 ↔ 车型配置 | feature_discussion_summary (通过 feature_aliases 标准化) |

### 13 Tables Summary

| # | 表名 | 行数 | 用途 | 关键列 |
|---|------|------|------|--------|
| 1 | `content_units` | 98,036 | 核心内容表 (所有数据源统一入口) | market, source_type, source_id, quality_flag, signal_score, intent, source_metadata(JSON) |
| 2 | `content_topics` | 245,931 | 话题标签 (19 tags × content_unit) | tag, sentiment, weight, tag_source, topic_metadata(JSON: sentiment_targets) |
| 3 | `content_mentions` | 49,034 | 车型提及 | model_key, relation, mention_metadata(JSON: comparison_outcome/win_reason) |
| 4 | `purchase_meta` | 402 | ProductReview购买元数据 | price_aud, badge, condition, year |
| 5 | `vehicle_specs` | 8 | 车型元数据 (Configdata导入) | canonical_name, brand, category, segment, market |
| 6 | `vehicle_variants` | 28 | 版本配置详情 | features_standard(JSON), features_optional(JSON), features_notable_missing(JSON), price_aud |
| 7 | `vehicle_prices` | **0** | 价格历史 (追加不覆盖) | variant_id, price_aud, effective_from/to, change_type |
| 8 | `feature_aliases` | 284 | 配置名标准化映射（保留原硬件别名 + Phase 2 体验/成本/服务别名） | feature_key, alias, lang, is_primary, category |
| 9 | `feature_discussion_summary` | **335** | canonical feature × cluster 痛点汇总缓存 | feature_key, display_name, category, topic_cluster_id, pain_score, discussion_count, negative_ratio |
| 10 | `need_statements` | 24,667 | VOC需求提取 (最小分析单元) | need_text, need_category, affected_feature, canonical_feature, importance, satisfaction, topic_cluster_id |
| 11 | `topic_clusters` | 33 | LLM聚类业务主题 (显示主单位) | topic_label, slug(V2.2 stable key), sentiment_json(JSON: pos/neg/neu/mix), primary_category, market |
| 12 | `content_fts` | **98,036** | FTS5全文索引 (porter tokenizer) | content, content_tokenized, source_metadata ← 3 sync triggers |
| 13 | `query_cache` + `stats_snapshot` | 0 | 查询缓存层 (TTL 1h); 仪表盘快照 | cache_key → result_json; snapshot_key → data_json |
| — | `schema_version` | 2 rows | Schema迁移记录 | latest version='2.3' |

**⚠️ 关键注意**:
- `content_fts` = 98,036 (全量) vs `quality_flag='normal'` = 95,057 → 全量rebuild绕过INSERT触发器quality_flag守卫。**C-7所有FTS查询 JOIN content_units ON rowid WHERE quality_flag='normal'** 排除2,979低质量行。
- `need_statements` = 24,667 (原始24,680扣除13条off_topic清理)，100%分配到cluster。
- `need_statements.canonical_feature` 覆盖 8,550 / 23,227 条有 `affected_feature` 的需求（36.8%）；未覆盖长尾保留 raw 搜索，不写入 `feature_discussion_summary`。
- `source_type` 实际100%为 `forum_post` (dealer_feedback/chat_message/youtube_comment 为架构预留空配置)。

### Key Indexes

| 索引 | 表 | 用途 | 效果 |
|------|-----|------|------|
| `idx_cu_market_date` | content_units | 市场+日期范围查询 | 核心 |
| `idx_cu_quality` | content_units | quality_flag过滤 | 3761ms→611ms (决策 #50) |
| `idx_ct_tag/sentiment` | content_topics | tag= + sentiment= | overview 端点主力 |
| `idx_ns_cluster` | need_statements | topic_cluster_id= | cluster抽屉 |
| `idx_ns_canonical_feature` | need_statements | canonical_feature= | Phase 2 feature pain 汇总 |
| `idx_fds_feature/cluster/market_pain` | feature_discussion_summary | feature / cluster / market+pain 查询 | `/api/v2/painpoints` feature overlay |
| `idx_tc_category` | topic_clusters | primary_category= | market-lens映射 |

---

## 4. Tag System Integration

### 标签流 (4层流水线)

```
content_units.content (源文本)
    │
    ▼
[Layer 1: Rule] keyword matching (tag_rules.json, 21 rules)
    │ tag_source='rule', sentiment from sentiment_patterns
    │
    ▼
[Layer 2: Sentiment] 95 positive + 105 negative patterns → override rule sentiment
    │ rule层neutral率: 58.5% (V3.1扩充后, 从61.4%降低)
    │
    ▼
[Layer 3: AI] DeepSeek V4 prompt → 补充缺失标签 + sentiment_targets + intent + extracted_needs
    │ tag_source='ai', AI单独触发的sentiment
    │
    ▼
[Layer 4: Hybrid] rule & ai agree → tag_source='hybrid'; ai-only → 'ai'; rule-only → 'rule'
    │ 所有4层完成后写入 content_topics
    │
    ▼
content_topics.topic_metadata.sentiment_targets → feature_aliases 标准化 (语义层)
content_units.source_metadata.extracted_needs → need_statements → topic_clusters (需求层)
```

### tag_source 分类

| tag_source | 含义 | 占比 |
|------------|------|------|
| `subratings` | ProductReview subRatings直接映射 (subRatings表实际0行, 预计C-9后启用) | ~0% |
| `rule` | 仅规则层关键词触发 | — |
| `ai` | 仅AI层检测 | — |
| `hybrid` | rule + ai 两者均触发 | — |

### Tag体系 V3 (19 tags × 2 markets, powertrain-agnostic)

6分类: 价格价值 (2) + 产品体验 (6) + 可靠与安全 (1) + 售后服务 (1) + 品牌市场 (2) + 购买决策 (2) + 市场特有 (4) + 其他 (2)
详见 `tag_schema.json`。

---

## 5. Web Application Architecture

### Backend: FastAPI V2.0

- **入口文件**: `web/app.py` (重写, 删V1 browse/*, ~500行)
- **数据库层**: `web/database.py` (只读连接, `query_db()` 复用, SQL安全校验)
- **AI引擎**: `web/ai_engine.py` (DeepSeek NL→SQL翻译, `web/ai_prompt.md` 为system prompt)

**10个 `/api/v2/*` 端点** (1:1对应 DataAdapter 10方法 + Pydantic response_model):

| # | 端点 | 实测 | 用途 |
|---|------|------|------|
| 1 | `GET /api/v2/overview?market=au` | 3.6s | KPI + 19 tags + sentiment分布 + 月度trend |
| 2 | `GET /api/v2/clusters?market=au` | 1.1s | 33 clusters + sentiment/satisfaction/importance/top_brands/trend |
| 3 | `GET /api/v2/clusters/{slug}` | <0.5s | 单cluster详情 + post_sentiment + top_needs |
| 4 | `GET /api/v2/clusters/{slug}/quotes` | <0.5s | 单cluster关联quote (max 2,428条) |
| 5 | `GET /api/v2/quotes?...` | <1s | 全文搜索 + 6种筛选 (cluster/tag/brand/sentiment/platform/q) |
| 6 | `GET /api/v2/painpoints?market=au` | 0.2s | 33 cluster-level pain ranking + Phase 2 feature-level pain overlay (`cluster+feature`) |
| 7 | `GET /api/v2/brands/{key}/profile` | instant | 品牌档案 (is_preset=true, C-8真实化) |
| 8 | `GET /api/v2/vehicles?market=au` | <0.5s | 8车型 + 28版本 (has/miss used by Battlecard) |
| 9 | `GET /api/v2/brand-cluster-matrix?market=au` | ~0.5s | 品牌×cluster矩阵 (2,269 cells) |
| 10 | `GET /api/v2/market-lens?market=au` | ~1s | 4条件+2服务 → slug解析 (按 market_lens_config.json) |

**五条全局口径 (所有端点强制遵循)**:
1. `WHERE quality_flag='normal'` — 排除2,979低质量行
2. FTS搜索 `JOIN content_units ON rowid WHERE quality_flag='normal'`
3. 日期范围使用**半开区间** `< 次月01` (禁BETWEEN, 决策 #20)
4. Cluster对外用 `slug` 作稳定主键 (numeric id 27-59仅内部, 决策 #49)
5. 平台筛选: `json_extract(source_metadata, '$.source_platform')`

### Frontend: Single-File SPA

- **文件**: `web/static/prototype-v7.html` (2,128行 / 150KB)
- **框架**: Vanilla JS, 零构建依赖, 浏览器直接打开即可用
- **图表**: Plotly.js 2.35 CDN (safePlot wrapper + 三层SVG artifact防护)
- **字体**: Poppins (标题) + Lora (正文), Google Fonts CDN
- **交互**: 5页导航 + 5种抽屉 + 图表点击下钻 + Quote Bank报告工作区

**DataAdapter (Repository Pattern)**: 10 async方法, UI不直接访问数据源.
```
render函数 → DataAdapter.getOverview() → fetch(/api/v2/overview) → 渲染
            ├── DataAdapter.getClusters()                         (USE_MOCK=false)
            ├── DataAdapter.getQuotes({filters})
            ├── DataAdapter.getPainPoints()
            ├── DataAdapter.getBrandProfile(key)
            ├── DataAdapter.getVehicles()
            ├── DataAdapter.getBrandClusterMatrix()
            └── DataAdapter.getMarketLens()
```

**5页结构**:
| 页 | 核心chart | 回答的问题 |
|----|----------|-----------|
| Overview | Cluster×Sentiment热力图 + Brand×Cluster矩阵 + 痛点Top10 + Tag全景条 + 月度Trend | 有什么需要关注? |
| Battlecard | 价位段/品牌多选 + 配置对标表(颜色编码) + 价格-配置散点图 | 竞品打什么仗? |
| Market Insights | 4驾驶条件 + 2服务区域 (购车+售后) | 澳洲用户独有需求? |
| Quote Bank | 6维筛选 + Quote卡片流 + 收藏⭐ + 报告导出(Markdown) | 证据在哪? |
| Drawers | 品牌/Cluster/Feature/Market概览/车型列表 (5种, 差异化内容) | 细节是什么? |

---

## 6. Key Technical Decisions

从64项决策中选取15项架构级决策:

| # | 决策 | 理由 | 日期 |
|---|------|------|------|
| 1 | V3标签体系 powertrain-agnostic (19 tags, 不区分EV/ICE) | 同一用户群讨论同一套需求, ICE数据是EV洞察的补充 | 2026-05-24 |
| 12 | Core+JSON Extension架构 (B2扩展字段全存JSON列) | 渐进式规范化, 不提前优化; 新数据源不改变表结构 | 2026-05-23 |
| 21 | 前端显示主单位从19 tags → topic_clusters (cluster-centric) | tags保证系统化全覆盖, clusters提供业务可读性和细粒度洞察 | 2026-05-27 |
| 22 | cluster情感从content_topics帖子态度聚合 (非need_statements.satisfaction) | 帖子态度反映讨论情感倾向 (分析主目标); satisfaction回答不同问题 | 2026-05-27 |
| 34 | signal_score重设计 [0,1]值域 (upvotes/50×0.3 + len/1000×0.2 + OP×0.1, ×source_weight/0.85) | 旧公式输出[0,100], 79.4%数据>1.0, 与DDL DEFAULT 0.5矛盾 | 2026-05-28 |
| 42 | 前端DataAdapter层 (Repository Pattern, async-ready) | C-7对接时只替换adapter内部~100行, UI~2000行不动 | 2026-05-28 |
| 49 | topic_clusters加slug列 (稳定语义键); 条件/服务→cluster映射按slug解析 | cluster numeric id随重聚类变; tag/slug是稳定骨架; 后端config单一来源 | 2026-05-29 |
| 50 | 加idx_cu_quality索引 | 质量过滤聚合 3761ms→611ms (6.2x) | 2026-05-29 |
| 53 | L3四段论第4段从"硬件配置缺口对标"重定向为"体验/成本/服务痛点优先级排序" | affected_feature多为delivery/price/insurance/OTA等体验类, 与feature_aliases 14硬件key品类错配 | 2026-05-30 |
| 55 | C-7重写app.py (删V1 browse/*, 新建10个/api/v2/*) | V1表已删(posts/post_topics/post_mentions), 无改造基础 | 2026-05-30 |
| 56 | 10端点1:1对应DataAdapter 10方法 + Pydantic response_model | DataAdapter即契约; 前端render零改动 | 2026-05-30 |
| 57 | FTS搜索层 JOIN content_units WHERE quality_flag='normal' | content_fts 98,036全量含2,979低质量行, INSERT触发器有守卫但全量rebuild绕过 | 2026-05-30 |
| 61 | affected_feature 7,802 distinct值 + 长尾极重(67.6%仅1次) → 需要两层架构(canonical+raw) | 原决策#54"~70值curate"仅覆盖27.8%, 不可行 | 2026-06-01 |
| 66 | Phase 2 canonical + raw 已实现：50 canonical keys、36.8% 覆盖、335 行 feature summary、painpoints 返回 cluster+feature | 解冻体验/成本/服务类 L3 痛点优先级，同时保留长尾 raw 搜索 | 2026-06-01 |
| 63 | Quote API分页100→5000 + sentiment硬编码→真实聚合 | 24,667条需大分页; sentiment全neutral导致筛选器无意义 | 2026-06-01 |
| 64 | `.draglayer{pointer-events:none}`在Plotly 2.35阻断heatmap click → 暂时注释 | Plotly版本升级后CSS交互与旧版不兼容 | 2026-06-01 |

---

## 7. Current Limitations

| # | 问题 | 架构影响 | 当前缓解 | 计划修复 |
|---|------|----------|----------|----------|
| L-1 | `vehicle_prices` = 0 | L3量化"价格-功能置换"(#E)冻结; 无时间维度价格分析 | API预留端点 | Phase 3手动录入 |
| L-2 | 硬件配置缺口仍不完整 | Phase 2 已覆盖体验/成本/服务 pain，但不能直接回答硬件缺配量化 | Battlecard 保留车型 has/miss；feature pain 用 canonical overlay | Phase 3 补价格历史 + 更多配置数据 |
| L-3 | `persona` 91%为空 {} | 用户画像交叉分析不可用 | cluster已覆盖使用场景 | C-8做50条抽样验证 |
| L-4 | `intent` 80.8% info_sharing | 12值intent坍缩, 用户旅程分析不可用 | C-7前端intent筛选器标注"Beta" | C-8优化prompt |
| L-5 | `competition` 82.3%假阳性 (规则层裸词误触, <2车型提及) | overview competition数据含大量噪音 | C-7未过滤 (遗留缺口) | C-8规则层加≥2车型门控 + API层tag_source过滤 |
| L-6 | `content_fts` 98,036含2,979低质量行 (全量rebuild绕过触发器) | Quote搜索可能返回deleted/too_short | C-7所有FTS查询JOIN quality_flag='normal' | C-8重建FTS时只索引normal行 |
| L-7 | `affected_feature` 7,802 distinct值, 长尾极重 | 长尾低频值不纳入结构化汇总 | Phase 2 canonical 覆盖 36.8%，长尾 raw 保留搜索 | 后续按新增高频值迭代 mapping |
| L-8 | `source_type` 100% forum_post | 所有洞察来自论坛 → selection bias (#J售后负面放大) | 诚实限定 | Phase 3接入Google Maps经销商评论(P1) |
| L-9 | `subRatings` 表实际0行 | ProductReview结构化自评分为空, 无法用作用户自评分锚点 | — | C-9重新解析ProductReview JSON |
| L-10 | `tag_posts.py` calc_signal_score仍为旧版[0,100]公式 | 新打标帖子signal_score与已修复数据不一致 | — | C-8同步为v2公式 |
| L-11 | DDL与实际DB索引/约束系统性差异 | UNIQUE约束缺失, tag_posts.py用简化schema建库 | Phase 0已补关键索引 | C-8表重建时修复 |
| L-12 | `overview`端点 3.6s | 首屏偏慢 | — | C-8 stats_snapshot预聚合缓存 (目标<1s) |

---

## 8. Extension Points

### 新数据源接入

```
新数据源 (如 dealer_feedback CSV / Google Maps review / YouTube comment)
    │
    ├─ source_type 在 content_units 中已预留4枚举值:
    │   'forum_post' | 'dealer_feedback' | 'chat_message' | 'youtube_comment'
    │
    ├─ 特有字段 → content_units.source_metadata (JSON, 不改变表结构)
    │   格式约定见 source_metadata_schemas.json
    │
    ├─ source_weight 在信号分矩阵中已预留:
    │   dealer_feedback=0.85 | forum_post=0.65 | chat_message=0.35 | youtube_comment=0.25
    │
    └─ 爬虫脚本 → Originaldata/ → tag_posts.py (增量处理) → TaggedData/ → index.db
```

### 泰国市场接入

| 层面 | 当前状态 | 接入要求 |
|------|----------|----------|
| 标签体系 | 19 tags已含th_前缀 | th_conditions + th_policy → AI prompt加market_context |
| 数据库 | market='th'列已预留 | 新增source_type行即可 |
| 车型注册 | vehicle_registry.json已预置BYD/MG/Neta/Isuzu等 | 补充Configdata YAML |
| 前端 | TH全局"数据未接入"横幅 | 移除横幅 + DataAdapter market='th'参数 |
| 语言 | 英文规则+prompt | 需要泰语关键词 + content_tokenized AI预分词 |
| FTS | tokenize='porter unicode61' (英文) | 泰语搜索需content_tokenized列 LIKE或应用层分词 |

### 新分析目标接入

- 新标签: 加入 `tag_schema.json` + `tag_rules.json` keyword rules + AI prompt market_context
- 新cluster: C-6流程 (LLM聚类 → 稳定性测试 → LLM分配 → 人工审核) → topic_clusters.slug
- 新端点: 遵循 `DataAdapter方法 → /api/v2/* → Pydantic response_model → test_contract.py` 1:1模式
- 新前端视图: prototype-v7.html 内遵循 DataAdapter (async fetch) + 三态组件(loading/error/empty) + 竞态保护(AbortController)

### 数据量预估

| 市场 | 当前 content_units | 预期增量 | 数据源 |
|------|-------------------|----------|--------|
| AU | 98,036 | ~10K/month new posts | Whirlpool + Reddit + ProductReview |
| TH | 0 | ~50K initial + ~5K/month | Pantip + LINE + YouTube + dealer CRM |
| Total | 98,036 | ~150K within 6 months | — |

SQLite单文件 <500MB仍可接受 (当前~228MB)。跨市场查询无需join分库。
