# Architecture Decision Index

> **Purpose**: This is the quick-reference index of all architectural decisions. AI must consult this before proposing any solution to avoid re-proposing rejected alternatives. Every decision # maps to a fuller record in CLAUDE.md "关键技术决策" table.

---

## Decision Table (All 68)

| # | Date | Decision | Rationale | Status |
|---|------|----------|-----------|--------|
| 1 | 2026-05-24 | V3 powertrain-agnostic tags (19 tags, no EV/ICE distinction) | Same user group discusses same needs; ICE is supplement not opposite | Active |
| 2 | 2026-05-24 | ICE configs (engine/transmission) via sentiment_targets, not standalone tags | Avoid tag bloat; analysis granularity matches business needs | Active |
| 3 | 2026-05-24 | ProductReview subRatings 8/8 full mapping (V1: only 3/8) | Only authoritative user self-rating data; discarding 5 dimensions is severe waste | Active |
| 4 | 2026-05-24 | sentiment_patterns expanded from 22+30 to 60+73 | price_value 50% neutral anomaly; prioritize price/after-sales negative words | Superseded by #41 |
| 5 | 2026-05-24 | range_charging narrowed to EV-only; ICE fuel consumption → fuel_efficiency | Eliminate ICE posts mis-tagged (BMW X3: 18/55→0/55) | Active |
| 6 | 2026-05-24 | AI prompt changed from "EV market" to "premium SUV market"; all tags cover EV+ICE | Eliminate AI bias against ICE posts | Active |
| 7 | 2026-05-24 | ride_comfort narrowed to suspension/NVH/seats; handling/steering → driving_dynamics | Driving pleasure and ride comfort are independent purchase dimensions | Active |
| 8 | 2026-05-24 | AI prompt adds sub-dimension guidance: insurance, test drive, TCO, resale | High-value discussions scattered across tags, need AI-specific identification | Active |
| 9 | 2026-05-24 | VOC benchmark stratified sampling 90 items (30W+30R+30PR); only extract OP needs, distinguish suggestion vs agreement | B2.7 need extraction quality validation | Active |
| 10 | 2026-05-24 | Intent enum migrated from 14 old values to 12 new values (1,962 rows) | V2 user journey stage division | Active |
| 11 | 2026-05-24 | signal_score weighted by source_type (dealer_feedback 0.85, forum_post 0.65, etc.) | Different data sources have different signal strength | Active |
| 12 | 2026-05-23 | Core + JSON Extension architecture: B2 extension fields all in JSON columns, no new columns | Progressive normalization, no premature optimization | Active |
| 13 | 2026-05-24 | tag_posts.py --force-all auto-backs up index.db to archive/ | Prevent irreversible misoperation from full re-tagging | Active |
| 14 | 2026-05-24 | AI call failures written to ai_errors.log | No more silent skip; traceable diagnosis | Active |
| 15 | 2026-05-24 | VOC need extraction: only extract OP's own needs, not reply targets. Distinguish need/suggestion/agreement | Replies often mix in others' needs, causing attribution errors | Active |
| 16 | 2026-05-24 | VOC sampling: stratified (by platform quota) + content length relaxed to 1500 chars | Previously 92% Reddit + 500-char cutoff caused Whirlpool long discussions to be missing | Active |
| 17 | 2026-05-26 | VOC eval framework changed from exact-match to business-theme coverage; old F1=0.748 reflected granularity disagreement not quality defect | Granularity divergence is systemic bottleneck; new framework coverage ~90% | Active |
| 18 | 2026-05-27 | Project path unified to D:\ZZH\Analyzer (single case); removed duplicate memory dirs | Windows NTFS case-insensitive caused same project recognized as multiple projects | Active |
| 19 | 2026-05-27 | CLAUDE.md / PROJECT.md division of responsibility: rules/decisions/risks→CLAUDE.md, design/arch/data→PROJECT.md, phase progress→both | Eliminate duplicate content between two files | Active |
| 20 | 2026-05-27 | Long task (>1h or overnight) pre-launch checklist (AG5) | 05-23 Agent overnight silent failure lesson | Active |
| 21 | 2026-05-27 | Frontend primary display unit switched from 19 tags to topic_clusters; tags retained as secondary filter | Tags guarantee systematic full coverage; clusters provide business readability and fine-grained insight | Active |
| 22 | 2026-05-27 | Cluster sentiment aggregated from content_topics post attitude; need_statements.satisfaction downgraded to auxiliary in cluster drawer | Post attitude reflects user discussion sentiment (primary analysis goal); need satisfaction answers a different question | Active |
| 23 | 2026-05-27 | C-7 (Web API + frontend integration) can parallel C-5/C-6; API based on V2.1 fixed schema unaffected by data value changes | Table schema frozen; C-5/C-6 only change data values not schema | Active |
| 24 | 2026-05-27 | Plotly anti-misoperation must be cured at DOM layer (CSS), not layout dragmode:false | layout dragmode:false breaks plotly_click events (Issue 8/9 recurred 4 times) | Partially superseded by #64 |
| 25 | 2026-05-27 | safePlot() layout params must deep merge (xaxis/yaxis/margin), never Object.assign | Shallow merge overwrites fixedrange:true, losing anti-misoperation protection | Active |
| 26 | 2026-05-27 | prototype-v6: cluster-centric 5 pages + AI sidebar, 1544 lines | Primary display unit switched from 19 tags to 25+ topic_clusters | Active |
| 27 | 2026-05-27 | C-5 silent death: use --force to complete remaining 9 files one-by-one (not --force-all rerun) | --force only processes specified files; final build_index_db reads all TaggedData | Active |
| 28 | 2026-05-27 | tag_posts.py background run: subprocess needs stdin=subprocess.DEVNULL | Process stuck at 0% CPU without this; no TTY stdin causes blocking | Active |
| 29 | 2026-05-27 | OpenAI SDK calling DeepSeek must set timeout=httpx.Timeout(120.0, connect=15.0) | Default no timeout; process hangs forever on API non-response (C-5 attempts 2/3 stuck 30min+) | Active |
| 30 | 2026-05-27 | call_deepseek_batch: checkpoint every 50 posts + progress printing | Large files (5000+ AI posts) had zero progress output; crash loses hours of API calls | Active |
| 31 | 2026-05-28 | C-6 clustering two rounds: ① LLM define clusters + keyword match ② Stability test (3 sample rounds) ③ Keyword noise too high→LLM batch assign (500/batch×50 batches) | Keyword matching has systematic noise but fast; LLM allocation accurate but needs ~50 API calls | Active |
| 32 | 2026-05-28 | C-6 #26 (Software/Hardware 5,360 needs) split to 5 sub-clusters; #27+#55 merged and re-split to ADAS(847)+Basic Automation(834) | LLM over-merged clusters need manual review and split | Active |
| 33 | 2026-05-28 | Data quality fixes: 639 relative dates + 62,322 month-name dates→ISO; 87 invalid intents remapped; 7 invalid need_category fixed; 1,907 Thai tags deleted | Eliminate residual data-layer issues after C-5/C-6 completion | Active |
| 34 | 2026-05-28 | signal_score redesigned to [0,1] range: upvotes/50→0.3 + len/1000→0.2 + OP→0.1, times source_weight/0.85; 4 boosts + 3 penalties | Old formula output [0,100], 79.4% data >1.0, contradicting DDL DEFAULT 0.5 | Active |
| 35 | 2026-05-28 | Low-quality content marked (quality_flag column) not deleted: deleted 926 + too_short 2,053; queries default exclude | Complies with D1 (raw data immutable); reversible operation | Active |
| 36 | 2026-05-28 | persona field demoted (91% empty {}); not fixed in C-7; C-8 do 50-item sample validation | Forum posts hard to infer persona; cluster-centric strategy covers usage scenario analysis | Active |
| 37 | 2026-05-28 | sentiment_targets 13.8% coverage accepted; C-8 optimize ride_comfort/buying_process/after_sales service targets | Excluding tags unsuitable for targets, actual ~25%; cluster-centric strategy reduces importance | Active |
| 38 | 2026-05-28 | intent 80.8% info_sharing demoted to "experimental feature"; C-8 optimize prompt | ProductReview 97.1% info_sharing proves AI classifier bias; cluster-centric strategy makes intent non-core | Active |
| 39 | 2026-05-28 | fuel_efficiency kept as standalone tag (not merged to range_and_efficiency) | 75.5% independent of range_charging; has dedicated cluster #45; ICE classification correct | Active |
| 40 | 2026-05-28 | L3 completion (feature_discussion_summary + vehicle_prices) deferred to C-9; C-7 API reserves endpoints | affected_feature 0.9% match rate→pain_score unreliable; cluster-centric uses cluster-level pain ranking instead | Active |
| 41 | 2026-05-28 | sentiment_patterns expanded to 95+105 (added service/price/wait/insurance sentiment words); no AI sentiment propagation | Rule layer neutral 61.4%→58.5%. Same-post mixed sentiment makes propagation infeasible | Active |
| 42 | 2026-05-28 | V7 frontend introduces DataAdapter layer (Repository Pattern); all render functions async; UI never directly accesses data source | C-7 integration only replaces adapter implementation (~50 lines), not UI code (~200 lines scattered changes) | Active |
| 43 | 2026-05-28 | Brand Drawer uses BRAND_PROFILES (brand-own sentiment) not cluster-associated sentiment. Data from ProductReview+Whirlpool only (by vehicle segment=that brand's owners) | Cluster-associated sentiment makes all brand pages identical; PR+WP segment naturally carries brand ownership | Active |
| 44 | 2026-05-28 | Market Lens expanded to Market Insights, adding purchase channel (#I) + after-sales (#J) sub-areas | Analysis goals #I/#J lacked dedicated views; Market Lens positioned as "market-specific insights" | Active |
| 45 | 2026-05-28 | Overview page adds Tag Panorama Bar (19 tag horizontal bar chart) as auxiliary to cluster heatmap | Cluster-centric view drowns low-volume high-signal tags (fbt_lease/buying_process/delivery_tracking) | Active |
| 46 | 2026-05-28 | AI sidebar made collapsible (48px icon bar ↔ 380px full sidebar) | 1366px screen: 380px fixed sidebar leaves only ~900px for data-dense pages | Active |
| 47 | 2026-05-29 | Plotly 2.35.2 excess SVG artifacts fix: CSS `.plot-container.plotly > svg ~ svg { display: none }` + safePlot autosize:false + container overflow:hidden + JS cleanup loop | Plotly 2.35 creates extra SVG below charts; transparent paper_bgcolor causes page flicker bars. Triple-layer defense | Active |
| 48 | 2026-05-29 | C-6.5 "Contract Reconciliation" gate: align mock↔DB contract + mark fake data before entering C-7; do NOT rewrite app.py directly | Full audit found frontend mock built on "ideal data" (cluster id 1-18 vs real 27-59); direct integration would force render rewrite | Active |
| 49 | 2026-05-29 | Frontend cluster rewritten with DB-real 33 clusters (id 27-59); CONDITION/SERVICE→cluster mapping uses stable slug parsing; server-side config in market_lens_config.json | Cluster numeric ids change (re-cluster/new market); tag/slug is stable skeleton. Re-cluster only changes backend config | Active |
| 50 | 2026-05-29 | topic_clusters add slug column (V2.2 schema) + idx_cu_quality index (quality filter aggregation 3761ms→611ms) | slug as external stable primary key; quality_flag had no index causing slow dashboard default queries | Active |
| 51 | 2026-05-29 | 6 types of fake/placeholder frontend views all get visible badges ("Example"/"Preset"/"Theme-level") + TH global "Data Not Available" banner | Beginner analysts cannot distinguish mock from real data (violates A2 spirit) | Active |
| 52 | 2026-05-29 | Battlecard table rows now driven by real vehicle specs has/miss (not cluster top_features); feature-level pain downgraded to theme-level | top_features empty in real clusters (affected_feature 1.7% match rate); old logic would make Battlecard table completely empty | Active |
| 53 | 2026-05-30 | L3 Segment 4 redirected from "hardware config gap benchmarking" to "experience/cost/service pain point prioritization" | affected_feature mostly experience items (delivery/price/insurance/OTA) mismatched with feature_aliases 14 hardware keys | Active |
| 54 | 2026-05-30 | ~70 distinct affected_feature values manually curated (no embedding) | Volume manageable; hardware config gap benchmarking deferred to vehicle_prices integration (C-9) | Superseded by #61 |
| 55 | 2026-05-30 | C-7 rewrite app.py (delete 5 V1 browse/*, create 10 /api/v2/*) rather than retrofit | V1 tables already deleted (posts/post_topics/post_mentions); runs crash immediately; no retrofit basis | Active |
| 56 | 2026-05-30 | 10 /api/v2/* endpoints 1:1 map DataAdapter 10 methods + Pydantic response_model | DataAdapter IS the contract; frontend render zero changes, only replace adapter internals ~100 lines | Active |
| 57 | 2026-05-30 | C-7 complete: app.py V2.0 (10 endpoints + Pydantic) + 55 contract tests all green + DataAdapter fetch integration + USE_MOCK switch | overview 3.6s / clusters 1.1s / painpoints 0.2s; FTS search JOIN quality_flag excludes dirty rows; trend real monthly aggregation implemented | Active |
| 58 | 2026-05-31 | Plotly container overflow:hidden must NEVER be removed; fix axis label clipping by enlarging container + Plotly margin (t/b/l/r), not removing overflow | Removing overflow:hidden causes SVG artifact flicker bars to return (W10 defense failure); verified twice during browser testing | Active |
| 59 | 2026-05-31 | Month x-axis must use month names (Jan/Feb/...) + type:'category', not numeric strings ("01"/"02") | Plotly treats numeric strings as values causing axis tick/sort anomalies; month names force categorical rendering | Active |
| 60 | 2026-06-01 | Phase 2 L3 unfreeze: three-stage execution framework (Phase 1=C-7 lightweight launch → Phase 2=L3 redirect unfreeze → Phase 3=data credibility+pricing) | Data does not support original "hardware config gap benchmarking" design; deliver L1+L2 first, then incrementally unfreeze L3 | Active |
| 61 | 2026-06-01 | affected_feature data assessment: 7,802 distinct values (lowered), extremely heavy long tail (67.6% appear only once), Top 70 covers only 27.8%. Original decision #54's "~70 values curate" insufficient | Need two-layer architecture (canonical + raw) not pure manual classification. Head uses structured canonical key, long tail keeps raw searchable | Active |
| 62 | 2026-06-01 | C-7 frontend omission fix: Quote Bank/TagBar/Battlecard/MarketLens/4 types of Drawer etc. 8 render functions still read static mock data; DataAdapter existed but was not called | Root cause: C-7 only changed DataAdapter internals and API, did not audit all render function call chains | Active |
| 63 | 2026-06-01 | Quote API two enhancements: ① pagination cap 100→5000 (frontend one-pull full set for client-side filtering) ② sentiment from hardcoded "neutral"→real aggregation from content_topics (priority: negative>positive>mixed>neutral) | 24,667 quotes need large pagination; sentiment all-neutral renders Quote Bank sentiment filter useless | Active |
| 64 | 2026-06-01 | .draglayer { pointer-events: none } CSS in Plotly 2.35 blocks heatmap plotly_click events (conflicts with decision #24). Currently commented out; Brand Matrix click pending user confirmation | draglayer CSS blocks all mouse events in Plotly 2.35; if drag regression occurs, use finer-grained drag sub-element CSS (.nsewdrag/.ewdrag etc.) | Active |
| 65 | 2026-06-01 | 文档体系重构完成：CLAUDE.md 200行 + 10份子文档 + 根目录清洁（30+→9文件） | 信息只存一处，文档分读者，渐进式披露 | Active |
| 66 | 2026-06-01 | Phase 2 canonical + raw implemented: 50 canonical feature keys, 36.8% affected_feature coverage, 335 feature_discussion_summary rows, painpoints API returns cluster+feature | Unfreezes L3 redirected output for experience/cost/service pain priority while preserving long-tail raw search | Active |
| 67 | 2026-06-02 | Codex CLI 双持文件体系：非对称设计，PROJECT_CONTEXT.md（104行共享核心）+ CLAUDE.md（31行薄壳）+ AGENTS.md（37行含安全网冗余） | 共享核心自包含防递归读取；Claude 已验证会 follow 引用故薄；Codex 新人故嵌入 9 条硬规则作安全网；三文件合计 172 行控制 Token 消耗 | Active |
| 68 | 2026-06-02 | Reference Skill 瘦身：python-conventions→docs/python-conventions.md（Document），analyzing-text-with-nlp→删除，sqlite-query-patterns 保留为唯一 Reference Skill | python-conventions 68行大部分与 PROJECT_CONTEXT.md/CLAUDE.md 重复；analyzing-text-with-nlp 触发词过宽且项目不使用其插件；另在 PROJECT_CONTEXT.md 加状态查询止步规则避免递归读文档 | Active |

---

## Decisions by Category

### Tag System
#1, #2, #5, #6, #7, #39

### Database / Schema
#12, #18, #33, #34, #35, #50, #66

### AI / Prompt / LLM
#4, #8, #9, #14, #15, #29, #30, #31, #32, #38, #41

### Frontend / Web / Plotly
#21, #22, #24, #25, #26, #42, #43, #44, #45, #46, #47, #48, #49, #51, #52, #55, #56, #57, #58, #59, #62, #64, #66

### Data Quality / Signal
#3, #10, #11, #33, #34, #35, #36, #37

### Process / Methodology
#13, #16, #17, #19, #20, #23, #27, #28, #40, #48, #53, #54, #55, #56, #60, #61, #63, #66, #67

### L3 / Feature Analysis
#40, #53, #54, #60, #61, #66

---

## Superseded Decisions

| # | Superseded By | Reason |
|---|---------------|--------|
| 4 | #41 | sentiment_patterns further expanded from 60+73 to 95+105 with rule priority changes |
| 24 | #64 | CSS `.draglayer{pointer-events:none}` conflicts with Plotly 2.35 heatmap click events; draglayer CSS commented out |
| 54 | #61 | "~70 values manual curate" found insufficient after data assessment revealed 7,802 distinct values; replaced by two-layer architecture (canonical + raw) |

---

## Frozen / Deferred Decisions

| ID | Description | Status | Target |
|----|-------------|--------|--------|
| P2-1 | Canonical mapping coverage strategy (two-layer: canonical + raw). Option D implemented in decision #66 | **Completed** | Phase 2 |
| #36 | persona field: 91% empty; C-8 do 50-item validation sample | Deferred | C-8 |
| #40 | L3 full hardware config gap + vehicle_prices integration | Deferred | C-9 / Phase 3 |
| #38 | intent classifier optimization (80.8% info_sharing bias) | Deferred | C-8 |
| #37 | sentiment_targets prompt optimization for ride_comfort/buying_process/after_sales | Deferred | C-8 |
| #22 risk | brand profile API returns generic note not preset data | Non-blocking; frontend fallback works | C-8 |
| #23 risk | overview endpoint 3.6s optimization (stats_snapshot pre-aggregation cache) | Deferred | C-8 |

---

## Quick Rules for AI

- **Before proposing ANY solution**: check this index for prior decisions on the same topic
- **If a decision exists in the same category**: explain why the old decision no longer applies before proposing a change
- **Never propose**: standalone ICE tags (#2), EV-only prompt framing (#6), Layout dragmode:false (#24), removing overflow:hidden (#58), hardcoding cluster numeric ids (#49), pure manual affected_feature curation (#54→#61)
- **Always deep-merge** safePlot layout (#25); **always set timeout** on DeepSeek SDK calls (#29); **always check** quality_flag='normal' in queries (#35)
