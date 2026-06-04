# C-8A V2 C5 Residual Quality Hotfix — 三段式规格文档

| 字段 | 值 |
|---|---|
| 状态 | 已按用户审批执行；C5 md-only dry-run 已完成；待用户看 `.md` 报告确认是否进入 C-8B 方案讨论 |
| 创建日期 | 2026-06-04 |
| 最近更新 | 2026-06-04 |
| 父规格 | `docs/specs/c8a-v2-target-taxonomy-topic-boundary.md` |
| 触发原因 | C4 最终 HTML 人工 review 发现 residual target、mention、topic 和规则泄漏问题 |
| 最新输入报告 | `reports/c8a_v2_validation_samples_20260604_114234.html` |
| 本规格目标 | 在进入 C-8B 历史重打前，做一轮小范围、可泛化的 C5 质量修正 |

审批说明：

- 本文档只是 C5 小修规格，不批准 C-8B 历史重打。
- 用户确认 Part 1 + Part 3 前，不修改 `scripts/tag_posts.py`、`config/tag_rules.json` 或 `config/vehicle_registry.json`。
- 若用户批准执行 C5，修改 `scripts/tag_posts.py` 前必须再次备份 `data/index.db`。
- C5 仍只做 dry-run 和 HTML 验收报告，不写 `TaggedData` 或 `data/index.db`。

---

## Part 1: 业务层

### 1.1 当前卡点是什么

C4 已把三份随机样本的 raw target 覆盖拉回 65% 以上，并修复了 Reddit Floor 45 的 `BYD Seal vs Jaecoo` 对比对象问题。但最新人工 review 说明，直接进入 C-8B 仍有风险。

残余问题分四类：

| 类型 | 代表样本 | 业务影响 |
|---|---|---|
| 明确对象漏抽 | ProductReview Floor 53 `reversing camera quality` | 用户明确抱怨的配置项没有进入结构化分析 |
| 车型/品牌 mention 幻觉或错配 | Volvo Floor 147 `Mercedes_GLE` 幻觉；Volvo Floor 80 `ES90` 被识别成 `EX90` | 竞品和车型提及统计会被污染 |
| 有内容但零 topic | Volvo Floor 90 `EX40` 更新到 `SPA3 platform` | 产品规划/车型平台讨论被漏掉 |
| 规则层宽泛误标 | delivery_tracking 泄漏；政治帖进 `reliability_safety`；ABRP 工具推荐进 `purchase_motivation` | 历史重打会继续制造垃圾 topic |

另有一类轻微问题：`driving_dynamics` 会在已有具体 target 时继续补 `performance_enjoyment`，造成重复 target 和覆盖率虚高。

### 1.2 C5 要解决到什么程度

C5 不追求把所有边界问题一次性清零，只处理进入 C-8B 前最值得修的泛化问题：

1. 明确配置项不能漏抽：例如 reversing camera 质量差，应进入 `tech_software`。
2. 明显幻觉 mention 要被拦住：正文没有品牌/车型证据时，不输出无依据车型。
3. 车型 registry 要补齐当前样本中已反复出现的 Volvo 车型：`EX40 / ES90 / EX90`。
4. 产品规划短帖不能零 topic：`EX40 + SPA3 platform + 2026/2027` 应至少进入 `brand_perception`。
5. 规则层短关键词和泛关键词要收紧，避免 C-8B 历史重打继续污染。
6. 驾驶动态 target 重复要轻量去重，不影响真实驾驶体验抽取。

### 1.3 本轮包含什么

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 修改 C5 小修规格 | 包含 | 本文档 |
| 修改 `tag_posts.py` | 用户审批后包含 | 修改前必须备份 `data/index.db` |
| 修改 `config/tag_rules.json` | 用户审批后包含 | 收紧 rule keywords，不新增标签 |
| 修改 `config/vehicle_registry.json` | 用户审批后包含 | 补 Volvo EX40 / EX90 / ES90；可评估是否正式补 Jaecoo |
| 修改 AI prompt / 后处理 | 用户审批后包含 | 只做通用规则，不写 floor 级硬编码 |
| 重跑同一 3 文件随机 dry-run | 用户审批后包含 | 每文件 8 条，`seed=20260603` |
| 生成新 HTML 验收报告 | 用户审批后包含 | 供用户人工确认 |
| 写 `TaggedData` | 不包含 | C5 dry-run 禁止写 |
| 写 `data/index.db` | 不包含 | C5 dry-run 禁止写 |
| C-8B 历史重打 | 不包含 | C5 通过后另写/审批重打方案 |
| Web/API 修改 | 不包含 | 本轮不改前端和接口 |
| `Originaldata/` 修改 | 不包含 | 只读，禁止修改 |

### 1.4 C5 方案选项

| 方案 | 做法 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| A. 接受 C4，直接进入 C-8B | 不再修 residual | 最快 | mention 幻觉和规则泄漏会进入历史数据 | 不推荐 |
| B. 只修 AI prompt | 让 AI 更谨慎抽 target/mention | 改动小 | 修不了 `VIN` 子串误命中、registry 缺失等规则问题 | 不推荐 |
| C. C5 小范围机制修正 | 同时修 target 漏抽、mention 校验、registry 缺口、规则误标、重复 target | 风险可控，可解释，可泛化 | 需要再跑一次 dry-run 验收 | 推荐 |
| D. 大规模重构标签体系 | 新增产品规划、工具推荐等标签 | 语义更细 | 需改 schema/API/Web，范围过大 | 不推荐 |

推荐方案 C。

### 1.5 C5 修正清单

| 优先级 | 问题 | C5 业务口径 |
|---|---|---|
| P0 | Volvo Floor 90 零 topic | 这是 `full_ai` 后输出空 topic，不是 skip_ai 问题；应补产品规划/平台讨论 fallback |
| P1 | Volvo Floor 147 `Mercedes_GLE` 幻觉 | mention 必须有当前正文或明确引用上下文证据；无证据车型直接移除 |
| P1 | Volvo Floor 80 `ES90` -> `EX90` 错配 | registry 补齐 Volvo EX40 / EX90 / ES90，避免相近车型被强行映射 |
| P1 | ProductReview Floor 53 reversing camera 漏抽 | `reversing camera / reverse camera / camera quality` 明确归 `tech_software` |
| P2 | `delivery_tracking` 泄漏 | `VIN` 等短词必须精确匹配；delivery tracking 需有交付/ETA/VIN/船运上下文 |
| P2 | Reddit Floor 15 政治帖误标 `reliability_safety` | `long term` 不能单独触发可靠性，需汽车/车主/耐久上下文 |
| P2 | Reddit Floor 35 ABRP 工具推荐误标 `purchase_motivation` | 推荐工具/链接不是购买动机；可归 `tech_software` 或购车辅助信息 |
| P3 | driving_dynamics target 重复 | 已有具体驾驶 target 时，不再追加泛化 `performance_enjoyment` |

### 1.6 本轮不解决什么

- 不新增 `product_planning` 或 `route_planning_tool` 等新 topic。
- 不要求所有中性事实帖都有 target。
- 不追求 raw target 覆盖继续大幅上升；重点是减少假 target、幻觉 mention 和规则污染。
- 不对单个 floor 写硬编码补丁；所有规则必须能解释为通用业务边界。
- 不执行 C-8B 历史重打。

---

## Part 2: 技术层

### 2.1 设计原则

1. 保持 19 topic 体系不变。
2. 不改数据库 schema。
3. 不修改 Web/API。
4. 优先修源头规则和通用后处理，不在报告层掩盖问题。
5. dry-run 只读输入，不写 `TaggedData` 或 `data/index.db`。
6. `DEEPSEEK_API_KEY` 只通过环境变量读取，不写入文件。

### 2.2 mention 校验和 registry 补齐

建议新增或收紧 mention 后处理：

| 技术点 | 规则 |
|---|---|
| 当前正文证据优先 | AI 输出的 mention 必须能在 current post 文本或明确引用文本中找到品牌/车型 alias |
| 无证据 mention 移除 | 如 Volvo Floor 147 输出 `Mercedes_GLE`，正文无 Mercedes/GLE，应移除 |
| thread title 不污染 current mention | thread title 可作为主题上下文，但不能单独制造 current post mention |
| registry 补齐 | 在 `config/vehicle_registry.json` 增加 `Volvo_EX40`、`Volvo_EX90`、`Volvo_ES90` |
| 相近车型不强行替代 | 原文 `ES90` 不能被映射成 `EX90`；原文 `EX40` 不能被映射成 `EX30` |

是否正式加入 `Jaecoo`：

- C4 已用 dry-run fallback 处理 Reddit Floor 45。
- C5 可以把 `Jaecoo` 正式加入 registry，优点是减少 fallback；缺点是当前注册表以项目目标车型/主要竞品为主，加入泛品牌可能扩大 mention 范围。
- 推荐：若 C5 实施时发现 Jaecoo 在样本和后续竞品讨论中反复出现，则正式加入；否则保留 C4 fallback。

### 2.3 产品规划短帖 fallback

Volvo Floor 90 文本：

```text
I hope they update the EX40 to this new SPA3 platform sometime soon in 2026/2027.
```

该帖 route 是 `full_ai`，不是 `skip_ai`。因此 C5 不应把主要排查方向放在 enrichment selector，而应加一个保守 fallback：

| 触发条件 | 输出 |
|---|---|
| 当前正文包含具体车型 + platform / architecture / update / facelift / next generation / 2026/2027 等规划信号 | 若 AI 输出无 topic，补 `brand_perception` |
| 有明确平台对象 | target 可为 `platform_update` 或 `ex40_spa3_platform_update` |
| 情绪 | 通常为 `neutral` 或 `positive`，按原文语气决定 |

不建议归入 `tech_software`，因为 SPA3 是车型平台/产品规划，不是车机软件或 OTA。

### 2.4 reversing camera 漏抽

建议在 prompt 和通用后处理中同时覆盖：

| 关键词/对象 | topic | target 示例 |
|---|---|---|
| reversing camera / reverse camera / camera quality / camera resolution | `tech_software` | `reversing_camera_quality` |
| 360 camera / parking camera / sensor | `tech_software` | `parking_camera` / `parking_sensor` |

规则：

- 明确说 camera 质量差、模糊、低于预期时，应生成 negative target。
- camera 作为“上一台车没有”的背景信息时，不强制生成当前车 target。

### 2.5 rule keyword 收紧

当前 `apply_rules()` 使用简单 substring 匹配，导致短词和泛词容易误命中。C5 建议：

| 问题 | 修正 |
|---|---|
| `VIN` 命中 `driving / having / leaving` | 对 4 字符以内或全大写短词使用 word-boundary 精确匹配 |
| `ship` 命中非船运语境 | `ship / shipping / vessel` 需作为独立词或明确船运词 |
| `tracking` / `onboard` 泛化 | 需与 delivery / ETA / VIN / vessel / port / order / handover 等上下文共同出现 |
| `long term` 命中政治长期政策 | `long term` 只有在 car / ownership / reliability / durability / battery / engine 等汽车上下文中才触发 `reliability_safety` |
| `recommend` 命中工具推荐 | `purchase_motivation` 的 recommend 需指向车辆/购买/劝退/车主推荐；工具链接推荐不算 |

实现上可以把 `apply_rules()` 的 keyword 匹配改为复用 `keyword_matches()`，并对少数 topic 增加上下文门控。

### 2.6 ABRP 工具推荐路由

Reddit Floor 35：

```text
For comparing the performance of EVs on your own routes, I really recommend ABRPs new tool...
```

业务口径：

- 这不是买某台车的 purchase motivation。
- 它是 EV 路线/性能比较工具推荐。
- 在现有 19 topic 下，优先可归 `tech_software`；如果强调帮助购车比较，也可补 `buying_process`，但不进 `purchase_motivation`。

技术建议：

- 若 `recommend` 后接 `tool / app / calculator / website / link / ABRP / A Better Routeplanner`，不要触发 `purchase_motivation`。
- 可在 full AI prompt 中说明：recommend a tool is not owner recommendation or purchase motivation.

### 2.7 driving_dynamics 去重

当前后处理会在检测到驾驶愉悦信号后补 `performance_enjoyment`。C5 建议增加保护：

| 情况 | 处理 |
|---|---|
| driving_dynamics 已有 `acceleration_performance / driving_feel / ride and handling / im6 performance` 等具体 target | 不再补泛化 `performance_enjoyment` |
| driving_dynamics 没有任何具体 target，但文本有 “enjoying driving / fun to drive / drives like a dream” | 可补 `driving_enjoyment` 或 `performance_enjoyment` |
| 同一 topic 下多个 target 语义高度重叠 | 保留更具体的 target，删除泛化 target |

### 2.8 实施步骤

用户审批后按以下顺序执行：

```text
Step 0: git status --short，确认不覆盖他人改动
Step 1: 修改 tag_posts.py 前备份 data/index.db
Step 2: 补充 vehicle_registry 中的 Volvo EX40 / EX90 / ES90
Step 3: 收紧 apply_rules keyword 匹配和 delivery/reliability/purchase 门控
Step 4: 增加 mention 校验，移除无当前正文证据的 AI mention
Step 5: 增加产品规划短帖 fallback
Step 6: 增加 reversing camera 通用 target 补抽
Step 7: 增加 driving_dynamics 泛化 target 去重
Step 8: py_compile 检查
Step 9: 重跑同一 3 文件随机 dry-run，seed=20260603，不写 TaggedData / data/index.db
Step 10: 生成新 dry-run md 和 HTML 验收报告
Step 11: 更新本规格 Part 4 执行记录
```

### 2.9 不应在 C5 做的技术动作

- 不修改 `Originaldata/`。
- 不新增数据库表或列。
- 不改 API endpoint。
- 不改 Web 前端。
- 不执行 `--force-all`。
- 不做历史数据重打。
- 不把 dry-run 结果写入 `TaggedData` 或 `data/index.db`。
- 不把 API key 写入任何文件。

---

## Part 3: 验收标准

### 3.1 AI 自检

| # | 检查项 | 方法 | 通过标准 |
|---|---|---|---|
| A1 | 工作区安全 | `git status --short` | 不覆盖用户或其他工具改动 |
| A2 | DB 安全 | 修改 `tag_posts.py` 前备份 | `data/index.db` 已备份到 `archive/` |
| A3 | 语法检查 | `python -m py_compile scripts/tag_posts.py` | 通过 |
| A4 | dry-run 写入安全 | 检查 `data/index.db` 和 `TaggedData` | 未写入 |
| A5 | API key 安全 | 人工检查 diff | 未把 `DEEPSEEK_API_KEY` 写入文件 |
| A6 | 无 floor 硬编码 | 人工检查 diff | 不出现针对 Floor 53/80/90/147 等楼层的专属分支 |
| A7 | 报告可验证 | 新 HTML | 每条样本能看到原文、mentions、topic、targets、empty/missing 状态 |

### 3.2 样本定点验收

| 样本 | 通过标准 |
|---|---|
| ProductReview Floor 53 | `tech_software` 包含 `reversing_camera_quality` 或同义 target；central locking / memory seat 不回退 |
| Volvo Floor 147 | 不再输出 `Mercedes_GLE` 或任何当前正文无证据车型 mention |
| Volvo Floor 90 | 不再是零 topic；至少有 `brand_perception` + `platform_update` 类 target |
| Volvo Floor 80 | `ES90` 不再被识别成 `EX90`；EX40 / ES90 车型关系不被错配 |
| Reddit Floor 45 / 57 | 不再因为 `driving / having` 里的 `vin` 误触发 `delivery_tracking` |
| Volvo Floor 147 | 不再因为 `leaving` 里的 `vin` 误触发 `delivery_tracking` |
| Reddit Floor 15 | 政治/民主制度内容不再标为 `reliability_safety`；可为空或 off-topic/政策类，不能污染汽车可靠性 |
| Reddit Floor 35 | ABRP 工具推荐不再标为 `purchase_motivation`；可归 `tech_software` 或 `buying_process` |
| Floor 19 / Floor 40 | `driving_dynamics` 不再展示明显重复的泛化 enjoyment target |

### 3.3 整体回归验收

| # | 检查项 | 通过标准 |
|---|---|---|
| D1 | ProductReview 不回退 | raw targets 仍 >=65%，missing target 不高于 C4 |
| D2 | Reddit 不回退 | raw targets 仍 >=65%，competition 判断仍可用 |
| D3 | Volvo 不回退 | raw targets 仍 >=65%，speculation/info_sharing 不被强行情绪化 |
| D4 | mention 准确性 | 抽查当前样本 mentions，无明显无证据车型 |
| D5 | competition 准确性 | C4 已修的 `BYD Seal vs Jaecoo` 不回退 |
| D6 | 规则泄漏收敛 | `delivery_tracking / reliability_safety / purchase_motivation` 不再由短词或工具推荐误触发 |
| D7 | target 不硬填 | 没有为了覆盖率给无正文对象 topic 填假 target |

### 3.4 用户验收

用户只需要看 C5 新 HTML：

| # | 用户检查项 | 判断方式 |
|---|---|---|
| U1 | C5 定点问题是否消失 | 对照 3.2 的楼层检查 |
| U2 | 原本 C4 已修内容是否回退 | 重点看 Reddit Floor 45、ProductReview target 覆盖、Volvo topic |
| U3 | mentions 是否更可信 | 看车型/品牌提及是否来自原文 |
| U4 | topic 是否符合业务常识 | 工具推荐、政策讨论、交付追踪是否不再乱挂 |
| U5 | 是否可以进入 C-8B 方案讨论 | 若样本可信，再单独审批 C-8B |

### 3.5 C-8B 进入闸门

只有同时满足以下条件，才允许重新讨论 C-8B：

1. 用户审批 C5 Part 1 + Part 3。
2. C5 实施完成，并生成新的 dry-run md 和 HTML。
3. 未写 `TaggedData` 或 `data/index.db`。
4. AI 自检 A1-A7 通过。
5. 定点验收和整体回归验收通过，或未通过项有明确业务豁免。
6. 用户看过 C5 HTML 并确认结果可信。
7. 单独提交 C-8B 重打范围、API 成本、耗时、备份和回滚方案。

未满足以上条件时，C-8B 继续暂停。

---

## Part 4: 执行记录（2026-06-04）

### 4.1 已执行内容

用户已审批 C5 小修，并明确后续 dry-run 不再生成 HTML，只需要 `.md` 报告。已完成以下动作：

- 修改 `scripts/tag_posts.py` 前备份 `data/index.db` 到 `archive/index.db.c8a_v2_c5_before_20260604_133209`。
- `config/vehicle_registry.json` 补充 `Volvo_EX40 / Volvo_EX90 / Volvo_ES90`，避免 EX40/ES90 被错配到 EX30/EX90。
- 收紧规则层 keyword 匹配：
  - `apply_rules()` 改为使用带边界的 `keyword_matches()`。
  - `delivery_tracking` 增加交付/VIN/船运上下文门控。
  - `purchase_motivation` 避免 ABRP/tool/link 推荐被当成购车动机。
  - `reliability_safety` 移除裸 `long term / long-term` 规则触发，避免政治长期政策误入汽车可靠性。
- 增加 AI mention 当前正文校验：
  - 无当前文本证据的车型 mention 会被移除。
  - 当前正文明确出现的车型会补入 mentions。
- 增加产品规划/平台短帖 fallback：
  - `EX40 + SPA3 platform + 2026/2027` 这类内容补到 `brand_perception`，不再零 topic。
- 增加 `reversing camera / camera quality` 通用 target 补抽，归入 `tech_software`。
- 增加 `driving_dynamics` 泛化 enjoyment target 去重。
- `.md` dry-run 报告新增 `Human Validation Samples`，直接包含完整原文、mentions、competition validation、topic/target 和 `missing_target / empty_reasonable` 状态。
- 本轮没有运行 `--validation-html`，未生成新的 HTML 报告。

### 4.2 验证与报告

验证命令已通过：

| 检查项 | 结果 |
|---|---|
| `python -m py_compile scripts/tag_posts.py` | 通过 |
| `python -m json.tool config/tag_rules.json` | 通过 |
| `python -m json.tool config/vehicle_registry.json` | 通过 |
| dry-run 写入安全 | 通过，`data/index.db` 时间戳保持 `2026-06-01 18:36:36` |
| HTML 输出 | 未生成新的 `c8a_v2_validation_samples_20260604_13*.html` |

有效 C5 dry-run 报告：

```text
reports/c8a_v2_dryrun_20260604_135325.md
```

说明：

- 首次普通沙箱真实 dry-run 出现 DeepSeek `Connection error`，报告为 `reports/c8a_v2_dryrun_20260604_134707.md`，不作为有效验收依据。
- 已按权限规则使用外部访问重跑，最终有效报告为 `reports/c8a_v2_dryrun_20260604_135325.md`。

### 4.3 C5 指标

| 样本 | Raw targets | Missing target | Empty reasonable | Competition | 当前判断 |
|---|---:|---:|---:|---|---|
| ProductReview RAV4 | 31/52（59.6%） | 2 | 19 | 0/1 >=2 vehicles | 定点问题已修；raw 覆盖低于 65%，需用户看 residual 是否可豁免 |
| Reddit BMW X3 | 14/20（70.0%） | 0 | 6 | 2/2 >=2 vehicles | 通过 |
| Volvo EX60 thread | 9/12（75.0%） | 0 | 3 | 无保留 competition | 通过 |

ProductReview raw coverage 从 C4 的 67.9% 降到 59.6%，主要原因是本轮收紧了 missing/empty 和硬填口径，更多无明确正文对象的 topic 被归为 `empty_reasonable`。这不应自动视为失败，但需要用户看 `.md` 报告确认 residual 是否业务可接受。

### 4.4 定点验收结果

| C5 检查项 | 结果 | 依据 |
|---|---|---|
| ProductReview Floor 53 reversing camera | 通过 | `tech_software` 已补 `reversing_camera_quality` |
| Volvo Floor 147 Mercedes_GLE 幻觉 | 通过 | mentions 为 `none`，无 Mercedes_GLE |
| Volvo Floor 90 零 topic | 通过 | 已有 `brand_perception`，target 包含 `spa3_platform / platform_update` |
| Volvo Floor 80 ES90/EX40 识别 | 通过 | mentions 为 `Volvo_ES90 / Volvo_EX40`，未错配 EX90 |
| Reddit Floor 45 competition | 通过 | `model_comparison` 仍为 `BYD Seal vs Jaecoo` |
| Reddit Floor 57 Sealion 识别 | 通过 | mentions 和 comparison 已为 `BYD_Sealion_6 vs Zeekr_7X` |
| Reddit Floor 15 reliability_safety 误标 | 通过 | 无 `reliability_safety`；该帖无 topic |
| Reddit Floor 35 ABRP 工具推荐 | 通过 | 归入 `tech_software`，不再是 `purchase_motivation` |
| delivery_tracking 泄漏 | 通过本轮样本 | Floor 45/57/147 未见 delivery_tracking |
| driving_dynamics 泛化重复 | 基本通过 | Floor 45 保留具体驾驶感受 target，未见额外 `performance_enjoyment` |

### 4.5 残余问题

| 问题 | 影响 | 建议 |
|---|---|---|
| ProductReview raw targets 59.6%，低于 65% | 指标低于 C4，但 missing 只有 2，empty_reasonable 19 | 用户看 `.md` 报告决定是否业务豁免 |
| ProductReview Floor 53 competition validation 仍认为 Subaru XV 是 valid competition | 旧车背景是否算当前 cross-shopping 仍有口径争议 | 若用户认为旧车升级背景不应算 competition，可做 C6 单点门控 |
| ProductReview Floor 53 `practicality/boot_space` 情感由 AI 写成 positive，但原文是旧 Subaru XV boot 太小 | 个别 target 情感/归属仍需人工看 | 若影响业务解释，可纳入后续小修 |

### 4.6 当前结论

C5 已解决用户 review 提出的核心残余问题，且不再需要 HTML 报告；后续验收以 `reports/c8a_v2_dryrun_20260604_135325.md` 为准。

C-8B 仍未批准。下一步应由用户查看 `.md` 报告，确认 ProductReview residual 是否可接受；若可接受，再单独提交 C-8B 历史重打方案。

---

## Part 5: C5.1 回归小修规格与执行记录（2026-06-04）

### 5.1 触发原因

C5 `.md` dry-run 经二次 review 后发现 2 个回归：

| 优先级 | 回归 | 业务影响 |
|---|---|---|
| P0 | ProductReview Floor 53 `Subaru XV` 被输出成 `Subaru_Forester` | competition pair 污染，C4 已正确识别的竞品对象被改错 |
| P1 | ProductReview Floor 43 丢失 `sales staff explanation` 和 `feel safer` targets | 明确购车过程和安全感信息没有进入结构化分析 |

用户补充要求：修复回归时必须避免过度拟合。因此 C5.1 不写 floor 编号硬编码，只做当前文本证据驱动的通用规则。

### 5.2 C5.1 业务口径

| 问题 | C5.1 口径 |
|---|---|
| 未注册车型导致错配 | 注册表应补真实出现且业务相关的车型；不能把未注册车型替换成相近或无证据车型 |
| competition pair | `A vs B` 的 A/B 必须能在当前正文中找到车型证据；否则降级为 AI evidence 文本，不保留错误 pair |
| sales staff explanation | 当前正文明确出现销售人员解释车辆功能/配置，归 `buying_process` |
| feel safer | 当前正文明确出现车辆/配置让用户感觉更安全，归 `reliability_safety` |
| 过度拟合保护 | 不使用 floor id、不用作者名、不只匹配单条原文完整句；规则必须能解释为通用业务边界 |

### 5.3 C5.1 实施内容

修改 `scripts/tag_posts.py` 前已备份：

```text
archive/index.db.c8a_v2_c51_before_20260604_140833
```

已实施：

- `config/vehicle_registry.json` 增加 `Subaru_XV`，pattern 仅保留明确写法 `Subaru XV / Subaru XV Crosstrek`，不使用裸 `XV`，避免短 alias 误命中。
- `scripts/tag_posts.py` 增加当前文本车型集合和 `model_comparison` pair 证据校验：
  - 若当前正文能抽出 pair，则用当前正文 pair 覆盖 AI pair。
  - 若 AI pair 中任一车型没有当前正文证据，则移除该 pair。
  - 若没有可证实 pair 但 AI 有 competition evidence，则保留 evidence 文本，避免制造错误车型。
- `scripts/tag_posts.py` 增加通用 content-derived targets：
  - `sales staff / salesperson / dealer sales` + `explain/helpful/features` -> `buying_process / sales_staff_explanation`
  - `feel safer / safety feel` + 车辆或配置上下文 -> `reliability_safety / safety_feel`

### 5.4 C5.1 验收标准

| 检查项 | 通过标准 |
|---|---|
| Floor 53 pair | 不再出现 `Subaru_Forester`；应为 `Toyota RAV4 vs Subaru XV`，或至少不输出错误 pair |
| Floor 43 targets | 出现 `buying_process / sales_staff_explanation` 和 `reliability_safety / safety_feel` |
| C4/C5 已修内容不回退 | `BYD Seal vs Jaecoo`、`reversing_camera_quality`、Volvo `EX40/ES90`、ABRP 工具推荐、delivery leakage 仍保持正确 |
| 安全 | 只 dry-run，不写 `TaggedData` / `data/index.db`；不生成 HTML |
| 过度拟合 | diff 中不出现 floor id / author id 专属分支 |

### 5.5 C5.1 初步自检

已通过：

- `python -m py_compile scripts/tag_posts.py`
- `python -m json.tool config/vehicle_registry.json`
- 函数级验证：
  - Floor 53 同类文本输出 `Toyota RAV4 vs Subaru XV`
  - Floor 43 同类文本补出 `sales_staff_explanation`、`safety_feel`

### 5.6 C5.1 dry-run 验收结果

最终同样本回归 dry-run 报告：

```text
reports/c8a_v2_dryrun_20260604_142219.md
```

说明：

- 本次仍使用 C5 同一组文件和 `seed=20260603`，目的是验证回归是否修复，不把“修回归”和“换样本泛化抽查”混在一起。
- 用户已要求下一次 dry-run 更换样本；下一轮默认使用新 seed 或新文件组合，并继续只生成 `.md`。
- 本次没有传 `--validation-html`，未生成 HTML。
- `data/index.db` 时间戳仍为 `2026-06-01 18:36:36`，未写数据库。

指标：

| 样本 | Raw targets | Missing target | Empty reasonable | Competition |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 35/53（66.0%） | 2 | 16 | 1/1 >=2 vehicles |
| Reddit BMW X3 | 13/20（65.0%） | 1 | 6 | 2/2 >=2 vehicles |
| Volvo EX60 thread | 7/12（58.3%） | 0 | 5 | n/a |

定点结果：

| 检查项 | 结果 |
|---|---|
| Floor 53 `Subaru_Forester` 回归 | 通过，已改为 `Toyota RAV4 vs Subaru XV` |
| Floor 53 `reversing_camera_quality` | 通过，仍保留 |
| Floor 43 `sales staff explanation` | 通过，位于 `buying_process` |
| Floor 43 `feel safer` | 通过，位于 `reliability_safety` |
| Reddit Floor 45 `BYD Seal vs Jaecoo` | 通过，未回退 |
| Volvo Floor 80/90 `EX40/ES90` | 通过，mentions 保持 `Volvo_EX40 / Volvo_ES90` |
| HTML 输出 | 通过，未生成新的 `c8a_v2_validation_samples_20260604_14*.html` |
| 过度拟合 | 通过，`scripts/tag_posts.py` 无 floor id / author id 专属分支 |

残余说明：

- ProductReview Floor 53 的 competition validation 仍把旧车 `Subaru XV` 视作 comparison 语境。这是 C4/C5 已存在的业务口径争议，不是 C5.1 新回归。
- ProductReview Floor 86 和 Reddit Floor 45 仍有少量 `missing_target` 提示，属于泛化抽查候选，不纳入 C5.1 两个回归修复范围。
- Volvo 样本 raw target 低于 65%，但 missing 为 0，主要是中性/事实性 topic 被判为 `empty_reasonable`；是否需要提升覆盖，应在下一轮换样本 dry-run 后再判断。
