# C-8A V2 AI Enrichment Pass — 三段式规格文档

| 字段 | 值 |
|---|---|
| 状态 | 已执行；下游 taxonomy + C2 修正 dry-run 已完成；待用户验收最终 HTML；C-8B 暂停 |
| 创建日期 | 2026-06-03 |
| 最近更新 | 2026-06-03 |
| 父规格 | `docs/specs/c8-data-credibility.md` |
| 触发原因 | C-8A 初版 3 样本 dry-run 未通过；V2 执行后 ProductReview 随机复核 targets 低于验收线 |
| 本规格目标 | 记录 C-8A V2 AI enrichment pass 的设计、执行结果、验收结论和下一步闸门 |

状态说明：

- 本规格的 Part 1 + Part 3 已按用户确认执行过。
- 本次更新只整理当前状态和验收结论，不新增代码授权。
- C-8A V2 方向有效；下游 taxonomy + C2 修正已完成真实 dry-run，但是否进入 C-8B 仍需用户验收最终 HTML 后单独审批。
- C-8B 历史重打仍需单独审批重打范围、成本、备份和回滚方案。

---

## 当前结论速读（2026-06-03）

C-8A V2 enrichment 已完成，并已通过下游 `docs/specs/c8a-v2-target-taxonomy-topic-boundary.md` 做 taxonomy + C2 二次修正。最新结论是：**C2 已解决主要 topic-routing 问题，但 C-8B 仍不能自动放行，需用户验收最终 HTML**。

| 验收面 | 结论 | 依据 |
|---|---|---|
| intent 坍缩 | 基本通过 | ProductReview 从初版几乎全 `info_sharing` 改为 `praise / complaint / long_term_ownership` 等；Reddit 和 Volvo 也出现合理分布 |
| competition 可信度 | 基本通过 | AI 能识别单车型误标并建议 `remove_competition`；随机样本中的真实对比判断保持可用 |
| mentions 可用性 | 基本通过 | dry-run 中能抽取车型/品牌提及，用于支持 competition 判断 |
| sentiment_targets 覆盖 | 待业务确认 | C2 最终 dry-run：ProductReview 32/57（56.1%）、Reddit 13/18（72.2%）、Volvo 7/12（58.3%）；ProductReview 仍需判断 `empty_reasonable` 是否可接受 |
| 泛化风险 | 明显收敛 | C2 已修复 sales/brand/fuel cost 错挂、trouble-free/seat memory/front headroom 漏抽、competition 空 target 等可泛化问题 |
| C-8B 进入闸门 | 未放行 | 最终 HTML `reports/c8a_v2_validation_samples_20260603_230622.html` 仍需用户确认 |

下一步不是继续扩大重打范围，而是用户先看最终 HTML，确认 residual missing/empty 是否业务可接受。通过后，才重新讨论 C-8B 重打范围、成本、备份和回滚。

---

## Part 1: 业务层

### 1.1 当前卡点是什么

C-8A 初版已经做了两类修复：

- 收紧 `competition` 规则和 AI prompt。
- 对 3 个样本做了真实 DeepSeek dry-run，但未写 `TaggedData` 或 `data/index.db`。

结果没有通过。核心原因不是“prompt 写得还不够细”，而是打标流程里有大量帖子被规则层认为已经足够，不再进入 AI。

这些 `rule-sufficient` 帖子会出现两个业务后果：

- `intent` 默认或保守地落到 `info_sharing`，导致用户旅程阶段仍然不可用。
- `sentiment_targets` 和 `mentions` 没有充分生成，导致“用户到底在夸/骂什么配置、价格、服务、车型”仍然不清楚。

所以 C-8A 第二轮不应继续只改 prompt，而应增加一个有控制的 AI enrichment pass。

### 1.2 做完后应该变成什么样

第二轮 dry-run 通过后，业务上应该看到：

- `competition` 标签更像真实车型对比，而不是单车型帖子或泛泛提问。
- `intent` 筛选后，不同类别能读出明显差异，例如抱怨、表扬、购车考虑、建议、猜测，而不是大部分都叫 `info_sharing`。
- `sentiment_targets` 能指向具体对象，例如价格、交付、经销商、服务成本、RAV4 hybrid、Model Y ride comfort、HUD、charging speed。
- `mentions` 能支持检查帖子到底提到了哪些车型，从而验证 `competition` 是否可信。
- 样本报告能让用户用“看原文、看标签、看常识”的方式判断是否可以进入 C-8B。

### 1.3 本轮做什么

本轮只做 C-8A 第二轮样本验证：

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 高信号 rule-sufficient 帖子进入 AI enrichment | 包含 | 本轮核心 |
| 补 `intent` | 包含 | 解决 `info_sharing` 坍缩 |
| 补 `sentiment_targets` | 包含 | 解决具体对象不足 |
| 补 `mentions` | 包含 | 支持车型提及和 competition 验证 |
| 生成更可信的 dry-run 摘要 | 包含 | 样本验证必须能看懂 |
| 修改 `tag_posts.py` | 审批后包含 | 修改前必须备份 `data/index.db` |
| 修改 AI prompt | 审批后包含 | 只通过环境变量使用 API key |
| 写 `TaggedData` | 不包含 | dry-run 阶段禁止写 |
| 写 `data/index.db` | 不包含 | dry-run 阶段禁止写 |
| C-8B 历史重打 | 不包含 | 需要本轮通过后另行确认 |
| overview 性能优化 | 不包含 | 属于 C-8C |
| persona 修复 | 不包含 | 属于 C-8C 验证项 |
| API / Web 页面改动 | 不包含 | 本轮不改前端和接口 |
| `Originaldata/` | 不包含 | 只读，禁止修改 |

### 1.4 哪些帖子应该进入 enrichment

不是所有规则命中的帖子都要再问 AI。进入 enrichment 的帖子应该是“业务上有信息密度，但当前规则层容易漏掉细节”的帖子。

推荐选择以下高信号/高风险帖子：

| 类型 | 为什么要进 AI |
|---|---|
| 已有 `competition` 标签或疑似对比语境 | 需要确认是否真的在比较两个以上具体车型 |
| 提到两个以上车型/品牌 | 需要抽取 `mentions` 并判断是否是交叉购买 |
| 带明显正负情绪但没有 targets | 需要知道夸/骂的具体对象 |
| 涉及价格、购买流程、交付、经销商、保养、保险、售后 | 这些内容规则层容易只打大类，缺少具体解释 |
| 长文本车主体验或产品评价 | 通常包含真实用车、配置和情绪信息 |
| 当前会被归为 `info_sharing`，但文本里有决策、建议、抱怨、表扬信号 | 是 intent 坍缩的主要来源 |

低信号内容可以继续跳过 AI，例如很短的链接分享、纯新闻标题、无观点的复制文本、只有一句“thanks”的回复。

### 1.5 方案选项

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| A. 继续 prompt-only | 只继续改 AI prompt，不改变哪些帖子进 AI | 改动最小，成本低 | 已被 2026-06-02 dry-run 证明不足，大量帖子仍绕过 AI | 不推荐 |
| B. 所有 rule-sufficient 都进 AI | 只要规则命中，也全部再跑 AI | 数据最完整 | API 成本和时间明显上升，低价值短帖浪费严重 | 不推荐第一步 |
| C. 高信号/高风险 enrichment | 只把有业务信息密度或高误判风险的 rule-sufficient 帖子送 AI | 平衡可信度、成本和速度，能直接解决当前卡点 | 需要设计选择规则和报告口径 | 推荐 |
| D. DB 后处理修正 | 不重跑 AI，只用 SQL 或规则清理旧标签 | 快，成本低 | 不能补 `intent / targets / mentions`，也难以解释业务语义 | 不作为主方案 |

推荐方案 C。

### 1.6 本轮通过后做什么

如果 3 样本 dry-run 通过：

1. 生成 C-8A V2 dry-run 报告，给用户检查样本原文和标签。
2. 用户确认后，再讨论是否进入 C-8B 历史重打。
3. C-8B 仍需单独确认重打范围、成本、备份和回滚方案。

如果 3 样本 dry-run 不通过：

1. 不进入 C-8B。
2. 根据失败项判断是 selector 太窄、prompt 仍不准，还是标签定义本身需要降级。
3. 保留 dry-run 报告，作为下一轮方案依据。

---

## Part 2: 技术层

### 2.1 设计原则

本轮技术实现遵循四个原则：

1. 不改变现有 19 标签体系，不新增业务枚举。
2. 不让 Web 层承担修复职责；数据语义应在打标流程源头修。
3. dry-run 必须真实调用 AI，但不能写 `TaggedData` 或 `data/index.db`。
4. 所有 C-8B 写库动作必须等样本验证和用户确认后再做。

### 2.2 新增处理路径

当前打标逻辑可抽象为：

```text
原文 -> 规则层 -> 如果规则足够则跳过 AI -> 输出标签
              -> 如果规则不足则调用 AI -> 输出标签
```

C-8A V2 增加第三条路径：

```text
原文 -> 规则层 -> 规则不足 -> full AI tagging
              -> 规则足够但高信号/高风险 -> AI enrichment
              -> 规则足够且低信号 -> 跳过 AI
```

建议在实现上区分三种 AI 路由：

| 路由 | 含义 | 输出重点 |
|---|---|---|
| `full_ai` | 规则层不足，需要完整 AI 打标 | topics、sentiment、intent、targets、mentions |
| `enrichment` | 规则层已有主题，但缺语义细节或有误判风险 | intent、sentiment_targets、mentions、competition validation |
| `skip_ai` | 低信号或规则已足够 | 保持现有规则输出 |

### 2.3 enrichment selector

新增一个选择函数，建议命名为 `should_enrich_post()`。函数只负责判断是否进入 enrichment，不直接修改标签。

输入建议：

- 原文标题和正文。
- 规则层输出 topics。
- 规则层 sentiment。
- 车型/品牌候选 mentions。
- 文本长度、平台、source metadata。
- 当前是否会被默认设为 `info_sharing`。

输出建议：

```text
{
  "should_enrich": true/false,
  "reasons": ["competition_risk", "non_neutral_no_targets", "..."]
}
```

推荐 selector 条件：

| reason | 触发条件 |
|---|---|
| `competition_risk` | 有 `competition` 标签，或有对比触发词，或疑似多个车型 |
| `multi_vehicle_mentions` | 正文识别到两个以上具体车型或品牌 |
| `non_neutral_no_targets` | 有 positive/negative 情绪，但缺少 `sentiment_targets` |
| `purchase_or_service_signal` | 涉及购买、价格、交付、经销商、保养、保险、售后 |
| `ownership_experience_signal` | 长文本车主体验、长期用车、故障、满意/不满意表达 |
| `intent_collapse_risk` | 当前会落到 `info_sharing`，但文本有问题、建议、情绪、决策或预测信号 |

为控制成本，可以增加两个限制：

- 极短文本跳过，例如正文有效长度低于 80 字符且没有车型对比/情绪信号。
- 每个文件 dry-run 报告 enrichment 候选数量和实际调用数量；若全量成本过高，C-8B 前再做 cap。

### 2.4 enrichment prompt 输出

AI enrichment 不需要重新发明所有标签。它应该围绕已有规则结果补语义字段。

建议 prompt 明确要求：

```text
You are enriching an existing rule-based automotive forum tag result.
Do not invent facts. Use the text only.

Given:
- post title/body
- rule topics already assigned
- rule sentiment
- detected vehicle candidates

Return:
- intent: exactly one allowed intent
- sentiment_targets: concrete objects behind positive/negative/neutral sentiment, max 3 per topic
- mentions: concrete vehicle/model/brand mentions found in the text
- competition_validation:
  - valid: true only when the post compares, cross-shops, asks between, or contrasts at least two concrete vehicles/models/brands
  - evidence: short reason from the text
  - suggested_action: keep_competition / remove_competition / unclear
```

注意：

- `info_sharing` 只能用于真正中性的事实分享。
- 有明确情绪时，应优先考虑 `complaint` 或 `praise`。
- 作者在为自己买车做选择时，应优先考虑 `consideration` 或 `purchase`。
- 给别人建议时，应优先考虑 `advice`。
- 不能为了提高覆盖率编造 target。

### 2.5 merge 规则

enrichment 输出合并时建议采用保守策略：

| 字段 | 合并规则 |
|---|---|
| `intent` | enrichment 输出可覆盖规则默认值，尤其是默认 `info_sharing` |
| `sentiment_targets` | 追加或替换空 targets；不得添加原文无依据对象 |
| `mentions` | 用 enrichment 输出补充结构化车型/品牌 mentions |
| `topics` | 默认不改已有 topics |
| `competition` | dry-run 中报告 AI 建议；是否自动移除需在样本验证后确认 |
| `tag_source` | 可记录为 `hybrid` 或保留现有来源并在摘要中统计 enrichment 来源 |

`competition` 的自动移除需要谨慎。本轮建议先在 dry-run 报告中列出 `remove_competition / unclear / keep_competition`，让用户看到样本后再决定是否在 C-8B 写回时启用自动移除。

### 2.6 dry-run 摘要增强

现有 dry-run 结果不足以解释 rule-sufficient 帖子发生了什么。C-8A V2 需要输出更完整的样本摘要。

每个样本文件至少输出：

| 指标 | 目的 |
|---|---|
| total posts | 样本规模 |
| full AI posts | 原本规则不足，需要完整 AI 的数量 |
| enrichment candidates | 被 selector 判定应补 AI 的数量 |
| enrichment AI calls | 实际调用 enrichment 的数量 |
| skip AI posts | 低信号或规则已足够的数量 |
| enrichment reasons 分布 | 检查 selector 是否合理 |
| intent 分布，区分 full AI / enrichment / skip | 验证 `info_sharing` 坍缩是否改善 |
| targets 覆盖率，按 topic 汇总 | 验证 `sentiment_targets` |
| mentions 覆盖率 | 验证车型抽取 |
| competition validation 分布 | 验证 competition 是否可信 |
| 待人工抽查样本 | 用户可直接读原文和标签 |

建议生成报告：

```text
reports/c8a_v2_dryrun_YYYYMMDD.md
```

报告中每条人工抽查样本应包含：

- source 文件。
- 原文标题和正文摘要。
- 原规则标签。
- enrichment 后的 `intent / targets / mentions`。
- `competition_validation`。
- AI 判断证据。

### 2.7 样本范围

沿用 C-8A 初版的 3 个样本，便于前后对比：

| 样本 | 用途 |
|---|---|
| `productreview_toyota-rav4_Toyota_RAV4_7decf04c.json` | 检查车主评价是否还会大面积坍缩到 `info_sharing` |
| `reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json` | 检查 Reddit 讨论、竞品、购买建议和 targets |
| `thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json` | 检查论坛长线讨论、猜测、车型提及和 targets |

### 2.8 实施步骤

审批通过后按以下顺序执行：

```text
Step 0: git status --short，确认不覆盖他人改动
Step 1: 修改 tag_posts.py 前备份 data/index.db
Step 2: 增加 enrichment selector 和 AI 路由
Step 3: 增加 enrichment prompt 和输出解析
Step 4: 增加保守 merge 规则
Step 5: 增强 dry-run 摘要和人工抽查报告
Step 6: 在 3 个样本上真实 dry-run，不写 TaggedData，不写 data/index.db
Step 7: py_compile 检查脚本
Step 8: 生成 C-8A V2 dry-run 报告
Step 9: 用户看报告后决定是否进入 C-8B
```

### 2.9 不应在本轮做的技术动作

- 不修改 `Originaldata/`。
- 不把 `DEEPSEEK_API_KEY` 写入任何文件。
- 不新增数据库表或列。
- 不修改 API 端点。
- 不修改 Web 前端。
- 不执行 `--force-all`。
- 不做历史数据重打。
- 不把 dry-run 结果写入 `TaggedData` 或 `data/index.db`。

---

## Part 3: 验收标准

### 3.1 AI 自检

| # | 检查项 | 方法 | 通过标准 |
|---|---|---|---|
| A1 | 工作区安全 | `git status --short` | 不覆盖用户或其他工具改动 |
| A2 | DB 安全 | 修改 `tag_posts.py` 前备份 | `data/index.db` 已备份到 `archive/` |
| A3 | dry-run 不写文件 | 检查 `TaggedData` 和 `data/index.db` 时间戳 | dry-run 后无写入 |
| A4 | API key 安全 | 人工检查改动文件 | 未把 `DEEPSEEK_API_KEY` 写入文件 |
| A5 | 语法检查 | `python -m py_compile scripts/tag_posts.py` | 通过 |
| A6 | enrichment 确实运行 | 3 样本 dry-run 摘要 | 高信号 rule-sufficient 帖子有进入 AI 的记录 |
| A7 | selector 可解释 | dry-run 摘要 | 每个 enrichment 帖子有 reason |
| A8 | 成本可控 | dry-run 摘要 | 报告 full AI、enrichment、skip 数量，能估算 C-8B 成本 |

### 3.2 数据语义验收

| # | 检查项 | 方法 | 通过标准 |
|---|---|---|---|
| D1 | `intent` 准确率 | 人工抽查 60 条，覆盖 3 样本 | 总体准确率 >=75% |
| D2 | `info_sharing` 精度 | 抽查被判为 `info_sharing` 的样本 | >=80% 确实是中性事实分享 |
| D3 | `intent` 坍缩改善 | 对比 C-8A 初版 dry-run | 不再出现 ProductReview/Reddits/thread 样本几乎全为 `info_sharing` 的结果；但不以固定占比作为唯一标准 |
| D4 | targets 覆盖 | 3 样本统计 | 整体覆盖率 >65% |
| D5 | targets 准确率 | 人工抽查 40 条 targets | 准确率 >=75%，硬填 target 比例 <15% |
| D6 | mentions 可用 | 抽查提到具体车型/品牌的帖子 | mentions 召回 >=80% |
| D7 | competition 可信 | 抽查 `competition` 样本 30 条 | >=24 条是真实车型/品牌对比或交叉购买 |
| D8 | competition 验证口径 | dry-run 报告 | 使用正文或 enrichment mentions 判断，不再依赖缺失 mentions 的旧摘要口径 |

### 3.3 用户验证

用户不需要看代码，只需要看 C-8A V2 dry-run 报告：

| # | 用户检查项 | 判断方式 |
|---|---|---|
| U1 | `intent` 是否像人话 | 读 20 条样本，看 `complaint / praise / advice / consideration / speculation / info_sharing` 是否符合原文 |
| U2 | targets 是否具体 | 看 AI 是否指出了价格、配置、服务、经销商、交付、车型等具体对象 |
| U3 | competition 是否真实 | 读 10 条 competition 样本，确认不是单车型泛泛讨论 |
| U4 | mentions 是否有用 | 看车型/品牌提及是否能支持对比判断 |
| U5 | 是否可以进入 C-8B | 业务上认为样本结果可信，再批准历史重打 |

### 3.4 C-8B 进入闸门

只有同时满足以下条件，才允许讨论 C-8B：

1. 3 样本真实 dry-run 完成。
2. dry-run 没有写 `TaggedData` 或 `data/index.db`。
3. AI 自检 A1-A8 通过。
4. 数据语义验收 D1-D8 通过，或未通过项有明确业务豁免。
5. 用户看过报告并确认样本结果可信。
6. 已给出 C-8B 的预计重打范围、API 成本、耗时和回滚方案。

未满足以上条件时，C-8B 保持暂停。

### 3.5 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| enrichment 选择过窄 | 坍缩问题仍在 | dry-run 报告展示 skipped high-signal 线索，必要时放宽 selector |
| enrichment 选择过宽 | API 成本上升 | 报告调用量，C-8B 前再决定 cap 和批次 |
| AI 为提高 targets 覆盖而编造对象 | 业务解释错误 | 验收加入硬填 target 比例 <15% |
| AI 把中性事实过度改成情绪/建议 | intent 偏激 | 以人工准确率为主，不以分布比例为主 |
| competition 自动移除误伤 | 漏掉隐含对比 | 本轮先报告 AI 建议，不急于写库自动移除 |
| dry-run 误写当前数据 | 破坏历史数据 | 明确 dry-run 禁止写入，并检查时间戳 |
| API key 泄漏 | 安全风险 | 只通过环境变量传入，不写文件 |

---

## Part 4: 执行与验收结论（2026-06-03）

### 4.1 执行状态

本规格已按用户审批执行，代码实现位于 `scripts/tag_posts.py`。本轮只做 dry-run 和人工验收报告，未写入 `TaggedData` 或 `data/index.db`。

已完成：

- 新增 `full_ai / enrichment / skip_ai` 三路处理。
- 新增 enrichment selector，让高信号/高风险 rule-sufficient 帖子进入 AI 补 `intent / sentiment_targets / mentions`。
- 新增 `competition_validation`，dry-run 中展示 `keep_competition / remove_competition / unclear`。
- 新增完整原文 HTML 验收报告，让用户按原文、标签和常识判断。
- 新增 dry-run 随机抽样参数 `--sample-posts` / `--sample-seed`，用于避免固定样本过拟合。
- 修改 `tag_posts.py` 前已备份 `data/index.db` 到 `archive/index.db.c8a_v2_before_20260603_154140`。

关键报告：

- 固定 3 样本 dry-run 报告：`reports/c8a_v2_dryrun_20260603_165749.md`
- 第一版业务验收 HTML：`reports/c8a_v2_validation_samples_20260603_172933.html`
- 最新随机复核 HTML：`reports/c8a_v2_validation_samples_20260603_184302.html`

### 4.2 固定样本 dry-run 结果

固定 3 样本报告显示，V2 enrichment 明显优于初版 prompt-only。

| 样本 | posts | full_ai | enrichment | skip_ai | targets 覆盖 | competition >=2 车型 | intent 主要结果 |
|---|---:|---:|---:|---:|---:|---:|---|
| ProductReview RAV4 | 99 | 3 | 96 | 0 | 480/612（78.4%） | 11/12（91.7%） | praise 65, complaint 25 |
| Reddit BMW X3 | 203 | 75 | 95 | 8 | 344/431（79.8%） | 28/32（87.5%） | info_sharing 73，其他 intent 分散 |
| Volvo EX60 thread | 149 | 55 | 88 | 4 | 279/351（79.5%） | 23/25（92.0%） | speculation 78, info_sharing 50 |

固定样本结论：

- `intent` 坍缩明显改善。
- `competition` 误标识别能力明显改善。
- 三个样本的 targets 覆盖都超过 65% 验收线。
- 但固定样本不能单独证明泛化能力，因此后续补做了随机复核。

### 4.3 用户验收反馈与修正原则

用户查看第一版完整原文 HTML 后指出若干 ProductReview RAV4 target/topic 边界问题：

- ACC / lane departure / remote control switches 等应更明确归入 `tech_software`。
- road noise 不应挂到 `interior_build` 或 `price_value`。
- delivery wait 应归入 `delivery_tracking`。
- center console / seat adjustment 等应归入 `interior_build`。
- 售后、买回、质保拒绝等应与 `after_sales / brand_perception / buying_process` 建立更稳定边界。

修正原则：

- 可以沉淀通用 target/topic 边界。
- 不保留针对 RAV4 单楼层或个案全文扫描的硬编码补丁。
- 不用固定前几条样本作为唯一验收依据。
- 后续必须用可复现随机抽样重新验收。

### 4.4 最新随机复核结果

最新随机复核报告：`reports/c8a_v2_validation_samples_20260603_184302.html`。抽样方式为 3 个文件各随机 8 条，`seed=20260603`。

| 样本 | 随机样本路由 | intent 分布 | targets 覆盖 | competition 判断 | 结论 |
|---|---|---|---:|---|---|
| ProductReview RAV4 | enrichment=8 | praise=6, complaint=2 | 23/48（47.9%） | 可用 | 未通过 |
| Reddit BMW X3 | full_ai=4, enrichment=2, noise=2 | info_sharing=6, complaint=1, praise=1 | 8/12（66.7%） | 可用 | 基本达线 |
| Volvo EX60 thread | full_ai=4, enrichment=3, skip_ai=1 | speculation=5, info_sharing=3 | 7/10（70.0%） | 可用 | 达线 |

随机复核结论：

- V2 enrichment 的方向有效，尤其是 `intent` 和 `competition`。
- ProductReview 长车主评价的 targets 泛化不足，随机复核低于 65% 验收线。
- 当前结果不满足 D4 targets 覆盖验收。
- C-8B 历史重打继续暂停。

### 4.5 验收项状态

| 验收项 | 状态 | 说明 |
|---|---|---|
| A1 工作区安全 | 通过 | 已查看 `git status`，不覆盖既有改动 |
| A2 DB 安全 | 通过 | 修改 `tag_posts.py` 前已有 DB 备份 |
| A3 dry-run 不写文件 | 通过 | 本轮报告声明未写 `TaggedData` / `data/index.db` |
| A4 API key 安全 | 通过 | API key 仅通过环境变量传入 |
| A5 语法检查 | 通过 | `py_compile` 已通过 |
| A6 enrichment 确实运行 | 通过 | 固定样本中大量 rule-sufficient 帖子进入 enrichment |
| A7 selector 可解释 | 通过 | 报告展示 enrichment reasons |
| A8 成本可估算 | 通过 | 报告区分 full_ai / enrichment / skip_ai |
| D1 intent 准确率 | 部分通过 | 分布明显改善，仍需下一轮随机样本人工抽查确认 |
| D2 info_sharing 精度 | 部分通过 | Reddit / Volvo 保留较多 info_sharing，需要继续人工看样本 |
| D3 intent 坍缩改善 | 通过 | 初版坍缩明显缓解 |
| D4 targets 覆盖 | 未通过 | ProductReview 随机复核 47.9%，低于 65% |
| D5 targets 准确率 | 部分通过 | 用户验收发现 topic 边界问题，需要 taxonomy 修正 |
| D6 mentions 可用 | 基本通过 | 支持 competition 判断，但仍需在下一轮样本中复查 |
| D7 competition 可信 | 基本通过 | AI 能区分真实对比和单车型上下文 |
| D8 competition 验证口径 | 通过 | 已使用 mentions + enrichment 判断 |

### 4.6 下一步闸门

C-8A V2 当前仍不批准直接进入 C-8B。`docs/specs/c8a-v2-target-taxonomy-topic-boundary.md` 已完成后续 taxonomy + C2 修正，最新最终验收页为 `reports/c8a_v2_validation_samples_20260603_230622.html`。

建议下一轮验收闸门：

1. 用户查看最终 HTML，重点确认 ProductReview residual missing/empty 是否业务可接受。
2. 确认 C2 没有明显硬填 target 或新的 topic 错挂。
3. Reddit 和 Volvo 没有明显回退。
4. 通过后才重新提交 C-8B 历史重打方案。

---

## 附录 A: C-8A 初版 dry-run 基线

| 样本 | posts | AI-needed | targets 覆盖 | intent 主要结果 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 99 | 3 | 80.0% | `info_sharing` 96 |
| Reddit BMW X3 | 203 | 75 | 49.6% | `info_sharing` 150 |
| Volvo EX60 thread | 149 | 55 | 55.4% | `info_sharing` 112 |

初版结论：

- Prompt-only 不足。
- 大量 rule-sufficient 帖子绕过 AI。
- `intent` 仍明显坍缩到 `info_sharing`。
- `sentiment_targets` 在 Reddit/thread 样本仍低于验收线。
- C-8B 历史重打应继续暂停。
