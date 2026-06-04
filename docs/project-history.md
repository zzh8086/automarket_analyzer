# 新能源SUV用户洞察系统 — 项目需求与设计方案

**版本**: V2.3  
**更新日期**: 2026-06-02  
**项目路径**: `D:\ZZH\Analyzer`  
**用户角色**: 豪华品牌汽车产品市场分析师，为 R&D 部门提供数据驱动的产品配置决策依据

---

## 2026-06-04：C-8A V2 C6.1 路由与去重小修

用户基于 C6 两个 seed 的审计结果批准 C6.1，小范围修复 5 个残余问题：Floor 94 售后 `customer_service` 错挂 `ride_comfort`，Floor 25 长列表 target 重复和 engine noise 折叠，Floor 26 `heated front seats` 错挂 `practicality`，Floor 32 `boot opening alarm` 错挂 `practicality`。

执行内容：
- C6.1 修改前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c61_before_20260604_170612`。
- `scripts/tag_posts.py` 增加 C6.1 target 归一、二次路由和跨 topic 去重。
- `customer_service` 类售后/经销商检查回复迁到 `after_sales`。
- `heated_seats / heated front seats` 优先归 `interior_build`；`boot opening alarm` 归 `tech_software`；`digital rear vision mirror` 优先保留在 `tech_software`。
- ProductReview 长列表中 `engine noisy / harsh acceleration` 补 `ride_comfort / engine_noise`，同时去除泛化 `driving_feel` 和 `acceleration` 重复。

验证：
- `python -m py_compile scripts/tag_posts.py` 通过。
- `python -m json.tool config/tag_rules.json` 与 `config/vehicle_registry.json` 通过。
- 函数级模拟覆盖 5 个审计点，全部通过。
- 未生成 HTML，未写 `TaggedData` / `data/index.db`；`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

有效 dry-run：
| 报告 | 用途 | ProductReview | Reddit | Volvo |
|---|---|---:|---:|---:|
| `reports/c8a_v2_dryrun_20260604_171707.md` | seed=20260604 定点回归 | 34/37（91.9%），missing=0 | 7/10（70.0%），missing=0 | 13/15（86.7%），missing=0 |
| `reports/c8a_v2_dryrun_20260604_171915.md` | seed=20260605 泛化复核 | 35/48（72.9%），missing=4 | 19/22（86.4%），missing=0 | 11/12（91.7%），missing=0 |

定点结果：
- Floor 94：`customer_service` 已归 `after_sales`，`ride_comfort` 只保留 suspension/road noise。
- Floor 25：仍保留丰富长列表 target；`engine_noise` 已补；数字后视镜和加热座椅不再跨 topic 双计；泛化驾驶/加速 target 已去重。
- Floor 26：`heated front seats` 已归 `interior_build`，不再归 `practicality`。
- Floor 32：`boot opening alarm` 已归 `tech_software`，不再归 `practicality`。

残余说明：
- seed=20260605 ProductReview 仍有 4 个 `missing_target`，主要是宽泛 `brand_perception / reliability_safety / interior_build` 证据口径，不属于 C6.1 已批准的 5 个定点问题。本轮不继续扩大修复范围，以避免 C-8B 前过度追小样本。
- C-8B 历史重打仍未批准；下一步是用户验收两份 C6.1 `.md` 报告后，再单独审批 C-8B 范围、成本和回滚方案。

---

## 2026-06-04：C-8A V2 C6 泛化小修

用户要求基于新样本审计执行 C6 小修，目标是在 C-8B 前修复 C5.1 泛化抽查暴露的问题：ProductReview 长列表车主评价漏抽、topic 路由边界错误、`competition_validation=unclear/remove` 后仍残留 competition topic，以及 `worth/order` false missing。

执行内容：

- C6 修改前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c6_before_20260604_155931`。
- 新增规格文档 `docs/specs/c8a-v2-c6-generalization-hotfix.md`，用户审批 Part 1 + Part 3 后实施。
- `scripts/tag_posts.py` 增加长列表 prompt 要求和 ProductReview 高置信配置项补抽：导航、无线充电、NVH、座椅、驾驶、油耗、内饰反光、控制布局等。
- 增加 topic 路由迁移：Apple CarPlay 升级讲解归 `after_sales`，800V/400V 充电技术归 `range_charging`，未来车型期待和发布会舞台效果归 `brand_perception`。
- 增加 competition 清理：当前正文没有 >=2 车型证据，或只是纯充电技术讨论时，不保留 `competition` topic。
- 收紧 `worth/order` missing 口径，补 `only 3k drop price` 到 `price_value / resale_value`。
- 增加车型 alias 子串保护，避免 `iX3 M Sport` 误命中 `BMW_X3 / X3 M`。

验证：

- `python -m py_compile scripts/tag_posts.py` 通过。
- `python -m json.tool config/tag_rules.json` 和 `config/vehicle_registry.json` 通过。
- 未生成 HTML；未写 `TaggedData` / `data/index.db`，`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

有效 dry-run：

| 报告 | 用途 | ProductReview | Reddit | Volvo |
|---|---|---:|---:|---:|
| `reports/c8a_v2_dryrun_20260604_164211.md` | C6 定点回归，seed=20260604 | 37/41（90.2%），missing=0 | 7/10（70.0%），missing=0 | 14/16（87.5%），missing=0 |
| `reports/c8a_v2_dryrun_20260604_164358.md` | 泛化抽查，seed=20260605 | 34/50（68.0%），missing=5 | 19/21（90.5%），missing=0 | 12/13（92.3%），missing=0 |

定点结果：

- ProductReview Floor 25 长列表不再接近零 target，已覆盖导航、无线充电、NVH、座椅、驾驶、油耗等主要对象。
- ProductReview Floor 72 的 Apple CarPlay upgrade 经销商讲解归 `after_sales`，未进入 `delivery_tracking`。
- Reddit Floor 31 无效 `competition` 已清理；Reddit Floor 33 纯充电技术讨论归 `range_charging`，不再保留 `competition` 或 `buying_process`。
- Volvo Floor 10 期待新车型归 `brand_perception`；Volvo Floor 102 发布会舞台效果不再作为 `interior_build` 车辆设计 target。
- ProductReview Floor 52 的 `only 3k drop price` 已归 `price_value / resale_value`。

残余说明：

- seed=20260605 仍有 ProductReview residual missing，主要是 brand/interior/reliability 的宽泛对象；不建议继续扩大 C6 范围。
- seed=20260605 Reddit/Volvo missing 均为 0，保留的 competition 均有 >=2 车型证据。

当前结论：C6 已完成实施和 md-only dry-run。C-8B 仍未批准；下一步是用户看两个 `.md` 报告，确认 residual 是否业务可接受，再决定是否进入 C-8B 历史重打方案审批。

---

## 2026-06-04：C-8A V2 C5/C5.1 residual quality 与回归小修

用户在 C4 后继续 review 样本质量，指出 reversing camera 漏抽、Mercedes_GLE 幻觉、Volvo EX40/ES90 车型识别、delivery_tracking 规则泄漏、ABRP 工具推荐误入 purchase_motivation、driving_dynamics 泛化重复等 residual 问题，并批准 C5 小修。随后 C5 `.md` dry-run 又暴露两个回归：ProductReview Floor 53 的 `Subaru XV` 被错配为 `Subaru_Forester`，ProductReview Floor 43 丢失 `sales staff explanation` 和 `feel safer` targets。用户确认执行 C5.1，并强调修回归时必须避免过度拟合。

执行内容：

- C5 修改前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c5_before_20260604_133209`；C5.1 修改前备份到 `archive/index.db.c8a_v2_c51_before_20260604_140833`。
- `config/tag_rules.json` 收紧 `delivery_tracking / purchase_motivation / reliability_safety` 等宽泛关键词，避免短词和工具推荐污染 topic。
- `config/vehicle_registry.json` 补充 Volvo `EX40 / EX90 / ES90`，C5.1 再补 `Subaru_XV`，且只使用明确 alias `Subaru XV / Subaru XV Crosstrek`，不使用裸 `XV`。
- `scripts/tag_posts.py` 增加当前文本 mention 校验、产品规划 fallback、reversing camera target 补抽、driving_dynamics 同义去重、competition pair 当前文本证据校验。
- C5.1 对 Floor 43 类文本增加通用 targets：销售人员解释车辆功能归 `buying_process`，车辆/配置让用户感觉更安全归 `reliability_safety`。
- 后续 dry-run 按用户要求只生成 `.md`，不再生成 HTML。

最终 C5.1 dry-run：

- 报告：`reports/c8a_v2_dryrun_20260604_142219.md`
- 未写 `TaggedData` / `data/index.db`，`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。
- 未生成新的 `c8a_v2_validation_samples_20260604_14*.html`。

指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 结论 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 35/53（66.0%） | 2 | 16 | C5.1 两个回归已修，仍有 residual |
| Reddit BMW X3 | 13/20（65.0%） | 1 | 6 | C4 `BYD Seal vs Jaecoo` 未回退 |
| Volvo EX60 thread | 7/12（58.3%） | 0 | 5 | missing 为 0，但 raw coverage 低于 65% |

定点结果：

- Floor 53 不再出现 `Subaru_Forester`，competition target 为 `Toyota RAV4 vs Subaru XV`。
- Floor 43 已恢复 `buying_process / sales staff explanation` 和 `reliability_safety / safety feel`。
- C5 已修项未明显回退：`reversing_camera_quality` 保留；Volvo `EX40/ES90` mentions 保持；ABRP 工具推荐不再误入 purchase_motivation；本轮未见 delivery_tracking 泄漏。

当前结论：C5.1 已完成同样本回归闭环，但 C-8B 历史重打仍未批准。下一步按用户要求更换样本继续跑 `.md` dry-run，验证 C5.1 是否泛化、是否存在新的 residual 或回归。

---

## 2026-06-04：C-8A V2 C4 comparison pair 单点通用小修

用户 review `reports/c8a_v2_validation_samples_20260604_091855.html` 后指出 Reddit 样本 `reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json` 的 Floor 45 仍有一个 competition target 问题：`model_comparison` 应是 “BYD Seal vs Jaecoo”，而不是 “BYD_Seal vs Tesla_Model_Y”；同时 `driving_dynamics` 下不应关联 “byd seal vs jaecoo” 这种车型 pair。

执行内容：

- 修改 `scripts/tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c4_before_20260604_113530`。
- 增加当前正文优先的 comparison pair 抽取，避免 thread title、OP 或上下文车型污染 `competition/model_comparison`。
- 对未入 `vehicle_registry` 但正文明确出现的 Jaecoo 增加 dry-run 后处理 fallback；未修改 `vehicle_registry.json` 或 schema。
- 清理非 `competition` topic 下的车型 pair target，避免 `driving_dynamics` 承载 “A vs B”。

最终 dry-run：

- 汇总报告：`reports/c8a_v2_dryrun_20260604_114234.md`
- 人工验收 HTML：`reports/c8a_v2_validation_samples_20260604_114234.html`
- 未写 `TaggedData` / `data/index.db`，`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 结论 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 38/56（67.9%） | 1 | 17 | 达到 raw 65% 线，待用户看 residual |
| Reddit BMW X3 | 12/18（66.7%） | 0 | 6 | 达到 raw 65% 线，Floor 45 已修 |
| Volvo EX60 thread | 8/12（66.7%） | 0 | 4 | 达到 raw 65% 线 |

针对用户 review 的结果：

- Reddit Floor 45 的 `competition/model_comparison` 已修为 `BYD Seal vs Jaecoo`，不再出现 `Tesla_Model_Y`。
- Reddit Floor 45 的 `driving_dynamics` 只保留 ride/handling 与 performance enjoyment，不再放 `byd seal vs jaecoo`。

当前结论：C4 已解决本轮人工 review 指出的 Reddit Floor 45 问题。C-8B 历史重打仍未批准；下一步是用户查看 `reports/c8a_v2_validation_samples_20260604_114234.html`，确认 residual missing/empty 是否业务可接受。

---

## 2026-06-04：C-8A V2 C3 定向小修

用户 review `reports/c8a_v2_validation_samples_20260603_230622.html` 后批准 C3 定向小修，目标是修复 4 个 residual 问题，不进入 C-8B 历史重打。

用户指出的问题：

- Floor 19：`purchase_motivation` 下多个 targets 只是车主推荐理由，不是作者购买时的动机，应合并为类似 Floor 43 的 `owner_recommendation`。
- Floor 53：`buying_process` 下 targets 可能重复，严重度低，可轻量去重。
- Floor 84：`toyota brand` 更适合放在 `purchase_motivation`，因为原文是丰田粉丝身份驱动 RAV4 选择。
- Floor 40：短句 “I’m really enjoying my IM6 Performance” 应补 `driving_dynamics` target。

执行内容：

- 修改 `scripts/tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c3_before_20260604_085956`。
- 收紧 full AI prompt 与 enrichment prompt：区分 owner recommendation 与 actual purchase motivation；品牌忠诚只有直接导致购买选择时才进入 `purchase_motivation`；驾驶愉悦归 `driving_dynamics`。
- 增加短句正向驾驶体验的噪音豁免，避免 “really enjoying my IM6 Performance” 被当成 `off_topic`。
- 增加通用后处理：推荐式购买动机收敛为 `owner_recommendation`、品牌驱动购买迁移到 `purchase_motivation`、同 topic target 轻量去重。
- 修正 dry-run 报告证据匹配，避免 `Toyota` 子串误触发 `OTA` / `tech_software` missing target。

最终 dry-run：

- 汇总报告：`reports/c8a_v2_dryrun_20260604_091855.md`
- 人工验收 HTML：`reports/c8a_v2_validation_samples_20260604_091855.html`
- 未写 `TaggedData` / `data/index.db`，`data/index.db` 时间戳保持 `2026-06-01 18:36:36`。

指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 结论 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 35/58（60.3%） | 2 | 21 | residual 需用户确认 |
| Reddit BMW X3 | 12/20（60.0%） | 1 | 7 | C3 review 点已修，需看 residual |
| Volvo EX60 thread | 7/10（70.0%） | 0 | 3 | 基本通过 |

针对用户 review 的结果：

| Floor | C3 状态 |
|---|---|
| 19 | `purchase_motivation` 已收敛为 `owner_recommendation`；技术、内饰、驾驶、安全等推荐理由保留在各自 topic |
| 40 | 短句已从 noise 路径救回，补出 `driving_dynamics` / `performance_enjoyment` |
| 53 | `buying_process` 去掉重复 test-drive target；seat memory 轻量去重 |
| 84 | Toyota fan / easy choice 已归入 `purchase_motivation` 的 `toyota_brand_choice`；`brand_perception` 不再重复表达 |

当前结论：C3 已解决本轮人工 review 指出的 4 类问题。C-8B 历史重打仍未批准；下一步是用户查看 `reports/c8a_v2_validation_samples_20260604_091855.html`，确认 residual missing/empty 是否业务可接受。

---

## 2026-06-03：C-8A V2 C2 topic-routing 二次修正

用户审核 `reports/c8a_v2_validation_samples_20260603_194431.html` 后指出若干可泛化问题：sales staff、fuel cost、Toyota brand/brand loyalty 被错挂到 `tech_software`，trouble-free ownership、seat memory、front-seat headroom、competition target 等漏抽。用户随后批准执行 C2。

执行内容：

- 修改 `scripts/tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c2_before_20260603_224426`。
- 收紧 full AI prompt 与 enrichment prompt 的 topic routing rules。
- 增加通用 target 后处理，不做 RAV4 / floor 级硬编码。
- 修复 `Toyota` 中的 `ota` 被误识别为 OTA/software 的短词误判。
- 增加 sales staff / dealer sales、Toyota brand / brand loyalty、fuel cost / running cost、trouble-free ownership、seat memory、front-seat headroom、luxury brand EVs 等通用路由。
- 增加旧车背景 competition 门控，避免旧车升级、旧 Hilux 油耗背景被当作当前 cross-shopping。
- competition valid=true 且 topic target 为空时补 `model_comparison` 或比较维度 target。

最终 dry-run：

- 汇总报告：`reports/c8a_v2_dryrun_20260603_230622.md`
- 人工验收 HTML：`reports/c8a_v2_validation_samples_20260603_230622.html`
- 未写 `TaggedData` / `data/index.db`，`data/index.db` 时间戳保持不变。

指标：

| 样本 | Raw targets | Missing target | Empty reasonable | 结论 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 32/57（56.1%） | 5 | 20 | 待用户确认 residual |
| Reddit BMW X3 | 13/18（72.2%） | 1 | 4 | 基本通过 |
| Volvo EX60 thread | 7/12（58.3%） | 0 | 5 | 基本通过 |

当前结论：C2 已解决主要 topic-routing 问题，但 C-8B 历史重打仍未批准；下一步是用户查看最终 HTML 后决定是否进入 C-8B 方案审批。

## 2026-06-03：C-8A V2 target taxonomy/topic 边界修正

用户确认采用 `docs/specs/c8a-v2-target-taxonomy-topic-boundary.md` 的方案 C：通用 taxonomy + topic 边界。目标是修复 ProductReview 长车主评价中 `sentiment_targets` 泛化不足的问题，不进入 C-8B 历史重打。

实施内容：

- 修改 `scripts/tag_posts.py` 的 full AI prompt 和 enrichment prompt，加入通用 topic routing rules。
- 将 `delivery_tracking` 口径扩展到交付等待、ETA/EDD、allocation、handover timing、VIN/ship tracking。
- 增加 `topic_rationale` 解析，用于解释 target 为什么挂到某个 topic。
- 扩展 target 路由后处理，覆盖 `tech_software / ride_comfort / interior_build / practicality / fuel_efficiency / price_value / buying_process / delivery_tracking / after_sales / reliability_safety / brand_perception / purchase_motivation`。
- 增加 dry-run 报告口径：`target_present / missing_target / empty_reasonable`，避免为了覆盖率硬填假 target。
- 修改 `tag_posts.py` 前已备份 `data/index.db` 到 `archive/index.db.c8a_v2_taxonomy_before_20260603_191246`。

验证结果：

- `python -m py_compile scripts/tag_posts.py` 通过。
- `--skip-ai` smoke test 通过，生成 `reports/c8a_v2_dryrun_20260603_192009.md` 和 `reports/c8a_v2_validation_samples_20260603_192009.html`。
- 随机报告字段验证通过，`reports/c8a_v2_validation_samples_20260603_192023.html` 已展示 `missing_target / empty_reasonable`。
- `data/index.db` 时间戳未变化，dry-run 未写 `TaggedData` 或数据库。

未完成：

- 真实 DeepSeek 随机复核未完成，因为当前 shell 没有 `DEEPSEEK_API_KEY`，脚本自动跳过 AI 层。
- 因此 `reports/c8a_v2_validation_samples_20260603_192023.html` 只能证明报告口径和本地流程可运行，不能作为 C-8A 语义验收报告。
- C-8B 历史重打继续暂停。下一步是在环境变量提供 `DEEPSEEK_API_KEY` 后，重跑 3 文件随机 AI dry-run（每文件 8 条，seed=20260603）。

关联规格：

- `docs/specs/c8a-v2-target-taxonomy-topic-boundary.md`
- `docs/specs/c8a-v2-ai-enrichment-pass.md`

---

## 2026-06-03：C-8A V2 AI enrichment pass 样本 dry-run

C-8A 第二轮按用户审批的 `docs/specs/c8a-v2-ai-enrichment-pass.md` 执行完成。目标是解决初版 prompt-only 不足的问题：让高信号/高风险的 rule-sufficient 帖子也进入 AI，补 `intent / sentiment_targets / mentions`，并让 AI 对 `competition` 标签做验证。

实施内容：

- 新增 AI enrichment 路由：`full_ai / enrichment / skip_ai` 三种路径分开统计。
- 新增 enrichment selector：针对竞品风险、多车型提及、非中性但缺 targets、购车/服务信号、长文本车主体验、intent 坍缩风险等帖子触发 AI 补充。
- 新增 enrichment prompt：只补语义字段，不重建标签体系；输出 `intent`、`sentiment_targets`、`mentions`、`competition_validation`。
- dry-run 报告增强：输出 enrichment reasons、AI routes、targets 覆盖、mentions 覆盖、competition 验证和人工抽查样本。
- 增加 `--limit-posts`，用于小样本 API 连通性验证；正式 dry-run 未使用该限制。
- 修改 `tag_posts.py` 前已备份 `data/index.db` 到 `archive/index.db.c8a_v2_before_20260603_154140`。

正式 3 样本 dry-run：

| 样本 | posts | full_ai | enrichment | targets 覆盖 | competition >=2 车型 | intent 主要结果 |
|---|---:|---:|---:|---:|---:|---|
| ProductReview RAV4 | 99 | 3 | 96 | 78.4% | 91.7% | praise 65, complaint 25 |
| Reddit BMW X3 | 203 | 75 | 95 | 79.8% | 87.5% | info_sharing 73, complaint/advice/speculation/praise 分散 |
| Volvo EX60 thread | 149 | 55 | 88 | 79.5% | 92.0% | speculation 78, info_sharing 50 |

结论：

- C-8A V2 样本 dry-run 通过，明显优于初版。
- `intent` 不再系统性坍缩到 `info_sharing`；ProductReview 车主评价能被识别为 `praise / complaint / long_term_ownership`。
- `sentiment_targets` 三样本均超过 65% 验收线。
- `competition` 的 >=2 车型比例均超过 80%，AI 明确建议移除的误标已在 dry-run 输出中剔除。
- 本轮仍未写 `TaggedData/*.json` 或 `data/index.db`。
- 下一步需用户验收报告 `reports/c8a_v2_dryrun_20260603_165749.md` 后，再决定是否进入 C-8B 历史重打。

验证与安全：

- `python -m py_compile scripts/tag_posts.py` 通过。
- DeepSeek API Key 仅通过环境变量传入，未写入文件。
- `TaggedData/*.json` 未更新，`data/index.db` 时间戳未变化。

补充复核：

- 用户验收完整原文 HTML 后指出 ProductReview RAV4 前 8 条中若干 target/topic 边界问题：ACC 应归入 `tech_software`，road noise 不应挂 `interior_build/price_value`，delivery wait 应归入 `delivery_tracking`，center console / seat adjustment / remote control switches 应归入 `interior_build`，lane departure system 应归入 `tech_software`。
- 为避免过拟合，撤销了基于 RAV4 个案全文扫描强制补 target 的硬编码，只保留通用 target/topic 边界迁移。
- 新增 dry-run 专用随机抽样参数：`--sample-posts` / `--sample-seed`，用于可复现跨来源验收；不影响正式打标路径。
- 最新随机复核报告：`reports/c8a_v2_validation_samples_20260603_184302.html`（3 文件各随机 8 条，seed=20260603）。结果显示 ProductReview targets 覆盖 23/48（47.9%），低于 65% 验收线；Reddit 8/12（66.7%），Volvo 7/10（70.0%）。
- 当前结论调整：C-8A V2 实现方向有效，但 ProductReview 的 target 抽取泛化不足，暂不进入 C-8B 历史重打。下一步应沉淀通用 target taxonomy/topic 边界后再随机抽样验收。

关联规格：

- `docs/specs/c8a-v2-ai-enrichment-pass.md`
- `docs/specs/c8-data-credibility.md`

---

## 2026-06-02：C-8A 数据可信度修复初版 dry-run

C-8 规格文档已优化为 V2，并按用户确认执行到 3 个样本真实 dry-run 后停止，未进入 C-8B 历史重打。

实施内容：

- 修改 `scripts/tag_posts.py`：`competition` 规则层增加 `multi_model` 必要门控，强化 AI prompt 中 `competition / intent / sentiment_targets` 的判定边界。
- 修改 `config/tag_rules.json`：删除 `competition` 中高误伤的通用词，如 `between`、`options`、`considering`、`alternative`、`better buy` 等。
- 增加真实 dry-run 摘要模式：`--dry-run --force file1 file2 ...` 会调用 AI 并打印样本统计，但不写 `TaggedData`，不重建 `data/index.db`，不写 checkpoint。
- 按规则先备份 `data/index.db` 到 `archive/index.db.c8_before_20260602_173724`。

3 样本结果：

| 样本 | posts | AI-needed | targets 覆盖 | intent 主要结果 |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 99 | 3 | 80.0% | `info_sharing` 96 |
| Reddit BMW X3 | 203 | 75 | 49.6% | `info_sharing` 150 |
| Volvo EX60 thread | 149 | 55 | 55.4% | `info_sharing` 112 |

结论：

- C-8A 初版没有通过样本验证，不应进入 C-8B 历史重打。
- 根因不是单纯 prompt 不够细，而是大量 rule-sufficient 帖子绕过 AI，导致 `intent` 默认 `info_sharing`，且 `sentiment_targets` 没有生成机会。
- 下一步应先设计 C-8A 第二轮 AI enrichment pass：高信号/高风险 rule-sufficient 帖子也进入 AI，补 `intent / sentiment_targets / mentions`；通过 3 样本验证后再考虑历史重打。

验证与安全：

- `python -m py_compile scripts/tag_posts.py` 通过。
- DeepSeek API Key 仅通过环境变量传入，未写入文件。
- `TaggedData/*.json` 未更新，`data/index.db` 时间戳未变化。

关联规格：

- `docs/specs/c8-data-credibility.md`

---

## 2026-06-02：Token 效率优化（会话级）

用户发现"了解项目状态"类问题消耗了 ~60K tokens，经分析发现两个浪费源：AI 过度递归读取文档 + 3 个 Reference Skill 中 2 个冗余。

修复内容：
- PROJECT_CONTEXT.md 加状态查询止步规则（双 AI 工具生效，Codex 侧 AGENTS.md 已有等效约束）
- python-conventions Reference Skill → 降级为 `docs/python-conventions.md` Document（68 行中大部分与 PROJECT_CONTEXT.md/CLAUDE.md 重复）
- analyzing-text-with-nlp → 删除（触发词过宽、内容通用、项目不使用其插件）
- sqlite-query-patterns 保留为唯一 Reference Skill（查询模式独有且不可替代）

效果：每会话节省 ~1.2K tokens（Skill 瘦身）+ 状态查询时避免 ~10K+ tokens（文档读取克制）。

关联决策：#68

---

## 2026-06-02：Phase 2 后 Web 回归修复

Phase 2 L3 重定向完成后，Web 页面出现两个前端回归问题，已按文档先行流程完成规格、审批、实施和验证。

修复内容：

- 修复 `prototype-v7.html` 中 cluster 抽屉“关键配置痛点”点击项的字符串转义错误，解决图表不显示、顶部导航无反应、F12 报 `Invalid or unexpected token` 和 `navigate is not defined` 的问题。
- 修复 Battlecard 车型选择范围：配置对战台现在只展示 Configdata 中有具体配置参数和 variants 的 8 个车型；`/api/v2/vehicles` 仍保留完整帖子提及车型口径，不影响 Quote Bank、首页和追踪车型展示。

验证结果：

- 前端脚本语法检查通过：`script 1: ok`
- Web 契约测试通过：59 passed
- 数据验证：`/api/v2/vehicles?market=au` 仍返回 515 个追踪车型，Battlecard 过滤后为 8 个配置车型

关联规格：

- `docs/specs/c8-web-interaction-hotfix.md`
- `docs/specs/c8-battlecard-configdata-scope.md`

---

## 一、项目概述

### 1.1 业务背景

用户负责为某豪华品牌的新能源 SUV 产品线做市场分析，核心市场为**澳洲**（已有数据），后续扩展**泰国**（待数据接入）。分析目标是：从真实用户讨论和经销商反馈中提取关于车辆配置、定价、竞品的结构化洞察，输出可执行的产品配置建议。

### 1.2 分析目标（10 个，2026-05-23 精简确认）

**产品维度**（8 个）：

| # | 分析目标 | 说明 |
|---|---|---|
| 1 | 产品优缺点 | 各车型在用户口碑中的长板与短板 |
| 2 | 用户用车习惯 | 澳洲/泰国特有的使用场景和需求 |
| 3 | 用户购车偏好 | 什么配置/特性驱动购买决策 |
| 4 | 品牌印象 | 每个品牌在用户心智中的定位 |
| B | 配置删减敏感度 | 哪些配置缺失会引起用户强烈不满 |
| E | 价格-功能置换 | 用户愿意为某个配置多付多少钱 |
| G | 品牌人设定位 | 竞品品牌与用户自我认知的匹配 |
| H | 竞品功能对标缺口 | 同价位段竞品配置差异量化 |

**渠道与服务维度**（2 个）：

| # | 分析目标 | 说明 |
|---|---|---|
| I | 购车渠道偏好与评价 | 线上/经销商/试驾体验 |
| J | 售后服务评价 | 维修、保养、配件、保修 |

### 1.3 分析理论框架（三层分析深度）

| 层次 | 名称 | 方法 | 当前状态 |
|---|---|---|---|
| L1 描述层 (What) | 标签计数 + 情感分布 | 规则层 + AI 打标 | ✅ 已覆盖 |
| L2 解释层 (Why) | Quote 提取 + 上下文分析 | Quote Bank + 话题共现 | ✅ VOC 主题覆盖率 90%；sentiment_targets AI 层覆盖 69.8%；cluster-centric 定性展示 |
| L3 预测层 (What if) | 竞品对标 + 机会评分 | feature_discussion_summary + 竞品对战台 | ✅ Phase 2 已部分解冻：体验/成本/服务 feature pain 可排序；#E 价格置换和硬件缺口仍待 Phase 3 |

**2026-05-25 诊断决策（方法论验证）：**
- L3 分析目标 B(配置删减敏感度)、E(价格-功能置换)、H(竞品功能对标缺口) 暂时冻结，待数据层补全后重新激活
- "建议配置"从量化建议降级为定性建议，待 vehicle_prices + feature_discussion_summary 填充后升级
- comparison_outcome 可提取性确认：源文本 ~17% 含对比数据

**2026-05-28 Phase 0 全面诊断决策（6 维并行审查 × 8 项人工决策）：**
- L1 完全可产出（251K content_topics, 19 标签全覆盖）
- L2 cluster-centric 定性展示策略确认：cluster 为前端显示主单位，tag 为二级筛选
- L3 C-7 中 API 预留端点，C-9 专项补全 feature 映射层 + vehicle_prices
- signal_score 重设计 [0,1]（决策 #34）
- intent 降级为实验性功能（决策 #38）
- persona 降级，不修复（决策 #36）
- sentiment_patterns 扩充至 95+105（决策 #41）
- 用户情感指向不仅限于车辆配置，也包括购车/售后等服务环节（影响 sentiment_targets 提取范围）

**2026-05-30 战略评审决策（框架成熟度评估）：**
- 框架成熟度：L1 描述 ✅、L2 解释 ✅、L3 预测 ❌（冻结）。**"监控+调查"模式（L1+L2）已可交付**分析目标 #1（用户画像/需求全景）、#2（情感/痛点）、#4（竞品定性）、#I（购车渠道）、#J（售后服务）的**定性**结论 → C-7 即可上线。
- L3 不解冻原因（实测 2026-05-30）：`vehicle_prices=0`、`feature_discussion_summary=0`、`affected_feature`↔`feature_aliases` 品类错配（前者多为 delivery/price/insurance/OTA 等体验/成本/服务，后者 14 个 key 全硬件，embedding 无法对齐）。
- **L3 重定向**：四段论第 4 段从"硬件配置缺口对标"改为"**体验/成本/服务痛点优先级排序**"。~70 个 distinct affected_feature 值人工 curate（量级可控），不做 embedding。硬件配置缺口对标推迟到 vehicle_prices 接入后（Phase 2 / C-9）。详见 CLAUDE.md 决策 53-54、56。
- 数据现状校准：subRatings 表实库 **0 行**（决策 #3"8/8 映射"失真）、persona 60.6% 空、sentiment_targets 14.1%、intent 在 `content_units.intent` 列 82.9% info_sharing、ProductReview 864 行=0.9% 语料（不能当 #I/#J 结构化锚点）。

**2026-06-01 Phase 2 L3 解冻执行框架（三阶段）：**

| Phase | 名称 | 目标 | 状态 |
|---|---|---|---|
| Phase 1 | C-7 轻量上线 + 诚实化 | L1+L2 推给分析师，监控+调查模式可用 | ✅ 已完成 |
| **Phase 2** | **L3 解冻（重定向版）** | **让"建议配置"可量化产出（体验/成本/服务痛点优先级）** | **✅ 已完成（2026-06-01）** |
| Phase 3 | 数据可信度 + 价格 | competition 假阳性修复 + vehicle_prices 录入 + #I/#J 诚实限定 | 后续 |

Phase 2 执行结果：
1. 扩 feature_aliases：保留原硬件别名，追加体验/成本/服务品类别名，表规模 284 行。
2. 建 affected_feature → canonical 映射：50 canonical keys、225 aliases，覆盖 8,550 / 23,227 条有 feature 需求（36.8%）。
3. 填充 feature_discussion_summary：生成 335 行 cluster-feature 痛点汇总。
4. 产出：`/api/v2/painpoints` 返回 `cluster+feature`，#B 部分解冻、#H 重定向可用。

Phase 3 执行步骤：
- 修 competition 82% 假阳性：规则层加"≥2 车型提及"门控（C-8）
- 录入 vehicle_prices：从已有 Configdata brochure 手录 → 解冻 #E（价格-功能置换）
- #I/#J 诚实限定为"论坛来源"（无 dealer 锚点无法消除 selection bias）

**2026-06-01 affected_feature 数据摸底（Phase 2 前置调研）：**

| 指标 | 值 |
|---|---|
| need_statements 总行数 | 24,667 |
| 有 affected_feature 的行数 | 23,227 (**94.2%** 覆盖率) |
| distinct 值 (lowered+trimmed) | **7,802** |
| 频次=1 的值（长尾噪声） | 5,271 (67.6% distinct 值, 22.7% needs) |

累积覆盖率：

| Top N 值 | 覆盖 needs | 覆盖率 |
|---|---|---|
| 20 | 3,676 | 15.8% |
| 50 | 5,640 | 24.3% |
| 70 | 6,460 | 27.8% |
| 100 | 7,353 | 31.7% |
| 200 | 9,293 | 40.0% |

**关键发现**：原决策 #54"~70 值 curate"仅覆盖 27.8%。同义词大量存在（delivery wait time/delivery timeline、ota update/ota updates/software update/software updates、price/purchase price/pricing）。需要**两层架构**：头部 canonical key（结构化聚合）+ 长尾 raw（仅搜索可命中）。P2-1 后续已在 §7.12 按方案 D 落地。

Top 20 affected_feature（全部为体验/成本/服务类，验证 L3 重定向正确性）：

| # | 值 | 频次 | 品类 |
|---|---|---|---|
| 1 | delivery wait time | 435 | 交付 |
| 2 | purchase price | 271 | 价格 |
| 3 | insurance premium | 251 | 保险 |
| 4 | ota updates | 242 | 软件 |
| 5 | range | 219 | 续航 |
| 6 | test drive | 215 | 购车 |
| 7 | home charging | 212 | 充电 |
| 8 | charging speed | 208 | 充电 |
| 9 | price | 180 | 价格 |
| 10 | ota update | 163 | 软件 |
| 11 | charging network | 156 | 充电 |
| 12 | auto wipers | 143 | 硬件 |
| 13 | boot space | 142 | 空间 |
| 14 | rear seat space | 136 | 空间 |
| 15 | delivery timeline | 135 | 交付 |
| 16 | software update | 126 | 软件 |
| 17 | pricing | 116 | 价格 |
| 18 | resale value | 112 | 残值 |
| 19 | warranty | 111 | 售后 |
| 20 | customer service | 103 | 售后 |

### 1.4 分析输出框架（四段论）

```
用户说 → 这意味着 → 竞品怎么做 → 建议配置
(Quote)  (分析)      (对标表)      (R&D input)
```

### 1.5 用户工作流

| 模式 | 描述 | 对应页面 |
|---|---|---|
| **监控模式** | 每周扫一眼市场脉搏，快速定位变化 | 首页总览 |
| **调查模式** | 接到具体问题后深度下钻（如"我们要不要上 HUD？"） | 竞品对战台 → 品牌抽屉 → Quote Bank |
| **输出模式** | 收集证据，产出结构化报告给 R&D | Quote Bank 报告工作区 → 导出 Markdown |

---

## 二、数据源

### 2.1 现有数据（澳洲）

| 数据源 | source_type | 文件数 | 帖子数 |
|---|---|---|---|
| Whirlpool 论坛 | forum_post | ~20 个 JSON | ~40,000 |
| Reddit (r/AustralianEV, r/CarsAustralia) | forum_post | ~18 个 JSON | ~30,000 |
| ProductReview | forum_post | ~14 个 JSON | ~15,000 |
| **合计** | | **52 个 JSON** | **~85,000** |

### 2.2 待接入数据（泰国）

| 数据源 | source_type | 预计格式 | 接入难度 |
|---|---|---|---|
| 经销商 CRM 反馈 | dealer_feedback | CSV/手动录入 | 低（结构统一） |
| LINE/WhatsApp 群聊 | chat_message | 聊天记录导出 | 中（多轮对话上下文） |
| YouTube 视频评论 | youtube_comment | API 爬取 / CSV 导入 | 中（高噪音） |
| Pantip 论坛 | forum_post | 爬虫（同澳洲模式） | 低 |

### 2.3 车型配置参考数据（Configdata）

手动从官方 brochure PDF 整理的 YAML 文件，已入库 `vehicle_specs` 和 `vehicle_variants` 表：

| 车型 | 版本数 | 价格区间 (AUD) | 数据来源文件 |
|---|---|---|---|
| Tesla Model Y | 4 | $58,900–$89,400 | ModelY_data.yaml |
| Zeekr 7X | 3 | $57,900–$72,900 | Zeekr_7x.yaml |
| Hyundai IONIQ 5 (2026) | 4 | $76,200–$115,000 | IONIQ_data.yaml |
| Hyundai IONIQ 5 (2025) | 6 | $69,800–$91,300 | IONIQ_data.yaml |
| BYD Sealion 7 | 3 | $48,990–$63,990 | byd_sealion_7_2025_au.yaml |
| Kia EV6 | 4 | $72,660–$99,660 | kia_ev6_australia.yaml |
| XPENG G6 | 2 | $54,800–$59,800 | xpeng_g6_2025_au.yaml |
| BMW iX1 | 2 | $77,900–$79,900 | bmw_ix1_australia.yaml |

配置文件规范见 `vehicle_specs_schema.yaml`，含标准配置名列表、feature_aliases 别名表、字段速查表。

### 2.4 后续可批量爬取数据源建议（2026-05-30 战略评审）

当前仅 3 个论坛（全 forum_post），存在 selection bias（#I/#J 售后洞察全来自论坛）。为强化分析目标，后续优先接入以下**公共渠道可批量爬取**的数据源：

| 优先级 | 数据源 | 强化的分析目标 | 备注 |
|---|---|---|---|
| P1 | Google Maps 经销商评论 | #I 购车渠道、#J 售后服务 | **唯一能修正论坛 selection bias 的公开源**；含星级 + 文本，天然带经销商/服务归属 |
| P2 | YouTube 车评视频评论 | #3 用户真实声音补充 | 评论区高情感密度；source_type=youtube_comment 已预留 |
| P3 | 澳洲汽车媒体评论区（CarExpert / Drive / WhichCar） | #4 竞品、#G 品牌认知、#H 竞品对比 | 专业语境，竞品对比讨论集中 |
| P4 | 品牌 App Store / Google Play 评论 | tech_software / OTA | 软件体验专属反馈 |
| P5 | 扩充 ProductReview + 解析 subRatings | #J 结构化自评分 | 当前仅 864 行、subRatings 表 0 行 |
| — | 品牌车主论坛 / FB Group | brand-own sentiment（决策 43/风险 16） | ⚠️ 注意 ToS / 合规 |

---

## 三、标签体系（V3，powertrain-agnostic）

### 3.1 设计原则

V3 核心设计原则：**同一群人讨论同一套需求，标签不区分动力类型**。ICE 特有配置（发动机/变速箱）通过 `sentiment_targets` 挂在通用标签下，不建独立标签。

- **统一标签池 × 双市场**：同一标签在不同市场的 AI prompt 中带不同 `market_context` 描述
- **配置级颗粒度**：AI 额外提取 `sentiment_targets`（指向具体配置名），通过 `feature_aliases` 标准化映射
- **向后兼容**：新增市场只需在标签定义中加 `markets` 条目和 `market_context`

### 3.2 标签列表（19 个）

| 分类 | 标签 | 适用市场 | 说明 |
|---|---|---|---|
| 价格价值 | price_value | au/th | 含 TCO、残值、保险成本 |
| 价格价值 | fbt_lease | au | FBT 豁免/novated lease |
| 产品体验 | range_charging | au/th | **[EV专有]** 续航/电池/充电。ICE油耗见 fuel_efficiency |
| 产品体验 | driving_dynamics | au/th | **[V3新增]** 转向/过弯/油门/单踏板/变速箱 |
| 产品体验 | ride_comfort | au/th | 悬挂/NVH/座椅（不含操控，操控见 driving_dynamics） |
| 产品体验 | fuel_efficiency | au/th | **[V3新增]** ICE油耗 L/100km + EV能耗 Wh/km |
| 产品体验 | interior_build | au/th | 内饰材质/做工/外观设计 |
| 产品体验 | tech_software | au/th | 车机/OTA/ADAS/CarPlay/V2L/HUD |
| 产品体验 | practicality | au/th | 后备箱/拖拽/天窗/儿童座椅/7座/储物 |
| 可靠与安全 | reliability_safety | au/th | **[V3新增]** ANCAP/耐久性/电池衰减/发动机寿命 |
| 售后服务 | after_sales | au/th | 维修/保养/配件/保修/经销商网络 |
| 品牌市场 | brand_perception | au/th | 品牌信任/中国品牌接受度/Elon因素 |
| 品牌市场 | competition | au/th | 车型对比/cross-shopping |
| 购买决策 | buying_process | au/th | 下单/交车/试驾/贷款/保险/置换 |
| 购买决策 | purchase_motivation | au/th | 购买动机/满意度/推荐度 |
| 市场特有 | au_conditions | au | 澳洲路况/高温/长途旅行 |
| 市场特有 | au_policy | au | ADR/LCT/州补贴/NVES/进口关税 |
| 市场特有 | th_conditions | th | 泰国路况（数据待接入） |
| 市场特有 | th_policy | th | 泰国政策（数据待接入） |
| 其他 | delivery_tracking | au | 船期追踪/VIN/EDD（Whirlpool特有） |
| 其他 | off_topic | au/th | 水帖/无意义内容 |

定义文件：`tag_schema.json` (V3)。规则配置：`tag_rules.json` (V3，含 sentiment_patterns 60正+73负、signal_scoring 权重矩阵)。

每个标签包含属性：`sentiment`（positive/negative/neutral/mixed）、`weight`（primary/secondary）、`tag_source`（subratings/rule/ai/hybrid）、`topic_metadata` JSON（含 sentiment_targets、affected_features、severity、ai_confidence）。

### 3.3 情感模式（sentiment_patterns）

95 个正面关键词 + 105 个负面关键词（V3.1，Phase 0 扩充）。规则层在 AI 调用之前先赋情感。
- V1: 22+30 → V3: 60+73 → V3.1: 95+105
- V3.1 扩充方向：服务类（friendly staff/rude/upsell）、价格类（good value/price hike）、等待类（quick delivery/backorder）、保险金融类（low premium/high interest rate）
- 效果：rule 层 neutral 率从 61.4% 降至 58.5%（6,646 条 sentiment 变化）

### 3.4 信号分权重矩阵

| source_type | 默认权重 | 加分项 | 扣分项 |
|---|---|---|---|
| dealer_feedback | 0.85 | 含购买动机 +0.15; 多车型提及 +0.10 | 过短 -0.20; 纯链接 -0.30 |
| forum_post | 0.65 | 同上 | 同上 |
| chat_message | 0.35 | 同上 | 同上 |
| youtube_comment | 0.25 | 同上 | 同上 |

> ⚠️ **实测（2026-05-29）**：当前 DB 中 `source_type` **100% 为 forum_post**（98,036 条全部）。dealer_feedback / chat_message / youtube_comment 三档权重为**架构预留的空配置**，泰国数据接入后才会生效。因此 #J 售后/#I 购车洞察当前全部来自论坛，存在 selection bias（论坛放大负面），无 dealer 正样本锚点。

| 值 | 含义 | 权重 |
|---|---|---|
| safety | 安全隐患（刹车、灯光、ADAS 安全） | 1.0 |
| usability | 使用障碍（缺关键配置、功能不好用） | 0.7 |
| cosmetic | 观感/审美（设计偏好、材质喜好） | 0.4 |

---

## 四、数据库方案（V2 Schema）

### 4.1 设计理由

V1 的 `posts` 表字段为论坛帖子量身定制（thread_title、floor、shortLink），无法承载经销商反馈、群聊、视频评论等异质数据源。V2 采用 **Core + Extension JSON + 关联桥接** 三层架构：

- **Core 层** (`content_units`)：所有数据源的公共字段。每个数据源特有的字段打包进 `source_metadata` JSON 列。新数据源接入不改变表结构。
- **Extension 层**：`vehicle_specs`、`vehicle_variants`、`vehicle_prices`、`feature_aliases` 等车型配置表，独立于用户内容。
- **Bridge 层**：`feature_discussion_summary` 把用户讨论和车型配置两路数据通过标准化配置名关联起来，是竞品对战台的"灵魂查询"。

### 4.2 表结构（历史快照 + 当前更新）

> 该表最初记录 V2.1/V2.2 阶段数据库快照；Phase 2 已在 2026-06-01 将 `feature_aliases` 扩至 284 行、`feature_discussion_summary` 填充至 335 行，并新增 `need_statements.canonical_feature`。当前精确状态以 `docs/data-sources.md` 和 `docs/architecture.md` 为准。

| # | 表名 | 当前行数 | 说明 |
|---|---|---|---|
| 1 | `content_units` | 98,036 | 核心内容表，含 quality_flag 列（normal/deleted/too_short） |
| 2 | `content_topics` | 245,931 | 话题标签（19标签），含 topic_metadata JSON |
| 3 | `content_mentions` | 49,034 | 车型提及，含 mention_metadata JSON（win/loss 归因） |
| 4 | `purchase_meta` | 402 | ProductReview 购买元数据（价格/版本/新旧） |
| 5 | `vehicle_specs` | 8 | 车型元数据（从 Configdata YAML 导入） |
| 6 | `vehicle_variants` | 28 | 版本配置详情（features_standard/optional/notable_missing） |
| 7 | `vehicle_prices` | 0 | 价格历史，追加不覆盖（待 C-9 录入） |
| 8 | `feature_aliases` | 284（原 V2.2: 63） | 配置名标准化映射，含 Phase 2 体验/成本/服务别名 |
| 9 | `feature_discussion_summary` | 335（原 V2.2: 0） | 配置×讨论量关联缓存，Phase 2 已填充 |
| 10 | `need_statements` | 24,667 | VOC 需求提取（C-6 全量入库，100% 分配到 cluster；Phase 2 追加 `canonical_feature`） |
| 11 | `topic_clusters` | 33 | LLM 聚类业务主题（V2.1, AU-only, sentiment_json 4 维含 mixed） |
| 12 | `content_fts` | **98,036** | FTS5 全文索引（porter tokenizer + 3 同步触发器）。⚠️ 实为全量，**含 2,979 低质量行未排除**（全量 rebuild 绕过了带 quality_flag 守卫的 INSERT 触发器）→ C-7 搜索须 JOIN quality_flag='normal' |
| 13 | `query_cache` + `stats_snapshot` | 0 | 查询缓存层 |

### 4.3 关键设计选择与理由

| 决策 | 选择 | 理由 |
|---|---|---|
| 单文件 vs 分库 | 单文件 SQLite，market 列区分 | 数据量 <100MB，无需分库；跨市场查询简单；无运维成本 |
| 预计算 vs 实时缓存 | query_cache (TTL 1h) | 多维度预计算会爆炸（6 维 × 2 市场 = 10 万+ 行）；SQLite 实时聚合毫秒级 |
| JSON 扩展 vs 独立列 | source_metadata JSON | 新数据源不改变表结构；字段渐进式规范化（频繁查询的再提为列） |
| 泰语分词 | AI 预分词 + content_tokenized 列 | 不需要重编译 SQLite+ICU，英文留 NULL |
| 价格历史 | vehicle_prices 追加不覆盖 | 支持按帖子日期匹配当时有效价格（如 Tesla 调价 3 次/年） |
| 去重键 | UNIQUE(source_type, source_id) | 跨数据源唯一标识，替代旧 file_name+floor |
| FTS 同步 | 触发器 (INSERT/DELETE/UPDATE) | 保证内容表与索引始终一致 |
| 聚合表删除 | 废弃 agg_brand_topic_sentiment | 见"预计算 vs 实时缓存"理由 |

### 4.4 完整 DDL

见 `schema_v2.sql`。

### 4.5 配置名标准化机制（feature_aliases）

```
用户写 "head-up display" → AI 提取 sentiment_targets → feature_aliases 映射 → 标准化为 "hud"
```

预置 63 条别名，覆盖 hud、ventilated_seats、surround_view_camera、power_sunshade、panoramic_roof、adaptive_suspension、matrix_headlights、premium_audio、wireless_apple_carplay、wireless_android_auto、heat_pump、powered_tailgate、tow_bar、acoustic_glass 共 14 个核心配置的中英文别名。

---

## 五、Web 原型方案（prototype-v5）

### 5.1 设计选择与理由

| 决策 | 选择 | 理由 |
|---|---|---|
| 设计方向 | Luxury Automotive Editorial | 区别于通用 SaaS 仪表盘；衬线正文+暖纸底色 = 高端出版品质感，符合豪华品牌内部工具的定位 |
| 品牌色 | Anthropic 官方色：ink #141413, paper #faf9f5, clay #d97757, sky #6a9bcc, moss #788c5d | 用户通过 `brand-guidelines` skill 指定；暖色调减少数据分析工具的"冰冷感" |
| 字体 | Poppins（标题/数据）+ Lora（正文/引用），Google Fonts CDN | `frontend-design` skill 要求避免 Inter/Arial 等通用字体；衬线正文在数据看板中极少见，形成记忆点 |
| 框架 | 原生 JS，单文件 HTML | 无构建工具依赖，浏览器直接打开 `file:///` 即可用 |
| 图表库 | Plotly.js 2.35 CDN | 交互式图表 + plotly_click 事件支持抽屉下钻 |
| 市场支持 | Topbar 市场切换器（au/th）+ EN/中文语言切换 | 用户无跨市场对比需求，独立切换即可 |
| 交互模式 | 页面导航 + 侧边抽屉下钻 + 图表点击 | 减少页面跳转，保持分析上下文连续性 |
| 颜色编码 | 橙色左线=机会窗口 / 绿色左线=入场门槛 / 灰色左线=差异化 | 细线替代整行背景色，不与 hl-flash 高亮动画混淆 |

### 5.2 页面结构（5 页 + 5 种抽屉）

| # | 页面 | 回答的核心问题 | 关键内容 |
|---|---|---|---|
| 1 | **首页总览** | 有什么需要关注的？ | 4 KPI 卡片（全部可点击打开抽屉）+ 话题×情感热力图 + 品牌×话题竞争矩阵 + 痛点 Top 10 + 月度趋势 |
| 2 | **竞品对战台** | 在 $X 价位，我们和竞品打什么仗？ | 价位段/品牌多选 + 配置对标表（颜色编码 + 图例）+ 价格-配置散点图 + 机会窗口列表 |
| 3 | **市场特化视角** | 澳洲/泰国用户有哪些独有需求？ | 4 个驾驶条件卡片 + 关联配置排行 + 典型 Quote + 产品建议 insight box |
| 4 | **Quote Bank** | 用户怎么说的？证据在哪？ | 话题/品牌/情感/来源多选筛选 + Quote 卡片流 + 报告工作区（四段论框架 + 导出 Markdown） |
| 5 | **抽屉**（品牌/话题/配置/市场概览/车型列表） | 某个实体的细节？ | 不同类型抽屉展示差异化内容，用户讨论为主体，配置表折叠为附属 |

### 5.3 交互规则

- **热力图点击**：话题热力图 → 打开话题抽屉；品牌矩阵 → 优先匹配品牌，fallback 匹配话题
- **痛点点击**：首页痛点排名 → 跳转竞品对战台 + 自动高亮对应配置行（hl-flash 脉冲动画 4 次，3 秒消失）
- **配置行点击**：对战台配置名 → 打开配置抽屉（pain score + 各品牌配置状态 + 相关 Quote）
- **KPI 点击**：4 个 KPI 分别打开市场概览/配置详情/话题详情/车型列表抽屉
- **Quote 收藏**：Quote Bank 中点击 ⭐ → 加入报告工作区 → 自动填入"用户说"文本框
- **报告导出**：报告工作区 → 导出 Markdown（含四段论框架）
- **品牌抽屉结构**：KPI → 主要痛点 Insight Box → 用户讨论精华（所有 Quote，为主体）→ 话题分布标签云 → 版本配置对比表（`<details>` 折叠默认收起）

### 5.4 图表防误操作设置

- `xaxis.fixedrange: true` / `yaxis.fixedrange: true` — 坐标轴固定
- `scrollZoom: false` / `doubleClick: false` — 禁用滚轮缩放和双击重置
- `.draglayer { pointer-events: none }` — 让 Plotly 拖拽层透明，彻底禁用框选/缩放/平移
- 全部 10 个 Plotly cursor class 强制覆盖为 `cursor: default`
- `displayModeBar: false` — 隐藏工具栏
- **Plotly 2.35 SVG artifacts 防护**（2026-05-29 修复）：
  - CSS: `.plot-container.plotly > svg ~ svg { display: none }` — 隐藏主 SVG 后的多余兄弟 SVG
  - Layout: `autosize: false` + Config: `responsive: false` — 禁止自动调整大小触发重绘
  - 容器: `overflow: hidden` + `background: #fff` — 裁剪溢出 + 背景与图表纸面色一致
  - JS: safePlot 完成后遍历 `.plot-container` 内 SVG，隐藏 index > 0 的元素
  - 根因：Plotly 2.35.2 在 `.plot-container` 内创建多个 SVG，配合 `paper_bgcolor:rgba(0,0,0,0)` 透明背景导致图表下方出现与页面底色相同的闪烁横条

### 5.5 双语支持

- `I18N` 翻译字典：中英文各 60+ 个 UI key
- `FEATURE_NAMES_ZH`：38 项配置中文名
- `TAG_LABELS_ZH`：18 项话题中文名
- `sentsZH`：4 项情感中文标签
- 图表内文字（坐标轴标签、热力图行列名、hover 提示、图例）全部跟随语言切换
- `tagLabel(tag)` / `featName(feat)` 辅助函数在渲染时动态取当前语言

### 5.6 每个图表辅助说明

6 个图表/数据区域旁有 `?` 圆形按钮，hover 显示 tooltip，分两段：
- **How to read** — 图表怎么看
- **Rationale** — 为什么设计这个图表、解决什么业务问题

### 5.7 V2.1 → V6 重构方向（2026-05-27 确认）

prototype-v5 基于 19 个 tag 构建，所有图表和筛选器以 tag 为显示单位。V2.1 引入 `topic_clusters` 后，**前端显示主单位从 tag 切换为 cluster**：

| 页面 | 当前 (v5, tag-centric) | 目标 (v6, cluster-centric) |
|---|---|---|
| 首页热力图 | Tag × Sentiment (16 行) | Cluster × Sentiment (Top N, 动态) |
| 首页痛点 | 硬编码 feature pain score | need_statements 聚合的 cluster pain ranking |
| Brand × Topic 矩阵 | Brand × 10 tags | Brand × top clusters（接受 24% 稀疏性） |
| 竞品对战台 | 配置对标表 | 保持 + 叠加 need 热度标注 |
| Quote Bank 筛选器 | 按 tag 过滤 | 按 cluster 过滤为主，tag 为辅助 |
| Topic 抽屉 | Tag 详情 | Cluster 详情（含 satisfaction 辅助维度） |

**关键设计决策**：
- Cluster 情感从 `content_topics` 聚合（帖子态度），不从 `need_statements.satisfaction`
- Tag 保留为二级筛选维度（保证系统化全覆盖）
- 前端动态读取 cluster 列表，不硬编码（适配 C-6 重聚类后数量/名称变化）
- 7 个设计问题已 review，2 个随 C-5/C-6 消失，5 个已定处理方案（见 CLAUDE.md 决策 21-23 + 风险 7-9）

**prototype-v6 状态**（2026-05-27）：
- 文件：`web/static/prototype-v6.html`（1544 行 / 101KB）
- 5 页全部实现：Overview（cluster 热力图+痛点+brand矩阵+趋势）、Battlecard（配置表+need 热度覆盖）、Market Lens（条件→cluster 动态关联）、Quote Bank（cluster 主筛选+tag 辅助）、5 种抽屉
- AI 侧边栏：380px left sidebar，4 个 cluster-centric 示例 prompt，中英双语，`sendChat()` 当前为 mock（关键词路由），对接时替换为 `POST /api/chat`
- Mock 数据：AU 15 clusters + TH 10 clusters，每个含 sentiment/top_features/top_brands/trend/importance_avg
- 3 个历史 bug 已修复：safePlot deep merge、Plotly cursor CSS 全局覆盖、dragmode 从 layout 移除

### 5.8 V6 → V7 重构方案（2026-05-28 设计确认 → 同日实现完成）

**重构背景**：V6 系统 review 发现三类问题——分析目标覆盖不足（#I 购车渠道 / #J 售后服务无视图）、交互体验断裂（drawer→Quote Bank 手动跳转、搜索无高亮）、技术债（无数据抽象层、sync 渲染）。

**计划文件**：`C:\Users\ca_zh\.claude\plans\tender-munching-reef.md`（4 Phase + 验证清单，已全部执行完毕。2128 行 / 150KB，JS 语法验证通过）

| Phase | 内容 | 关键决策 |
|-------|------|---------|
| **1 基础架构** | DataAdapter 层（Repository Pattern）+ 所有 render 改 async + Topbar 布局调整 + 三态组件（loading/error/empty）+ 竞态保护 | UI 不直接访问数据源，C-7 对接时只替换 adapter 实现 |
| **2 布局改造** | AI 侧边栏可折叠（48px 图标栏 ↔ 380px）+ Market Lens → Market Insights（新增购车渠道+售后服务子区域） | 购车/售后合并入 Market Lens 而非新建页面 |
| **3 功能增强** | Overview: Tag 全景条; Brand drawer: BRAND_PROFILES 品牌自有情感 Top5+5; Feature drawer: 竞品速查; Cluster drawer: satisfaction bar; Quote Bank: 路径连贯+搜索高亮+筛选计数+Clear All; Report: 导出预览 | Brand 用 ProductReview+Whirlpool 数据（按车型分区=车主假设） |
| **4 国际化+数据** | i18n 全量补全（tooltip/硬编码/Report）+ 45 条 quote + satisfaction 字段 | Help tooltip 双语化 |

**V7 关键设计选择**：

| 决策 | 选择 | 理由 | 替代方案 |
|------|------|------|---------|
| 数据抽象层 | DataAdapter（Repository Pattern）| C-7 对接时只改 adapter 内部 ~50 行，UI 不动 | 直接读 MOCK（C-7 需改 ~200 行分散在 render 函数中）|
| AI 侧边栏 | 48px 图标栏 ↔ 380px 完整侧边栏 | 1366px 屏幕上最大化主内容区 | 底部抽屉式（遮挡内容）/ 右抽屉式（与现有 drawer 冲突）|
| Market Lens 扩展 | 新增"购车与服务"子区域 | 覆盖分析目标 #I/#J，Market Lens 定位为"市场特有洞察" | 新建第 5 页 Service & Channel（原型膨胀）|
| Overview 辅助视图 | Tag 全景条（19 tag 水平条形图） | 恢复 fbt_lease/buying_process 等低量高信号标签可见性 | Tag 分布环形图（占空间大）/ 不需要 |
| Brand Drawer | BRAND_PROFILES 品牌自有情感（PR+WP 数据） | 每个品牌页内容不同（Tesla 侧重充电/软件、BMW 侧重驾驶/品牌）| cluster 关联情感（所有品牌内容相同）/ 品牌相对偏差（数据不足）|
| 分析路径连贯 | `navigate('quotebank', filters)` 携带筛选参数 | 从 drawer 跳转 Quote Bank 自动设置筛选器，不丢失上下文 | 无（当前手动重选） |
| 搜索高亮 | `<mark>` 标签包裹匹配关键词 | 用户知道为什么搜出这条 quote | 无 |
| 导出预览 | Export 前弹出 modal 预览 Markdown | 防止导出空内容 | 无 |

**产出**：`prototype-v7.html`（2,128 行 / 150KB），保留 v6 作为参考。C-7 对接时替换 DataAdapter 内部实现即可（~50 行改动）。

**分析目标覆盖度提升**：

| 分析目标 | V6 覆盖 | V7 覆盖 | 变化 |
|---------|---------|---------|------|
| #1 产品优缺点 | ✅ | ✅ | 不变 |
| #2 用户用车习惯 | ✅ | ✅ | Market Lens 条件卡片保持 |
| #3 购车偏好 | ⚠️ 需手动搜索 | ⚠️ | 不变（待 C-8 数据增强）|
| #4 品牌印象 | ✅ | ✅+ | Brand drawer 增加品牌自有优缺点 |
| #B 配置删减敏感度 | ❌ L3 冻结 | ❌ L3 冻结 | 不变 |
| #E 价格-功能置换 | ⚠️ 散点图 | ⚠️ | 不变（待 C-9 价格数据）|
| #G 品牌人设 | ⚠️ 矩阵 | ⚠️+ | Brand profiles 间接补充 |
| #H 竞品功能缺口 | ✅ | ✅ | Feature drawer 增强 |
| #I 购车渠道 | ❌ 无 | ✅ | Market Insights 新增购车区域 |
| #J 售后服务 | ⚠️ 一行 | ✅ | Market Insights 新增售后区域 |

### 5.9 C-6.5 契约对账层（2026-05-29，prototype-v7 数据真实化）

V7 原 mock 按"理想数据"造，与真实 DB 不同构。C-6.5 在不改 UI 结构的前提下，把数据层对齐真实 DB：

| 改动 | 内容 |
|---|---|
| Cluster mock | 18 个虚构 → DB 真实 33 个（id 27-59 + slug + 真实 sentiment/satisfaction/importance/top_brands/description） |
| 稳定键 | 引入 `topic_clusters.slug`（V2.2）。前端 `CONDITION_CLUSTER/SERVICE_CONDITIONS` 改用 `slugs` + `clustersBySlugs()` 解析，不再硬编码数字 id（决策 49，规则 W11） |
| 服务端映射 | `market_lens_config.json`（按 slug）为单一来源，C-7 由 `/api/v2/market-lens` 返回 |
| 数据诚信 | 6 类无真实数据的视图加 `.mock-badge`（示例/预设/主题级）+ TH 全局横幅（规则 W12） |
| 工作流修复 | source→platform 筛选；切市场不丢收藏；Brand 喜欢栏 neg_pct 语义；Battlecard 表格行改真实车型 has/miss 驱动（top_features 已降级为空）；QUOTES au cluster_ids 重映射 27-59 |
| 契约文档 | `web/CONTRACT_RECONCILIATION.md`：9 DataAdapter 方法逐字段处置，C-7 写 Pydantic 对照 |

C-7 对接策略不变（替换 DataAdapter 内部），但 mock 已与真实 DB 同构 → render 零改动。

---

## 六、打标流水线

### 6.1 处理流程

```
Originaldata/52 JSON
  → tag_posts.py
    → 规则层: 关键词匹配 → content_topics (tag + sentiment)
    → 情感层: sentiment_patterns → 覆盖 AI 情感赋值
    → AI 层: DeepSeek V4 → content_topics (补充标签) + content_mentions (车型识别) + intent + signal_score
    → 写入层: content_units + content_topics + content_mentions + content_fts
  → TaggedData/*.json (含 tags 字段)
  → index.db (SQLite V2 schema)
```

### 6.2 B1/B2 阶段划分

| 阶段 | 状态 | 内容 |
|---|---|---|
| **B1（最小适配）** | ✅ 完成 | 表结构映射（posts→content_units 等），不动 AI prompt。sample 验证通过（3 文件跨 3 平台 → 19K content_units） |
| **B2（AI 增强）** | 待执行 | sentiment_targets 提取 + feature_aliases 标准化 + 用户画像推断 + win/loss 归因 + VOC 需求提取 (extracted_needs) + emergent_topics 检测 |

### 6.3 B2 子阶段

| 子阶段 | 改动 | 依赖 |
|---|---|---|
| B2.1 | AI prompt 加 sentiment_targets 提取任务 | B1 数据流验证通过 |
| B2.2 | sentiment_targets 用 feature_aliases 做标准化映射 | B2.1 |
| B2.3 | AI prompt 加用户画像推断 | B2.1 |
| B2.4 | AI prompt 加 win/loss 归因 | B2.1 |
| B2.5 | AI prompt 加 emergent_topics 检测 | B2.1 |
| B2.6 | AI prompt 加 VOC 需求语句提取 | B2.1 |
| B2.7 | voc_benchmark.py 跑质量验证 → F1≥0.80 则建 need_statements 表 | B2.6 |
| B2.8 | intent 枚举迁移（旧 7 值 → 新 12 值含旅程阶段） | B1 |
| B2.9 | signal_score 按 source_type 权重矩阵调整 | B1 |

### 6.4 B2 优化策略

B2 改 AI prompt 后不需要完整 `--force-all`（10h+）。计划加 `--b2-upgrade` 参数：只清空 AI 来源的标签和 JSON 扩展字段（topic_metadata、source_metadata、mention_metadata），保留规则层结果，重新调用 AI 更新。大幅缩短迭代周期。

---

## 七、已完成工作

### 7.1 V1 时代（2026-05-23 会话前）

- [x] 15→16 标签体系定义
- [x] au_conditions 关键词从 33 收紧为 13 个澳洲独有特征词
- [x] sentiment_patterns 情感规则层（22 正 + 30 负）
- [x] 12 个非标准标签 + 20 个 intent 值清理
- [x] 日期标准化（85,026/85,212 → ISO 8601）
- [x] index.db FTS5 全文索引
- [x] web/ FastAPI + Plotly 单页应用（7 个 API 端点）
- [x] 11 个代码/架构修复
- [x] 10 个有效分析目标确认（精简掉 4 个数据支撑不足的）

### 7.2 V2 数据库升级（2026-05-23 会话）

- [x] 旧文件归档（`archive/`）
- [x] schema_v2.sql（11 张表，含触发器和索引）
- [x] source_metadata_schemas.json（4 种 source_type 的 JSON 字段约定）
- [x] tag_schema.json V2 版（18 标签 × 双市场，含 market_context/sub_topics/severity）
- [x] tag_rules.json V2 版（含 signal_scoring 权重矩阵）
- [x] vehicle_registry.json V2 版（53 车型 × 双市场，新增泰国车型）
- [x] feature_aliases 预置数据（63 条，含中英文别名）
- [x] load_configdata.py（Configdata YAML → vehicle_specs/vehicle_variants 导入脚本）
- [x] voc_benchmark.py（VOC 需求提取质量验证框架）
- [x] index.db V2 schema 建库 → 8 车型 / 28 版本入库验证通过
- [x] tag_posts.py B1 适配（表映射 + market/source_type/source_metadata，不动 AI prompt）
- [x] Sample 打标验证（3 文件跨 3 平台 → ~19K content_units 写入成功）
- [x] vehicle 表在重打标后不被删除（build_index_db 从 os.remove 改为 DROP 精确表 + IF NOT EXISTS）

### 7.3 Web 原型（2026-05-23/24 会话）

- [x] prototype-v5.html（Anthropic 品牌色 + 中英双语 + 完整交互）
  - [x] 5 页完整内容
  - [x] 5 种抽屉（品牌/话题/配置/市场概览/车型列表）
  - [x] 市场切换器（🇦🇺 澳洲 / 🇹🇭 泰国）
  - [x] 中/英文语言切换（I18N 字典 60+ key，38 项配置中文名，18 项话题中文名）
  - [x] 话题×情感热力图 + 品牌×话题竞争矩阵（plotly_click 下钻）
  - [x] 首页痛点 → 竞品对战台联动（hl-flash 脉冲高亮动画）
  - [x] 竞品对战台配置对标表（价位段/品牌选择器 + 颜色编码左线 + 图例 + 散点图 + 机会窗口列表）
  - [x] 市场特化视角（4 个驾驶条件 × 双市场，点击展开关联配置 + Quote + 建议）
  - [x] Quote Bank（话题/品牌/情感/来源筛选器 + 卡片流 + ⭐收藏 + 四段论报告工作区 + 导出 Markdown）
  - [x] 品牌抽屉以用户讨论为主体，配置表折叠为附属
  - [x] 首页 4 个 KPI 卡片全部可点击打开抽屉
  - [x] 6 个图表 ? 帮助按钮（How to read + Rationale tooltip）
  - [x] 所有图表防误操作（fixedrange + scrollZoom:false + draglayer pointer-events:none + cursor 覆盖）
  - [x] 解释性文字对比度修复（--stone-text: #6b6760）
  - [x] 话题详情抽屉增强（品牌情感排名 + 共现话题标签云 + 5 条 Quote）

### 7.4 VOC 质量评估 + V2.1 建表（2026-05-26 会话）

- [x] Gold 标注全部完成（90/90 条帖子，213 条 gold needs）
- [x] AI 提取覆盖全部 90 帖（215 条 needs，英文，0 错误）
- [x] 三种匹配方法对比：exact (0.26) → Jaccard (0.58) → normalized Jaccard (0.67) → LLM-as-Judge (0.75)
- [x] 发现 F1 瓶颈是人机粒度分歧（长帖中人和 AI 选取不同需求子集），非提取质量问题
- [x] 评估框架切换为 **主题覆盖**（business-theme coverage）：覆盖率 90%，相关率 87%
- [x] 3 个故障帖修复（1200 字符截断 + 控制字符清洗）
- [x] 11 轮 prompt 迭代，最终确认中文原始 prompt + 后翻译方案最优
- [x] `voc_benchmark.py --eval` 固化为主题覆盖评估（LLM-as-Judge）
- [x] V2.1 DDL：`need_statements` (215行) + `topic_clusters` (25行) 写入 schema_v2.sql + 建表入库
- [x] LLM 主题聚类验证通过（25 个业务主题，tech_software 正确拆分为独立子主题）
- [x] 全局规则建立：No Shortcut Decisions + Rigorous Evidence (`C:\Users\ca_zh\.claude\CLAUDE.md`)
- [x] 项目记忆文件全部更新至 2026-05-26 状态

### 7.5 C-5/C-6 全量打标与聚类（2026-05-27/28 会话）

- [x] C-5 全量重打标：52/52 文件，98,036 content_units（第 3 次前台运行，11.4h）
- [x] `populate_needs.py`: 24,680 extracted_needs → need_statements 入库
- [x] `cluster_needs.py`: LLM 聚类 29 clusters + 关键词匹配分配（后替换）
- [x] `cluster_stability_test.py`: 3 轮稳定性测试通过（30 条/类采样量足够）
- [x] `reassign_needs.py`: LLM 逐批重分配 24,680 needs → 关键词匹配噪音消除（50 API calls）
- [x] `split_cluster26.py`: #26（5,360 needs）拆分为 5 个 tech_software 子 cluster
- [x] `merge_27_55.py` + `fix_27_55.py`: #27+#55 合并，重拆为 ADAS(847) + Basic(834)
- [x] `fix_data_quality.py`: 日期全部 ISO 化、无效 intent/need_category 清零、Thai 标签删除
- [x] 最终: 33 topic_clusters, 24,680 needs 100% 分配（后 off_topic 清理 13 条 → 当前 need_statements=**24,667**）
- [x] index.db 169.6 MB, schema_version 2.1（C-6.5 后 → ~228 MB, schema_version **2.2**）

### 7.6 Phase 0 全面诊断与数据/前端修复（2026-05-28 会话）

**诊断阶段**：6 个 Agent 并行审查（方法论验证 / 数据库审计 / 标签质量 / 图表业务价值 / API 对齐 / 前端可用性），共发现 57 项问题（9 致命 / 19 高 / 18 中 / 11 低）。

**8 项人工决策**（逐项讨论后确认）：
1. signal_score → 方案 B（重设计 [0,1] 公式 + boosts/penalties）
2. 低质量内容 → 方案 B（quality_flag 标记而非删除）
3. persona → 方案 B（降级，C-8 抽样验证）
4. sentiment_targets 13.8% → 方案 C（接受，AI 层实际 69.8%）
5. intent 80.8% → 方案 B（降级为实验性功能）
6. fuel_efficiency → 方案 B（保留独立标签）
7. L3 补全 → 方案 B（C-7 预留，C-9 专项）
8. sentiment_patterns → 方案 C 修正版（扩充至 95+105，不做 AI 情感传播）

**数据修复（12 项）**：
- [x] 创建 16 个缺失索引（DDL 定义但 tag_posts.py 未创建）
- [x] 删除遗留表 agg_brand_topic_sentiment（7,431 行）
- [x] signal_score 重设计：[0,100] → [0,1]，avg=0.134, max=0.66
- [x] platform 修复：43,482 Unknown → Whirlpool
- [x] quality_flag 列：deleted 926 + too_short 2,053 + normal 95,057
- [x] 去重：content_topics 1 组 + content_mentions 111 组
- [x] FTS5 重建：porter tokenizer + 3 同步触发器 + 排除低质量内容
- [x] delivery_tracking 门控：删除 5,239 条非 Whirlpool 泄漏
- [x] sentiment_json 补 mixed 维度：33 cluster 全部更新
- [x] sentiment_patterns 扩充：60+73 → 95+105（rule 层 neutral 61.4%→58.5%）
- [x] cluster #55 need_count 修正：834 → 792
- [x] off_topic need_statements 清理：删除 13 条

**前端修复（3 项，prototype-v6.html）**：
- [x] 颜色对比度：5 CSS 变量 + 10 色值（WCAG AA ≥ 4.5:1）
- [x] 语义化 HTML：header/main/h1/h2/skip link/sr-only
- [x] 键盘可访问：nav a→button、tabindex、role=button/dialog、aria-modal/label

**index.db**: 169.6 MB → 217.5 MB（含新索引），schema_version 2.1

### 7.7 全面评审 + C-6.5「契约对账」gate（2026-05-29 会话）

**全面评审**（5 诊断 Agent + 2 探查 Agent + 主 Agent 实证）：审查分析目标/框架/DB/标签/前端/API 六维度，对标行业最佳实践。结论 **"有条件继续"**——架构与数据底座健康可进 C-7，但发现 3 条返工根因：① 契约错位（mock cluster id 1-18 vs 真实 27-59 等）② 假数据当真数据展示 ③ 文档与实库失真。

**关键实证发现**：cluster id 实为 27-59（非 1-18）；source_type 100% forum_post；market 100% au（TH 零数据）；content_fts 98,036 含 2,979 脏行未排除；quality_flag 无索引（聚合 3761ms）；competition 82% 假阳性；vehicle_prices/feature_discussion_summary 空。

**C-6.5 修复（7 项）**：
- [x] DB migration v2.2：备份 + `idx_cu_quality`（3761ms→611ms）+ `topic_clusters.slug`（33 稳定键）+ schema_version 2.2
- [x] `market_lens_config.json`：条件/服务→cluster 映射服务端化（按 slug，重聚类/新市场只改一处）
- [x] `web/CONTRACT_RECONCILIATION.md`：9 方法逐字段对账（SQL/降级/标记/推迟）+ 全局口径 + C-7 端点建议
- [x] prototype-v7：真实 33 cluster 重写 mock（id 27-59 + slug + 真实 sentiment/satisfaction/importance/top_brands）；真实 tag 情感/top brands/总量；CONDITION/SERVICE 改 slug 解析
- [x] 数据诚信：6 类假数据加"示例/预设/主题级"角标 + TH 全局"数据未接入"横幅
- [x] 工作流/语义修复：Quote source→platform 筛选；切市场不丢收藏；Brand"喜欢"栏 neg_pct 语义（升序+争议率+中性色）；Battlecard 表格行改真实车型 has/miss 驱动（feature pain 降主题级）；QUOTES au cluster_ids 重映射
- [x] 文档诚信：CLAUDE.md/PROJECT.md 修正 FTS/need_count/日期/dealer/db 大小

**验证**：JS 语法（node --check）通过；核心逻辑烟测通过（33 cluster、pain 排序、slug 解析、quote 重映射）；15 个映射 slug 全部可解析、前后端一致。交互式浏览器点击（W5）待人工确认。

### 7.8 战略评审（2026-05-30 会话）

**性质**：战略评审（非新代码）。以"类似项目的产品经理 + 软件架构师 + 前端设计师"视角评估现框架能否实现分析目标。

**结论**：现框架 L1 描述 ✅ + L2 解释 ✅ 已能交付目标 #1/#2/#4/#I/#J 的**定性**洞察，C-7 即可上线"监控+调查"模式。四段论第 4 段（L3 量化"建议配置"）保持冻结并**重定向**为"体验/成本/服务痛点优先级"（详见 §1.3、CLAUDE.md 决策 53-56）。

**C-7 可执行计划**：`C:\Users\ca_zh\.claude\plans\dreamy-squishing-ember.md` —— 10 个 `/api/v2/*` 端点 1:1 对应 DataAdapter + Pydantic response_model + 契约测试（`web/test_contract.py`）+ 五条全局口径（quality_flag='normal' / FTS JOIN / 日期半开区间 / slug 对外 / source_platform）。第一步重写 `web/app.py`（删 /api/browse/*），复用 `web/database.py` 的 `query_db`。

**补充数据源建议**：见 §2.4（P1 Google Maps 经销商评论为修正论坛 selection bias 的关键源）。

### 7.9 C-7 Web API 重写 + 前端对接（2026-05-30 会话）

**性质**：核心工程阶段。重写 app.py（V1→V2.0）+ DataAdapter 对接真实 API。

**计划依据**：`dreamy-squishing-ember.md`（10 端点规范）+ `CONTRACT_RECONCILIATION.md`（9 方法逐字段对账）。

**产出**：

| 文件 | 改动 |
|---|---|
| `web/app.py` | V2.0 重写：删 5 个 `/api/browse/*`，新建 **10 个 `/api/v2/*`** + Pydantic response_model（复用 database.query_db、ai_engine） |
| `web/test_contract.py` | 新建：55 项 pytest（200 + 模型校验 + DB 不变量 + FTS 计数一致性），全绿 |
| `web/static/prototype-v7.html` | DataAdapter 10 方法 mock→fetch + USE_MOCK 开关 + trend [{month,count}]→[number×6] 转换 + cluster_ids slug↔id 双向映射 |

**10 个端点实测**：

| # | 端点 | 关键数据 | 耗时 |
|---|------|----------|------|
| 1 | `GET /api/v2/overview?market=au` | 95,057 posts / 70 models / 3 platforms / 19 tags / 8 brands | 3.6s ⚠️ |
| 2 | `GET /api/v2/clusters?market=au` | 33 clusters（sentiment/satisfaction%/importance/trend/top_brands） | 1.1s |
| 3 | `GET /api/v2/clusters/{slug}` | 详情 + post_sentiment + top_needs(20) | <0.5s |
| 4 | `GET /api/v2/clusters/{slug}/quotes` | 分页（单 cluster 最多 2,428 条） | <0.5s |
| 5 | `GET /api/v2/quotes?cluster_slugs=&tag=&brand=&sentiment=&platform=&q=` | 24,667 条；FTS 'hud'=132；6 种筛选器 | <1s |
| 6 | `GET /api/v2/painpoints?market=au` | 33 cluster 级痛点（top: competitive pricing pain=1088） | 0.2s |
| 7 | `GET /api/v2/brands/{key}/profile` | is_preset=true（C-8 真实化） | instant |
| 8 | `GET /api/v2/vehicles?market=au` | 8 EV specs + 28 variants (has/miss) | <0.5s |
| 9 | `GET /api/v2/brand-cluster-matrix?market=au` | 2,269 cells（189 brands × 33 clusters） | ~0.5s |
| 10 | `GET /api/v2/market-lens?market=au` | 4 conditions + 2 services → slug 解析 | ~1s |

**五条全局口径（全部实现 + 测试覆盖）**：
1. `WHERE quality_flag='normal'`（95,057 / 排除 2,979 低质量）
2. FTS 搜索 `JOIN content_units ON rowid WHERE quality_flag='normal'`
3. 日期半开区间 `< 次月01`（禁 BETWEEN）
4. cluster 对外用 slug（数字 id 27-59 仅内部）
5. 平台筛选 `json_extract(source_metadata, '$.source_platform')`

**C-7 遗留缺口**（非阻塞，C-8 修复）：
- overview 端点未对 competition 标签按 `tag_source IN ('ai','hybrid')` 过滤（风险 19）
- brand profile API 返回通用 note 而非前端预设 BRAND_PROFILES 数据（风险 22，前端 fallback 有效）
- overview 端点 3.6s 偏慢，需 stats_snapshot 预聚合优化（风险 23）

**验证状态**：55 项 pytest 全绿；curl 10 端点逐字段验证通过；**浏览器 W5 交互验证 ✅ 通过**（2026-05-31/06-01，5 轮修复 16+ bug）。

### 7.10 C-7 浏览器 W5 验收 + Phase 2 L3 讨论启动（2026-06-01 会话）

**C-7 W5 验收**：经 5 轮迭代修复 16+ bug，用户确认全部通过。关键修复：趋势图 `margin.b` 50→70 解决 x 轴标签裁剪问题。C-7 正式关闭。

**Phase 2 L3 重定向解冻讨论**：
- 用户分享历史对话记录，确认三阶段执行框架（Phase 1=C-7 ✅ → Phase 2=L3 解冻 → Phase 3=数据可信度+价格）
- 数据摸底完成：affected_feature 7,802 distinct 值（lowered），94.2% 覆盖率，长尾极重（67.6% 仅出现 1 次），Top 20 全为体验/成本/服务类（验证 L3 重定向正确性）
- 发现原决策 #54"~70 值 curate"仅覆盖 27.8%（不足），需要两层架构
- 提出决策 P2-1（canonical mapping 覆盖策略）4 方案，推荐方案 D（两层架构：canonical + raw）；后续用户确认并在 §7.12 落地

### 7.11 C-7 前端遗漏修复（2026-06-01 会话）

**性质**：Bug 修复。C-7 只完成了 DataAdapter 内部实现和 API 重写，但**未审计前端渲染函数的调用链**——多处渲染函数直接读取静态 mock 变量（QUOTES/TAG_SENTIMENT_AU/VEHICLES_AU 等），DataAdapter 虽已就绪但从未被调用。

**API 修复（app.py）**：

| 改动 | 端点 | 说明 |
|---|---|---|
| 分页上限 100→5000 | `/api/v2/quotes` + `/api/v2/clusters/{slug}/quotes` | 前端一次拉取全量 24,667 条做客户端筛选 |
| sentiment 硬编码→真实聚合 | 同上 | 从 content_topics 按 negative>positive>mixed>neutral 优先级取值 |

**前端修复（prototype-v7.html）— 8 处**：

| # | 函数 | 修复 |
|---|---|---|
| 1 | `renderQuotes()` | 重写为 async，调用 `DataAdapter.getQuotes()` 取真实 24,667 条 |
| 2 | `toggleSave()` / `renderSavedQuotes()` | QUOTES 数组索引→quote ID 对象存储 |
| 3 | `renderQuoteBank()` | filter 下拉框改用 clusters/overview 聚合数据替代 QUOTES 计数 |
| 4 | `renderTagBar()` | `TAG_SENTIMENT_AU`→`DataAdapter.getOverview()` |
| 5 | `renderBattlecard()` 机会窗口 | `computePainPoints(clusters())`→`DataAdapter.getPainPoints()` |
| 6 | `renderMarketLens()` + `showServiceDetail`/`showConditionDetail` | 缓存真实 clusters 到 STATE；QUOTES→`loadDrawerQuotes()` 异步 |
| 7 | 4 种 Drawer quotes | Cluster/Brand/Feature/MarketLens → `loadDrawerQuotes()` 异步加载 |
| 8 | `vehicle_list` drawer | `vlist()`（静态 VEHICLES_AU）→`STATE._vehicles`（真实 API）

**架构改进**：
- `clusters()` helper 优先返回 `STATE._allClusters`（真实数据），MOCK 仅 fallback
- `renderHome` / `renderQuoteBank` / `renderMarketLens` 都缓存 clusters 到 STATE
- 新增 `loadDrawerQuotes()` 可复用异步加载函数
- `renderHome` 预加载 vehicles（供 vehicle_list drawer 使用）

**图表修复**：
- 趋势图图例从顶部 `y:1.12`（被容器 `overflow:hidden` 裁掉）移至底部 `y:-0.25` + bottom margin 85px
- Brand Matrix 点击：`.draglayer { pointer-events: none }` CSS 注释掉（Plotly 2.35 中阻断 click 事件）
- KPI 卡片 cluster/brand 增加 onclick 跳转（修复 `||` 运算符优先级导致的语法错误）

**已知遗留**：
- ⚠️ Brand Matrix 点击恢复 → 待用户验证
- ⚠️ `.draglayer` 去掉后误拖拽是否回归 → 待验证
- ⚠️ `vehicle_list` 在 Battlecard 页未访问前仍 fallback 到静态数据（首页已预加载，但不 await）

### 7.12 Phase 2 canonical + raw 落地（2026-06-01 会话）

**性质**：L3 重定向解冻。用户确认按 `docs/specs/phase2-l3-unfreeze.md` 推进，并指定方案 D：canonical + raw 两层架构。

**数据层结果**：

| 指标 | 结果 |
|---|---|
| canonical feature keys | 50 |
| aliases | 225 |
| mapped needs | 8,550 |
| affected_feature 覆盖率 | 36.8% |
| `feature_discussion_summary` | 335 rows |
| schema_version | 2.3 |
| DB 备份 | `archive/index.db.before_phase2_feature_map_20260601_183635` |

**代码与 API**：
- 新增 `config/feature_canonical_map.json` 和 `scripts/build_feature_map.py`。
- `need_statements` 增加 nullable `canonical_feature`；`feature_aliases` 增加 `category`；`feature_discussion_summary` 重建为 cluster-feature pain cache。
- `/api/v2/painpoints` 返回 `granularity: "cluster+feature"`，cluster 列表、cluster 详情和 painpoints 均增加 `features`。
- `prototype-v7.html` 在 Overview、Battlecard、Cluster Drawer 展示 feature-level pain。

**验证**：
- `python scripts/build_feature_map.py --dry-run` 通过。
- `python scripts/build_feature_map.py --apply` 通过。
- `python -m pytest -q web/test_contract.py`：59 passed，2 个 FastAPI deprecation warnings。
- `python scripts/validate_tags.py` 通过。
- `python -m py_compile scripts/build_feature_map.py web/app.py` 通过。
- 未启动浏览器/dev server 做视觉验收。

---

## 八、待完成工作

### 8.1 高优先级（近期）

| # | 任务 | 阶段 | 说明 |
|---|---|---|---|
| 1 | ~~改进 AI prompt：增加 comparison_outcome/win_reason 提取~~ | C | ✅ 完成 (2026-05-26): prompt_hash=bb7f50ce, 1200字符截断, 控制字符清洗 |
| 2 | ~~修复 signal_score 异常值~~ | C | ✅ 完成 (2026-05-26): 代码 clamp [0,100] + DB 修复 508负值+90超限 |
| 3 | ~~**全量重打标**~~ | C | ✅ 完成 (2026-05-28): 52/52文件, 98,036 units, 164.6MB → 169.6MB |
| 4 | ~~全量需求聚类 → topic_clusters 更新~~ | C | ✅ 完成 (2026-05-28): 33 clusters, 24,680 needs 100% 分配 |
| 5 | ~~**prototype-v6 页面重设计**~~ | C | ✅ 完成 (2026-05-27): cluster-centric 5页+AI侧边栏, 1544行 |
| 5.1 | ~~**Phase 0 数据+前端修复**~~ | Phase 0 | ✅ 完成 (2026-05-28): 12 项数据修复 + 3 项前端可访问性修复 |
| 6 | ~~**prototype-v7 前端重构**~~ | V7 | ✅ 完成 (2026-05-28)：2128 行 / 150KB，4 Phase 全部实现。DataAdapter 9 async 方法 + 竞态保护 + 折叠侧边栏 + Market Insights + Brand Profiles(5×10) + Tag 全景条 + Feature 竞品速查 + Cluster satisfaction bar + Quote Bank(45条+搜索高亮+筛选计数+Clear+跨页filters) + Report 预览 Modal + HELP_TOOLTIPS 双语 + signal_score [0,1] |
| 6.5 | ~~**全面评审 + 契约对账 gate**~~ | C-6.5 | ✅ 完成 (2026-05-29)：评审结论"有条件继续"。DB→V2.2(slug+索引)、market_lens_config.json、CONTRACT_RECONCILIATION.md、prototype-v7 真实 33 cluster 重写 + slug 解析 + 假数据角标 + TH 横幅 + 多项工作流修复 |
| 7 | ~~**web/ API 适配 → app.py 重写**~~ | C-7 | ✅ 完成 (2026-05-30)：V2.0 重写，删 5 个 browse/*，新建 10 个 /api/v2/* + Pydantic response_model。五条全局口径（quality_flag/FTS JOIN/半开区间/slug/source_platform）。真实数据：overview 95,057 posts / 70 models / 19 tags / 33 clusters；brand-cluster matrix 2,269 cells；FTS search + market-lens slug 解析 |
| 8 | ~~prototype-v7 mock → 真实 API 对接~~ | C-7 | ✅ 完成 (2026-05-30)：DataAdapter 10 方法 mock→fetch + USE_MOCK 开关。trend [{month,count}]→[number×6] 转换；cluster_ids slug↔numeric id 双向映射；getQuotes 分页 size=5000。55 项契约测试全绿 |
| 8.1 | ~~C-7 浏览器 W5 验证~~ | C-7 | ✅ 完成 (2026-06-01)：5 轮修复 16+ bug，趋势图 margin.b 修复后用户确认全部通过 |
| 8.2 | ~~**C-7 前端遗漏修复**~~ | C-7 | ✅ 完成 (2026-06-01)：8 处渲染函数仍读静态 mock→改为 DataAdapter 异步调用（Quote Bank/TagBar/Battlecard/MarketLens/4 Drawers）。API 分页 100→5000 + sentiment 硬编码→真实聚合。KPI 点击修复 + 趋势图图例移至底部 + vehicle_list drawer 真实数据 |
| 9 | ~~**Phase 2 L3 重定向解冻**~~ | Phase 2 | ✅ 完成 (2026-06-01)：方案 D canonical + raw 已落地。50 canonical keys / 225 aliases / 8,550 mapped needs / 36.8% 覆盖 / 335 行 summary；painpoints API 返回 `cluster+feature` |

### 8.2 中优先级

| # | 任务 | 说明 |
|---|---|---|
| 10 | 填充 vehicle_prices + query_cache | Phase 3 专项：feature_discussion_summary 已由 Phase 2 填充；vehicle_prices 仍需手动/脚本维护，query_cache/stats_snapshot 后续优化 |
| 11 | --b2-upgrade 参数实现 | 只重跑 AI 层，保留规则层 |
| 12 | tag_posts.py 架构拆分 + calc_signal_score v2 同步 + UNIQUE 约束表重建 | C-8 阶段：validate / tag / index 三模块 + signal_score 新公式 + 去重约束 |
| 12.1 | intent prompt 增强 + sentiment_targets 服务环节优化 | C-8 阶段：解决 info_sharing 80.8% 坍缩 + buying_process/after_sales 的 targets 提取 |
| 12.2 | persona 50 条抽样验证 | C-8 backlog：验证 8.9% 有值 persona 的准确率 |
| 13 | 停用词过滤优化 | 词云/关键词提取 |
| 14 | 竞品对战台配置行 hover 显示讨论量 | prototype-v7 增强 |

### 8.3 低优先级（后续）

| # | 任务 | 说明 |
|---|---|---|
| 14 | 泰国数据入库脚本 | forum_post / dealer_feedback / chat_message / youtube_comment |
| 15 | 泰语 AI 分词 | 泰国数据到达后 |
| 16 | 价格历史录入 | vehicle_prices 手动/脚本维护 |
| 17 | config-gap 页数据驱动 | 从 feature_discussion_summary 实时读取 |

---

## 九、潜在风险

### 9.1 数据质量风险

| 风险 | 影响 | 缓解措施 |
|---|---|---|
| VOC 需求提取 F1 < 0.80 | need_statements 表不能建，L3 预测层缺数据 | voc_benchmark.py 先验证再建表；prompt 迭代优化 |
| AI 打标跨版本不一致 | 趋势分析不可靠（标签分布跳变） | B2 prompt 固化后用 sample 跑前后对比；记录每次打标的 prompt hash |
| 泰语分词失效 | 泰国市场搜索、关键词提取全部不可用 | AI 预分词方案已预留 content_tokenized 列 |
| 经销商反馈格式不统一 | 入库失败或字段映射错误 | source_metadata JSON schema 约定 + 入库脚本格式校验 |
| 论坛 selection bias | 分析结论不代表整体市场 | 多数据源交叉验证（dealer_feedback 高信号分 0.85 作为锚点） |
| intent 分类器坍缩（80.8% info_sharing） | 用户旅程阶段分析不可用 | C-8 阶段优化 prompt；C-7 前端 intent 筛选器标注"Beta" |
| affected_feature 自由文本长尾极重 | 全量 feature 结构化不可行 | Phase 2 已建 canonical + raw：头部 36.8% 可汇总，长尾保留搜索 |
| DDL (schema_v2.sql) 与实际 DB 系统性差异 | tag_posts.py 用简化 schema 建库 | Phase 0 已补索引/触发器；UNIQUE 约束推迟到 C-8 表重建 |
| tag_posts.py calc_signal_score 仍为旧版 [0,100] | 新打标帖子 signal_score 与已修复数据不一致 | C-8 同步更新为 v2 公式 |

### 9.2 技术风险

| 风险 | 影响 | 缓解措施 |
|---|---|---|
| --force-all 全量打标 10h+ | B2 调试迭代周期长 | --b2-upgrade 只重跑 AI 不重跑规则层 |
| Plotly heatmap 交互反复出问题 | 点击事件、光标样式来回修 | 已定位根因（draglayer pointer-events + dragmode 冲突），当前方案稳定 |
| SQLite 并发瓶颈 | Web 多用户同时查询可能慢 | 单用户场景暂不担心；后续可换 PostgreSQL |
| 多市场数据量增长 | query_cache 失效频繁 | 监控 hit_count，调整 TTL |

### 9.3 业务风险

| 风险 | 影响 | 缓解措施 |
|---|---|---|
| Configdata 数据过时 | 竞品对战表展示错误信息 | vehicle_prices 历史追踪 + source_document 溯源 + last_verified_date 字段 |
| 泰国市场竞品池与澳洲完全不同 | 标签、品牌注册表不适用 | vehicle_registry 已预置泰国车型（BYD/MG/Neta/Isuzu/Dolphin 等），tag_schema 已加 th_conditions/th_policy |
| 全量打标 10h+ 阻塞后续工作 | 无法快速验证 B2 效果 | B1 sample 模式（3 文件）可快速验证；B2 --b2-upgrade 增量更新 |

---

## 十、关键文件索引

### 配置文件（运行态）

| 文件 | 说明 |
|---|---|
| `tag_schema.json` | 19 标签定义（V3，powertrain-agnostic，含 EV+ICE 双语境） |
| `tag_rules.json` | 21 条关键词规则 + 情感模式 (95正+105负, V3.1) + signal_scoring 权重矩阵 |
| `vehicle_registry.json` | 54 车型注册表（V3，18 ICE + 36 EV/PHEV/Hybrid，双市场） |
| `vehicle_specs_schema.yaml` | 配置 YAML 格式规范 + 标准配置名 + feature_aliases 别名表 |
| `feature_canonical_map.json` | Phase 2 canonical feature 映射（50 keys + 225 aliases） |
| `source_metadata_schemas.json` | 4 种 source_type 的 JSON 字段约定文档 |

### 脚本

| 文件 | 说明 |
|---|---|
| `tag_posts.py` | 主打标脚本（V3 prompt + B2 扩展字段，含断点续传） |
| `load_configdata.py` | Configdata YAML → vehicle_specs/vehicle_variants 表导入 |
| `build_feature_map.py` | Phase 2 affected_feature → canonical_feature 映射与 feature_discussion_summary 构建 |
| `voc_benchmark.py` | VOC 需求提取质量验证（主题覆盖评估） |
| `validate_tags.py` | 标签枚举值校验（已适配 V2 content_topics） |
| `populate_needs.py` | C-6 工具：source_metadata.extracted_needs → need_statements |
| `cluster_needs.py` | C-6 工具：LLM 聚类 + 关键词匹配（已被 reassign_needs.py 替代） |
| `reassign_needs.py` | C-6 工具：LLM 逐批重分配 needs → clusters |
| `fix_data_quality.py` | 数据质量修复：日期/意图/分类标准化 |
| `fix_phase0_data.py` | Phase 0 数据修复：索引/删表/platform/quality_flag/去重/FTS5/delivery/sentiment_json 等 10 项 |
| `fix_signal_score.py` | signal_score v2 重设计：[0,1] 值域 + boosts/penalties + 全量重算（支持 --dry-run） |
| `fix_sentiment.py` | sentiment_patterns 扩充：95+105 关键词 + rule 层情感重算（支持 --dry-run） |

### 数据库

| 文件 | 说明 |
|---|---|
| `schema_v2.sql` | 完整 DDL（含 V2.3 Phase 2 feature canonical layer） |
| `index.db` | 运行数据库（V2.3 schema，98,036 units, ~228 MB，+topic_clusters.slug +idx_cu_quality +feature summary indexes） |
| `market_lens_config.json` | 条件/服务→cluster 映射（按稳定 slug，服务端单一来源，C-7 由 API 返回） |
| `migrate_v2.2_cluster_slug.py` | V2.1→V2.2 迁移（备份+索引+slug 列+版本号） |
| `web/CONTRACT_RECONCILIATION.md` | DataAdapter↔DB 契约对账表（C-6.5 产物，C-7 已按此写 Pydantic response_model） |

### Web

| 文件 | 说明 |
|---|---|
| `web/static/prototype-v7.html` | ✅ V7 原型（C-7 已对接真实 API）：DataAdapter 10 方法 fetch + USE_MOCK 开关 + 折叠侧边栏 + Market Insights + Brand Profiles + Tag 全景条 + 45 quotes + i18n |
| `web/static/prototype-v6.html` | 上一版原型：cluster-centric 5页+AI侧边栏+WCAG修复（1548 行） |
| `web/static/prototype-v5.html` | 上一版原型：tag-centric（~1,372 行 / 100KB） |
| `web/static/index.html` | V1 真实 API 版（569 行，已弃用） |
| `web/app.py` | FastAPI V2.0 入口（10 个 /api/v2/* 端点 + Pydantic，C-7 ✅） |
| `web/test_contract.py` | ✅ 契约测试（59 项 pytest，全绿） |
| `web/database.py` | 只读 SQLite 连接 + SQL 安全校验 |
| `web/ai_engine.py` | DeepSeek NL→SQL 翻译引擎 |
| `web/ai_prompt.md` | AI System Prompt（从代码中抽出，可独立编辑） |

### 方案文档

| 文件 | 说明 |
|---|---|
| `CLAUDE.md` | 项目基础信息 + Agent 协作规则 |
| `PROJECT.md` | **本文档**：项目需求与设计方案 |
| `MIGRATION_V2.md` | V1→V2 迁移步骤 |
| `C:\Users\ca_zh\.claude\plans\piped-snuggling-volcano.md` | B1/B2/C 阶段执行计划 |
| `C:\Users\ca_zh\.claude\plans\tender-munching-reef.md` | V7 前端重构计划（4 Phase + 验证清单，已执行完毕） |

### 归档（archive/）

| 文件 | 说明 |
|---|---|
| `tag_schema_v1.json` | V1 标签定义 |
| `tag_rules_v1.json` | V1 规则配置 |
| `vehicle_registry_v1.json` | V1 车型注册表 |
| `index.db.v1_backup` | V1 数据库备份 |

---

## 十一、Skill 体系

完整 Skill 体系（22 个 skill，四层架构：Reference / Task / Agent / Command）及使用指南见 `SKILL_SYSTEM.md`。

---

## 十二、术语对照

| 术语 | 英文 | 说明 |
|---|---|---|
| 内容单元 | content_unit | 所有数据源的最小分析单位（一条帖子/一条反馈/一条评论） |
| 痛点分数 | pain_score | 频次 × 负面率 × severity_weight，用于排序用户抱怨的优先级 |
| 机会窗口 | opportunity window | 竞品全系缺失 + 用户高频抱怨的配置，代表差异化竞争机会 |
| 入场门槛 | baseline | 所有竞品全系标配的配置，缺失即为竞争劣势 |
| 对战台 | battlecard | 在选定价位段对比各品牌版本配置 + 用户口碑的矩阵视图 |

---

## 十三、历史经验教训（2026-05-23/24 会话）

以下问题均在本次 V2 升级会话中实际发生，已转化为 CLAUDE.md 项目规则以避免重复。

### Agent 协作

| # | 问题 | 后果 | 根因 | 对应规则 |
|---|---|---|---|---|
| 1 | 后台 Agent 无 Bash 权限，无法执行打标命令 | 样本打标任务失败，需手动重跑 | 启动前未检查 Agent 工具权限 | AG1 |
| 2 | prototype-v4 Agent 运行 18 分钟后连接断开 | 914 行 HTML 文件未写入 | 单次任务过大，Agent 在写入前断连 | AG2 |
| 3 | tag_posts.py 适配 Agent 产出有 3 个 bug（build_index_db 删库、purchase_meta 列名错误、缺少 vehicle 表创建） | 需手动修复 3 处后才能跑通 | Agent 未理解改动对全局的影响 | AG3, AG4 |

### 数据库

| # | 问题 | 后果 | 根因 | 对应规则 |
|---|---|---|---|---|
| 4 | `build_index_db` 中 `os.remove(INDEX_DB)` 会清掉 vehicle_specs 等配置表 | 每次重打标后 Configdata 入库数据丢失 | V1 删库重建逻辑未适配 V2 多表结构 | DB1 |
| 5 | 首版 schema_v2.sql 遗漏了车型配置相关 4 张表 | 需后续补表 + 补导入脚本 | 设计时关注用户内容表，忽略了参考数据这路 | C2 |

### Web 前端交互

| # | 问题 | 后果 | 根因 | 对应规则 |
|---|---|---|---|---|
| 6 | Plotly heatmap 可拖拽缩放，用户误操作后无法恢复 | 操作困难 | Plotly 默认 dragmode: 'zoom' | W6 |
| 7 | 热力图 hover 时鼠标变成双向箭头 | 用户误以为可以调整格子大小 | Plotly 内置 drag cursor class | W6 |
| 8 | `dragmode: false` 在 layout 层导致 heatmap 的 plotly_click 失效 | Brand × Topic 矩阵点击无反应 | Plotly layout 层 dragmode:false 会禁用所有鼠标事件 | W6 |
| 9 | 问题 7 和 8 反复出现 4 次（修好→又坏→修好→又坏） | 反复调试浪费时间 | 每次只改 config 或 layout，没从 DOM 层根除 | W6 |
| 10 | 对战表 row-opp（红背景）/ row-base（绿背景）被用户误解为"高亮残留" | 反复报告"HUD/Heat Pump 常亮" | 静态颜色编码和交互高亮使用相似视觉语言 | W4 |
| 11 | 痛点排名点击后滚动到散点图区域而非配置表位置 | 用户看不到高亮的目标行 | scrollIntoView 作用在 overflow-x:auto 内部的表格行上 | W5 |
| 12 | 话题详情抽屉只有 KPI + Quote，中间无分析内容 | 用户反馈"太空间了" | 初始设计缺少中间层分析（品牌排名、共现话题） | — |

### 代码工程

| # | 问题 | 后果 | 根因 | 对应规则 |
|---|---|---|---|---|
| 13 | `replace_all` 全局替换 `FEATURE_NAMES[` → `featName(` 后遗留 `]` 括号 | `featName(hud]` 语法错误 | 批量替换不处理配对括号 | C4 |
| 14 | 中文全量本地化第一版只翻译 UI 标签，图表内文字仍为英文 | 切换中文后热力图、散点图轴标签未变 | 初期只做了 I18N UI key，忽略了图表渲染函数中的硬编码 | C5 |
| 15 | `tag_posts.py --force-all` 预估 10h+，无法快速迭代 | B2 AI prompt 调试将非常缓慢 | 52 个文件 × AI 调用的组合效应 | D4 |

### 项目管理

| # | 问题 | 后果 | 根因 | 对应规则 |
|---|---|---|---|---|
| 16 | V1/V2 配置文件同目录混放（tag_schema.json vs tag_schema_v2.json） | 无法快速判断哪个是当前版本 | 新增文件用 _v2 后缀，旧文件未归档 | P2, P4 |
| 17 | 根目录遗留 7 个一次性实验脚本（_batch_runner.py 等） | 目录混乱，不确定哪些可安全删除 | 用完未归档 | P4 |
| 四段论 | — | 用户说（Quote）→ 这意味着（分析）→ 竞品怎么做（对标表）→ 建议配置（R&D input） |

---

## 2026-06-04（会话）：C5 审计 → C6 审计 → C6.1 完成 → C-8B 方案 V2→V4

### C5/C5.1/C6/C6.1 审计与迭代

- C5 审计发现 2 个回归：Floor 53 `Subaru_XV`→`Subaru_Forester`（registry 缺口）、Floor 43 丢失 buying_process/reliability_safety targets
- C5.1 修复上述回归：`Subaru_XV` 入 registry、`model_pair_has_current_text_evidence()` 校验、通用 sales-staff/safety-feel target 恢复
- C5.1 换样本（seed=20260604）审计暴露：ProductReview Floor 25 长列表 20+ 观察→0 target（AI 零输出）、4 类 topic 路由错误、competition unclear 残留
- C6 修复：长列表 prompt+后处理补抽、路由迁移（dealer→after_sales、charging→range_charging、anticipation→brand_perception、stage→brand_perception）、competition 清理、false missing 收紧、`iX3 M Sport` alias 保护
- C6 双 seed 验证通过。审计发现 5 个残余 routing edge case
- C6.1 修复：`customer_service`→after_sales、`heated_seats`→interior_build、`boot opening alarm`→tech_software、`engine_noise` 补 ride_comfort、长列表去重
- C6.1 双 seed 指标：seed=20260604 — PR 91.9%, Reddit 70.0%, Volvo 86.7%；seed=20260605 — PR 72.9%, Reddit 86.4%, Volvo 91.7%
- 全部 C1-C6.1 均未写 `TaggedData` / `data/index.db`

### C-8B 历史重打方案编写与审核

- 初版 V2 方案：两阶段（`--force-all --skip-index` → `--update-index`）、Whirlpool 预检门控、8 项风险登记
- 用户审核指出 9 项硬伤：阶段过期（C6→C6.1）、dry-run 命令缺 `--dry-run`、`--skip-index` 不存在、quality_flag 缺失、行数混淆、need_statements 检查不足、Part 3 重复、C-8B≠C-8 范围混淆、命令语法不适配 Windows
- V2 修订版逐条修正全部 9 项
- 用户进一步建议 V3/V4：四段架构（P0 前置修复→P1 预检→P2 工作区重打→P3 影子库验证后切换），并补齐影子库刷新算法、FTS trigger、manifest、测试机制和聚合表刷新
- V4 核心原则：**先生成新 TaggedData 和影子 DB，验证通过后一次性切换；任何一步失败都不影响当前可用系统**
- V4 关键决策：
  - TaggedData 输出到 `TaggedData_c8b_work/`（不碰正式目录）
  - DB 通过复制当前 DB 后在影子库按 source_id 原地刷新，保留 need_statements 外键；source_id 集合必须完全一致，不允许自动 INSERT 新 content_units
  - quality_flag 复用 Phase 0 规则（固定 98,036/95,057/926/2,053）
  - FTS5 只索引 normal 内容（95,057 行），同步修正 `cu_ai/cu_ad/cu_au` trigger
  - need_statements 外键偏移零容忍，id→source_id 映射必须完全一致
  - `agg_brand_topic_sentiment` 随 C-8B `content_mentions × content_topics` 一并重建
  - `ANALYZER_DB_PATH` 支持 Web/契约测试/VOC benchmark 指向影子 DB
  - Whirlpool 预检指定 `whirlpool_ModelY.json`、`whirlpool_Zeekr_7X.json`
- 规格文档：`docs/specs/c8b-historical-retag.md`（V4，待用户审批 Part 1 + Part 3）
- 下一步：用户验收 C6.1 residual → 审批 C-8B V4 → 执行 P0-P3 → 用户验收后更新总览/历史并创建 git checkpoint。
