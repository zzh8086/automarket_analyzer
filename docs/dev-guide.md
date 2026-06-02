# AI Developer Guide — 中高端SUV用户洞察系统 (V3)

> **Target audience**: AI agents executing code in this project.
> **Last updated**: 2026-06-01 | **Schema version**: V2.3 | **DB rows**: ~98K content_units

---

## 1. Environment Setup

```bash
# Python interpreter (Windows, absolute path required)
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"

# API key — environment variable ONLY, never write to any config file
export DEEPSEEK_API_KEY="sk-..."

# Install dependencies
$PY -m pip install -r requirements.txt
```

Dependencies: `fastapi`, `uvicorn`, `pydantic`, `openai`, `httpx`, `pyyaml`, `pytest`.

---

## 2. All Commands

All commands run from project root `D:\ZZH\Analyzer`.

### Tag Posts (core data pipeline)

```bash
$PY scripts/tag_posts.py                      # Incremental: process un-tagged files only
$PY scripts/tag_posts.py --dry-run             # Preview what would be processed
$PY scripts/tag_posts.py --force f1.json f2.json  # Re-tag specific files
$PY scripts/tag_posts.py --force-all           # Full re-tag (~13-15h, auto-backs up index.db)
$PY scripts/tag_posts.py --update-index        # Rebuild index.db from TaggedData/ only
$PY scripts/tag_posts.py --skip-ai             # Rule layer only, skip AI
```

### Config & Validation

```bash
$PY scripts/load_configdata.py                 # Import Configdata/*.yaml → DB (vehicle_specs + variants)
$PY scripts/build_feature_map.py --dry-run     # Validate Phase 2 canonical feature mapping without persisting
$PY scripts/build_feature_map.py --apply       # Apply Phase 2 canonical feature mapping + summary cache
$PY scripts/validate_tags.py                   # Validate tag enum values post-tagging
```

### VOC Benchmark

```bash
$PY scripts/voc_benchmark.py --eval            # Evaluate need extraction quality (F1 against gold)
```

### Web Server & Testing

```bash
$PY -m uvicorn web.app:app --host 0.0.0.0 --port 8080   # Start API server
$PY -m pytest web/test_contract.py -v                    # Run 59 contract tests
```

---

## 3. Paths Reference

```
D:\ZZH\Analyzer/
├── config/                          # Configuration files (read-only to scripts)
│   ├── tag_schema.json              #   19-tag definitions (V3, powertrain-agnostic)
│   ├── tag_rules.json               #   Keyword rules + sentiment_patterns (95+/105-)
│   ├── vehicle_registry.json        #   54 models x 2 markets
│   ├── vehicle_specs_schema.yaml    #   56 standard feature names
│   ├── feature_canonical_map.json   #   Phase 2 canonical feature map (50 keys, 225 aliases)
│   ├── source_metadata_schemas.json #   JSON field conventions per source_type
│   └── market_lens_config.json      #   Condition/Service → cluster slug mappings
├── scripts/                         # Long-term maintained scripts
│   ├── tag_posts.py                 #   Main tagging pipeline (~1200 lines, single entry point)
│   ├── load_configdata.py           #   Config YAML → DB importer
│   ├── build_feature_map.py         #   Phase 2 canonical feature mapping builder
│   ├── validate_tags.py             #   Tag enum validator
│   └── voc_benchmark.py             #   VOC extraction quality eval
├── web/                             # FastAPI application
│   ├── app.py                       #   V2.0 entry point, 10 /api/v2/* endpoints
│   ├── database.py                  #   Read-only SQLite connection + SQL validator
│   ├── ai_engine.py                 #   DeepSeek NL→SQL translator
│   ├── ai_prompt.md                 #   AI system prompt (CHANGELOG inside)
│   ├── test_contract.py             #   55 contract tests (pytest)
│   └── static/                      #   Frontend prototypes (v1-v7, index.html)
├── data/
│   └── index.db                     #   SQLite V2.3 (~228 MB, 15 tables)
├── Originaldata/                    # READ-ONLY — 52 raw crawler JSON files
├── TaggedData/                      # Tagged output (with tags field)
├── Configdata/                      # Vehicle spec YAML files (8 models / 28 variants)
├── archive/                         # Archived scripts + DB backups
├── docs/
│   ├── dev-guide.md                 #   This file
│   ├── decisions/                   #   Design decision records
│   └── specs/                       #   Feature specification documents (3-part format)
├── schema_v2.sql                    # Full DDL reference (15 tables + indexes + triggers)
└── requirements.txt                 # Python dependencies
```

---

## 4. Backup & Recovery

### Automatic
`scripts/tag_posts.py --force-all` auto-copies `data/index.db` → `archive/index.db.YYYYMMDD` before processing.

### Manual
```bash
cp data/index.db "archive/index.db.$(date +%Y-%m-%d)"
```

### DB Migration
```bash
$PY scripts/migrate_v2.2_cluster_slug.py    # Example: V2.1 → V2.2 migration
$PY scripts/build_feature_map.py --apply    # V2.2 → V2.3 Phase 2 feature mapping
$PY -c "import sqlite3; c=sqlite3.connect('data/index.db'); print(c.execute('SELECT * FROM schema_version').fetchall())"
# Verify latest version includes ('2.3',...)
```

---

## 5. Common Errors & Fixes

| Error | Cause | Fix |
|-------|-------|-----|
| DeepSeek API hangs forever | `openai` SDK default no timeout | Set `timeout=httpx.Timeout(120.0, connect=15.0)` on client |
| Subprocess stuck at 0% CPU | No TTY stdin blocks | Add `stdin=subprocess.DEVNULL` to `subprocess.Popen()` |
| Plotly chart shows flickering bars below | Plotly 2.35 creates extra SVG elements with transparent `paper_bgcolor` | CSS: `.plot-container.plotly > svg ~ svg { display: none }` + layout `autosize:false` + JS cleanup loop |
| Heatmap `plotly_click` not firing | `.draglayer { pointer-events: none }` blocks all mouse events in Plotly 2.35 | Comment out that CSS; rely on `fixedrange:true` + `scrollZoom:false` + `config: {doubleClick: false}` |
| FTS search returns deleted/too_short posts | `content_fts` has 98,036 rows (full rebuild bypassed quality trigger) | Always `JOIN content_units ON rowid WHERE quality_flag='normal'` |
| `tag_posts.py` crashes after prompt change | New prompt produces invalid JSON/tags | Run A4 validation first: `--force` on 3 sample files before `--force-all` |
| Web server fails to start | V1 `browse/*` endpoints reference deleted tables | Use `web/app.py` V2.0 (all `/api/v2/*` endpoints); V1 endpoints removed |

---

## 6. AI Behavior Rules (Mandatory)

These rules apply to ALL code changes in this project. Violating any triggers rework.

| # | Rule | Trigger |
|---|------|---------|
| D1 | **Never modify `Originaldata/`** | Any file operation |
| A3 | **`DEEPSEEK_API_KEY` via env var only**, never in config files | API key handling |
| DB1 | **Schema changes via migration script**, never drop-and-rebuild | Adding tables/columns |
| DB2 | **Update `schema_version` table** after every schema change | Migration |
| DB3 | **Web layer is read-only**; `tag_posts.py` is the sole write entry point | DB operations |
| A4 | **Validate prompt on 3 sample files before full re-tag** | AI prompt changes |
| A5 | **Log AI failures to `ai_errors.log`**, never silently skip | API call errors |
| C1 | **Config files are read-only** to scripts; scripts do not modify them | Config access |
| C3 | **One-off scripts move to `archive/`** after use, never stay in root | Script lifecycle |
| P6 | **Discuss design options before coding** — list options + pros/cons + recommendation | Any design decision |

---

## 7. Database Quick Reference

### Core Tables

| Table | Rows | Key Columns |
|-------|------|-------------|
| `content_units` | 98,036 | `id, market, source_type, source_id, content, date, signal_score, intent, quality_flag, source_metadata(JSON)` |
| `content_topics` | 245,931 | `id, content_unit_id, tag(19 values), sentiment, tag_source, topic_metadata(JSON)` |
| `content_mentions` | 49,034 | `id, content_unit_id, model_key, relation, mention_metadata(JSON)` |
| `need_statements` | 24,667 | `id, content_unit_id, need_text, need_category, affected_feature, importance, satisfaction, topic_cluster_id` |
| `topic_clusters` | 33 | `id, slug(stable key), topic_label, primary_category, sentiment_json, need_count, market` |
| `vehicle_specs` | 8 | `id, canonical_name, brand, category(EV/PHEV/Hybrid/ICE), segment` |
| `vehicle_variants` | 28 | `id, spec_id, variant_name, price_aud, drivetrain, battery_kwh, range_wltp_km, features_standard(JSON)` |
| `feature_aliases` | 284 | `id, feature_key, alias, lang, is_primary, category` |
| `feature_discussion_summary` | 335 | `feature_key, display_name, category, topic_cluster_id, pain_score, discussion_count, negative_ratio` |

### Mandatory WHERE Clause

```sql
-- ALL queries against content_units MUST include this:
WHERE quality_flag = 'normal'
-- This excludes 926 deleted + 2,053 too_short rows.
-- FTS5 queries: JOIN content_units ON content_fts.rowid = content_units.id WHERE quality_flag = 'normal'
```

### FTS5 Search

```sql
-- Simple search (porter tokenizer: stemming ON, stop-words OFF)
SELECT cu.id, cu.content_preview, cu.date
FROM content_fts fts
JOIN content_units cu ON fts.rowid = cu.id
WHERE fts MATCH '"ventilated seats"'
  AND cu.quality_flag = 'normal'
ORDER BY cu.signal_score DESC
LIMIT 20;
```

### JSON Extraction Patterns

```sql
-- Extract sentiment targets from content_topics
SELECT json_extract(topic_metadata, '$.sentiment_targets') FROM content_topics;

-- Filter by JSON field value
SELECT * FROM content_units
WHERE json_extract(source_metadata, '$.prompt_hash') = 'bb7f50ce';

-- Aggregate cluster sentiment (4-dimension JSON)
SELECT slug, json_extract(sentiment_json, '$.positive') as pos,
       json_extract(sentiment_json, '$.negative') as neg
FROM topic_clusters;
```
