# SPEC-001: Phase 2 L3 重定向解冻 — affected_feature canonization

| 字段 | 值 |
|---|---|
| 状态 | **Implemented**（2026-06-01，Phase 2 已落地） |
| 创建 | 2026-06-01 |
| 关联决策 | P2-1（canonical mapping 覆盖策略）, ADR-001 |
| 关联分析目标 | #B（配置删减敏感度）, #H（竞品功能对标缺口）, #E（价格-功能置换，部分） |
| 关联文档 | docs/architecture.md, docs/tag-system.md, docs/data-sources.md |

## 实施结果摘要（2026-06-01）

| 指标 | 结果 |
|---|---|
| canonical key 数 | 50 |
| aliases | 225 |
| mapped needs | 8,550 |
| affected_feature 覆盖率 | 36.8% |
| `feature_discussion_summary` | 335 rows |
| API | `/api/v2/painpoints` 返回 `granularity="cluster+feature"` |

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第一部分：业务层（给你看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 1. 为什么要做这个？

实施前，L3 预测层（"建议配置"）处于冻结状态。冻结原因是：`affected_feature` 字段有 7,802 个不同的值（如 "delivery wait time"、"ota updates"），而且 67.6% 仅出现 1 次——太碎、太乱，无法直接用于排序和分析。

但 L3 不能永远冻结。用户需要回答"哪些体验/成本/服务痛点的优先级最高"——这不依赖于 vehicle_prices（仍为零），只依赖于把现有的 affected_feature 数据结构化。

本 Phase 的目标：**让 L3 第 4 段（"建议配置"）能产出可量化的痛点优先级排名**。该目标已按方案 D 落地，完整执行结果见本文顶部摘要和 `docs/decisions/adr-001-canonical-mapping.md`。

## 2. 做完后是什么样的？

### 场景 A：你在首页看痛点 Top 10
- "交付等待时间" pain_score = 42（来自 435 条投诉，68% 负面）
- "OTA 软件更新" pain_score = 38（来自 242 条讨论，45% 负面）
- "保险费用" pain_score = 35（来自 251 条讨论，52% 负面）
- 每个痛点可点击展开，看到关联的 quote 原文

### 场景 B：你在 Battlecard 页面看竞品对比
- 选择"交付体验"维度 → 显示各品牌在交付维度的讨论量、负面率、pain score
- 标记"机会窗口"（竞品都做得不好 + 用户高频抱怨的领域）
- 标记"入场门槛"（所有竞品都在抱怨 = 行业通病，但用户期望高）

### 场景 C：你向 R&D 输出报告
- Quote Bank 导出中，"建议配置"段不再是空的
- 按照"体验/成本/服务"三类组织痛点 → 每类 top 3 带 pain_score + quote 证据

## 3. 不做什么？

- **NOT**: 接入 vehicle_prices（那是 Phase 3）
- **NOT**: 做"硬件配置缺口对标"（`feature_aliases` 14 个硬件 key 与 affected_feature 品类错配，等 vehicle_prices 接入后单独做）
- **NOT**: 覆盖 100% 的 affected_feature（长尾 67.6% 频次=1 的值不做 canonization，保持原始可搜索即可）
- **NOT**: 修改 need_statements 提取逻辑（那是 C-8 的范围）
- **NOT**: 新增 API 端点（复用现有 /api/v2/painpoints，增强返回字段）

## 4. 优先级

- **MUST**: affected_feature → canonical key 映射层（目标 30~50 个 key，覆盖率 ≥30%；实际 50 keys / 36.8%）
- **MUST**: 填充 feature_discussion_summary 表（cluster-level pain_score）
- **MUST**: painpoints API 返回 feature-level 数据（新增 features 字段）
- **SHOULD**: Battlecard 页面展示 feature-level pain overlay
- **SHOULD**: cluster 抽屉展示该 cluster 下的 top affected_features
- **NICE**: canonical key 自动建议（LLM 辅助新增值的归类）

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第二部分：技术层（给 AI 看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 5. 技术上下文

### 数据现状

| 指标 | 值 |
|---|---|
| need_statements 总行数 | 24,667 |
| 有 affected_feature 的行 | 23,227 (94.2%) |
| distinct affected_feature (lowered) | 7,802 |
| 频次=1 的值 | 5,271 (67.6% distinct, 22.7% needs) |
| Top 20 覆盖 | 3,676 needs (15.8%) |
| Top 70 覆盖 | 6,460 needs (27.8%) |
| Top 100 覆盖 | 7,353 needs (31.7%) |

### 关键发现
- Top 20 affected_feature **全部为体验/成本/服务类**（delivery wait time, purchase price, insurance premium, ota updates, test drive, home charging...），验证了 L3 重定向的正确性
- 大量同义词：ota update/ota updates/software update/software updates、delivery wait time/delivery timeline、price/purchase price/pricing
- 现有 feature_aliases（63 条，14 个硬件 key）与 affected_feature **零匹配**——品类错配

### 涉及的表/文件
- `need_statements` (24,667 rows) — 源数据
- `feature_aliases` — 实施前 63 rows；实施后 284 rows（保留原硬件别名 + Phase 2 别名）
- `feature_discussion_summary` — 实施前 0 rows；实施后 335 rows
- `topic_clusters` (33 rows) — cluster 级聚合
- `content_mentions` (49,034) + `content_topics` (245,931) — pain_score 计算数据源
- `web/app.py` — painpoints 端点增强
- `web/static/prototype-v7.html` — Battlecard + cluster 抽屉增强

## 6. 技术方案（方案 D：两层架构 canonical + raw）

### 架构设计

```
affected_feature (raw, 7,802 values)
    │
    ▼
┌──────────────────────────────────────┐
│  Layer 1: Canonical Mapping          │
│  ~40 canonical keys                 │
│  覆盖 top 100 raw 值 (~32% needs)   │
│                                     │
│  映射规则：                           │
│  - 同义词合并 (ota update/updates/   │
│    software update → ota_software)  │
│  - 层级归类 (charging speed/        │
│    network/home → charging_*)       │
│  - 品类标注 (delivery/pricing/       │
│    insurance/software/charging/     │
│    space/safety/service/comfort)    │
└──────────┬───────────────────────────┘
           │
           ▼
┌──────────────────────────────────────┐
│  Layer 2: Raw Preservation           │
│  长尾 raw 值保留在 need_statements    │
│  仅搜索可命中（FTS5）                 │
│  不做 canonization                   │
└──────────────────────────────────────┘
```

### 6.1 扩 feature_aliases

从 14 硬件 key → 增加体验/成本/服务品类，目标 ~40 canonical key：

| 品类 | Canonical Key | 覆盖的 raw 值示例 | 预计覆盖 needs |
|---|---|---|---|
| 交付 | delivery_timeline | delivery wait time, delivery timeline, EDD, ship tracking | ~600 |
| 价格 | purchase_price | purchase price, price, pricing, driveaway price, RRP | ~600 |
| 保险 | insurance_premium | insurance premium, insurance cost, comprehensive insurance | ~300 |
| 软件 | ota_software | ota updates, ota update, software update, software updates | ~550 |
| 充电 | charging_home | home charging, wall charger, charging installation | ~250 |
| 充电 | charging_speed | charging speed, fast charging, DC charging speed | ~230 |
| 充电 | charging_network | charging network, public charging, chargefox, evie | ~180 |
| 续航 | ev_range | range, real world range, WLTP range, range anxiety | ~240 |
| 空间 | boot_space | boot space, cargo space, trunk space, frunk | ~160 |
| 空间 | rear_seat_space | rear seat space, back seat room, legroom | ~150 |
| 购车 | test_drive | test drive, test drove, demo drive | ~230 |
| 售后 | warranty | warranty, warranty terms, battery warranty | ~130 |
| 售后 | customer_service | customer service, dealer service, after sales service | ~120 |
| 残值 | resale_value | resale value, resale, depreciation, retention value | ~130 |
| 硬件 | auto_wipers | auto wipers, rain sensor, rain sensing wipers | ~150 |
| ... | ... | ... | ... |

### 6.2 映射实现

**方法**：手工 curate（~40 key 量级可控，不做 embedding）

步骤：
1. 提取 top 100 affected_feature 值（覆盖 ~32% needs）
2. 人工归类到 canonical key
3. 写映射表 JSON → 导入 feature_aliases（新增 `category` 列区分硬件/体验/成本/服务）
4. need_statements 新增 `canonical_feature` 列（nullable，仅头部有值）
5. 写 `scripts/build_feature_map.py` 执行映射 + 验证覆盖率

### 6.3 填充 feature_discussion_summary

```
INSERT INTO feature_discussion_summary
SELECT
    cf.canonical_key AS feature_key,
    ns.topic_cluster_id,
    COUNT(*) AS discussion_count,
    SUM(CASE WHEN ct.sentiment = 'negative' THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS negative_ratio,
    AVG(CASE ns.importance
        WHEN 'critical' THEN 1.0
        WHEN 'high' THEN 0.7
        WHEN 'medium' THEN 0.4
        ELSE 0 END) AS avg_importance,
    ... -- pain_score = discussion_count × negative_ratio × avg_importance
FROM need_statements ns
JOIN canonical_feature_map cf ON ns.affected_feature = cf.raw_value
JOIN content_units cu ON ns.content_unit_id = cu.id AND cu.quality_flag = 'normal'
LEFT JOIN content_topics ct ON cu.id = ct.content_unit_id AND ct.tag = ns.need_category
GROUP BY cf.canonical_key, ns.topic_cluster_id
```

### 6.4 API 增强

`/api/v2/painpoints` 返回增加 `features` 字段：

```json
{
  "cluster_slug": "charging-infrastructure",
  "cluster_pain_score": 42.5,
  "features": [
    {"canonical_key": "charging_network", "pain_score": 18.2, "discussion_count": 156, "negative_ratio": 0.65},
    {"canonical_key": "charging_speed", "pain_score": 15.8, "discussion_count": 208, "negative_ratio": 0.42}
  ]
}
```

### 6.5 关键算法

**pain_score 公式**（与 cluster 级一致）：
```
pain_score = discussion_count × negative_ratio × avg_importance_weight
```
其中 importance_weight: critical=1.0, high=0.7, medium=0.4, low=0

**canonical key 覆盖率**：
```
coverage = SUM(needs with canonical_feature IS NOT NULL) / SUM(all needs with affected_feature IS NOT NULL)
```
目标：≥ 30%（头部 ~40 key 覆盖 top 100 raw 值）

## 7. 现有 Skill 是否够用

| 已安装 Skill | 类型 | 此任务的用途 |
|---|---|---|
| sqlite-query-patterns | Reference | DDL 变更 + JSON 列查询 + FTS5 |
| python-conventions | Reference | Python 脚本规范 |
| data-quality-auditor | Task | 映射完成后验证覆盖率 |

> AI 判断：现有 Skill 足够，不需要新安装 Skill。

## 8. AI 行为约束

- 映射表手工 curate，不用 embedding（决策 53/54）
- feature_aliases 扩充不删除现有 63 条硬件别名
- 新增 `canonical_feature` 列为 nullable，不修改 need_statements 现有数据
- `feature_discussion_summary` 仅填充 canonical（头部），不填 raw（长尾）
- DDL 变更必须同步更新 `config/schema_v2.sql`
- 映射表 JSON 放在 `config/` 目录
- 映射脚本需 `--dry-run` 模式

## 9. 备选方案

| 方案 | 为什么不用 |
|---|---|
| A: 手工 curate 70 个值 | 仅覆盖 27.8%，量不够 |
| B: Embedding 聚类 7,802 值 | 品类错配（硬件 key vs 体验/成本/服务值），embedding 无法解决语义鸿沟 |
| C: LLM 全量逐条归类（24,667 × API calls） | 成本高（~$12），且 67.6% 频次=1 的值不值得 canonize |
| **D: 两层架构（canonical + raw）** | ✅ 当前选择：头部结构化聚合（~40 key），长尾保持可搜索 |

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第三部分：验收标准（共用）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 10. 你的验收清单（不看代码就能验）

- [ ] 打开首页 → 痛点 Top 10 中出现"交付等待""OTA 更新""保险费用""充电网络"等体验/成本/服务类痛点（而非全是 cluster 级通用描述）
- [ ] 每个痛点有具体数字（讨论量、负面率、pain_score），不是空的
- [ ] 点击痛点能展开看到相关 quote（至少 3 条有意义的原文）
- [ ] Battlecard 页面出现 feature 级对比（哪些 feature 各品牌都在抱怨）
- [ ] cluster 抽屉中出现"该主题下的关键配置痛点"子区域
- [ ] 数据值符合常识（如：充电网络确实是用户抱怨的热点，OTA 更新确实很多人讨论）

## 11. AI 自验收清单

- [x] `web/test_contract.py` 全绿（59 passed）
- [x] canonical key 覆盖率 ≥ 30%（8,550 / 23,227 = 36.8%）
- [x] canonical key 数量 ~40（实际 50，30~50 范围内）
- [x] `feature_discussion_summary` 行数 > 0（实际 335）
- [x] painpoints API 返回 `features` 字段且非空数组
- [x] pain_score 值域 [0, 100]（标准化到百分制）
- [x] 映射表 JSON 格式有效，所有 canonical key 唯一
- [x] `scripts/build_feature_map.py --dry-run` 执行成功
- [x] DDL 变更已同步到 `config/schema_v2.sql`

## 12. 回归检查

- [x] 现有契约测试全绿（59 passed）
- [x] validate_tags.py 通过
- [ ] tag_posts.py --dry-run 通过（本次未重跑打标流程）
- [ ] 前端 USE_MOCK=false 时页面不报 JS 错误（本次未启动浏览器验收）
- [x] 现有 painpoints API 响应格式向后兼容（旧字段不变，新增 features 字段）
- [x] feature_aliases 现有硬件别名保留，Phase 2 追加别名后表规模 284 行

## 13. 成功指标

| 指标 | 目标值 | 测量方式 |
|---|---|---|
| canonical key 数 | 30~50（实际 50） | `SELECT COUNT(DISTINCT canonical_feature) FROM need_statements WHERE canonical_feature IS NOT NULL` |
| 覆盖率 | ≥ 30%（实际 36.8%） | canonical_needs / total_needs_with_feature |
| painpoints API 耗时 | < 1s | pytest duration |
| feature_discussion_summary 行数 | > 0（实际 335） | `SELECT COUNT(*) FROM feature_discussion_summary` |
| 契约测试 | 全部通过（59 passed） | `pytest web/test_contract.py -v` |
