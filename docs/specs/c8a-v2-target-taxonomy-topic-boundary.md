# C-8A V2 Target Taxonomy / Topic Boundary 修正规格

| 字段 | 值 |
|---|---|
| 状态 | 方案 C + C2 + C3 + C4 已实施；C4 最终 dry-run 已完成，待用户人工确认最终 HTML；C-8B 暂停 |
| 创建日期 | 2026-06-03 |
| 最近更新 | 2026-06-04 |
| 父规格 | `docs/specs/c8a-v2-ai-enrichment-pass.md` |
| 触发原因 | C-8A V2 随机复核中 ProductReview targets 覆盖 23/48（47.9%），低于 65% 验收线 |
| 本规格目标 | 沉淀通用 target taxonomy 和 topic 边界，修复 ProductReview 长车主评价 targets 泛化不足，不进入 C-8B 历史重打 |

审批说明：

- 用户已确认采用方案 C：通用 taxonomy + topic 边界。
- 本规格只授权 C-8A V2 泛化修正和随机样本复核，不批准 C-8B 历史重打。
- 截至最近更新，方案 C 与用户审批的 C2 二次修正均已实施，真实 DeepSeek dry-run 已完成。
- 2026-06-04 用户人工 review 发现 4 个 residual 问题，已补充并执行 C3 定向小修；真实 DeepSeek dry-run 已完成，未写 `TaggedData` / `data/index.db`。
- C-8B 仍需用户人工确认最终 HTML 后单独审批。

---

## Part 1: 业务层

### 1.1 当前卡点是什么

C-8A V2 enrichment 已经证明方向有效：`intent` 坍缩改善，`competition` 判断也更可信。但最新随机复核暴露一个新问题：

| 样本 | targets 覆盖 | 结论 |
|---|---:|---|
| ProductReview RAV4 | 23/48（47.9%） | 未通过 |
| Reddit BMW X3 | 8/12（66.7%） | 基本达线 |
| Volvo EX60 thread | 7/10（70.0%） | 达线 |

问题集中在 ProductReview 长车主评价。它们经常一条评论里同时出现车辆体验、售后、经销商、等待、故障、品牌信任和推荐/劝退。如果 topic 边界不清，AI 会出现三类错误：

- **漏 target**：原文明确说了 CarPlay、经销商、等待、座椅调节，但对应 topic 没有具体对象。
- **错 topic**：比如 road noise 被挂到 `interior_build` 或 `price_value`，delivery wait 被混进 `buying_process`。
- **硬填 target**：为了提高覆盖率，把没有明确对象的 subrating topic 也塞进模糊 target，反而降低可信度。

所以这一步不是简单继续加 prompt 示例，而是先把“什么对象归哪个 topic”沉淀成通用边界。

### 1.2 本轮目标

本轮目标是让用户在验收样本时能看懂三件事：

1. **用户到底在夸/骂什么具体对象**：例如 wireless Apple CarPlay、dealer service、delivery wait、seat adjustment、road noise。
2. **这些对象挂在合理 topic 下**：例如 CarPlay 属于 `tech_software`，road noise 属于 `ride_comfort`，买回/保修拒绝属于 `after_sales`。
3. **没有对象时不要硬填**：如果某个 ProductReview subrating 只有评分，没有正文证据，target 可以为空，但报告要能说明“空得合理”。

本轮通过后，C-8A V2 才能重新做随机复核；复核通过后，才讨论 C-8B 历史重打。

### 1.3 本轮做什么

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 梳理通用 target taxonomy | 包含 | 定义具体对象归属，不针对单一楼层硬编码 |
| 梳理 topic 边界优先级 | 包含 | 解决同一句话可挂多个 topic 时的主次关系 |
| 修改 AI prompt | 审批后包含 | 只改通用边界和输出要求 |
| 修改 target merge / report 口径 | 审批后包含 | 区分“漏 target”和“空得合理” |
| 固定 3 文件随机复核 | 审批后包含 | 不写 `TaggedData` / `data/index.db` |
| 修改 `tag_posts.py` | 审批后可能包含 | 修改前必须备份 `data/index.db` |
| 修改 `docs/tag-system.md` | 实施后包含 | 若边界口径被确认，应同步文档 |
| 新增数据库表/列 | 不包含 | 不改 schema |
| 写 `TaggedData` | 不包含 | dry-run 阶段禁止写 |
| 写 `data/index.db` | 不包含 | dry-run 阶段禁止写 |
| C-8B 历史重打 | 不包含 | 需后续单独审批 |
| API / Web 页面改动 | 不包含 | 本轮不改前端和接口 |
| `Originaldata/` | 不包含 | 只读，禁止修改 |

### 1.4 推荐 topic 边界

以下边界是本轮最重要的业务口径。目标不是新增标签，而是让现有 19 标签更稳定。

| 用户表达 / 对象 | 推荐 topic | 不应优先归入 | 说明 |
|---|---|---|---|
| CarPlay / Android Auto / infotainment / app / OTA / connected services | `tech_software` | `interior_build` | 软件、车机和连接体验统一归这里 |
| ACC / lane departure / lane keep / AEB / 360 camera / parking sensors / HUD | `tech_software` | `reliability_safety` | ADAS 功能体验归软件；只有安全信任/事故风险才可同时挂 `reliability_safety` |
| road noise / wind noise / tyre noise / cabin quietness | `ride_comfort` | `interior_build`, `price_value` | NVH 是舒适性，不是内饰质感或价值判断 |
| seat comfort / lumbar / support / long-distance fatigue | `ride_comfort` | `interior_build` | 身体舒适度归 `ride_comfort` |
| seat adjustment mechanism / driving position / center console / control layout / switch placement | `interior_build` | `ride_comfort` | 人机工程、布局、调节机构归内饰/座舱设计 |
| boot space / child seats / dog / surfboard / towing / storage capacity | `practicality` | `interior_build` | 装载和家庭使用能力归实用性 |
| fuel economy / hybrid economy / L/100km / energy efficiency | `fuel_efficiency` | `price_value` | 只有明确算钱、回本、TCO 时才同时挂 `price_value` |
| purchase price / discount / depreciation / resale / insurance premium / TCO | `price_value` | `fuel_efficiency` | 货币价值、残值和拥有成本归价格价值 |
| order process / deposit / test drive / finance / trade-in / dealer sales experience | `buying_process` | `after_sales` | 购车前和成交过程归这里 |
| delivery wait / ETA / delivery delay / allocation / handover timing | `delivery_tracking` | `buying_process` | 本轮建议扩大 `delivery_tracking` 到所有交付等待和进度，不只 Whirlpool 船期/VIN |
| warranty claim / service booking / dealer repair / parts wait / buyback / customer service / ACL complaint | `after_sales` | `buying_process` | 购车后服务和厂家/经销商处理归这里 |
| unresolved defect / repeated fault / durability / long-term trouble-free | `reliability_safety` | `after_sales` | 产品是否可靠归这里；服务如何处理可同时挂 `after_sales` |
| brand trust / Toyota accountability / Chinese brand acceptance / badge perception | `brand_perception` | `after_sales` | 上升到品牌信任、形象或口碑时归这里 |
| why bought / why not buy / recommend / do not buy / regret / best decision | `purchase_motivation` | `buying_process` | 决策理由和推荐/劝退归这里 |
| Model A vs Model B / shortlist / cross-shop / replacement alternatives | `competition` | `brand_perception` | 必须是真实车型/品牌之间的对比、取舍或交叉购买 |

### 1.5 多 topic 时的优先级

同一句原文可能同时支持多个 topic。本轮推荐采用“具体对象优先，服务响应其次，品牌结论最后”的顺序：

| 场景 | 推荐处理 |
|---|---|
| “CarPlay 一直接电话掉线，Toyota 不解决” | `tech_software` target=wireless_apple_carplay；`after_sales` target=repair / buyback response |
| “Toyota 知道问题但不承认，违反消费者权益” | `after_sales` target=customer service / warranty response；如上升到信任，再加 `brand_perception` |
| “等了 2 年才交车，但车很好” | `delivery_tracking` target=delivery wait；正面用车体验另挂对应产品 topic |
| “座椅不舒服，调不到合适位置” | seat comfort -> `ride_comfort`；seat adjustment mechanism -> `interior_build` |
| “油耗很好，55K 很难回本” | fuel economy -> `fuel_efficiency`；回本/价格计算 -> `price_value` |
| “从旧 Hilux 换到 RAV4，油耗好很多” | `fuel_efficiency` 可有 target；不自动作为 `competition`，除非在做当前车型取舍 |

### 1.6 方案选项

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| A. 继续加 prompt 示例 | 只在 prompt 里追加更多例子 | 快，改动小 | 不能保证边界一致，容易继续漏 target 或错 topic | 不推荐 |
| B. 针对 RAV4/ProductReview 写硬编码 | 对用户指出的楼层和词做特殊补丁 | 短期指标会升 | 过拟合，换车型/来源就失效，业务口径不可解释 | 不推荐 |
| C. 通用 taxonomy + topic 边界 | 定义对象归属和优先级，再更新 prompt/report | 可泛化，符合业务验证方式，风险可控 | 需要重新随机复核 | 推荐 |
| D. 新增更多标签 | 拆出 ADAS、dealer、delivery 等新标签 | 颗粒度更细 | 破坏 19 标签体系，需要改 schema/API/Web，范围过大 | 不推荐 |

推荐方案 C。

### 1.7 本轮通过后做什么

如果随机复核通过：

1. 更新 `docs/tag-system.md` 中对应 topic 边界。
2. 更新 C-8A V2 验收结论。
3. 再提交 C-8B 历史重打方案，单独说明范围、成本、耗时、备份和回滚。

如果随机复核不通过：

1. 不进入 C-8B。
2. 判断失败原因是 taxonomy 仍不清、prompt 没执行、selector 太窄，还是报告口径不合理。
3. 保留随机复核报告，作为下一轮修正依据。

---

## Part 2: 技术层

### 2.1 设计原则

1. 不新增标签，不改 19 标签体系。
2. 不改数据库 schema。
3. 不针对具体楼层、具体车型或 ProductReview 单个样本做硬编码。
4. 不为了覆盖率编造 target。
5. dry-run 必须真实调用 AI，但不能写 `TaggedData` 或 `data/index.db`。
6. 修改 `tag_posts.py` 前必须备份 `data/index.db`。

### 2.2 prompt 修正方向

在 enrichment prompt 中增加“topic routing rules”，让 AI 先判断对象，再决定 topic。

建议加入以下结构：

```text
Before extracting sentiment_targets, route each concrete object to the most specific topic:

- Software / ADAS / infotainment / app / camera / HUD -> tech_software.
- NVH / road noise / wind noise / tyre noise / seat comfort -> ride_comfort.
- Seat adjustment mechanism / console / control layout / switch placement / cabin design -> interior_build.
- Delivery wait / ETA / allocation / handover timing -> delivery_tracking.
- Warranty / repair / dealer service / buyback / customer support / parts wait -> after_sales.
- Product defect / repeated failure / durability / long-term trouble-free -> reliability_safety.
- Brand trust / accountability / reputation -> brand_perception.
- Purchase recommendation / do-not-buy / regret / reason for buying -> purchase_motivation.

Do not fill a target for a topic unless the text names or clearly implies a concrete object.
If a ProductReview subrating topic has no supporting text object, leave targets empty.
```

### 2.3 target 输出规范

建议要求 AI 输出更稳定的 target 对象：

| 字段 | 要求 |
|---|---|
| `feature` | 使用具体对象名，例如 `wireless_apple_carplay`, `delivery_wait`, `seat_adjustment`, `road_noise` |
| `sentiment` | `positive / negative / neutral`，与原文一致 |
| `detail` | 80 字以内，说明原文依据 |
| `topic_rationale` | dry-run 报告用，说明为什么挂到这个 topic |

target 命名建议：

- 使用小写英文短语或 snake_case。
- 不使用过泛的 `overall`, `car`, `experience`，除非原文真的只有整体评价。
- 同一对象不要在多个 topic 重复，除非原文同时讨论产品对象和服务响应。

### 2.4 “空得合理”报告口径

当前 ProductReview 低覆盖可能混合了两类情况：

- 真漏：原文有具体对象，但 AI 没抽 target。
- 合理空：ProductReview subrating 产生了 topic，但正文没有这个 topic 的具体对象。

因此 dry-run 报告建议把 topic rows 分成三类：

| 类型 | 含义 | 验收方式 |
|---|---|---|
| `target_present` | 有具体 target | 检查准确率 |
| `missing_target` | 应该有 target 但为空 | 计入失败 |
| `empty_reasonable` | 没有正文依据，空着合理 | 不按漏抽取处理，但要展示 |

这样可以避免为了 raw coverage 硬填假 target。报告仍保留旧的 raw coverage，便于和前一轮比较。

### 2.5 merge 规则

enrichment 输出合并时建议：

| 字段 | 合并规则 |
|---|---|
| `topics` | 默认不新增大量 topic；只允许补明显漏掉的通用 topic |
| `sentiment_targets` | 对已有 topic 补 target；若 topic 明显错挂，可在 dry-run 报告中标出建议迁移 |
| `tag_source` | 保持可追溯，AI 补过的对象报告为 `hybrid` 或 enrichment 来源 |
| `competition` | 继续只报告 `keep/remove/unclear`，不在本轮写库自动移除 |
| `empty_reasonable` | 只用于 dry-run 报告，不写入 DB schema |

### 2.6 样本与复核方式

沿用 C-8A V2 的 3 个样本文件：

| 样本 | 用途 |
|---|---|
| `productreview_toyota-rav4_Toyota_RAV4_7decf04c.json` | ProductReview 长评价、售后、等待、配置、品牌信任 |
| `reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json` | Reddit 购车建议、竞品、价格、配置 |
| `thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json` | Whirlpool 长线讨论、猜测、价格、车型提及 |

复核建议：

- 第一轮：每文件随机 8 条，`seed=20260603`，与失败报告对齐。
- 若通过但边界仍有争议：每文件扩大到 15-20 条随机样本。
- 只生成 dry-run 和 HTML 验收报告，不写 `TaggedData` / `data/index.db`。

### 2.7 实施步骤

审批通过后按以下顺序执行：

```text
Step 0: git status --short，确认不覆盖他人改动
Step 1: 修改 tag_posts.py 前备份 data/index.db
Step 2: 更新 enrichment prompt 的 topic routing rules
Step 3: 更新 target 输出规范和解析容错
Step 4: 更新 dry-run 报告，区分 target_present / missing_target / empty_reasonable
Step 5: 3 文件随机 dry-run，不写 TaggedData，不写 data/index.db
Step 6: 生成 HTML 人工验收报告
Step 7: py_compile 检查脚本
Step 8: 根据验收结果更新本规格和 C-8A V2 结论
Step 9: 若通过，再讨论 C-8B 历史重打
```

### 2.8 不应在本轮做的技术动作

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
| A3 | dry-run 不写文件 | 检查 `TaggedData` 和 `data/index.db` | dry-run 后无写入 |
| A4 | API key 安全 | 人工检查改动文件 | 未把 `DEEPSEEK_API_KEY` 写入文件 |
| A5 | 语法检查 | `python -m py_compile scripts/tag_posts.py` | 通过 |
| A6 | prompt 使用通用边界 | 人工检查 prompt | 没有 RAV4 楼层级硬编码 |
| A7 | 报告可解释 | HTML 报告 | 每条样本能看原文、topic、target、empty reason |

### 3.2 数据语义验收

| # | 检查项 | 方法 | 通过标准 |
|---|---|---|---|
| D1 | ProductReview target 覆盖 | 随机样本复核 | eligible target 覆盖 >=65%，或 raw coverage >=65% 且硬填率达标 |
| D2 | ProductReview 硬填率 | 人工抽查空/有 target 的 topic rows | 无正文依据的硬填 target <15% |
| D3 | topic 边界准确率 | 人工抽查 40 个 targets | >=75% 挂在合理 topic 下 |
| D4 | 关键对象不漏抽 | 人工抽查 ProductReview 样本 | CarPlay、ADAS、road noise、seat/console、delivery wait、dealer/service、warranty/buyback 等明显对象应被抽出 |
| D5 | Reddit 不回退 | 随机样本复核 | targets 覆盖不低于 65%，competition 判断保持可用 |
| D6 | Volvo 不回退 | 随机样本复核 | targets 覆盖不低于 65%，speculation/info_sharing 不被强改成情绪 |
| D7 | competition 不被污染 | 抽查 competition 样本 | 仍以真实多车型对比为准，旧车背景不自动算 competition |
| D8 | intent 不回退 | 随机样本复核 | ProductReview 不重新坍缩到 `info_sharing` |

说明：

- `eligible target 覆盖` 指“原文有明确或清楚暗示具体对象的 topic rows”中，有 target 的比例。
- `raw coverage` 继续保留，用于和旧报告比较，但不鼓励通过硬填 target 提升 raw coverage。

### 3.3 用户验证

用户只需要看新的 HTML 验收报告：

| # | 用户检查项 | 判断方式 |
|---|---|---|
| U1 | target 是否具体 | 看 AI 是否指出具体对象，而不是泛泛写 `overall experience` |
| U2 | topic 是否符合常识 | 例如 CarPlay 在 `tech_software`，road noise 在 `ride_comfort`，delivery wait 在 `delivery_tracking` |
| U3 | 空 target 是否合理 | 如果某个 topic 没 target，确认是不是原文确实没说具体对象 |
| U4 | 是否避免过拟合 | 随机样本中不是只对 RAV4 特定楼层表现好 |
| U5 | 是否可以回到 C-8B 讨论 | 业务上认为样本可信，再审批历史重打方案 |

### 3.4 C-8B 进入闸门

只有同时满足以下条件，才允许重新讨论 C-8B：

1. 本规格 Part 1 + Part 3 已获用户确认。
2. 3 文件随机 dry-run 完成，且没有写 `TaggedData` 或 `data/index.db`。
3. AI 自检 A1-A7 通过。
4. 数据语义验收 D1-D8 通过，或未通过项有明确业务豁免。
5. 用户看过 HTML 报告并确认样本结果可信。
6. 已更新 `docs/tag-system.md` 中被确认的边界口径。
7. 单独提交 C-8B 重打范围、API 成本、耗时、备份和回滚方案。

未满足以上条件时，C-8B 继续暂停。

### 3.5 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| taxonomy 太细 | AI 执行不稳定 | 保持 19 topic 不变，只规范常见对象 |
| 为了覆盖率硬填 target | 业务解释变假 | 增加 `empty_reasonable` 和硬填率验收 |
| ProductReview 达标但 Reddit/Volvo 回退 | 修了一个来源，破坏其他来源 | 三来源同时随机复核 |
| delivery_tracking 口径扩大带来历史不一致 | 文档和旧数据口径暂时不一致 | 通过后同步 `docs/tag-system.md`，C-8B 再处理历史数据 |
| ADAS 同时像科技又像安全 | topic 边界不稳定 | 功能体验归 `tech_software`，安全信任/事故风险才加 `reliability_safety` |
| 代码误写数据 | 破坏当前 DB | dry-run 禁止写，修改 `tag_posts.py` 前备份 DB |

---

## Part 4: 执行记录（2026-06-03）

### 4.1 已实施内容

用户确认方案 C 后，已在 `scripts/tag_posts.py` 实施通用 taxonomy/topic 边界修正。

已完成：

- 修改 `tag_posts.py` 前已备份 `data/index.db` 到 `archive/index.db.c8a_v2_taxonomy_before_20260603_191246`。
- 更新 full AI prompt 和 enrichment prompt 的 topic routing rules。
- 将 `delivery_tracking` 口径从 Whirlpool 船期/VIN 扩展到通用交付等待、ETA/EDD、allocation、handover timing。
- 增加 `topic_rationale` 解析，便于 HTML 报告展示 target 挂靠理由。
- 扩展通用 target 路由后处理，覆盖 `tech_software / ride_comfort / interior_build / practicality / fuel_efficiency / price_value / buying_process / delivery_tracking / after_sales / reliability_safety / brand_perception / purchase_motivation`。
- 增加 dry-run target row 状态：`target_present / missing_target / empty_reasonable`。
- HTML 验收报告已展示 missing target 和 empty reasonable 的原因。

### 4.2 已完成验证

| 检查项 | 结果 |
|---|---|
| DB 备份 | 通过，备份路径见 4.1 |
| 语法检查 | 通过，`python -m py_compile scripts/tag_posts.py` |
| dry-run 写入安全 | 通过，`data/index.db` 时间戳未变化 |
| smoke test 报告 | 通过，生成 `reports/c8a_v2_dryrun_20260603_192009.md` 和 `reports/c8a_v2_validation_samples_20260603_192009.html` |
| 随机报告字段 | 通过，`reports/c8a_v2_validation_samples_20260603_192023.html` 已展示 `missing_target / empty_reasonable` |

### 4.3 真实 AI 随机复核结果

真实 DeepSeek 随机复核已完成，报告：

- `reports/c8a_v2_dryrun_20260603_194431.md`
- `reports/c8a_v2_validation_samples_20260603_194431.html`

运行范围：3 个样本文件，各随机 8 条，`seed=20260603`。本轮未写 `TaggedData` 或 `data/index.db`。

| 样本 | Raw targets | Missing target | Empty reasonable | Eligible 覆盖 | 初步结论 |
|---|---:|---:|---:|---:|---|
| ProductReview RAV4 | 26/59（44.1%） | 7 | 26 | 26/(26+7)=78.8% | 量化达标 |
| Reddit BMW X3 | 9/17（52.9%） | 3 | 5 | 9/(9+3)=75.0% | 量化达标 |
| Volvo EX60 thread | 4/10（40.0%） | 1 | 5 | 4/(4+1)=80.0% | 量化达标 |

同步观察：

- ProductReview intent 已从 `info_sharing` 坍缩恢复到 `praise=6 / complaint=2`。
- Reddit 保留 `info_sharing=5`，并出现 `complaint / praise / advice`。
- Volvo 保留 `speculation=4 / info_sharing=4`。
- competition 判断保持可用：ProductReview 仅保留 1 条真实比较，Reddit 保留 2 条，Volvo 移除误判。

### 4.4 用户人工审核问题

用户审核 `reports/c8a_v2_validation_samples_20260603_194431.html` 后指出：未提到的样本视为无问题。

#### ProductReview RAV4

| Floor | 用户审核意见 | 问题类型 | 建议通用修正 |
|---|---|---|---|
| 43 | `toyota sales staff` 不属于 `tech_software` | target 错 topic | sales staff / dealer sales explanation 应归 `buying_process` |
| 43 | `safety` 是推荐理由，不是购买动机 | target 错 topic | safety feel 优先归 `reliability_safety`；只有明确“我买它因为安全”才归 `purchase_motivation` |
| 45 | `50k trouble free` 属于 `reliability_safety`，但 AI 未提取 | 漏 target | trouble-free ownership / durability 应补入 `reliability_safety` |
| 53 | `test drive and decision` 应属 `buying_process`，不是 `tech_software` | target 错 topic | test drive / decision process 应归 `buying_process` |
| 53 | `tech_software` 漏了积极的座椅记忆功能 | 漏 target | memory seat / seat memory 若是电子功能控制，可归 `tech_software` |
| 53 | `practicality` 漏了前排座椅空间对高个乘客不友好 | 漏 target | front seat space / tall passenger fit 应归 `practicality` |
| 73 | `fuel cost` 不属于 `tech_software` | target 错 topic | fuel cost / running fuel cost 应归 `price_value`，油耗本身归 `fuel_efficiency` |
| 84 | `toyota brand loyalty` 不属于 `tech_software`，应属 `purchase_motivation` 和 `brand_perception` | target 错 topic | brand loyalty 可同时支持 `brand_perception` 和购买理由 |
| 86 | `toyota brand` 不属于 `tech_software`，应属 `brand_perception` | target 错 topic | Toyota brand / prior Toyota experience 应归 `brand_perception` |

#### Reddit BMW X3

| Floor | 用户审核意见 | 问题类型 | 建议通用修正 |
|---|---|---|---|
| 45 | 可增加 `purchase_motivation`，target 是 `driving enjoyment` | 漏 topic/target | 当“因为驾驶感受更喜欢某车”时，`driving_dynamics` 可同时支撑 `purchase_motivation` |
| 45 | competition 判断写了 Jaecoo vs BYD Seal，但 `competition` topic targets 为空 | 漏 target | competition valid=true 时，应给 `competition` topic 补比较对象或比较维度 target |

#### Volvo EX60

| Floor | 用户审核意见 | 问题类型 | 建议通用修正 |
|---|---|---|---|
| 94 | `luxury brand evs` 更应属于 `brand_perception`，不是 `price_value` | target 错 topic | depreciation / resale 归 `price_value`；luxury brand perception 归 `brand_perception` |

### 4.5 当前结论

本轮不能直接放行 C-8B。原因不是覆盖率，而是人工审核发现仍有一类可泛化的边界问题：

1. AI 仍会把非技术对象塞入 `tech_software`，例如 sales staff、brand loyalty、fuel cost。
2. 部分 target 应该从一个 topic 派生到另一个 topic，例如 driving enjoyment 既是驾驶体验，也能成为购买理由。
3. competition 通过验证后，`competition` topic 自身仍可能缺 target。
4. 个别 ProductReview 明确对象仍漏抽，例如 trouble-free、seat memory、front-seat space。

这些问题应通过通用 topic-routing / post-processing 规则解决，不做 RAV4 楼层硬编码。

### 4.6 二次修正建议（待用户审批）

建议采用 **方案 C2：通用 topic-routing 后处理 + prompt 收紧**。

| 方案 | 做法 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| A. 接受当前结果，进入 C-8B | 不再修正 | 快 | 错 topic 会进入历史数据，影响业务解释 | 不推荐 |
| B. 只加 prompt 示例 | 在 prompt 增加这些样本说明 | 改动小 | DeepSeek 仍可能不稳定，不能保证 sales/brand/fuel 不错挂 | 不推荐 |
| C2. 通用 topic-routing 后处理 + prompt 收紧 | 增加通用关键词路由、允许必要派生 topic、competition target 补全 | 可解释、可泛化、风险可控 | 需要再跑同一随机复核 | 推荐 |
| D. 楼层级硬编码 | 针对 floor 43/45/53 等修补 | 指标最快 | 过拟合，违反本规格原则 | 禁止 |

建议 C2 的修正范围：

1. `preferred_topic_for_target()` 扩展关键词：
   - sales staff / dealer sales explanation -> `buying_process`
   - fuel cost / running cost -> `price_value`
   - toyota brand / brand loyalty / prior brand experience -> `brand_perception`
   - trouble-free / 50k trouble free -> `reliability_safety`
   - front seat space / tall passenger fit -> `practicality`
   - seat memory / memory seat -> `tech_software`
   - luxury brand evs -> `brand_perception`，但 depreciation/resale 保持 `price_value`
2. `purchase_motivation` 派生规则：
   - recommend / highly recommended / do-not-buy / chose X because Y / enjoyed X more than Y 可以生成购买理由。
   - 单纯 “feel safer” 不自动归购买动机，除非原文明确说这是购买原因或推荐/劝退理由。
3. `competition` target 补全：
   - 当 `competition_validation.valid=true` 且存在 `competition` topic 时，若 topic target 为空，应补比较对象或比较维度，例如 `Jaecoo vs BYD Seal driving enjoyment`。
4. prompt 收紧：
   - 明确禁止把 dealer/sales/brand/fuel-cost 归入 `tech_software`。
   - 要求 target 只能挂到其最具体 topic；需要跨 topic 时必须有明确业务理由。

验证方式：

1. 修改 `tag_posts.py` 前再次备份 `data/index.db`。
2. 运行 `python -m py_compile scripts/tag_posts.py`。
3. 重跑同一 3 文件随机 AI dry-run：每文件 8 条，`seed=20260603`，生成 HTML。
4. 用户复核上述 12 条问题是否消除，且未引入明显新错挂。

C-8B 继续暂停，直到 C2 修正和复核通过。

### 4.7 C2 执行记录（2026-06-03）

用户确认执行 C2 后，已完成以下动作：

- 修改 `tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c2_before_20260603_224426`。
- 收紧 full AI prompt 和 enrichment prompt 的 topic routing rules。
- 扩展通用 target 后处理，不做 RAV4 / floor 级硬编码。
- 修复 `Toyota` 中的 `ota` 被误识别为 OTA/software 的短词误判。
- 增加 sales staff / dealer sales、Toyota brand / brand loyalty、fuel cost / running cost、trouble-free ownership、seat memory、front-seat headroom、luxury brand EVs 等通用路由。
- 增加旧车背景 competition 门控：旧车升级、旧 Hilux 油耗背景不自动算当前 cross-shopping。
- competition valid=true 且 topic target 为空时，补 `model_comparison` 或比较维度 target。
- 收紧 `delivery_tracking` missing-target 证据，避免 “taking delivery” 被误判为交付等待。

验证：

| 检查项 | 结果 |
|---|---|
| DB 安全 | 通过，`data/index.db` 时间戳未变化 |
| dry-run 写入安全 | 通过，未写 `TaggedData` / `data/index.db` |
| 语法检查 | 通过，`python -m py_compile scripts/tag_posts.py` |
| 最终 dry-run 报告 | `reports/c8a_v2_dryrun_20260603_230622.md` |
| 最终 HTML 验收页 | `reports/c8a_v2_validation_samples_20260603_230622.html` |

最终 dry-run 指标：

| 样本 | Raw targets | Missing target | Empty reasonable | Competition | 当前判断 |
|---|---:|---:|---:|---|---|
| ProductReview RAV4 | 32/57（56.1%） | 5 | 20 | 1 条保留，旧车背景误判已移除 | 待用户看 residual |
| Reddit BMW X3 | 13/18（72.2%） | 1 | 4 | 2 条真实比较，均有 target | 基本通过 |
| Volvo EX60 thread | 7/12（58.3%） | 0 | 5 | 无保留 competition | 基本通过 |

针对上一轮用户指出的问题，C2 结果：

| 问题 | C2 状态 |
|---|---|
| Floor 43 `toyota sales staff` 错挂 `tech_software` | 已移出 `tech_software`，落到购车/销售流程相关 topic |
| Floor 43 `safety` 不应是购买动机 | 已移到 `reliability_safety`，`purchase_motivation` 只保留 owner recommendation |
| Floor 45 `50k trouble free` 漏抽 | 已补 `trouble_free_ownership` 到 `reliability_safety` |
| Floor 53 `test drive and decision` | 已支持通用补抽；最终样本仍需人工看 HTML 确认 |
| Floor 53 座椅记忆 | 已支持 `driver_memory_seat` -> `tech_software` |
| Floor 53 前排高个乘客空间 | 已支持 `front_seat_headroom` -> `practicality` |
| Floor 73 `fuel cost` 错挂 `tech_software` | 已支持 fuel/running cost -> `price_value` |
| Floor 84/86 Toyota brand/brand loyalty 错挂 `tech_software` | 已支持 Toyota brand / prior experience -> `brand_perception` |
| Reddit Floor 45 driving enjoyment 作为购买理由 | 已补 `purchase_motivation` target=`driving_enjoyment` |
| Reddit Floor 45 competition target 空 | 已补 comparison target |
| Volvo Floor 94 luxury brand EVs | 已分拆：resale/depreciation -> `price_value`，luxury brand EV depreciation -> `brand_perception` |

当前结论：

- C2 已解决上一轮人工审核中的主要可泛化问题。
- ProductReview raw coverage 仍低于 65%，但 missing target 降到 5，主要原因仍是 ProductReview subrating 带来的 `empty_reasonable`。
- 是否放行 C-8B 不由本轮自动决定，仍需用户查看最终 HTML 后确认业务可信度。

### 4.8 C3 定向小修规格（待用户审批）

2026-06-04，用户 review `reports/c8a_v2_validation_samples_20260603_230622.html` 后指出 4 个 residual 问题：

| Floor | 用户意见 | 初步判断 | 严重度 |
|---|---|---|---|
| 19 | `purchase_motivation` 下的 targets 是推荐这台车的理由，不是作者购买动机；应合并为类似 Floor 43 的 `owner_recommendation` | 成立，应修 | 中 |
| 53 | `buying_process` 下两个 targets 可能重复；若不影响后续分析可接受 | 成立，可顺手去重 | 低 |
| 84 | `toyota brand` 更适合放在 `purchase_motivation`；原文是因为丰田粉丝选择 RAV4，且 `brand_perception` 已有重复含义 target | 成立，应修 | 中 |
| 40 | “I’m really enjoying my IM6 Performance” 应能提取 `driving_dynamics` 相关 target | 成立，应修 | 中 |

#### 4.8.1 C3 业务目标

C3 不重新设计 taxonomy，不扩大到 C-8B，只做一轮定向、可泛化的小修：

1. 区分“车主推荐理由”和“本人购买动机”。
2. 降低同一 topic 下重复 target 对后续统计的轻微污染。
3. 让品牌忠诚在“明确因为品牌而选择车型”时可以成为购买动机。
4. 让明确驾驶愉悦表达进入 `driving_dynamics`。

#### 4.8.2 C3 修改范围

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 修改 `tag_posts.py` | 用户审批后包含 | 修改前必须再次备份 `data/index.db` |
| 修改 AI prompt topic routing | 用户审批后包含 | 只增加通用边界，不写 floor/RAV4 硬编码 |
| 修改 target 后处理 | 用户审批后包含 | 增加推荐理由、品牌购买动机、驾驶愉悦、轻量去重 |
| 重跑同一随机 dry-run | 用户审批后包含 | 3 文件各随机 8 条，`seed=20260603` |
| 生成新 HTML 验收报告 | 用户审批后包含 | 供用户人工检查 |
| 写 `TaggedData` | 不包含 | C3 dry-run 阶段禁止写 |
| 写 `data/index.db` | 不包含 | C3 dry-run 阶段禁止写 |
| C-8B 历史重打 | 不包含 | C3 通过后再单独审批 |

#### 4.8.3 C3 通用规则

| 规则 | 口径 |
|---|---|
| owner recommendation | 当原文是在总结优点、推荐别人买、给车主评价结论，而不是解释“我当时为什么买”，`purchase_motivation` target 应合并为 `owner_recommendation` 或同等通用 target |
| actual purchase motivation | 只有原文明确表达 “I chose/bought because...”“as a Toyota fan I chose...” 等本人购买原因时，才保留具体购买动机 target |
| brand loyalty as motivation | 如果品牌忠诚、粉丝身份、过往品牌经验直接导致购买选择，可进入 `purchase_motivation`；若只是泛泛评价品牌，留在 `brand_perception` |
| target de-duplication | 同一 topic 下语义近似的 targets 做轻量合并，不影响原文证据展示 |
| driving enjoyment | 明确 “enjoying my [model/performance]”“fun to drive”“drives better”等驾驶感受，应补 `driving_dynamics` target |

#### 4.8.4 C3 推荐实现

审批后建议按以下技术点实施：

1. 在 topic routing prompt 中补充 owner recommendation 与 actual purchase motivation 的区别。
2. 在 `preferred_topic_for_target()` 或同等后处理里增加 `driving enjoyment / fun to drive / enjoying my performance` 到 `driving_dynamics`。
3. 在 purchase motivation 派生规则中增加 brand loyalty gating：只有明确“因为品牌而选择”才作为购买动机。
4. 在 target merge 阶段对同一 topic 下近似 target 做保守去重。
5. 不添加 floor id、RAV4、IM6 专属硬编码。

#### 4.8.5 C3 验收标准

| 检查项 | 通过标准 |
|---|---|
| Floor 19 | 推荐理由不再拆成多个伪购买动机，合并为 `owner_recommendation` 或同等 target |
| Floor 53 | `buying_process` 下明显重复 target 被合并或不再重复展示 |
| Floor 84 | 明确 Toyota fan / brand-driven choice 可作为 `purchase_motivation`，同时避免与 `brand_perception` 重复表达 |
| Floor 40 | “enjoying my IM6 Performance” 能补出 `driving_dynamics` 相关 target |
| 无新污染 | sales/brand/fuel-cost 不回退错挂 `tech_software` |
| dry-run 安全 | 不写 `TaggedData` / `data/index.db` |
| 语法检查 | `python -m py_compile scripts/tag_posts.py` 通过 |

C3 完成并由用户确认后，才可重新讨论 C-8B。

### 4.9 C3 执行记录（2026-06-04）

用户确认 C3 定向小修后，已完成以下动作：

- 修改 `tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c3_before_20260604_085956`。
- 收紧 full AI prompt 与 enrichment prompt，区分 owner recommendation 与 actual purchase motivation。
- 增加短句正向驾驶体验的噪音豁免，避免 “I’m really enjoying my IM6 Performance” 被判为 `off_topic`。
- 增加通用后处理：推荐式购买动机收敛为 `owner_recommendation`、品牌驱动购买迁移到 `purchase_motivation`、同 topic target 轻量去重。
- 修正 dry-run 报告证据匹配，避免 `Toyota` 子串误触发 `OTA` / `tech_software` missing target。

最终 dry-run：

- 汇总报告：`reports/c8a_v2_dryrun_20260604_091855.md`
- 人工验收 HTML：`reports/c8a_v2_validation_samples_20260604_091855.html`
- 未写 `TaggedData` / `data/index.db`；`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

最终指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 当前判断 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 35/58（60.3%） | 2 | 21 | 待用户看 residual |
| Reddit BMW X3 | 12/20（60.0%） | 1 | 7 | C3 review 点已修，待用户看 residual |
| Volvo EX60 thread | 7/10（70.0%） | 0 | 3 | 基本通过 |

针对用户 review 的结果：

| Floor | C3 状态 |
|---|---|
| 19 | `purchase_motivation` 已收敛为 `owner_recommendation`；技术、内饰、驾驶、安全等推荐理由保留在各自 topic |
| 40 | 短句已从 noise 路径救回，补出 `driving_dynamics` / `performance_enjoyment` |
| 53 | `buying_process` 去掉重复 test-drive target；seat memory 轻量去重 |
| 84 | Toyota fan / easy choice 已归入 `purchase_motivation` 的 `toyota_brand_choice`；`brand_perception` 不再重复表达 |

验证：

| 检查项 | 结果 |
|---|---|
| DB 备份 | 通过，备份路径见本节 |
| 语法检查 | 通过，`python -m py_compile scripts/tag_posts.py` |
| dry-run 写入安全 | 通过，未写 `TaggedData` / `data/index.db` |
| API key 安全 | 通过，仅从环境变量读取，未写入文件 |
| 无楼层硬编码 | 通过，使用通用短语/target/topic 规则 |

当前结论：C3 已解决本轮人工 review 指出的 4 类问题。C-8B 仍未批准；下一步是用户查看最终 HTML 后决定是否接受 residual missing/empty 口径。

### 4.10 C4 单点通用小修规格（2026-06-04）

用户 review `reports/c8a_v2_validation_samples_20260604_091855.html` 后指出 Reddit 样本 `reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json` 的 Floor 45 仍有 1 个问题：

| Floor | 用户意见 | 初步判断 | 严重度 |
|---|---|---|---|
| Reddit Floor 45 | `competition/model_comparison` 应是 “BYD Seal vs Jaecoo”，不是 “BYD_Seal vs Tesla_Model_Y”；`driving_dynamics` 下不应关联 “byd seal vs jaecoo” | 成立，应修 | 中 |

C4 业务口径：

1. `competition` 的 `model_comparison` 必须优先来自当前正文中的真实对比对象。
2. 当前正文明确比较 “Seal vs Jaecoo” 时，不应被 thread title、OP 或上下文里的 `Tesla_Model_Y` 污染。
3. `driving_dynamics` 只承载驾驶感受对象，例如 ride/handling、remote-feeling ride、driving enjoyment。
4. 车型对比 pair 只能放在 `competition`，不放在 `driving_dynamics`。

C4 修改范围：

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 修改 `tag_posts.py` | 包含 | 修改前必须备份 `data/index.db` |
| competition target 补全规则 | 包含 | 优先从当前正文抽取真实 pair |
| driving_dynamics target 清理 | 包含 | 移除车型 vs 车型 pair target |
| 重跑同一随机 dry-run | 包含 | 3 文件各随机 8 条，`seed=20260603` |
| 写 `TaggedData` / `data/index.db` | 不包含 | C4 dry-run 禁止写 |
| C-8B 历史重打 | 不包含 | 仍需单独审批 |

C4 验收标准：

| 检查项 | 通过标准 |
|---|---|
| Reddit Floor 45 competition | `model_comparison` 显示 BYD Seal vs Jaecoo，不出现 Tesla Model Y |
| Reddit Floor 45 driving_dynamics | 不出现 `byd seal vs jaecoo` 这类车型 pair target |
| 无新污染 | ProductReview/Volvo 不回退；competition 判断仍以真实多车型对比为准 |
| dry-run 安全 | 不写 `TaggedData` / `data/index.db` |
| 语法检查 | `python -m py_compile scripts/tag_posts.py` 通过 |

### 4.11 C4 执行记录（2026-06-04）

用户确认执行 C4 后，已完成以下动作：

- 修改 `tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c4_before_20260604_113530`。
- 增加当前正文优先的 comparison pair 抽取，避免 thread title、OP 或上下文车型污染 `competition/model_comparison`。
- 对未入 `vehicle_registry` 但正文明确出现的 Jaecoo 增加 dry-run 后处理 fallback；未修改 `vehicle_registry.json` 或 schema。
- 清理非 `competition` topic 下的车型 pair target，避免 `driving_dynamics` 承载 “A vs B”。

最终 dry-run：

- 汇总报告：`reports/c8a_v2_dryrun_20260604_114234.md`
- 人工验收 HTML：`reports/c8a_v2_validation_samples_20260604_114234.html`
- 未写 `TaggedData` / `data/index.db`；`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

最终指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 当前判断 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 38/56（67.9%） | 1 | 17 | 达到 raw 65% 线，待用户看 residual |
| Reddit BMW X3 | 12/18（66.7%） | 0 | 6 | 达到 raw 65% 线，Floor 45 已修 |
| Volvo EX60 thread | 8/12（66.7%） | 0 | 4 | 达到 raw 65% 线 |

针对用户 review 的结果：

| Floor | C4 状态 |
|---|---|
| Reddit Floor 45 | `competition/model_comparison` 已修为 `BYD Seal vs Jaecoo`，不再出现 `Tesla_Model_Y` |
| Reddit Floor 45 | `driving_dynamics` 只保留 ride/handling 与 performance enjoyment，不再放 `byd seal vs jaecoo` |

验证：

| 检查项 | 结果 |
|---|---|
| DB 备份 | 通过，备份路径见本节 |
| 语法检查 | 通过，`python -m py_compile scripts/tag_posts.py` |
| dry-run 写入安全 | 通过，未写 `TaggedData` / `data/index.db` |
| API key 安全 | 通过，仅从环境变量读取，未写入文件 |

当前结论：C4 已解决本轮人工 review 指出的 Reddit Floor 45 问题。C-8B 仍未批准；下一步是用户查看最终 HTML 后决定是否接受 residual missing/empty 口径。

---

## 附录 A: 当前失败样本基线

最新随机复核报告：`reports/c8a_v2_validation_samples_20260603_184302.html`

| 样本 | 抽样 | targets 覆盖 | intent 分布 | 结论 |
|---|---|---:|---|---|
| ProductReview RAV4 | 8 条，seed=20260603 | 23/48（47.9%） | praise=6, complaint=2 | 未通过 |
| Reddit BMW X3 | 8 条，seed=20260603 | 8/12（66.7%） | info_sharing=6, complaint=1, praise=1 | 基本达线 |
| Volvo EX60 thread | 8 条，seed=20260603 | 7/10（70.0%） | speculation=5, info_sharing=3 | 达线 |

当前判断：

- C-8A V2 enrichment 方向有效。
- ProductReview target/topic 泛化不足。
- 不应使用 RAV4 楼层硬编码补丁。
- 下一轮必须用通用 taxonomy + 随机复核证明泛化能力。
