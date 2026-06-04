# C-8B 历史重打方案 — 三段式规格文档

| 字段 | 值 |
|---|---|
| 状态 | 待用户审批 |
| 创建日期 | 2026-06-04 |
| 最近更新 | 2026-06-04（V4，补齐影子 DB 刷新算法、FTS trigger、manifest 与测试机制） |
| 父规格 | `docs/specs/c8a-v2-c61-routing-dedup-hotfix.md` |
| 触发原因 | C6.1 双 seed dry-run 已完成，AI enrichment 质量接近可全量落库 |
| 上游门控 | 用户必须先完成 C6.1 residual 业务验收；验收前不入 C-8B |

审批说明：

- 本文档是 C-8B 历史重打方案。用户审批 Part 1 + Part 3 且完成 C6.1 业务验收后，才能开始实施。
- 本轮不直接在正式 `TaggedData/` 和正式 `data/index.db` 上施工；先生成 `TaggedData_c8b_work/` 和 `data/index.c8b_build.db`，验证通过后再切换。
- 本轮包含必要的 P0 代码修复：`quality_flag` 精确重建、schema 文件一致性、`--skip-index`、工作目录参数、影子 DB 刷新、FTS trigger 修正、run manifest/resume。
- 执行前必须通过 Whirlpool 预检 dry-run 和所有安全检查。

---

## Part 1: 业务层

### 1.1 C-8B 是什么

C-8B 是用 C6.1 版 `tag_posts.py` 对全部 52 个 JSON 文件（98,036 条帖子全量）重新执行一次全量打标，将 C1→C6.1 七轮迭代中积累的 intent、competition、sentiment_targets、mentions、topic routing 改进落到新的打标结果和新的索引数据库中。

当前正式 `data/index.db` 是 2026-06-01 C-5 全量打标后的产物，尚未应用 C-8A V2 的历史重打结果。

### 1.2 当前卡点

C6.1 已完成两组 md-only dry-run，但仍需用户从业务角度确认 residual 是否可接受：

| 报告 | 结果摘要 | 状态 |
|---|---|---|
| `reports/c8a_v2_dryrun_20260604_171707.md` | ProductReview 91.9%，Reddit 70.0%，Volvo 86.7% | 待用户业务验收 |
| `reports/c8a_v2_dryrun_20260604_171915.md` | ProductReview 72.9%，Reddit 86.4%，Volvo 91.7% | 待用户业务验收 |

只有当用户确认这些 residual 在业务上可接受，C-8B 才能进入执行。

### 1.3 与 C-5 正式库的差异

| 维度 | C-5 正式库 | C-8B 预期 |
|---|---|---|
| intent | `info_sharing` 坍缩，约 80% | complaint / praise / long_term_ownership / purchase 等显著增加 |
| sentiment_targets | 仅约 14.1% topic 有 target | target 覆盖显著上升，目标 >40% |
| competition | 规则层关键词过宽，假阳性高 | 无 >=2 车型证据的 competition 被移除 |
| mentions | 无正文证据校验 | 过滤幻觉 mention，补充正文中真实出现的车型 |
| topic routing | sales / brand / fuel-cost 可误入 `tech_software` | C2→C6.1 通用 routing rules 修正 |
| target 去重 | 长列表帖存在漏抽或重复 | 长列表补抽，跨 topic 轻量去重 |
| `competition_validation` | 不存在 | 写入 `source_metadata` |
| `topic_rationale` | 不存在 | 写入 `content_topics.topic_metadata.sentiment_targets` |
| topic 体系 | 19 个 topic | 不变 |
| VOC / need_statements | 24,667 条 | 不重跑，必须保持引用正确 |

### 1.4 本轮包含什么

| 范围 | 是否包含 | 说明 |
|---|---|---|
| C6.1 residual 业务验收门控 | 包含 | 未通过不执行 C-8B |
| Whirlpool 预检 dry-run | 包含 | 执行前门控 |
| P0：`quality_flag` 精确重建 | 包含 | 按 Phase 0 规则复算，不用 AI noise |
| P0：`config/schema_v2.sql` 一致性修复 | 包含 | 补齐 `quality_flag` 字段定义 |
| P0：工作目录输出 | 包含 | 新结果写入 `TaggedData_c8b_work/` |
| P0：影子 DB 构建 | 包含 | 新 DB 写入 `data/index.c8b_build.db` |
| P0：`--skip-index` 参数 | 包含 | Phase A 只打标不建库 |
| P0：`--update-index` 影子刷新语义 | 包含 | Phase B 不再复用 DROP/CREATE 建库路径 |
| P0：run manifest / resume | 包含 | 只跳过同一 run_id 已完成文件 |
| P0：FTS5 trigger 修正 | 包含 | 后续增量也只索引 normal 内容 |
| 全量重打 52 个 JSON | 包含 | 使用 C6.1 当前逻辑 |
| 正式切换 | 包含 | 验证通过后替换 `TaggedData/` 和 `data/index.db` |
| 修改 Web/API | 不包含 | 10 个端点不变 |
| 重跑 VOC/need_statements | 默认不包含 | 仅当映射校验失败时作为补救 |
| Persona 修复 | 不包含 | C-8 子任务 3 |
| Overview 性能优化 | 不包含 | C-8 子任务 4 |
| 修改 `Originaldata/` | 不包含 | 原始数据只读 |

### 1.5 方案选项

| 方案 | 做法 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| A. 原地重打 | 备份后直接覆盖 `TaggedData/` 和 `data/index.db` | 实现最少 | 约 25 小时内正式目录处于半成品，失败回滚压力大 | 不推荐 |
| B. 只用工作目录，最后原地建库 | `TaggedData_c8b_work/` + 正式 DB 重建 | 打标阶段安全 | 建库阶段仍有外键/半升级风险 | 不推荐 |
| C. 工作目录 + 影子 DB + 验证后切换 | 先生成 `TaggedData_c8b_work/` 和 `index.c8b_build.db`，通过后替换正式产物 | 当前系统始终可用，失败可丢弃工作区，验收清晰 | P0 改动略多 | **推荐** |

**推荐方案 C**。理由：C-8B 是一次 98K 帖的高成本历史重打，风险重点不是能不能跑完，而是跑完后能否稳定解释、稳定验证、稳定回滚。影子构建能把失败限制在工作产物内，不影响当前 Web。

---

## Part 2: 技术层

### 2.1 总体执行架构

```
正式产物（执行前保持可用）
────────────────────────────────────────
TaggedData/               C-5 正式打标结果
data/index.db             C-5 正式索引库

C-8B 工作产物
────────────────────────────────────────
TaggedData_c8b_work/      C-8B 新打标结果
data/index.c8b_build.db   C-8B 影子数据库
reports/c8b_*.md          预检/自检报告

验证通过后切换
────────────────────────────────────────
TaggedData/               替换为 C-8B 结果
data/index.db             替换为 C-8B 影子 DB
```

### 2.2 P0 修复 1：`quality_flag` 精确重建

当前 `build_index_db()` 重建 `content_units` 时没有创建/写入 `quality_flag`。Web/API 所有核心查询都依赖 `WHERE quality_flag='normal'`，因此 C-8B 必须先修复。

`quality_flag` 不使用 AI noise 判断，必须复用 Phase 0 数据质量规则：

| 条件 | `quality_flag` |
|---|---|
| `content = '[deleted]'` 或 `content = '[removed]'` | `deleted` |
| `content IS NULL` 或 `content = ''` 或 `LENGTH(content) <= 20` | `too_short` |
| 其他 | `normal` |

验收必须精确匹配当前 52 文件基线：

| 指标 | 目标 |
|---|---|
| `content_units` 全量 | 98,036 |
| `quality_flag='normal'` | 95,057 |
| `quality_flag='deleted'` | 926 |
| `quality_flag='too_short'` | 2,053 |

如果这些数字变化，必须解释原始文件数量或清洗规则为什么变化。否则 Phase B 不通过。

### 2.3 P0 修复 2：`config/schema_v2.sql` 一致性

当前实际 DB 有 `content_units.quality_flag`，但 `config/schema_v2.sql` 的 `content_units` 定义缺少该字段，后面却创建 `idx_cu_quality`。这是 schema 文件不自洽。

C-8B P0 必须同步修复：

- 在 `config/schema_v2.sql` 的 `content_units` 定义中加入 `quality_flag TEXT DEFAULT 'normal'`。
- 保留 `CREATE INDEX idx_cu_quality ON content_units(quality_flag)`。
- 将 `config/schema_v2.sql` 中的 `cu_ai / cu_ad / cu_au` 三个 FTS trigger 同步替换为过滤版，保证新建库也只索引 normal 内容。
- 在 `scripts/tag_posts.py` 的内联 `CREATE TABLE IF NOT EXISTS content_units` 中同步加入 `quality_flag TEXT DEFAULT 'normal'`。
- 在 `scripts/tag_posts.py` 写入 `content_units` 的 INSERT/UPDATE 字段中同步写入 `quality_flag`。
- 不新增业务列，不升级 schema version；记录为“重建逻辑与 schema 文件一致性修复”。

### 2.4 P0 修复 3：工作目录参数

新增参数建议：

```text
--tagged-dir PATH       读写 tagged JSON 的目录，默认 TaggedData
--index-db PATH         build_index_db 输出的 DB 路径，默认 data/index.db
--update-index          Phase B 模式：从 --tagged-dir 刷新 --index-db
--skip-index            处理文件后不自动建库
--run-id ID             本次全量重打 run id，用于 manifest/resume
```

Phase A 使用：

```powershell
python scripts/tag_posts.py --force-all --skip-index --tagged-dir TaggedData_c8b_work --run-id c8b_YYYYMMDD_HHMMSS
```

Phase B 使用：

```powershell
python scripts/tag_posts.py --update-index --tagged-dir TaggedData_c8b_work --index-db data/index.c8b_build.db
```

V4 中的 `--update-index` 不再等同于旧 `build_index_db()` 的 DROP/CREATE 全量建库路径。它必须调用新的影子库刷新函数，例如：

```text
refresh_shadow_index_db(tagged_dir, index_db)
```

该函数只允许刷新影子库。C-8B 执行期禁止将 `--index-db` 指向正式 `data/index.db`；正式切换只能通过已验证影子 DB 的文件替换完成。

### 2.5 P0 修复 4：run manifest / resume

不能用“目标文件存在且无 checkpoint”判断是否完成，因为正式 `TaggedData/` 已有 52 个 C-5 旧文件。

C-8B resume 规则：

1. Phase A 只写 `TaggedData_c8b_work/`。
2. 每个输出 JSON 顶层写入：
   - `_c8b_run_id`
   - `_tagged_at`
   - `_prompt_hash`
   - `_tagged_version`
3. `TaggedData_c8b_work/_manifest.json` 记录 52 个文件的状态：`pending / running / complete / failed`。
4. 重跑时只跳过同一 `run_id`、状态为 `complete`、且文件可解析的输出。
5. 如果某文件有 checkpoint 或 manifest 状态为 `running/failed`，允许从 checkpoint 恢复或重新处理该文件。

文件内 checkpoint 机制沿用当前 `tag_posts.py` 已有实现：

- full AI checkpoint：`TaggedData_c8b_work/_checkpoints/{filename}.checkpoint.json`
- enrichment checkpoint：`TaggedData_c8b_work/_checkpoints/{filename}.enrichment.checkpoint.json`
- manifest 中的 `checkpoint_full / checkpoint_enrichment` 记录对应 checkpoint 路径或 `null`。
- 本轮 resume 以文件级 manifest 为主；单文件中断时优先沿用现有 checkpoint 恢复，若 checkpoint 无法解析，则该文件重新处理。

Manifest schema：

```json
{
  "run_id": "c8b_YYYYMMDD_HHMMSS",
  "started_at": "2026-06-04T12:00:00",
  "finished_at": null,
  "prompt_hash": "v3_xxx",
  "tagged_dir": "TaggedData_c8b_work",
  "files": {
    "productreview_toyota-rav4_Toyota_RAV4_7decf04c.json": {
      "status": "complete",
      "started_at": "2026-06-04T12:01:00",
      "finished_at": "2026-06-04T12:10:00",
      "posts_tagged": 1234,
      "full_ai_count": 100,
      "enrichment_count": 450,
      "skip_ai_count": 684,
      "checkpoint_full": null,
      "checkpoint_enrichment": null,
      "error": null
    }
  }
}
```

### 2.6 P0 修复 5：影子 DB 构建与外键策略

当前正式库中 `need_statements.content_unit_id` 外键指向 `content_units.id`。直接在正式库里 `DROP content_units` 会触发外键失败，且会带来 need 引用错位风险。

推荐实现：

1. Phase B 前复制正式 DB：

```powershell
Copy-Item data/index.db data/index.c8b_build.db -Force
```

2. 在 `data/index.c8b_build.db` 中执行 `refresh_shadow_index_db(tagged_dir, index_db)`，使用 **UPDATE 原地刷新** 策略：

| 表 | 动作 |
|---|---|
| `content_units` | 保留 id 稳定，按 `source_id` 更新内容、intent、metadata、quality_flag |
| `content_topics` | 删除并按 C-8B tagged 结果重建 |
| `content_mentions` | 删除并按 C-8B tagged 结果重建 |
| `purchase_meta` | 删除并按 C-8B tagged 结果重建 |
| `agg_brand_topic_sentiment` | 删除并按 C-8B mentions × topics 重建 |
| `content_fts` | 重建 |
| `need_statements` | 默认保留 |
| `topic_clusters` | 保留 |
| `vehicle_specs / vehicle_variants / feature_aliases` | 保留 |

3. `source_id` 集合必须严格一致：

| 校验 | 通过标准 |
|---|---|
| 影子 DB 现有 `content_units.source_id` 集合 | 98,036 个 |
| `TaggedData_c8b_work/` 生成的 source_id 集合 | 98,036 个 |
| DB 有但 TaggedData 没有 | 0 |
| TaggedData 有但 DB 没有 | 0 |

不允许自动 INSERT 新 `content_units`。C-8B 是同一批 52 文件的历史重打，新增或缺失任何 `source_id` 都说明输入、去重或构建逻辑异常。出现集合不一致时，Phase B 失败，不允许切换正式 DB。

4. 影子库刷新算法：

```text
refresh_shadow_index_db(tagged_dir, index_db):
  connect index_db
  load db_source_id_to_id from content_units
  load tagged posts from tagged_dir/*.json and build tagged_source_id set
  assert tagged_source_id set == db_source_id set

  drop old FTS triggers
  delete content_topics / content_mentions / purchase_meta / agg_brand_topic_sentiment

  for each tagged post:
    source_id = f"{filename}__{shortLink}__{floor}"
    content_unit_id = db_source_id_to_id[source_id]
    quality_flag = compute_phase0_quality_flag(content)
    update content_units set
      content, author, date, signal_score, intent, market, source_type,
      lang, source_metadata, content_tokenized, fetch_date, quality_flag
      where id = content_unit_id
    insert content_topics using content_unit_id
    insert content_mentions using content_unit_id
    insert purchase_meta using content_unit_id when present
    accumulate agg_brand_topic_sentiment from mentions x topics

  insert agg_brand_topic_sentiment
  rebuild content_fts with normal rows only
  recreate filtered FTS triggers
  validate counts and source_id mapping
```

5. 不修改旧 `build_index_db()` 的行为给普通增量路径使用，除非同时完成同等安全修复。C-8B Phase B 必须走 `refresh_shadow_index_db()`，不得走当前 DROP/CREATE 路径。

### 2.7 FTS5 策略

C-8B 推荐趁本轮修正 FTS，只索引 normal 内容：

```sql
INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
SELECT id, content, content_tokenized, source_metadata
FROM content_units
WHERE quality_flag = 'normal';
```

验收标准：

| 指标 | 目标 |
|---|---|
| `content_fts` 行数 | 95,057 |
| FTS 搜索 | `web/test_contract.py` 全部通过 |
| deleted/too_short | 搜索结果不返回低质量内容 |

如果执行时决定继续保留全量 FTS（98,036），必须在执行记录中明确写出原因，并继续要求所有 Web FTS 查询 JOIN `quality_flag='normal'`。推荐策略仍是只索引 normal。

FTS trigger 修正策略：

1. Phase B 刷新影子库前，先 drop 旧 trigger：`cu_ai / cu_ad / cu_au`（以及历史名 `content_fts_insert / content_fts_delete / content_fts_update`，如果存在）。目的不是防止删除 topic/mention 子表的副作用，而是防止后续 UPDATE `content_units` 时触发旧的不过滤 FTS 同步。
2. 批量 UPDATE `content_units`、重建 topic/mention/purchase 表。
3. DROP/CREATE `content_fts`，手动插入 `quality_flag='normal'` 的 95,057 行。
4. 重建过滤后的 trigger，供后续增量打标使用。

过滤 trigger 语义：

```sql
-- INSERT: 只有 normal 内容进入 FTS
CREATE TRIGGER cu_ai AFTER INSERT ON content_units
WHEN NEW.quality_flag = 'normal'
BEGIN
  INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
  VALUES (NEW.id, NEW.content, NEW.content_tokenized, NEW.source_metadata);
END;

-- DELETE: 无条件删除旧 FTS row
CREATE TRIGGER cu_ad AFTER DELETE ON content_units
BEGIN
  INSERT INTO content_fts(content_fts, rowid, content, content_tokenized, source_metadata)
  VALUES('delete', OLD.id, OLD.content, OLD.content_tokenized, OLD.source_metadata);
END;

-- UPDATE: 先删除旧 FTS row；如果 NEW 是 normal，再插入新 row
CREATE TRIGGER cu_au AFTER UPDATE ON content_units
BEGIN
  INSERT INTO content_fts(content_fts, rowid, content, content_tokenized, source_metadata)
  VALUES('delete', OLD.id, OLD.content, OLD.content_tokenized, OLD.source_metadata);
  INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
  SELECT NEW.id, NEW.content, NEW.content_tokenized, NEW.source_metadata
  WHERE NEW.quality_flag = 'normal';
END;
```

不能简单给 UPDATE trigger 加 `WHEN NEW.quality_flag='normal'`。如果一条内容从 normal 变成 too_short，简单 WHEN 会导致 trigger 不触发，旧 FTS row 残留。

### 2.8 Whirlpool 预检 dry-run

Whirlpool 占全量数据约 40%，且帖型包含船期追踪、长线程引用、新品牌竞品讨论。Phase A 前必须用真实 AI 做 dry-run。

固定预检文件：

```powershell
if (-not $env:DEEPSEEK_API_KEY) { throw "DEEPSEEK_API_KEY is not set" }

python scripts/tag_posts.py --dry-run --force `
  productreview_toyota-rav4_Toyota_RAV4_7decf04c.json `
  reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json `
  thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json `
  whirlpool_ModelY.json `
  whirlpool_Zeekr_7X.json `
  --sample-posts 10 --sample-seed 20260604
```

文件选择理由：

| 文件 | 用途 |
|---|---|
| ProductReview RAV4 | C6.1 回归锚点，验证 ProductReview 长列表/target 逻辑未回退 |
| Reddit BMW X3 | C6.1 回归锚点，验证 Reddit competition / charging 边界未回退 |
| Volvo EX60 thread | C6.1 回归锚点，验证 Whirlpool 长线程基础样本未回退 |
| `whirlpool_ModelY.json` | 大体量 Whirlpool 样本，覆盖软件、交付、车主讨论 |
| `whirlpool_Zeekr_7X.json` | 新品牌/竞品/订单讨论样本，覆盖 Whirlpool 未充分测试形态 |

通过标准：

| 检查 | 通过标准 |
|---|---|
| Whirlpool target 覆盖 | 两个 Whirlpool 文件 raw target 覆盖不低于 60%，或低于 60% 时有明确业务解释 |
| missing target | 不集中出现在同一 topic，不能暴露系统性漏抽 |
| delivery / order / 船期帖 | 不污染 `competition`、`tech_software` 等无关 topic |
| mention | 抽查 10 条，无正文证据幻觉车型 |
| 长线程引用 | 不把引用楼层中的无关车型误当成本帖观点 |

预检不通过，不进入 Phase A。

### 2.9 API Key 安全

- `DEEPSEEK_API_KEY` 只能通过环境变量传入。
- 执行文档不展示、不复制、不记录 key。
- 检查方式只判断是否存在：

```powershell
if (-not $env:DEEPSEEK_API_KEY) { throw "DEEPSEEK_API_KEY is not set" }
```

### 2.10 影子 DB 测试连接

为了在正式切换前验证 `data/index.c8b_build.db`，P0 允许 Web DB 连接层和 `web/test_contract.py` 支持一个只读环境变量：

```powershell
$env:ANALYZER_DB_PATH = "data/index.c8b_build.db"
python -m pytest web/test_contract.py -v
```

规则：

- 不新增或修改任何 Web/API 端点。
- 默认不设置 `ANALYZER_DB_PATH` 时仍读取 `data/index.db`。
- 设置 `ANALYZER_DB_PATH` 时，Web、契约测试和 `scripts/voc_benchmark.py` 只读连接指定 DB。
- 改动 `web/test_contract.py` 或 DB 连接层后，必须跑契约测试。

### 2.11 成本与时间估算

| 项目 | 估算 |
|---|---|
| AI 调用总数 | 约 75,000 次 |
| 输入 token | 约 50M |
| 输出 token | 约 22M |
| API 成本 | DeepSeek-V3 约 $35-50 |
| 预算上限 | $50 |
| Phase A | 约 25 小时 |
| Phase B | 约 30 分钟 |
| 人工抽查 | 约 30 分钟 |

说明：

- `--sample-seed` 只影响 dry-run 抽样。Phase A 全量重打不使用抽样，处理全部 98,036 条帖子，不受 seed 影响。
- 当前时间估算基于现有 DeepSeek 调用方式和历史运行速度。执行时如果遇到 API 限速、超时或临时不可用，依赖 checkpoint + manifest 暂停后续跑，不强行绕过限速。

### 2.12 备份策略

| 时机 | 操作 |
|---|---|
| P0 代码修改前 | 备份 `data/index.db` 到 `archive/index.db.c8b_p0_before_YYYYMMDD_HHMMSS` |
| Phase A 前 | 备份 `data/index.db` 到 `archive/index.db.c8b_before_YYYYMMDD_HHMMSS` |
| Phase A 前 | 备份 `TaggedData/` 到 `archive/TaggedData.c8b_before_YYYYMMDD_HHMMSS/` |
| Phase B 前 | 删除旧的 `data/index.c8b_build.db`，重新从正式 DB 复制 |
| 切换前 | 再次备份 `data/index.db` 和 `TaggedData/` |

### 2.13 回滚方案

如果 C-8B 未通过验收，直接丢弃工作产物即可，正式系统不受影响：

```powershell
Remove-Item -Recurse TaggedData_c8b_work -Force -ErrorAction SilentlyContinue
Remove-Item data/index.c8b_build.db -Force -ErrorAction SilentlyContinue
```

如果已经完成正式切换但用户验收失败，恢复备份：

```powershell
Copy-Item archive/index.db.c8b_before_YYYYMMDD_HHMMSS data/index.db -Force
Remove-Item -Recurse TaggedData -Force -ErrorAction SilentlyContinue
Copy-Item -Recurse archive/TaggedData.c8b_before_YYYYMMDD_HHMMSS TaggedData
```

执行恢复前必须确认备份路径存在，且目标路径在项目目录内。

### 2.14 风险登记

| # | 风险 | 严重度 | 概率 | 缓解 |
|---|---|---|---|---|
| R1 | Phase A 约 25 小时执行中断 | 中 | 中 | checkpoint + manifest resume |
| R2 | 旧 `TaggedData/` 被误判为 C-8B 完成 | 高 | 中 | 使用 `TaggedData_c8b_work/` + run_id |
| R3 | 正式 DB 建库失败影响 Web | 高 | 低 | 只构建 `index.c8b_build.db`，验证后切换 |
| R4 | `need_statements` 引用错位 | 高 | 低 | 保留 content_units id，按 source_id 校验 |
| R5 | `quality_flag` 分布错误 | 高 | 中 | 按 Phase 0 规则精确复算，验收写死数量 |
| R6 | API 成本超 $50 | 中 | 低 | manifest/resume，异常时暂停 |
| R7 | Whirlpool 预检暴露新问题 | 中 | 中 | 不通过不入 Phase A |
| R8 | FTS 搜索返回低质量内容 | 中 | 低 | C-8B 只索引 normal，契约测试验证 |

### 2.15 不做的事

- 不新增或修改 19 topic 体系。
- 不新增或修改 Web/API 端点；仅允许 Web DB 连接、契约测试和 `voc_benchmark.py` 读取 `ANALYZER_DB_PATH` 以验证影子 DB。
- 不重跑 VOC 管线，除非 need 映射校验失败。
- 不修复 persona。
- 不修复 overview 性能。
- 不修改 `Originaldata/`。
- 不把 API key 写入任何文件或日志。

---

## Part 3: 验收标准

### 3.1 门控 1：C6.1 业务验收

| # | 检查项 | 通过标准 |
|---|---|---|
| G0-1 | `reports/c8a_v2_dryrun_20260604_171707.md` | 用户确认 residual 业务可接受 |
| G0-2 | `reports/c8a_v2_dryrun_20260604_171915.md` | 用户确认 residual 业务可接受 |

未通过 G0，不执行 C-8B。

### 3.2 门控 2：P0 代码修复自检

| # | 检查项 | 通过标准 |
|---|---|---|
| P0-1 | `scripts/tag_posts.py` 语法 | `python -m py_compile scripts/tag_posts.py` 通过 |
| P0-2 | 配置 JSON | `python -m json.tool config/tag_rules.json config/vehicle_registry.json` 通过 |
| P0-3 | schema 文件 | `config/schema_v2.sql` 中 `content_units` 含 `quality_flag` |
| P0-4 | tag_posts 内联 DDL | `scripts/tag_posts.py` 内联 `content_units` DDL 含 `quality_flag` |
| P0-5 | dry-run 不写正式产物 | `--dry-run --force` 不修改 `TaggedData/` 和 `data/index.db` |
| P0-6 | shadow build 参数 | `--tagged-dir`、`--index-db`、`--run-id` 可用 |
| P0-7 | `--update-index` V4 语义 | 调用 `refresh_shadow_index_db()`，不走 DROP/CREATE `build_index_db()` |
| P0-8 | Web/测试影子 DB 参数 | `web/test_contract.py` 和 Web DB 连接支持 `ANALYZER_DB_PATH` |

### 3.3 门控 3：Whirlpool 预检

| # | 检查项 | 通过标准 |
|---|---|---|
| G1 | Whirlpool 2 文件 dry-run | raw target 覆盖不低于 60%，或低于时有明确解释 |
| G2 | delivery/order/船期路由 | 不污染无关 topic |
| G3 | mention 质量 | 抽查 10 条无幻觉车型 |
| G4 | 长线程引用 | 不把引用楼层观点误作本帖观点 |

### 3.4 Phase A 前检查

| # | 检查项 | 通过标准 |
|---|---|---|
| B1 | 正式 DB 备份 | `archive/index.db.c8b_before_*` 存在且 ≥218MB |
| B2 | 正式 TaggedData 备份 | `archive/TaggedData.c8b_before_*/` 含 52 个 JSON |
| B3 | 工作目录 | `TaggedData_c8b_work/` 不存在，或已确认可删除重建 |
| B4 | API Key | `$env:DEEPSEEK_API_KEY` 非空，不打印值 |
| B5 | Windows 休眠 | Sleep 设置为 Never |

### 3.5 Phase A 完成后检查

| # | 检查项 | 通过标准 |
|---|---|---|
| A-P1 | 工作目录文件数 | `TaggedData_c8b_work/*.json` = 52 |
| A-P2 | manifest | `_manifest.json` 中 52 文件均为 `complete` |
| A-P3 | manifest schema | 包含 `run_id / prompt_hash / files[*].status / posts_tagged / route counts` |
| A-P4 | 正式 TaggedData | `TaggedData/` 修改时间未变 |
| A-P5 | 正式 DB | `data/index.db` 修改时间未变 |
| A-P6 | 抽查 | 人工抽查 3-5 个文件，无系统性异常 |

Phase A 人工抽查 checklist：

| 抽查点 | 怎么看 | 异常信号 |
|---|---|---|
| intent 是否多样化 | 在 3-5 个 JSON 中搜索 `"intent"` | 仍几乎全是 `info_sharing` |
| topics 是否非空 | 每个文件随机看 5 条帖子 | 多数正常长帖没有 topic |
| competition 是否过量 | 搜索 `"tag": "competition"` | 单车型/船期/泛讨论中密集出现 competition |
| sentiment_targets 是否具体 | 搜索 `"sentiment_targets"` | 大量 topic 仍为空，或 target 是泛化空话 |
| mentions 是否有正文证据 | 随机看 10 条 `"mentions"` | 出现正文未提到的车型 |

### 3.6 Phase B 影子 DB 自检

| # | 检查项 | 方法 | 通过标准 |
|---|---|---|---|
| S1 | 影子 DB 存在 | 文件检查 | `data/index.c8b_build.db` 存在且大小合理 |
| S2 | content_units 全量 | SQL | 98,036 |
| S3 | quality_flag 分布 | SQL | normal=95,057 / deleted=926 / too_short=2,053 |
| S4 | source_id 集合 | SQL + TaggedData 扫描 | DB 与 TaggedData source_id 集合完全一致 |
| S5 | content_topics | SQL | 不低于 C-5 的 90%，下降需可解释；competition 清理导致的合理下降不算异常 |
| S6 | intent 修复 | SQL | `info_sharing` 占比 <60% |
| S7 | target 覆盖 | SQL | topic 有 target 的比例 >40% |
| S8 | competition 收敛 | SQL + 抽查 | 总量下降，抽查无明显假阳性 |
| S9 | mention 质量 | 抽查 | 无正文证据幻觉车型 |
| S10 | need_statements 数量 | SQL | 24,667 |
| S11 | need 外键 | SQL | 悬空数 = 0 |
| S12 | need source_id 映射 | SQL 对比正式 DB | 每条 need 的 content_unit_id 对应同一 source_id |
| S13 | FTS5 | SQL | 推荐行数 95,057，搜索结果合理 |
| S14 | FTS trigger | SQL 检查 trigger DDL | INSERT/UPDATE 只索引 normal，DELETE 清理旧 row |
| S15 | Web 契约 | `$env:ANALYZER_DB_PATH='data/index.c8b_build.db'; python -m pytest web/test_contract.py -v` | 全部通过 |
| S16 | VOC 文件 | 文件检查 | `gold_annotated.json` 存在且可解析 |
| S17 | VOC 回归 | `$env:ANALYZER_DB_PATH='data/index.c8b_build.db'; python scripts/voc_benchmark.py --eval gold_annotated.json` | 主题覆盖率不低于 C-5 基线 |
| S18 | agg_brand_topic_sentiment | SQL | 行数 > 0，且与 `build_index_db()` 现有 `content_mentions × content_topics` 聚合口径一致 |

need source_id 映射验收要求：不接受“id 偏移在 ±10 内”。Quote Bank 必须仍引用同一原帖。如果映射不一致，Phase B 不通过，不允许切换正式 DB。

### 3.7 正式切换检查

只有 S1-S18 全部通过后才能切换。

切换前要求：

- 停止正在使用 `data/index.db` 的 Web 服务或测试进程。
- 确认 `data/index.c8b_build.db` 已通过 S1-S18。
- 确认 `archive/index.db.c8b_switch_before_*` 和 `TaggedData_c5_before_c8b_*` 不会覆盖已有目录。

切换动作：

```powershell
# 停止 Web 服务后执行
Copy-Item data/index.db archive/index.db.c8b_switch_before_YYYYMMDD_HHMMSS -Force
Copy-Item data/index.c8b_build.db data/index.db -Force

Rename-Item TaggedData TaggedData_c5_before_c8b_YYYYMMDD_HHMMSS
Rename-Item TaggedData_c8b_work TaggedData
```

切换后检查：

| # | 检查项 | 通过标准 |
|---|---|---|
| C1 | Web 启动 | `localhost:8080` 正常 |
| C2 | 契约测试 | `python -m pytest web/test_contract.py -v` 全部通过 |
| C3 | Overview | KPI / 热力图 / 品牌矩阵合理 |
| C4 | Quote Bank | topic / brand / sentiment 筛选有意义 |
| C5 | Brand 抽屉 | 品牌优缺点有更具体 target |
| C6 | Battlecard / competition | 无明显不合理 competition |

### 3.8 用户验收

| # | 用户检查项 | 判断方式 |
|---|---|---|
| U1 | 首页 Overview | 数据量、热力图、品牌矩阵符合常识 |
| U2 | Quote Bank | 筛选结果更具体，不出现明显低质量内容 |
| U3 | Brand 抽屉 | 品牌自有优缺点 target 更细 |
| U4 | competition | 竞品对战台无明显假阳性 |
| U5 | 标记 C-8B 完成 | intent / competition / sentiment_targets 历史重打完成 |

注意：C-8B 完成后，只能标记 C-8 子任务 1、2、5 的历史重打部分完成。Persona 修复和 overview 性能优化仍需后续单独处理。

### 3.9 不可逆边界

| 动作 | 触发条件 |
|---|---|
| 修改 `scripts/tag_posts.py` | 用户批准 C-8B Part 1 + Part 3，且修改前备份 DB |
| 写 `TaggedData_c8b_work/` | C6.1 验收通过 + P0 自检通过 + Whirlpool 预检通过 |
| 写 `data/index.c8b_build.db` | Phase A 完成并抽查通过 |
| 替换正式 `TaggedData/` 和 `data/index.db` | 影子 DB S1-S18 全部通过 |
| 清理备份 | 用户验收 C-8B 全部通过后，单独确认 |

---

## Part 4: 执行流程总览

```
Step 0: 用户门控
  ├─ 用户审批 C-8B Part 1 + Part 3
  └─ 用户确认 C6.1 residual 业务可接受

Step 1: P0 代码修复
  ├─ 备份 data/index.db
  ├─ 修复 quality_flag 精确重建
  ├─ 修复 config/schema_v2.sql 一致性
  ├─ 修复 tag_posts.py 内联 content_units DDL
  ├─ 新增 --skip-index / --tagged-dir / --index-db / --run-id
  ├─ 定义 --update-index V4 语义：refresh_shadow_index_db()，不走旧 DROP/CREATE build_index_db()
  ├─ 新增 manifest/resume
  ├─ 修正 FTS trigger 为 normal-only
  ├─ 支持 ANALYZER_DB_PATH（web/database.py、web/test_contract.py、scripts/voc_benchmark.py）
  ├─ 刷新 agg_brand_topic_sentiment
  └─ py_compile + JSON 校验

Step 2: Whirlpool 预检
  ├─ 确认 DEEPSEEK_API_KEY 环境变量存在
  ├─ 运行固定 5 文件 dry-run
  └─ 通过 G1-G4

Step 3: Phase A 前备份
  ├─ 备份 data/index.db
  ├─ 备份 TaggedData/
  └─ 准备 TaggedData_c8b_work/

Step 4: Phase A 全量重打
  └─ python scripts/tag_posts.py --force-all --skip-index --tagged-dir TaggedData_c8b_work --run-id c8b_YYYYMMDD_HHMMSS

Step 5: Phase A 验证
  ├─ 52 文件 complete
  ├─ 正式 DB / TaggedData 未变
  └─ 人工抽查 3-5 文件

Step 6: Phase B 影子 DB
  ├─ Copy-Item data/index.db data/index.c8b_build.db
  └─ python scripts/tag_posts.py --update-index --tagged-dir TaggedData_c8b_work --index-db data/index.c8b_build.db

Step 7: 影子 DB 自检
  ├─ 行数 / quality_flag / intent / target / competition
  ├─ need source_id 映射
  ├─ FTS5
  ├─ VOC 回归
  └─ web/test_contract.py（通过环境变量或临时配置指向 data/index.c8b_build.db）

Step 8: 正式切换
  ├─ 再次备份正式产物
  ├─ index.c8b_build.db -> index.db
  └─ TaggedData_c8b_work -> TaggedData

Step 9: 用户验收
  ├─ Overview
  ├─ Quote Bank
  ├─ Brand Drawer
  ├─ Battlecard / competition
  └─ 标记 C-8B 完成

Step 10: 阶段文档更新
  ├─ 更新 PROJECT_CONTEXT.md
  ├─ 更新 docs/project-overview.md
  ├─ 更新 docs/project-history.md
  └─ 用户确认后创建 git checkpoint
```

---

## Part 5: 执行记录

（待执行后填写）
