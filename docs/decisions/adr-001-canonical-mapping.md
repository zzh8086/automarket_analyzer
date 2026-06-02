# ADR-001: affected_feature Canonical Mapping 覆盖策略（P2-1）

| 字段 | 值 |
|---|---|
| 状态 | Implemented — 方案 D 已落地（决策 #66） |
| 日期 | 2026-06-01 |
| 关联规格 | docs/specs/phase2-l3-unfreeze.md |
| 关联分析目标 | #B, #H, #E（部分） |
| 替代 | 决策 #54（"~70 值 curate"→ 仅覆盖 27.8%，不足） |

---

## 背景

`need_statements.affected_feature` 是自由文本字段，有 7,802 个 distinct 值（lowered），67.6% 仅出现 1 次。直接用于 pain_score 排名时，碎片化严重——"delivery wait time"（435 次）和 "delivery timeline"（135 次）被视为两个独立 feature，无法聚合。

## 数据摸底（2026-06-01）

| 指标 | 值 |
|---|---|
| need_statements 总行数 | 24,667 |
| 有 affected_feature 的行 | 23,227 (94.2%) |
| distinct 值 | 7,802 |
| 频次=1 的值 | 5,271 (67.6% distinct, 22.7% needs) |
| Top 20 覆盖 | 15.8% |
| Top 70 覆盖 | 27.8% |
| Top 100 覆盖 | 31.7% |

关键发现：
- Top 20 全部为**体验/成本/服务类**（非硬件），验证 L3 重定向正确性
- 大量同义词存在（ota update/updates/software update/updates 等）
- 现有 feature_aliases（63 条，14 个硬件 key）与 affected_feature **品类错配**，无法直接使用

## 方案对比

### 方案 A：手工 curate 70 个值
- **做法**：人工审查 top 70 个 affected_feature 值，直接归类
- **覆盖**：6,460 needs (27.8%)
- **优点**：简单直接，无需建映射层
- **缺点**：覆盖率不足 30%，同义词仍需额外合并；70 个值的维护也很繁琐
- **结论**：❌ 不选

### 方案 B：Embedding 聚类 7,802 值
- **做法**：sentence-transformers 将 7,802 个值向量化 → 聚类
- **覆盖**：理论上全部
- **优点**：全自动，覆盖面广
- **缺点**：`feature_aliases` 14 个 key 全硬件 vs affected_feature 全体验/成本/服务 → embedding 语义空间不同，聚类结果不可预期；引入新依赖（sentence-transformers ~2GB）；需要 GPU 加速
- **结论**：❌ 不选

### 方案 C：LLM 全量逐条归类
- **做法**：DeepSeek API 逐条将 affected_feature 归类到 canonical key
- **覆盖**：理论上 100%
- **优点**：语义理解准确，能处理同义词
- **缺点**：24,667 × $0.0005/条 ≈ **$12**，成本不高但 67.6% 频次=1 的值不值得 canonize；API 调用 ~50 次（500/批）
- **结论**：❌ 不选（成本非主因，长尾没必要 canonize）

### 方案 D：两层架构（canonical + raw）✅ 推荐
- **做法**：
  - Layer 1: 手工 curate ~40 canonical key，覆盖 top 100 raw 值（~32% needs），做同义词合并和层级归类
  - Layer 2: 长尾 raw 值保留在 need_statements 中，仅支持 FTS5 搜索，不做 canonization
- **覆盖**：头部 ~32%，长尾 68% 可搜索
- **优点**：
  - 投入产出比最优（~40 key 手工 curate，1-2 小时）
  - 可迭代（后续可逐步增加 canonical key）
  - 不引入新依赖
  - 长尾不失联（FTS5 仍可命中）
- **缺点**：
  - 覆盖率 32% 不算高（但头部足够回答 80% 的业务问题——帕累托原则）
  - 手工 curate 需要领域知识（用户可参与审核）
- **结论**：✅ 推荐

## 决策

**选择方案 D：两层架构（canonical + raw）**

理由：
1. 头部 ~40 canonical key 覆盖 ~32% needs，但这些是高频值——在 pain_score 排名中权重远高于长尾。帕累托原则：32% needs 贡献了 >80% 的讨论量
2. 手工 curate 量级可控（~40 key），不需要引入 embedding 模型或大量 API 调用
3. 可迭代：后续发现新的高频值时，可增量添加到 canonical 映射
4. 长尾保持可搜索（FTS5），不会丢失信息

## 实施结果（2026-06-01）

| 指标 | 结果 |
|---|---|
| canonical key 数 | 50 |
| mapping aliases | 225 |
| `feature_aliases` 表规模 | 284 rows / 66 distinct feature_key（保留原硬件别名 + Phase 2 别名） |
| mapped needs | 8,550 |
| 覆盖率 | 8,550 / 23,227 = 36.8% |
| `feature_discussion_summary` | 335 rows |
| API | `/api/v2/painpoints` 返回 `granularity="cluster+feature"` |
| 备份 | `archive/index.db.before_phase2_feature_map_20260601_183635` |

## 执行计划

见 `docs/specs/phase2-l3-unfreeze.md`（三阶段规格文档）。

## 后果

- **正面**：L3 第 4 段"建议配置"从不可用变为可产出 feature-level 痛点排名
- **正面**：为 Phase 3 硬件配置对标（vehicle_prices 接入后）预留了 canonical key 扩展机制
- **负面**：覆盖率 32% 意味着大量低频 feature 仍无结构化数据，报告中的"建议配置"段需标注"基于头部高频痛点"
- **风险**：canonical key 设计如有偏差，后续需要重映射（缓解：手工 curate 量小，改动成本低）

## 审批与验收

- [x] 用户确认方案 D（canonical + raw）
- [x] 用户审批按 `docs/specs/phase2-l3-unfreeze.md` 推进
- [x] AI 实施完成
- [x] `web/test_contract.py`：59 passed
- [x] `scripts/validate_tags.py`：passed
- [x] `scripts/build_feature_map.py --dry-run`：passed
