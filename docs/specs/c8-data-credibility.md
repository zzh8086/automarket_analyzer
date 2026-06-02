# C-8 数据可信度修复 — 三段式规格文档

> 版本: V1 | 日期: 2026-06-02 | 状态: 待审批
> 关联决策: #68 (Token 效率优化, 本次会话前置工作)

---

## Part 1: 业务层

### 1.1 业务背景

C-7 已将 Web 仪表盘接入真实数据，Phase 2 L3 重定向解冻完成。但在实际使用中，5 个数据质量漏洞使部分分析视图不可信：
- competition 标签 82.3% 假阳性 → 竞品对标分析结论不可用
- intent 80.2% info_sharing 坍缩 → 用户旅程阶段分析不可用
- persona 85.9% 为空 → 用户画像不可用
- overview 首页超 1.9s → 用户体验受影响
- sentiment_targets 50% 覆盖率 → L2 解释层"具体配置指向"能力不足

### 1.2 五个子任务: 业务边界与优先级

| # | 子任务 | 严重度 | 修复范围 | 不做什么 |
|---|--------|--------|---------|---------|
| ① | competition 假阳性 | 🔴 致命 | 规则层 + AI prompt + Web 过滤 | 不重建 competition 标签定义，不改变 19 标签体系 |
| ② | intent 坍缩 | 🔴 致命 | AI prompt 引导 + 评估 | 不改变 12 值枚举结构（先试 prompt，不理想再降级） |
| ③ | persona 抽样验证 | 🟡 高 | 人工验证 50 条 | 不修改 prompt（非修复，仅验证准确率） |
| ④ | overview 性能 | 🟡 高 | 预聚合表 + 索引审查 | 不改 API 响应结构，不换数据库 |
| ⑤ | sentiment_targets | 🟡 中 | AI prompt 强化 | 不改变输出 JSON schema |

### 1.3 依赖关系

```
① competition ──┐
② intent ────────┼── 可并行（都改 prompt，可同批测试）
⑤ targets ──────┘
③ persona ──── 独立（人工抽样，不依赖代码改动）
④ overview ─── 独立（纯后端优化）
```

---

## Part 2: 技术层

---

### 2.1 子任务 ①: competition 82.3% 假阳性修复

#### 2.1.1 根因分析

**数据证据**:
```
competition 标签: 20,624 条
├── rule:  14,638 (71%)
├── ai:     5,134 (25%)
└── hybrid:   852 (4%)

帖子中 ≥2 车型:  3,660 (17.7%)  ← 真正在做竞品对比
帖子中 <2 车型: 16,964 (82.3%)  ← 假阳性
```

**假阳性样本**:
| post_id | 内容摘要 | 被误标原因 |
|---------|---------|-----------|
| 3 | "Software update has been done. So far so good." | 含 "between" 或 "compared" 等词 |
| 6 | "Piece of rubbish, I bought an Audi Q5..." | 单车型抱怨，不含对比 |
| 40 | "Good car for cruising on country roads - BUT!" | 优缺点讨论，不含竞品对比 |
| 66 | "Great all rounder car for a small family" | 纯用车体验，无对比 |

**代码根因**: `scripts/tag_posts.py` 第 298-319 行

```python
# 第 298-301 行: 关键词匹配——无条件直接命中
for kw in kw_list:
    if kw.lower() in content_lower:
        matched = True    # ← "between""options""considering" 任何上下文都命中
        break

# 第 312-319 行: multi_model 门控——只在关键词未命中时作为 fallback
if not matched and is_multi_model:  # ← "not matched" 意味着关键词已匹配的直接跳过
    if has_trigger and len(vehicles_found) >= 2:
        matched = True
```

**配置根因**: `config/tag_rules.json` 第 382-412 行，competition 关键词含 20 个通用词:
```
"between", "options", "considering", "alternative", "deciding", "which one",
"should I get", "better pick", "better buy", "better choice"
```
这些词在非对比语境中出现频率极高。

**AI 层根因**: 同一 prompt (第 359 行) 定义 competition 为 `"model comparison, cross-shopping between specific models, 'vs' discussions"`——但没有明确要求"必须提及 ≥2 个具体车型"。AI 可能将单车型讨论也标为 competition。

#### 2.1.2 修复方案

**方案 B (推荐)**: 规则层 + AI 层双源头修复

| 改动点 | 文件 | 具体改动 |
|--------|------|---------|
| 规则层门控前置 | `scripts/tag_posts.py` L298-319 | 将 `len(vehicles_found) >= 2` 条件从 fallback 提升为所有 competition 匹配的必要条件 |
| 收紧关键词 | `config/tag_rules.json` L382-412 | 删除 "between""options""considering""alternative""deciding""which one""should I get""better pick""better buy""better choice" |
| AI prompt 加约束 | `scripts/tag_posts.py` L359 | competition 定义后追加: `MUST mention at least 2 specific vehicle models from the vehicle list. Single-model discussions are NOT competition.` |
| Web 层过滤 (保险) | `web/app.py` L256-263 | `_agg_tag_sentiment` 中 competition 标签加 `AND (ct.tag_source IN ('ai','hybrid') OR (ct.tag_source='rule' AND ...))`——如果规则层已修好则不需要，仅做保险 |

**规则层改动详情** (`apply_rules` 函数):

```python
# 旧逻辑 (L298-319):
for kw in kw_list:
    if kw.lower() in content_lower:
        matched = True
        break
if not matched and is_multi_model:
    if has_trigger and len(vehicles_found) >= 2:
        matched = True

# 新逻辑:
for kw in kw_list:
    if kw.lower() in content_lower:
        if is_multi_model and len(vehicles_found) < 2:
            continue   # competition 必须 ≥2 车型
        matched = True
        break
if not matched and is_multi_model:
    if has_trigger and len(vehicles_found) >= 2:
        matched = True
```

#### 2.1.3 验证方法

1. 改完后在 3 个 sample 文件上 dry-run
2. 对比修复前后 competition 标签数量
3. SQL 验证: competition 帖子中 ≥2 车型的比例应从 17.7% 升至 >80%
4. 人工抽查 20 条修复后的 competition 帖子，确认语义正确

---

### 2.2 子任务 ②: intent 80.2% info_sharing 坍缩

#### 2.2.1 根因分析

**数据证据**:
```
info_sharing:    76,204 (80.2%)  ← 坍缩
complaint:        8,618 (9.1%)
advice:           2,634 (2.8%)
speculation:      2,593 (2.7%)
praise:           1,162 (1.2%)
evaluation:       1,086 (1.1%)
awareness:          957 (1.0%)
consideration:      642 (0.7%)
purchase:           575 (0.6%)
early_ownership:    538 (0.6%)
long_term_ownership: 47 (0.05%)
repurchase:           1 (0.001%)
```

**应该被归为其他 intent 但被标为 info_sharing 的样本**:
| post_id | 实际内容 | 正确 intent |
|---------|---------|------------|
| 59117 | "somehow go off the weight in the seat... Or better yet use the cabin camera" | speculation/advice |
| 63545 | "But it has much more detailed/adjustable scheduling options" | advice |
| 9660 | "The EV is absolutely going to be more reliable. Modern EVs have active battery management" | advice/speculation |
| 23157 | "White with black interior is the base option. Other colours are 1500 or 3k more" | info_sharing (正确) |

**代码根因**:
- `scripts/tag_posts.py` 第 497 行: `result["intent"] = "info_sharing"` (AI 缺失字段时的 fallback)
- 第 637/647 行: JSON 解析失败时 intent = "info_sharing"
- AI prompt 第 383-384 行: 12 类平铺列举，无优先级引导，无判定标准

**根因总结**: 三个层面叠加导致坍缩——
1. **默认值坍缩**: 代码 fallback = info_sharing
2. **AI 安全偏好**: 12 分类太细，AI 倾向选最中性安全的
3. **prompt 缺乏引导**: 没有说"先判断楼主在做什么，再选 intent"

#### 2.2.2 修复方案

**方案 C (推荐)**: 两步走——先 prompt 引导，效果不理想再降级分类

**Step 1: Prompt 强化** (零代码风险)

在 `SYSTEM_PROMPT_TEMPLATE` 第 383 行 INTENT 段替换为:

```
## INTENT (choose ONE — classify what the POST AUTHOR is doing):

First, ask yourself: "What is the author's primary goal in writing this post?"
Then choose from:

**Action-oriented** (author is DOING something):
- awareness: first time learning about a model/feature, asking basic questions
- consideration: actively deciding between models, weighing pros/cons
- evaluation: analyzing specific aspects in depth, comparing specs
- purchase: discussing order/price/negotiation/delivery for their own purchase
- complaint: expressing frustration or dissatisfaction (even mildly)
- praise: expressing satisfaction or delight
- advice: giving recommendations or guidance to others
- speculation: predicting, guessing, or wondering about future events

**State-oriented** (author is SHARING their situation):
- early_ownership: first weeks/months of owning a new vehicle (impressions, discoveries)
- long_term_ownership: reflecting on ownership experience over months/years
- info_sharing: neutral factual information sharing with no clear action or sentiment
- repurchase: discussing buying the same model/brand again

CRITICAL: complaint/praise/advice are MORE COMMON than info_sharing in forums. 
If the post has ANY emotional tone or actionable content, pick the specific intent. 
info_sharing should be a LAST RESORT for truly neutral, factual-only posts.
```

**Step 2: 评估** (改 prompt 后在 3 sample 文件上跑 --dry-run):
- 目标: info_sharing 占比从 80% 降至 ≤50%
- 如果达标 → C-8 intent done
- 如果不达标 → 将 12 值降级为 5 值: question / experience / complaint / praise / comparison

#### 2.2.3 验证方法

1. 改 prompt 后在 3 sample 文件上 dry-run
2. 对比 intent 分布变化: info_sharing 占比应明显下降
3. 人工抽查 20 条各类 intent，确认分类合理
4. 特别检查 complaint/praise/advice 是否从 info_sharing 中"释放"出来

---

### 2.3 子任务 ③: persona 91% 为空 → 抽样验证

#### 2.3.1 根因分析

**数据现状**:
```
empty_persona:  81,668 (85.9%)
has_persona:    13,389 (14.1%)
```

**有值 persona 的分布**:
| usage | 数量 | budget_range | 数量 |
|-------|------|-------------|------|
| commuter | ? | value_seeker | ? |
| family_daily | ? | premium_buyer | ? |
| ... | | ... | |

**根因**: 论坛帖子天然缺乏用户画像信号。
- AI prompt 第 401-404 行已定义 persona 三维度 (usage/budget_range/ev_experience)，但:
  1. 论坛用户很少会说"我是 commuter，预算敏感"
  2. 三维度全为 nullable，AI 倾向于不填
  3. 决策 #36 已决定 persona 降级，C-8 只验证不修复

#### 2.3.2 验证方案

1. **分层抽样 50 条**: 从 13,389 条有 persona 的帖子中，按 `platform × usage × budget_range` 分层抽样
2. **人工读帖判断**: 阅读原文，判断 AI 推断的 persona 是否合理（合理/部分合理/不合理）
3. **准确率报告**: 如果 >80% 准确 → persona 数据可用，标记 C-8 done；如果 <60% → 讨论是否修复 prompt
4. **不修改代码**，纯验证任务

#### 2.3.3 验收标准

- 抽样 50 条完成
- 准确率报告输出
- 根据准确率决定下一步: >80% = done, 60-80% = 可选择性修 prompt, <60% = 必修

---

### 2.4 子任务 ④: overview 3.6s 性能优化

#### 2.4.1 根因分析

**实测数据**:
```
6 个 SQL 查询总耗时: 1.919s (热缓存)
├── COUNT content_units:         <0.01s
├── COUNT models tracked:        ~0.2s (子查询 + HAVING)
├── platform GROUP BY:           ~0.1s (JSON extract + GROUP BY)
├── COUNT topic_clusters:        <0.01s
├── _agg_tag_sentiment:          0.546s (JOIN + GROUP BY, 76 rows)
└── _agg_top_brands:             0.214s (JOIN + GROUP BY + ORDER BY, 8 rows)

query_cache: 0 rows (未使用)
stats_snapshot: 0 rows (未使用)
```

**EXPLAIN QUERY PLAN 分析**:
```
_agg_tag_sentiment:
  SEARCH cu USING INDEX idx_cu_quality  ← 索引有效
  SEARCH ct USING INDEX idx_ct_cuid     ← 索引有效
  USE TEMP B-TREE FOR GROUP BY          ← 76行聚合，不可避免

_agg_top_brands:
  SEARCH cu USING INDEX idx_cu_quality  ← 索引有效
  SEARCH cm USING INDEX idx_cm_cuid     ← 索引有效
  USE TEMP B-TREE FOR GROUP BY + ORDER BY  ← 189品牌聚合
```

**结论**: 索引覆盖良好，单个查询无法再优化。1.9s 是 95K 数据规模下的合理时间。3.6s 可能来自:
- 首次请求冷缓存 (SQLite page cache 未预热)
- FastAPI + Pydantic 序列化开销
- 多个查询串行执行

#### 2.4.2 修复方案

**方案: stats_snapshot 预聚合**

`stats_snapshot` 表已在 schema_v2.sql 中定义（DDL 存在），当前 0 行。利用它缓存 overview 的聚合结果。

```sql
-- stats_snapshot 结构 (已存在，无需 DDL 变更)
CREATE TABLE IF NOT EXISTS stats_snapshot (
    snapshot_key TEXT PRIMARY KEY,   -- 如 'overview:au'
    data_json TEXT,                   -- JSON 快照
    computed_at TEXT,                 -- 计算时间
    ttl_seconds INTEGER DEFAULT 3600 -- TTL 1h
);
```

**实现**:
1. 在 `web/app.py` overview 端点加缓存逻辑: 先查 stats_snapshot，命中且未过期则直接返回
2. 新建 `scripts/refresh_stats.py`: 计算 overview 聚合，写入 stats_snapshot
3. 修改 `scripts/tag_posts.py`: 每次打标完成后调用 refresh_stats

**预期效果**: overview 从 1.9-3.6s → <0.05s (单行 JSON 读取)

#### 2.4.3 验证方法

1. curl `/api/v2/overview?market=au` 前后耗时对比
2. stats_snapshot 命中率验证
3. 打标后缓存自动刷新验证

---

### 2.5 子任务 ⑤: sentiment_targets prompt 优化

#### 2.5.1 根因分析

**数据证据**:
```
AI/Hybrid 层 sentiment_targets 填充率: 50.0% (34,574/69,191)

问题标签:
  purchase_motivation:  33.7% (1,851/5,497)
  competition:          31.1% (1,860/5,986)
  price_value:          37.8% (1,814/4,797)
  buying_process:       43.6% (3,228/7,408)
  after_sales:          53.4% (1,677/3,138)

表现好的标签:
  reliability_safety:   80.4% (2,643/3,287)
  practicality:         69.0% (2,165/3,137)
```

**代码根因**: AI prompt 第 377-381 行:
```
## SENTIMENT TARGETS (per topic, optional):     ← "optional"
When the user mentions a SPECIFIC vehicle feature/config, list the targets
```

第 428 行:
```
sentiment_targets per topic max 3              ← 只有上限，无下限
```

**根因**: prompt 将 targets 标记为 optional，且示例中的 feature 偏向硬件配置（HUD、suspension、glass roof），对 buying_process/after_sales/purchase_motivation 等服务类标签的 targets 缺乏引导。

#### 2.5.2 修复方案

**Prompt 改动** (第 377-381 行替换为):

```
## SENTIMENT TARGETS (per topic, REQUIRED when sentiment is positive or negative):

When sentiment is positive or negative, you MUST provide at least 1 target. When neutral/mixed, targets are optional.

Target types by tag:
- Hardware features: "HUD", "suspension", "glass roof", "heated seats", "360 camera", "towing", "battery", "charging speed"
- Software/UX: "CarPlay", "OTA", "voice control", "app", "navigation"
- Driving: "steering", "acceleration", "gearbox", "fuel economy", "one-pedal", "regen braking"
- Service: "warranty", "insurance premium", "service cost", "dealer experience", "parts wait", "mobile service"
- Purchase: "test drive", "delivery time", "finance rate", "trade-in value", "ordering process"
- Value: "resale value", "running costs", "TCO", "FBT savings"

Format:
- feature: common name from the examples above
- sentiment: positive / negative / neutral
- detail: short quote or paraphrase (max 80 chars)
Max 3 per topic. At least 1 when sentiment is positive or negative.
```

#### 2.5.3 验证方法

1. 改 prompt 后在 3 sample 文件上 dry-run
2. 对比 targets 填充率: 整体应从 50% 升至 >70%
3. 重点检查 buying_process/after_sales/purchase_motivation 的提升幅度
4. 人工抽查 20 条 targets，验证 feature 名称和 sentiment 准确性

---

## Part 3: 验收标准

### 3.1 AI 自检项

| # | 检查项 | 方法 | 通过标准 |
|---|--------|------|---------|
| ①-a | competition 规则层 ≥2 车型门控 | dry-run 3 files | competition rule 标签中 ≥2 车型占比 >80% |
| ①-b | competition AI prompt 约束 | dry-run 3 files | competition AI 标签中 ≥2 车型占比 >80% |
| ①-c | competition 总假阳性率 | SQL 全量检查 | 总假阳性率 <30% (从 82.3% 降到) |
| ②-a | intent info_sharing 占比下降 | dry-run 3 files | info_sharing <50% (从 80.2% 降到) |
| ②-b | intent 各类分布合理 | 人工抽查 20 条 | complaint/praise/advice 数量明显增加 |
| ③ | persona 准确率 | 人工抽样 50 条 | 准确率报告输出（不做数值目标） |
| ④ | overview 响应时间 | curl 计时 | <0.5s (从 1.9-3.6s) |
| ⑤-a | sentiment_targets 填充率 | dry-run 3 files | 整体 >70% (从 50%) |
| ⑤-b | 薄弱标签提升 | dry-run 3 files | buying_process >60%, purchase_motivation >50% |
| 全 | 契约测试 | pytest web/test_contract.py | 59 passed |
| 全 | 语法检查 | py_compile | 所有改动脚本编译通过 |

### 3.2 用户验证项

| # | 检查项 | 方法 |
|---|--------|------|
| U1 | competition 标签在前端显示可信 | 打开 Quote Bank，筛选 competition，阅读 10 条确认都是在对比车型 |
| U2 | intent 筛选器有意义 | Quote Bank 按 intent 筛选，各类别有实质内容差异 |
| U3 | persona 抽样结果 | 查看 50 条抽样 + AI 的 persona 推断，判断是否合理 |
| U4 | 首页打开速度 | 浏览器 F5 刷新首页，体感 <1s |
| U5 | sentiment_targets 在 drawer 中显示 | 打开品牌/话题 drawer，click 具体 quote，能看到具体配置指向 |

### 3.3 实施顺序

```
Step 1: ① competition (规则层) → dry-run 验证 → 通过后继续
Step 2: ② intent + ⑤ targets (prompt 同批改) → dry-run 验证 → 通过后继续
Step 3: ④ overview (stats_snapshot) → curl 验证
Step 4: ③ persona (人工抽样) → 准确率报告
Step 5: 全量契约测试 + 语法编译 → git checkpoint
```

### 3.4 风险与回滚

| 风险 | 应对 |
|------|------|
| competition 门控过严，漏掉隐含对比 | 保留 vehicle_detection competition_triggers 作为第二道匹配 |
| intent prompt 改动影响其他标签质量 | 只改 INTENT 段，不动话题/情感/mentions 定义 |
| stats_snapshot 缓存过期未刷新 | TTL 1h + tag_posts.py 打标后自动刷新 |
| 改 prompt 后全量 --force-all 10h+ | 不需要 --force-all。新增 `--b2-upgrade` 只重跑 AI 层（如果已实现），或者用 `--force` 逐文件重打 |

---

## 附录: 当前数据基线 (修复前)

```
competition:
  total tags: 20,624 (rule 14,638 + ai 5,134 + hybrid 852)
  <2 vehicles: 16,964 (82.3%)
  >=2 vehicles: 3,660 (17.7%)

intent:
  info_sharing: 76,204 (80.2%)
  complaint: 8,618 (9.1%)
  advice: 2,634 (2.8%)
  speculation: 2,593 (2.7%)
  praise: 1,162 (1.2%)
  其他 7 类: 3,846 (4.0%)

persona:
  empty: 81,668 (85.9%)
  filled: 13,389 (14.1%)

overview:
  hot cache: ~1.9s
  cold cache: ~3.6s (projected)
  query_cache: 0 rows
  stats_snapshot: 0 rows

sentiment_targets:
  AI+hybrid overall: 34,574/69,191 (50.0%)
  weakest: competition 31.1%, purchase_motivation 33.7%, price_value 37.8%
```
