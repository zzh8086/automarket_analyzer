# C-8A V2 C6 Generalization Hotfix — 三段式规格文档

| 字段 | 值 |
|---|---|
| 状态 | 已实施，md-only dry-run 已完成；待用户业务验收 |
| 创建日期 | 2026-06-04 |
| 最近更新 | 2026-06-04 |
| 父规格 | `docs/specs/c8a-v2-c5-residual-quality-hotfix.md` |
| 触发原因 | C5.1 换样本 `.md` dry-run 发现长列表帖漏抽、topic 路由边界和 competition unclear 残留 |
| 最新输入报告 | `reports/c8a_v2_dryrun_20260604_154341.md` |
| 本规格目标 | 在 C-8B 历史重打前，用小范围、通用口径修复新样本暴露的 C5.1 泛化问题 |

审批与范围说明：

- 用户已批准 C6 规格的 Part 1 + Part 3，本文档不批准 C-8B 历史重打。
- 修改 `scripts/tag_posts.py` 前已再次备份 `data/index.db`。
- C6 仍只做 `.md` dry-run，不生成 HTML，不写 `TaggedData` 或 `data/index.db`。

---

## Part 1: 业务层

### 1.1 当前卡点是什么

C5.1 换 seed 后，三份样本的 raw target 覆盖率都过线：

| 样本 | Raw targets | Missing target | Empty reasonable |
|---|---:|---:|---:|
| ProductReview RAV4 | 23/29（79.3%） | 2 | 4 |
| Reddit BMW X3 | 9/11（81.8%） | 0 | 2 |
| Volvo EX60 thread | 15/17（88.2%） | 0 | 2 |

但人工审计发现，指标掩盖了三类业务风险：

| 风险 | 代表样本 | 业务影响 |
|---|---|---|
| 长列表车主评价漏抽 | ProductReview Floor 25 | 原文有 20+ 个配置/体验观察，但结构化 target 大量缺失 |
| topic 路由边界不稳 | ProductReview Floor 72、Reddit Floor 33、Volvo Floor 10/102 | 配置、服务、技术、品牌期待被挂到错误 topic |
| competition unclear 残留 | Reddit Floor 31 | 不是有效车型对比，却保留 `competition` topic，污染竞品分析 |

这些问题说明 C5.1 已经减少了许多旧回归，但还不能直接进入 C-8B 历史重打。

### 1.2 C6 要解决到什么程度

C6 是一次小修，不追求重构标签体系。目标是：

1. ProductReview 长列表评价中，明确列出的配置/体验点要尽量进入对应 topic target。
2. 经销商讲解/服务体验不误入 `delivery_tracking`。
3. 充电技术解释不误入 `buying_process`。
4. 未上市车型期待/发布会舞台效果不误入 `purchase_motivation` 或 `interior_build`。
5. `competition_validation=unclear/remove_competition` 时，不保留无效 `competition` topic。
6. 修正明显 false missing，例如修辞性 `worth/order` 不应触发 missing target。

### 1.3 本轮包含什么

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 修改 C6 小修规格 | 包含 | 本文档 |
| 修改 `tag_posts.py` | 用户审批后包含 | 修改前必须备份 `data/index.db` |
| 修改 AI prompt / enrichment prompt | 用户审批后包含 | 只改通用边界，不写 floor 级硬编码 |
| 修改 topic 后处理 | 用户审批后包含 | 长列表抽取、路由迁移、competition 清理 |
| 修改 `config/tag_rules.json` | 视实现需要包含 | 只收紧或补充规则，不新增 topic |
| 修改 `config/vehicle_registry.json` | 默认不包含 | 本轮未发现必须新增车型 |
| 换样本 `.md` dry-run | 包含 | 继续只生成 `.md`，不生成 HTML |
| 写 `TaggedData` | 不包含 | dry-run 阶段禁止写 |
| 写 `data/index.db` | 不包含 | dry-run 阶段禁止写 |
| C-8B 历史重打 | 不包含 | C6 通过后另行审批 |
| Web/API 修改 | 不包含 | 本轮不改前端和接口 |
| `Originaldata/` 修改 | 不包含 | 只读，禁止修改 |

### 1.4 C6 方案选项

| 方案 | 做法 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| A. 接受 C5.1，进入 C-8B | 不再修新样本 residual | 最快 | 长列表漏抽和路由错会进入历史数据 | 不推荐 |
| B. 只改 prompt | 让 AI 更关注长列表和路由边界 | 改动小 | 无法稳定清理 `competition unclear` 和 false missing | 不推荐单独采用 |
| C. C6 小范围通用修正 | prompt + 后处理 + 报告口径一起收紧 | 可泛化、范围可控、便于业务验收 | 需要再跑一次 `.md` dry-run | 推荐 |
| D. 新增更多 topic | 拆出发布会、产品规划、购车工具等 | 语义更细 | 需要 schema/API/Web 联动，范围过大 | 不推荐 |

推荐方案 C。

### 1.5 C6 修正清单

| 优先级 | 问题 | C6 业务口径 |
|---|---|---|
| P0 | ProductReview Floor 25 长列表漏抽 | 列表里的明确配置/体验点应按 topic 抽 target，不应整条几乎零 target |
| P1 | ProductReview Floor 72 dealer service -> `delivery_tracking` | Apple CarPlay 升级讲解/经销商不会操作，归 `after_sales`，不是交付追踪 |
| P1 | Reddit Floor 33 charging tech -> `buying_process` | 800V/400V 充电方案归 `range_charging` 或 `tech_software` |
| P1 | Volvo Floor 10 expectation -> `purchase_motivation` | 对未发布 EX60 的期待归 `brand_perception`，不是购买动机 |
| P1 | Volvo Floor 102 stage wheels -> `interior_build` | 发布会舞台效果不代表车辆内外饰；应降级为 off-topic 或品牌发布信息 |
| P1 | Reddit Floor 31 invalid competition | `competition_validation=unclear/remove` 且无 >=2 车型证据时，移除 `competition` topic |
| P2 | Floor 14 comfort 漏抽 | `very comfortable` 应补 `ride_comfort / comfort` |
| P2 | Floor 23 false missing | 修辞性 `worth` 不触发 price missing；单纯 `place your order` 不触发 buying_process missing |
| P2 | Floor 40 oil burning | `engine burns oil` 应补 `reliability_safety` 或动力系统耐久 target |
| P2 | Floor 52 trade-in / resale | `only 3k drop price` 应优先归 `price_value / resale_value`，不只在 buying_process |

### 1.6 本轮不解决什么

- 不新增 `product_planning`、`launch_event`、`route_planning_tool` 等新 topic。
- 不要求每个中性事实帖都有 target。
- 不追求 raw target 覆盖无限提高；宁可空得合理，也不硬填假 target。
- 不用 floor id、作者名或完整原文片段做专属补丁。
- 不执行 C-8B 历史重打。

---

## Part 2: 技术层

### 2.1 设计原则

1. 保持现有 topic 体系不变。
2. 不改数据库 schema。
3. 不改 Web/API。
4. 优先修 prompt 边界和通用后处理，不在报告层掩盖问题。
5. dry-run 只读输入，不写 `TaggedData` 或 `data/index.db`。
6. `DEEPSEEK_API_KEY` 只通过环境变量读取，不写入文件。

### 2.2 长列表 ProductReview 抽取

Floor 25 暴露的问题是：一条评论用编号列表连续描述配置优缺点时，AI enrichment 容易漏掉大量 target。

建议增加两层保护：

| 层级 | 做法 |
|---|---|
| Prompt | 明确要求处理 numbered/bulleted list，每个明确配置点都要映射到最合适 topic |
| 后处理 | 对 ProductReview 长文本中的高置信配置词做轻量补抽，避免整条丰富评价接近零 target |

建议覆盖的通用对象：

| 表达 | topic | target 示例 |
|---|---|---|
| built in sat nav / navigation | `tech_software` | `built_in_navigation` |
| wireless charging pad too small / phone charging base | `tech_software` | `wireless_charging_pad` |
| wind noise / road noise / tyre noise | `ride_comfort` | `wind_noise` / `road_noise` |
| auto wipers / headlights | `tech_software` | `auto_wipers` / `headlights` |
| electric seats / heated seats / ventilated seats | `interior_build` 或 `ride_comfort` | `electric_seats` / `heated_seats` |
| steering / acceleration / cornering / body roll | `driving_dynamics` | `steering_feel` / `acceleration` / `cornering_stability` |
| fuel economy / L/100km / full tank range | `fuel_efficiency` | `fuel_consumption` / `tank_range` |
| engine noisy / engine burns oil | `reliability_safety` 或 `driving_dynamics` | `engine_oil_consumption` / `engine_noise` |
| mirror glare / trim reflection / control placement | `interior_build` | `trim_reflection` / `control_layout` |

后处理只补正文明确出现的对象，不补泛泛 `luxury / all bells and whistles`。

### 2.3 topic 路由迁移

对 AI 或规则输出后的 topic 做保守迁移：

| 原错误 | 迁移规则 |
|---|---|
| `delivery_tracking` 中 target/detail 含 Apple CarPlay upgrade、dealer demonstration、staff stumped | 迁到 `after_sales` |
| `buying_process` 中 target/detail 含 800V、400V、DC charging、battery splitting、Supercharger speed | 迁到 `range_charging` |
| `purchase_motivation` 中只是 looking forward / hoping new model is good / future model expectation | 迁到 `brand_perception` |
| `interior_build` 中只是 launch stage / on-stage reveal / wheels spin in place | 移除或迁到 `brand_perception`，不算车辆设计 target |

迁移后同一 topic 下要去重；如果迁移后原 topic 没有 target 且没有正文对象证据，可标为 `empty_reasonable`。

### 2.4 competition 清理

当前 `competition_validation` 已能输出 `keep/remove/unclear`，但部分 full_ai 路径仍可能保留 `competition` topic。

C6 规则：

| 条件 | 处理 |
|---|---|
| `competition_validation.suggested_action == keep_competition` 且当前正文有 >=2 车型/品牌证据 | 保留 `competition` |
| `remove_competition` | 移除 `competition` topic 和无依据 model pair |
| `unclear` 且当前正文少于 2 个车型/品牌证据 | 移除 `competition` topic |
| `unclear` 但当前正文有明确 A vs B 或 cross-shop 证据 | 保留，但 target/detail 必须写清楚具体 pair |

这可以修复 Reddit Floor 31 这种“BYD 充电技术影响 BMW iX3 吸引力，但不是有效车型对比”的污染。

### 2.5 false missing 收紧

dry-run 报告中的 `missing_target` 应服务人工验收，不能被修辞词污染。

建议收紧触发：

| 词 | 新口径 |
|---|---|
| `worth` | 只有和价格、费用、折扣、保值、TCO 明确相关时，才触发 `price_value` missing |
| `order` | 只有和等待、ETA、deposit、allocation、delivery、handover 明确相关时，才触发 buying/delivery missing |
| `comfortable` | 对 `ride_comfort` 是有效对象线索，应补 comfort target |
| `price` / `drop price` | 对 trade-in / resale / depreciation 是 `price_value` 对象线索 |

### 2.6 实施步骤

用户审批后按以下顺序执行：

```text
Step 0: git status --short，确认不覆盖他人改动
Step 1: 修改 tag_posts.py 前备份 data/index.db
Step 2: 更新 prompt 的长列表和 topic routing 说明
Step 3: 增加 ProductReview 长列表高置信 target 补抽
Step 4: 增加 topic 路由迁移后处理
Step 5: 增加 competition unclear/remove 清理
Step 6: 收紧 missing_target 触发口径
Step 7: py_compile 和 JSON 校验
Step 8: 跑同一新样本 seed=20260604 `.md` dry-run，确认 C6 定点问题
Step 9: 再换一个 seed `.md` dry-run，确认不是只修本轮楼层
Step 10: 检查 `data/index.db` / `TaggedData` 未写入
Step 11: 更新本规格 Part 4 执行记录
```

### 2.7 不应在 C6 做的技术动作

- 不修改 `Originaldata/`。
- 不新增数据库表或列。
- 不改 API endpoint。
- 不改 Web 前端。
- 不执行 `--force-all`。
- 不做历史数据重打。
- 不生成 HTML 报告，除非用户重新要求。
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
| A4 | JSON 校验 | `python -m json.tool config/tag_rules.json` 等 | 通过，如本轮修改 JSON |
| A5 | dry-run 写入安全 | 检查 `data/index.db` 和 `TaggedData` | 未写入 |
| A6 | API key 安全 | 人工检查 diff | 未把 `DEEPSEEK_API_KEY` 写入文件 |
| A7 | 无 floor 硬编码 | 人工检查 diff | 不出现 Floor 25/72/33/10/102/31 等专属分支 |
| A8 | md-only | 检查 reports | 未生成新的 validation HTML |

### 3.2 定点验收

| 样本 | 通过标准 |
|---|---|
| ProductReview Floor 25 | 不再接近零 target；至少覆盖导航/无线充电、NVH、座椅、驾驶、油耗中的主要明确对象 |
| ProductReview Floor 72 | Apple CarPlay upgrade 经销商讲解问题归 `after_sales`；不归 `delivery_tracking` |
| Reddit Floor 33 | 800V/400V/battery splitting 归 `range_charging` 或 `tech_software`；不归 `buying_process` |
| Volvo Floor 10 | 期待 EX60 / 当前 XC60 好评归 `brand_perception`；不归 `purchase_motivation` |
| Volvo Floor 102 | 发布会舞台车轮效果不归 `interior_build` 车辆设计 target |
| Reddit Floor 31 | 若 `competition_validation=unclear` 且无 >=2 车型证据，则不保留 `competition` topic |
| ProductReview Floor 14 | `very comfortable` 有 `ride_comfort` target |
| ProductReview Floor 23 | `worth/order` 不再制造明显 false missing |
| ProductReview Floor 40 | `engine burns oil` 有可靠性/动力系统相关 target |
| ProductReview Floor 52 | `only 3k drop price` 进入 `price_value / resale_value` 或同义 target |

### 3.3 整体回归验收

| # | 检查项 | 通过标准 |
|---|---|---|
| D1 | ProductReview 不回退 | raw targets >=65%，missing target 不高于 C5.1 新样本 |
| D2 | Reddit 不回退 | raw targets >=65%，competition 无明显污染 |
| D3 | Volvo 不回退 | raw targets >=65%，speculation/info_sharing 不被强行情绪化 |
| D4 | C5.1 回归点不回退 | `Subaru XV`、`BYD Seal vs Jaecoo`、sales staff/safety feel 不回退 |
| D5 | competition 准确性 | 无 evidence 的 `competition` topic 被清掉 |
| D6 | target 不硬填 | 无正文对象的 topic 仍允许 `empty_reasonable` |
| D7 | 泛化验证 | 第二个新 seed 未出现同类大面积回归 |

### 3.4 用户验收

用户只需要看 C6 新 `.md` 报告：

| # | 用户检查项 | 判断方式 |
|---|---|---|
| U1 | Floor 25 是否不再浪费丰富车主评价 | 看明确配置点是否进入 targets |
| U2 | 4 个路由错误是否消失 | 看 Floor 72/33/10/102 |
| U3 | competition 是否更干净 | 看 Floor 31 和其他 competition examples |
| U4 | C5.1 已修内容是否回退 | 看 Subaru XV、Jaecoo、sales staff/safety feel |
| U5 | 是否可以进入 C-8B 方案讨论 | 若样本可信，再单独审批 C-8B |

### 3.5 C-8B 进入闸门

只有同时满足以下条件，才允许重新讨论 C-8B：

1. 用户审批 C6 Part 1 + Part 3。
2. C6 实施完成，并生成新的 `.md` dry-run 报告。
3. 未生成 HTML，除非用户重新要求。
4. 未写 `TaggedData` 或 `data/index.db`。
5. AI 自检 A1-A8 通过。
6. 定点验收和整体回归验收通过，或未通过项有明确业务豁免。
7. 用户看过 C6 `.md` 并确认结果可信。
8. 单独提交 C-8B 重打范围、API 成本、耗时、备份和回滚方案。

未满足以上条件时，C-8B 继续暂停。

---

## Part 4: 执行记录

### 4.1 审批与安全

用户已批准 C6 规格的 Part 1 + Part 3。C6 只授权小修与 `.md` dry-run，不授权 C-8B 历史重打。

修改 `scripts/tag_posts.py` 前已备份：

```text
archive/index.db.c8a_v2_c6_before_20260604_155931
```

本轮未修改 `Originaldata/`，未写 `TaggedData`，未写 `data/index.db`，未生成 HTML。

### 4.2 已实施内容

- Prompt 增加长列表车主评价处理要求：编号/逗号分隔的配置优缺点要逐项映射 target，不能把长列表折叠成空 target。
- 增加 ProductReview 长列表高置信 target 补抽：
  - 导航、无线充电、风噪/路噪、雨刷、头灯、电动/加热/通风座椅、转向、加速、过弯、油耗、机油消耗、内饰反光、控制布局等。
- 增加 topic 路由迁移：
  - Apple CarPlay 升级后的经销商讲解问题迁到 `after_sales`。
  - 800V/400V、battery splitting、Supercharger speed 等迁到 `range_charging`。
  - 未来车型期待迁到 `brand_perception`。
  - 发布会舞台车轮效果迁到 `brand_perception`，不作为 `interior_build` 车辆设计 target。
- 增加 competition 清理：
  - `competition_validation` 为 `remove_competition / unclear / keep_competition` 但当前正文没有 >=2 车型证据时，清理 `competition` topic。
  - 纯充电技术讨论即使 AI 说 keep，也不保留 competition。
- 收紧 false missing：
  - `worth/order` 不再轻易制造 `price_value / buying_process` missing。
  - `only 3k drop price` 补 `price_value / resale_value`。
- 增加车型 alias 子串保护：
  - 避免 `iX3 M Sport` 同时误命中 `BMW_X3 / X3 M`。

### 4.3 验证命令

已通过：

| 检查项 | 结果 |
|---|---|
| `python -m py_compile scripts/tag_posts.py` | 通过 |
| `python -m json.tool config/tag_rules.json` | 通过 |
| `python -m json.tool config/vehicle_registry.json` | 通过 |
| DB 写入安全 | `data/index.db` 时间戳保持 `2026-06-01 18:36:36` |
| HTML 输出 | 未生成新的 `c8a_v2_validation_samples_20260604_16*.html` |

说明：沙箱内首次 dry-run 出现 DeepSeek `Connection error`，报告 `reports/c8a_v2_dryrun_20260604_161130.md` 不作为有效验收依据。

### 4.4 有效 dry-run 报告

#### seed=20260604 定点回归报告

```text
reports/c8a_v2_dryrun_20260604_164211.md
```

| 样本 | Raw targets | Missing target | Empty reasonable | Competition |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 37/41（90.2%） | 0 | 4 | 1/1 >=2 vehicles |
| Reddit BMW X3 | 7/10（70.0%） | 0 | 3 | n/a |
| Volvo EX60 thread | 14/16（87.5%） | 0 | 2 | 1/1 >=2 vehicles |

定点结果：

| 检查项 | 结果 |
|---|---|
| ProductReview Floor 25 长列表 | 通过，已覆盖导航、无线充电、NVH、座椅、驾驶、油耗等主要对象 |
| ProductReview Floor 72 | 通过，Apple CarPlay upgrade 经销商讲解归 `after_sales`，未进 `delivery_tracking` |
| Reddit Floor 31 | 通过，`competition_validation=unclear` 且无 >=2 车型证据，已清理 `competition` |
| Reddit Floor 33 | 通过，800V/400V 充电技术归 `range_charging`，未再进入 `competition` 或 `buying_process` |
| Volvo Floor 10 | 通过，期待 EX60 / 当前 XC60 好评归 `brand_perception` |
| Volvo Floor 102 | 通过，发布会舞台效果归 `brand_perception`，不再作为 `interior_build` target |
| ProductReview Floor 14 | 通过，`very comfortable` 有 `ride_comfort / comfort` |
| ProductReview Floor 23 | 通过，`worth/order` 不再制造明显 false missing |
| ProductReview Floor 52 | 通过，`only 3k drop price` 进入 `price_value / resale_value` |

注意：Reddit 在清理无效 `competition` 后 raw targets 回到 70.0%，没有再出现低于 65% 的回归。

#### seed=20260605 泛化报告

```text
reports/c8a_v2_dryrun_20260604_164358.md
```

| 样本 | Raw targets | Missing target | Empty reasonable | Competition |
|---|---:|---:|---:|---|
| ProductReview RAV4 | 34/50（68.0%） | 5 | 11 | n/a |
| Reddit BMW X3 | 19/21（90.5%） | 0 | 2 | 2/2 >=2 vehicles |
| Volvo EX60 thread | 12/13（92.3%） | 0 | 1 | 2/2 >=2 vehicles |

泛化观察：

- 未出现 Floor 25 类长列表整条接近零 target 的大面积回归。
- competition 清理整体可用；Reddit/Volvo 的保留 competition 都有 >=2 车型证据。
- ProductReview 仍有 residual missing，主要是 `brand_perception / interior_build / reliability_safety` 等宽泛对象。
- Reddit/Volvo 第二 seed missing 均为 0；competition 保留项都有 >=2 车型证据。

### 4.5 当前结论

C6 已解决用户指出的新样本核心问题：长列表漏抽、4 类 topic 路由错误、无效 competition、`worth/order` false missing、Floor 40 oil burning 和 Floor 52 resale 归属。

C6 仍不批准 C-8B。下一步应由用户查看两个 `.md` 报告，确认以下业务口径：

1. 是否接受 seed=20260605 中 ProductReview residual missing。
2. 是否认可 Reddit/Volvo 的 competition 收敛口径。
3. 是否可以进入 C-8B 历史重打方案讨论。
