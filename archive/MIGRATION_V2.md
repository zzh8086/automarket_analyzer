# Schema V2 迁移指南

## 变更摘要

| 旧 (V1) | 新 (V2) | 说明 |
|---|---|---|
| `posts` | `content_units` | 核心表重构: 加 market/source_type/lang/source_metadata/content_tokenized |
| `post_topics` | `content_topics` | 加 topic_metadata JSON (sentiment_targets/severity/ai_confidence) |
| `post_mentions` | `content_mentions` | 加 mention_metadata JSON (comparison_outcome/win_reason) |
| `posts_fts` | `content_fts` | 加 content_tokenized + source_metadata 列 |
| — | `vehicle_specs` + `vehicle_variants` | **新增**: Configdata YAML 入库 |
| — | `vehicle_prices` | **新增**: 价格历史追踪 |
| — | `feature_aliases` | **新增**: 配置名标准化映射 (←→ AI sentiment_targets) |
| — | `feature_discussion_summary` | **新增**: 竞品对战台"灵魂查询"缓存 |
| `agg_brand_topic_sentiment` | `query_cache` | 不再预计算, 改为按需查询缓存 |
| — | `stats_snapshot` | 新增: 仪表盘快速加载用 |
| `purchase_meta` | `purchase_meta` | 不变 (仅外键改为 content_unit_id) |

## 迁移步骤

### 1. 备份旧数据库
```bash
cp index.db index.db.v1.backup
```

### 2. 执行 schema_v2.sql 建表
```bash
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
$PY -c "
import sqlite3
db = sqlite3.connect('index.db')
with open('schema_v2.sql', 'r', encoding='utf-8') as f:
    db.executescript(f.read())
db.commit()
print('Schema V2 created')
"
```

### 3a. 导入车型配置数据
```bash
# 依赖: pip install pyyaml
$PY load_configdata.py              # 预览: --dry-run
$PY load_configdata.py --refresh-discussion   # 导入后刷新 feature_discussion_summary
```

### 3b. 数据迁移 (旧 → 新)
```bash
$PY migrate_v1_to_v2.py
```

此脚本负责:
- 从 `posts` 迁移到 `content_units` (自动补充 market='au', source_type='forum_post')
- 从 `post_topics` 迁移到 `content_topics` (topic_metadata 初始化为 NULL)
- 从 `post_mentions` 迁移到 `content_mentions` (mention_metadata 初始化为 NULL)
- 重建 FTS5 索引
- 更新自增序列

### 4. 重新打标 (全量)
```bash
$PY tag_posts.py --force-all --schema v2
```

### 5. 验证
```bash
$PY -c "
import sqlite3
db = sqlite3.connect('index.db')
print('content_units:', db.execute('select count(*) from content_units').fetchone()[0])
print('content_topics:', db.execute('select count(*) from content_topics').fetchone()[0])
print('content_mentions:', db.execute('select count(*) from content_mentions').fetchone()[0])
print('FTS rows:', db.execute('select count(*) from content_fts').fetchone()[0])
"
```

## 配置文件对应关系

| V1 文件 | V2 文件 | 状态 |
|---|---|---|
| `tag_schema.json` | `tag_schema_v2.json` | 增量: 加 markets/market_context/sub_topics/severity_values |
| `tag_rules.json` | `tag_rules_v2.json` | 增量: 加 th_conditions/th_policy/signal_scoring |
| `vehicle_registry.json` | `vehicle_registry_v2.json` | 增量: 加 markets 字段 + 泰国车型 (BYD Dolphin/Neta/Isuzu等) |
| — | `source_metadata_schemas.json` | 新增: 各 source_type JSON 约定 |
| — | `schema_v2.sql` | 新增: 完整 DDL |

## 切换时机

1. 当前重打标任务完成后
2. 确认 `index.db` 数据完整 (85,212 posts)
3. 备份 → 删库重建 → 重新导入打标
4. 更新 `tag_posts.py` 读取新配置文件
5. 更新 `web/database.py` 适配新 schema
6. 更新 `web/app.py` API 适配新字段

## 回滚方案

如果迁移后发现问题:
```bash
cp index.db.v1.backup index.db
# 重启 Web 服务即可
```
