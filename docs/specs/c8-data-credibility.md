# C-8 数据可信度修复 — 三段式规格文档

> 版本: V2 | 日期: 2026-06-02 | 状态: C-8A 样本 dry-run 已完成，未进入历史重打  
> V2 修订原因: V1 方案方向基本正确，但缺少历史数据修复闭环，部分验收指标偏分布而非准确率，且 `stats_snapshot` 表结构与实际 schema 不一致。
> 2026-06-02 dry-run 结论: 3 个样本已用 DeepSeek 跑真实 dry-run；`TaggedData` 和 `data/index.db` 未写入。样本结果未达到 C-8A 验收线，暂不进入 C-8B 历史重打。

---

## Part 1: 业务层

### 1.1 业务背景

C-7 已将 Web 仪表盘接入真实数据，Phase 2 L3 重定向解冻完成。但实际使用中，5 个数据质量漏洞会让部分视图不可信：

- `competition` 标签 82.3% 假阳性：竞品对标分析不可用
- `intent` 80.2% 坍缩为 `info_sharing`：用户旅程阶段分析不可用
- `persona` 85.9% 为空：用户画像可用性未知
- overview 首页 1.9-3.6s：用户体验受影响
- `sentiment_targets` 50% 覆盖率：L2 解释层“具体配置/服务/价格指向”不足

C-8 的目标不是增加新功能，而是恢复当前仪表盘的可信度。验收重点应是“当前 Web 页面展示的数据是否可信”，不是只让未来新增数据变好。

### 1.2 V2 核心修订

| V1 风险 | V2 修订 |
|---------|---------|
| 只改规则/prompt，未明确旧数据怎么修 | 增加“历史数据重算/覆盖”路径，确保当前 DB 和 Web 同步变好 |
| 过度依赖 Web 过滤 | Web 只读，不作为主要修复；源头标签修好后 Web 自然展示正确口径 |
| intent 只看 `info_sharing` 占比 | 增加人工抽样准确率和混淆检查，避免把中性内容硬改成情绪/建议 |
| persona 只抽“有值”样本 | 同时抽“有值”和“为空”样本，判断是合理缺失还是漏抽取 |
| `stats_snapshot` DDL 写错 | 按实际 schema 使用 `snapshot_key / market / data_json / updated_at` |

### 1.3 五个子任务: 业务边界与优先级

| # | 子任务 | 严重度 | 修复范围 | 不做什么 |
|---|--------|--------|---------|---------|
| ① | `competition` 假阳性 | 🔴 致命 | 规则层 + AI prompt + 历史数据重算 | 不重建 19 标签体系；不靠 Web 隐藏错误 |
| ② | `intent` 坍缩 | 🔴 致命 | AI prompt + fallback 审查 + 抽样评估 + 历史数据重算 | 不立即降级 12 值枚举 |
| ③ | `persona` 可用性验证 | 🟡 高 | 有值/为空双样本人工验证 | 第一轮不改 prompt |
| ④ | overview 性能 | 🟡 高 | 预聚合缓存 + 只读命中 + 写入边界确认 | 不改 API 响应结构；不换数据库 |
| ⑤ | `sentiment_targets` 覆盖不足 | 🟡 中 | AI prompt 强化 + 准确率抽查 + 历史数据重算 | 不改变输出 JSON schema；不强迫 AI 编造 target |

### 1.4 推荐实施分组

```
C-8A 数据语义修复: ① competition + ② intent + ⑤ sentiment_targets
C-8B 当前数据修复: 对受影响历史文件重打/入库，确保 Web 当前数据更新
C-8C 可用性修复: ③ persona 抽样报告 + ④ overview 性能缓存
```

推荐先审批并实施 C-8A + C-8B。原因是 `competition` 和 `intent` 直接影响业务结论，必须优先恢复可信度；overview 是体验问题，persona 先验证再决定是否修。

---

## Part 2: 技术层

### 2.0 已核对的代码事实

本规格 V2 仅核对以下必要文件，不依赖其它项目文档：

- `scripts/tag_posts.py`
- `config/tag_rules.json`
- `web/app.py`
- `config/schema_v2.sql`

核对结果：

- `apply_rules()` 当前确实先做关键词命中，再把 `multi_model` 作为 fallback；因此 `competition` 通用词会绕过“至少 2 车型”门控。
- `SYSTEM_PROMPT_TEMPLATE` 中 `competition`、`INTENT`、`SENTIMENT TARGETS` 定义都较宽，V1 对 prompt 根因判断基本成立。
- `tag_posts.py` 当前只有 `--dry-run`、`--force`、`--force-all`，没有 V1 提到的 `--b2-upgrade`。
- `stats_snapshot` 实际 schema 是 `snapshot_key, market, data_json, updated_at`，没有 `computed_at` 或 `ttl_seconds` 字段。
- `web/app.py` 当前 overview 端点直接实时查询，没有读取 `stats_snapshot`。

---

### 2.1 子任务 ①: `competition` 82.3% 假阳性修复

#### 2.1.1 根因判断

V1 根因分析基本正确，但需要补充一个边界：`competition` 的业务定义应是“用户在做具体车型之间的对比、交叉购买或取舍”，不是所有含 `between/options/considering` 的帖子。

当前问题来自三层叠加：

1. 规则层关键词过宽，且关键词命中绕过 `multi_model` 门控。
2. `tag_rules.json` 中包含多个通用词，如 `between`、`options`、`considering`、`alternative`。
3. AI prompt 没有硬性说明 `competition` 必须出现至少 2 个具体车型。

#### 2.1.2 修复方案

推荐方案：源头修复，不把 Web 过滤作为主方案。

| 改动点 | 文件 | 具体改动 |
|--------|------|---------|
| 规则层门控前置 | `scripts/tag_posts.py` | 对 `multi_model=true` 的规则，关键词/pattern 命中后仍必须满足 `len(vehicles_found) >= 2` |
| 使用配置触发词 | `scripts/tag_posts.py` | 避免在代码中硬编码第二套 competition triggers，优先使用 `tag_rules.json` 的 `vehicle_detection.competition_triggers` |
| 收紧通用关键词 | `config/tag_rules.json` | 删除或降权 `between/options/considering/alternative/deciding/which one/should I get/better pick/better buy/better choice` |
| AI prompt 加硬约束 | `scripts/tag_posts.py` | `competition` 必须提到至少 2 个具体车型；单车型抱怨、单车型体验不是 competition |

Web 层过滤只允许作为临时诊断开关，不建议写入正式业务口径。正式修复应落在标签生成和历史数据重算上。

#### 2.1.3 历史数据修复

只改规则/prompt 不能修复当前 DB。实施后必须执行其中一种路径：

| 路径 | 做法 | 利弊 | 推荐 |
|------|------|------|------|
| A. `--force-all` 全量重打 | 重跑所有原始 JSON 并重新入库 | 最完整，但耗时和 API 成本最高 | 不推荐第一步 |
| B. 受影响文件 `--force` 重打 | 找出含 `competition` 高风险标签的来源文件，逐文件重打 | 改动范围可控，能修当前数据 | 推荐 |
| C. DB 层清理错误 rule 标签 | 只删除 `<2 车型` 的 rule competition 标签 | 快，但需要谨慎写库，且 AI 旧误判仍在 | 可作为补充，不作唯一方案 |

推荐使用 B：先在样本验证，再列出受影响文件清单，分批 `--force` 重打并入库。修改 `tag_posts.py` 前必须先备份 `data/index.db`。

#### 2.1.4 验收标准

- dry-run 3 个样本文件：新增 `competition` 中 ≥2 车型比例 >80%
- 入库后全量 SQL 检查：当前 DB 中 `competition` 的 `<2 车型` 比例 <30%
- 人工抽查 30 条当前 Web Quote Bank 的 `competition`：至少 24 条是真实车型对比
- Web 不应只靠过滤隐藏旧错误；DB 层统计和 Web 展示口径应一致

---

### 2.2 子任务 ②: `intent` 80.2% `info_sharing` 坍缩

#### 2.2.1 根因判断

V1 根因分析基本正确，但 “`info_sharing` <50%” 不能作为唯一验收标准。占比下降可能只是把中性帖子误分到 `complaint`、`advice` 或 `speculation`。

根因包括：

1. prompt 中 12 类平铺，没有判断顺序和边界。
2. AI 对模糊内容倾向选择安全的 `info_sharing`。
3. JSON 解析失败、缺失字段、规则层充分命中等 fallback 会写入 `info_sharing`。

其中 fallback 不一定是错的：解析失败时用安全默认值可以避免数据中断，但需要统计 fallback 占比，不能把它和正常 AI 判断混在一起解释。

#### 2.2.2 修复方案

推荐方案：先加强 prompt 和评估，不立即改 12 值枚举。

新的 INTENT prompt 应强调“作者发帖目的”，但避免过度暗示某些类别一定更多：

```text
## INTENT (choose ONE — classify what the post author is primarily doing):

First ask: "What is the author's main purpose in this post?"

- awareness: first learning about a model/feature, basic discovery questions
- consideration: actively deciding what to buy, weighing options for own decision
- evaluation: analyzing specs, trade-offs, pros/cons, or feature performance
- purchase: own order, price negotiation, finance, delivery, test drive, trade-in
- early_ownership: first weeks/months of ownership, initial impressions/discoveries
- long_term_ownership: months/years of ownership, durability or long-run experience
- repurchase: buying the same model/brand again, loyalty replacement decision
- complaint: dissatisfaction, frustration, defect, regret, poor service
- praise: satisfaction, delight, recommendation based on positive experience
- advice: recommending actions or choices to another user
- speculation: predicting, guessing, rumour, wondering about future events
- info_sharing: neutral factual information only, with no clear decision, advice, emotion, or ownership signal

Tie-breakers:
- If there is clear emotion, prefer complaint/praise over info_sharing.
- If the author tells someone what to do, prefer advice.
- If the author is deciding for their own purchase, prefer consideration/purchase.
- Use info_sharing only for genuinely neutral facts.
```

#### 2.2.3 历史数据修复

Prompt 修复后需要重算当前数据，否则 Web intent 筛选器仍会显示旧分布。

推荐路径：

1. 先对 3 个样本文件 dry-run，记录 intent 分布和人工准确率。
2. 若通过，选取覆盖 Whirlpool/Reddit/ProductReview 的受影响文件分批 `--force` 重打。
3. 重打后重新入库，检查当前 DB 分布和 Web 筛选效果。

不建议在未验证准确率前做 `--force-all`。

#### 2.2.4 验收标准

- dry-run 样本中 `info_sharing` 占比应明显下降，但不把固定阈值作为唯一标准
- 人工标注 60 条样本，覆盖 `info_sharing/complaint/praise/advice/speculation/consideration/purchase`
- intent 总体准确率 ≥75%
- `info_sharing` 召回检查：被判为 `info_sharing` 的样本中，至少 80% 确实是中性事实分享
- 当前 Web Quote Bank 按 intent 筛选后，各类别内容差异能被业务用户读出来

---

### 2.3 子任务 ③: `persona` 85.9% 为空 → 可用性验证

#### 2.3.1 根因判断

V1 “先验证、不修 prompt” 的方向合理。但只抽有 persona 的帖子不够，因为最大问题是为空比例高。需要同时回答两个问题：

1. AI 填了 persona 时，推断是否准？
2. AI 没填 persona 时，原文是否真的缺少画像信号？

#### 2.3.2 验证方案

分两组抽样，共 80 条：

| 样本组 | 数量 | 目的 |
|--------|------|------|
| 有 persona | 40 条 | 验证已填画像是否合理 |
| 空 persona | 40 条 | 验证是否真的没有可推断画像信号 |

抽样应覆盖平台和内容类型，优先包含高信号帖子，例如有购买、用车、家庭、通勤、预算、EV 经验描述的内容。

人工判定分三档：

- 合理：原文有明确证据支持
- 部分合理：方向可接受，但维度不完整或证据较弱
- 不合理：原文无依据或明显误判

#### 2.3.3 验收标准

- 有 persona 样本：合理 + 部分合理 ≥80%
- 空 persona 样本：真正无画像信号 ≥70%
- 如果有 persona 准确率低于 60%，需要另开 persona prompt 修复
- 如果空 persona 中大量存在明显画像信号，说明当前 prompt 过于保守，需要另开修复

---

### 2.4 子任务 ④: overview 性能优化

#### 2.4.1 根因判断

V1 对性能根因判断大体合理：当前 overview 是多条实时聚合 SQL，热缓存约 1.9s，冷缓存可能更慢。索引已有一定效果，继续微调单条 SQL 的收益有限。

但 V1 的 `stats_snapshot` 表结构写错。实际 schema：

```sql
CREATE TABLE stats_snapshot (
    snapshot_key TEXT PRIMARY KEY,
    market       TEXT NOT NULL,
    data_json    TEXT NOT NULL,
    updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

没有 `ttl_seconds` 字段，因此 TTL 需要由代码基于 `updated_at` 判断，或暂不做 TTL，只在打标后刷新。

#### 2.4.2 修复方案

推荐方案：`stats_snapshot` 预聚合，但明确写入边界。

| 部分 | 方案 |
------|------|
| Web 端 | `/api/v2/overview` 先查 `stats_snapshot`；命中未过期则直接返回 JSON |
| 缓存 key | `overview:{market}`，如 `overview:au` |
| 过期判断 | 代码读取 `updated_at`，超过 1 小时视为过期并回退实时查询 |
| 写入位置 | 不在 Web 请求中写库；由写入流程或明确批准的刷新脚本生成快照 |
| API 结构 | 保持 `OverviewResponse` 不变 |

写入边界有两种选择：

| 方案 | 利弊 | 推荐 |
|------|------|------|
| A. `tag_posts.py` 打标结束后刷新 `stats_snapshot` | 符合“打标流程写入”的边界，缓存随数据更新 | 推荐 |
| B. 新建 `scripts/refresh_stats.py` 独立写入 | 便于手动刷新，但会形成新的 DB 写入入口 | 仅在用户批准后使用 |

如果采用 B，规格和代码中必须明确：该脚本只写 `stats_snapshot`，不修改业务标签表。

#### 2.4.3 验收标准

- 缓存命中时 `/api/v2/overview?market=au` <0.5s
- 缓存缺失或过期时能回退实时查询，不返回空数据
- API 响应结构不变，`web/test_contract.py` 通过
- 打标或手动刷新后 `stats_snapshot` 中 `overview:au` 数据更新

---

### 2.5 子任务 ⑤: `sentiment_targets` prompt 优化

#### 2.5.1 根因判断

V1 根因分析基本正确：当前 prompt 把 `sentiment_targets` 标记为 optional，且示例偏硬件配置，导致购买流程、售后、价格价值等标签的 target 覆盖不足。

但 V1 的“positive/negative 必须至少 1 个 target”过强。论坛里有些情绪表达没有明确对象，如果强制填写，可能制造假 target。

#### 2.5.2 修复方案

推荐改为“有明确对象时必填，无明确对象时允许为空”：

```text
## SENTIMENT TARGETS (per topic):

Extract targets when the author mentions a concrete object behind the sentiment.
A target can be a vehicle feature, service process, price/cost item, purchase step, safety item, software function, or ownership factor.

Required when:
- topic sentiment is positive or negative, AND
- the text names or clearly implies a concrete object being praised/criticised.

Do NOT invent a target when the post only expresses a general opinion without a concrete object.

Target examples:
- Hardware/features: HUD, suspension, glass roof, heated seats, 360 camera, towing, battery, charging speed
- Software/UX: CarPlay, OTA, voice control, app, navigation
- Driving: steering, acceleration, gearbox, fuel economy, one-pedal, regen braking
- Service/ownership: warranty, insurance premium, service cost, dealer experience, parts wait, mobile service
- Purchase/value: test drive, delivery time, finance rate, trade-in value, ordering process, resale value, running costs, TCO, FBT savings

Format:
- feature: common object name
- sentiment: positive / negative / neutral
- detail: short quote or paraphrase, max 80 chars
Max 3 per topic.
```

#### 2.5.3 历史数据修复

与 intent 一样，prompt 修复只影响重跑后的数据。需要在 C-8B 中对样本验证通过后的受影响文件分批 `--force` 重打，并重新入库。

#### 2.5.4 验收标准

- dry-run 样本中 targets 整体覆盖率从 50% 提升到 >65%
- `buying_process`、`purchase_motivation`、`price_value` 至少明显提升
- 人工抽查 40 条 targets：准确率 ≥75%
- “无明确对象但被硬填 target”的比例 <15%

---

## Part 3: 验收标准

### 3.1 AI 自检项

| # | 检查项 | 方法 | 通过标准 |
|---|--------|------|---------|
| ①-a | `competition` 规则门控 | dry-run 3 files | 新增 rule competition 中 ≥2 车型比例 >80% |
| ①-b | `competition` AI 约束 | dry-run 3 files | 新增 AI competition 中 ≥2 车型比例 >80% |
| ①-c | 当前 DB 修复效果 | 入库后 SQL 全量检查 | `<2 车型` competition 比例 <30% |
| ①-d | 业务可读性 | 人工抽查 30 条 | ≥24 条是真实车型对比 |
| ②-a | intent 分布 | dry-run + 入库后统计 | `info_sharing` 明显下降，但不单独作为通过标准 |
| ②-b | intent 准确率 | 人工标注 60 条 | 总体准确率 ≥75% |
| ②-c | `info_sharing` 精度 | 人工标注 | 被判为 info_sharing 的样本中 ≥80% 为中性事实 |
| ③-a | persona 有值准确率 | 人工抽样 40 条 | 合理 + 部分合理 ≥80% |
| ③-b | persona 为空合理性 | 人工抽样 40 条 | 真正无画像信号 ≥70% |
| ④-a | overview 响应时间 | curl 计时 | 缓存命中 <0.5s |
| ④-b | overview 回退 | 删除/过期快照后请求 | 能回退实时查询且结构不变 |
| ⑤-a | targets 覆盖率 | dry-run 3 files | 整体 >65% |
| ⑤-b | targets 准确率 | 人工抽查 40 条 | 准确率 ≥75%，硬填比例 <15% |
| 全 | 契约测试 | pytest `web/test_contract.py` | 全部通过 |
| 全 | 语法检查 | py_compile | 所有改动脚本编译通过 |

### 3.2 用户验证项

| # | 检查项 | 方法 |
|---|--------|------|
| U1 | `competition` 标签在前端可信 | 打开 Quote Bank，筛选 competition，阅读 10 条确认都是车型对比 |
| U2 | intent 筛选器有意义 | Quote Bank 按 intent 筛选，各类别有实质内容差异 |
| U3 | persona 抽样结果 | 查看 80 条抽样和 AI 推断，判断“填得准”和“空得合理” |
| U4 | 首页打开速度 | 浏览器 F5 刷新首页，体感 <1s |
| U5 | sentiment targets 可解释 | 打开 drawer/quote 详情，能看到具体配置、服务、价格或购买流程指向 |

### 3.3 实施顺序

```
Step 0: 修改 tag_posts.py 前备份 data/index.db
Step 1: competition 规则 + tag_rules + prompt 修复
Step 2: intent + sentiment_targets prompt 修复
Step 3: dry-run 3 个样本文件，做人工抽样评估
Step 4: 通过后，列出受影响文件清单并分批 --force 重打
Step 5: 入库后验证当前 DB 和 Web 数据口径
Step 6: overview stats_snapshot 缓存，明确写入边界
Step 7: persona 80 条人工抽样报告
Step 8: 契约测试 + 语法检查 + 用户验证 + git checkpoint
```

### 3.4 风险与回滚

| 风险 | 应对 |
|------|------|
| `competition` 门控过严，漏掉隐含对比 | 允许“2 个车型 + 对比触发词/不同车型优缺点”命中；人工抽查同时看漏标 |
| intent prompt 过度纠偏 | 以人工准确率为主，不以占比为唯一目标 |
| targets 覆盖率提升但准确率下降 | 增加“硬填 target”抽查指标 |
| 历史重打耗时过长 | 先受影响文件分批 `--force`，不直接 `--force-all` |
| DB 写入风险 | 修改 `tag_posts.py` 前备份 `data/index.db`；禁止改 `Originaldata/` |
| overview 缓存陈旧 | 基于 `updated_at` 判断过期；缓存失效时回退实时查询 |
| 新刷新脚本破坏写入边界 | 优先由 `tag_posts.py` 刷新；如新建脚本，限定只写 `stats_snapshot` 并经用户批准 |

---

## 附录 A: 2026-06-02 三样本 dry-run 结果

执行范围：

- `productreview_toyota-rav4_Toyota_RAV4_7decf04c.json`
- `reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json`
- `thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json`

执行说明：

- 已按规则先备份 `data/index.db` 到 `archive/index.db.c8_before_20260602_173724`
- DeepSeek API Key 仅通过环境变量传入，未写入文件
- 真实 dry-run 调用了 AI，但未写 `TaggedData/*.json`，未更新 `data/index.db`
- 运行总耗时约 5 分钟

样本结果：

| 样本 | posts | AI-needed | competition posts | targets 覆盖 | intent 主要分布 |
|------|------:|----------:|------------------:|-------------:|----------------|
| ProductReview RAV4 | 99 | 3 | 28 | 4/5 (80.0%) | info_sharing 96, praise 2, complaint 1 |
| Reddit BMW X3 | 203 | 75 | 39 | 65/131 (49.6%) | info_sharing 150, speculation 13, complaint 12, advice 8 |
| Volvo EX60 thread | 149 | 55 | 35 | 51/92 (55.4%) | info_sharing 112, speculation 27, consideration 4 |

阶段判断：

- `intent` 仍明显偏向 `info_sharing`，prompt 强化不足，不能进入历史重打。
- `sentiment_targets` 在 Reddit/thread 样本仍低于 >65% 验收线，不能进入历史重打。
- `competition` 数量明显下降，但 dry-run 摘要里的“>=2 vehicles”口径受当前汇总工具限制：规则层命中帖子没有同步写 `mentions`，因此该比例不能直接作为最终验收。下一轮应修正验证口径，用正文重新识别车型或在规则层输出 mentions 后再评估。
- 本轮结论是“C-8A 初版未通过样本验证”，C-8B 历史数据重打应暂停。

---

## 附录: 当前数据基线（修复前）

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
  cold cache: ~3.6s
  query_cache: 0 rows
  stats_snapshot: 0 rows

sentiment_targets:
  AI+hybrid overall: 34,574/69,191 (50.0%)
  weakest: competition 31.1%, purchase_motivation 33.7%, price_value 37.8%
```
