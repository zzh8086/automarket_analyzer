# C-8A V2 C6.1 Routing & Dedup Hotfix — 三段式规格文档

| 字段 | 值 |
|---|---|
| 状态 | 已实施并完成 md-only dry-run；待用户业务验收 |
| 创建日期 | 2026-06-04 |
| 最近更新 | 2026-06-04 |
| 父规格 | `docs/specs/c8a-v2-c6-generalization-hotfix.md` |
| 触发原因 | C6 两个 seed 审计发现少量 topic 路由错误、跨 topic target 重复和长列表个别对象折叠 |
| 输入报告 | `reports/c8a_v2_dryrun_20260604_164211.md` / `reports/c8a_v2_dryrun_20260604_164358.md` |
| 本规格目标 | 在进入 C-8B 前做一次极小范围收口，减少全量重打后的错 topic 与重复计数 |

审批与范围说明：

- 本文档只申请 C6.1 小修，不批准 C-8B 历史重打。
- 用户确认 Part 1 + Part 3 前，不修改 `scripts/tag_posts.py`、`config/tag_rules.json` 或 `config/vehicle_registry.json`。
- 若用户批准执行 C6.1，修改 `scripts/tag_posts.py` 前必须再次备份 `data/index.db`。
- C6.1 仍只做 `.md` dry-run，不生成 HTML，不写 `TaggedData` 或 `data/index.db`。

---

## Part 1: 业务层

### 1.1 当前卡点是什么

C6 已解决核心问题：长列表 ProductReview 不再接近零 target，charging / after_sales / brand_perception / competition 等边界明显收敛。

但人工审计两个 seed 的 48 条样本后，又发现 5 个残余小问题：

| 优先级 | 样本 | 问题 | 业务影响 |
|---|---|---|---|
| P1 | Floor 94 seed=20260605 | `customer_service` 被放进 `ride_comfort` | 售后负面被计入乘坐舒适性，污染两个 topic |
| P1 | Floor 25 seed=20260604 | 长列表 target 跨 topic 重复 | 后续 feature pain / topic 汇总可能双计数 |
| P2 | Floor 26 seed=20260605 | `heated front seats` 被放进 `practicality` | 配置归类偏差 |
| P2 | Floor 32 seed=20260605 | `boot opening alarm` 被放进 `practicality` | 尾门提示音不是空间/载物能力 |
| P2 | Floor 25 seed=20260604 | engine noise 被折叠进 acceleration | NVH/动力噪声对象有轻微信息损失 |

这些问题不是 C6 失败，而是 C6 把长列表抽出来后暴露出的“去重/归位”细节。若直接进入 C-8B，全量数据会带入少量重复和错 topic。

### 1.2 C6.1 要解决到什么程度

C6.1 是比 C6 更小的收口，不追求提高 raw target 覆盖率。目标是：

1. 售后/经销商回复 target 不挂到 `ride_comfort`。
2. 加热座椅、数字后视镜、发动机噪声等常见对象的主归属更稳定。
3. 长列表里明显同义 target 做轻量去重。
4. 不因为去重导致 C6 已修的 Floor 25 又丢大量 target。
5. 不扩大 prompt，不新增 topic，不修改 Web/API/schema。

### 1.3 本轮包含什么

| 范围 | 是否包含 | 说明 |
|---|---|---|
| 新增 C6.1 规格 | 包含 | 本文档 |
| 修改 `scripts/tag_posts.py` | 用户审批后包含 | 只做后处理迁移/去重，必要时补极少量 prompt 边界 |
| 修改 `config/tag_rules.json` | 默认不包含 | 除非发现必须收紧规则关键词 |
| 修改 `config/vehicle_registry.json` | 不包含 | 本轮无车型识别新增 |
| 重新跑两个 seed `.md` dry-run | 包含 | 仍使用 seed=20260604 / 20260605 |
| 写 `TaggedData` | 不包含 | dry-run 阶段禁止写 |
| 写 `data/index.db` | 不包含 | dry-run 阶段禁止写 |
| C-8B 历史重打 | 不包含 | C6.1 通过后另行审批 |
| 生成 HTML | 不包含 | 继续遵守 md-only |

### 1.4 修正口径

| 问题 | C6.1 口径 |
|---|---|
| `customer_service` 在 `ride_comfort` | 若 target/detail 含 dealer/service/customer service/told nothing wrong，并且与维修/检查相关，迁到 `after_sales` |
| `heated_seats` 同时在 `ride_comfort` 和 `interior_build` | 优先保留 `interior_build`；只有正文明确说“comfortable / warm / comfort”时才允许 `ride_comfort` |
| `heated front seats` 在 `practicality` | 迁到 `interior_build` |
| `digital rear vision mirror` 同时在 `interior_build` 和 `tech_software` | 优先保留 `tech_software`；物理镜面/视野结构才保留 `interior_build` |
| `driving_feel` vs `steering_feel` | 有 `steering_feel` 时删除泛化的 `driving_feel` |
| `acceleration_performance` vs `acceleration` | 保留更具体且情感正确的一条；若同句含 engine noisy/harsh acceleration，补 `ride_comfort / engine_noise` 或 `driving_dynamics / engine_noise` |
| `boot opening alarm` 在 `practicality` | 迁到 `tech_software`；若强调噪声扰民，可迁到 `ride_comfort` |

### 1.5 本轮不解决什么

- 不处理所有 ProductReview residual missing。
- 不把所有跨 topic target 强制唯一化；有些对象天然可以多 topic，比如“座椅舒适性”可同时关联配置与舒适性。
- 不重构 target taxonomy。
- 不新增 canonical feature map。
- 不执行 C-8B。

---

## Part 2: 技术层

### 2.1 实施原则

1. 后处理优先，prompt 最小修改。
2. 不使用 floor id、作者名或完整原文硬编码。
3. 只按 target feature/detail 和正文语义迁移。
4. 迁移后去重，避免目标 topic 出现重复 target。
5. 保留 C6 的长列表补抽，不降低 Floor 25 的信息量。

### 2.2 建议实现

在 `scripts/tag_posts.py` 现有 `tune_targets_by_business_rules()` / `reroute_c6_targets()` 之后增加 C6.1 收口逻辑，建议函数名：

```text
reroute_c61_targets(content, topics)
dedupe_c61_cross_topic_targets(content, topics)
```

建议规则：

| 规则 | 技术动作 |
|---|---|
| 售后 target 错挂 ride_comfort | 从源 topic 移到 `after_sales` |
| heated seat 错挂 practicality | 从 `practicality` 移到 `interior_build` |
| boot alarm 错挂 practicality | 从 `practicality` 移到 `tech_software` 或 `ride_comfort` |
| digital rear mirror 重复 | 删除 `interior_build` 中的 digital mirror target，保留 `tech_software` |
| steering/acceleration 同义重复 | 删除泛化 target，保留具体 target |
| engine noise 漏抽 | 正文含 engine noisy/noisy engine/harsh acceleration 时补 `engine_noise` target |

### 2.3 验证命令

审批后执行：

```text
python -m py_compile scripts/tag_posts.py
python -m json.tool config/tag_rules.json
python -m json.tool config/vehicle_registry.json
python scripts/tag_posts.py --dry-run --sample-posts 8 --sample-seed 20260604 --force productreview_toyota-rav4_Toyota_RAV4_7decf04c.json reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json
python scripts/tag_posts.py --dry-run --sample-posts 8 --sample-seed 20260605 --force productreview_toyota-rav4_Toyota_RAV4_7decf04c.json reddit-search_AustralianEV_Search_BMW_x3_in_rAustralianEV_mpf1z6my_1.json thread_Volvo_EX60_mid_size_EV_SUV_-_Volvo_9pxj44nj.json
```

说明：后两条需要 `DEEPSEEK_API_KEY` 环境变量；只生成 `.md` 报告，不加 `--validation-html`。

---

## Part 3: 验收标准

### 3.1 AI 自检

| # | 检查项 | 通过标准 |
|---|---|---|
| A1 | DB 安全 | 修改 `tag_posts.py` 前已备份 `data/index.db` 到 `archive/` |
| A2 | 语法检查 | `python -m py_compile scripts/tag_posts.py` 通过 |
| A3 | JSON 检查 | 如配置文件未改可复核通过；如改动必须通过 |
| A4 | md-only | 不生成新的 validation HTML |
| A5 | 写入安全 | `TaggedData` 和 `data/index.db` 未写 |
| A6 | 无 floor 硬编码 | 不按 Floor 94/25/26/32 写专属分支 |
| A7 | API key 安全 | 未把 `DEEPSEEK_API_KEY` 写入任何文件 |

### 3.2 定点验收

| 样本 | 通过标准 |
|---|---|
| Floor 94 seed=20260605 | `customer_service` 在 `after_sales`，不在 `ride_comfort` |
| Floor 25 seed=20260604 | `driving_feel/steering_feel` 不重复；`acceleration_performance/acceleration` 不重复；数字后视镜不双计数 |
| Floor 25 seed=20260604 | engine noisy/harsh acceleration 有 `engine_noise` 或等价 target |
| Floor 26 seed=20260605 | `heated front seats` 不在 `practicality`，应在 `interior_build` 或 `ride_comfort` |
| Floor 32 seed=20260605 | `boot opening alarm` 不在 `practicality` |

### 3.3 回归验收

| # | 检查项 | 通过标准 |
|---|---|---|
| R1 | C6 Floor 25 长列表 | 不回退为低 target；主要对象仍覆盖 |
| R2 | C6 Floor 72 | Apple CarPlay dealer issue 仍归 `after_sales` |
| R3 | C6 Floor 33 | 800V/400V charging 仍归 `range_charging`，不归 `buying_process/competition` |
| R4 | C6 Floor 10/102 | future model / launch stage 仍归 `brand_perception` |
| R5 | Reddit/Volvo competition | 保留项仍有 >=2 车型证据 |
| R6 | 指标底线 | 两个 seed 中 Reddit/Volvo missing 维持 0；ProductReview 不出现大面积新增 missing |

### 3.4 用户验收

用户只需看 C6.1 的两个 `.md` 报告，重点确认：

1. Floor 94 售后服务是否归位。
2. Floor 25 长列表是否仍信息丰富，但重复减少。
3. Floor 26/32 的配置/提示音归类是否符合业务常识。
4. 是否可以进入 C-8B 历史重打方案讨论。

### 3.5 C-8B 进入闸门

C6.1 完成后仍不自动批准 C-8B。只有用户看过 C6.1 报告并确认结果可信，才单独提交 C-8B 重打范围、成本、耗时、备份和回滚方案。

---

## Part 4: 执行记录

### 4.1 实施摘要

执行日期：2026-06-04。

已按用户批准的 C6.1 范围实施，未进入 C-8B 历史重打。

实际改动：

- `scripts/tag_posts.py` 增加 C6.1 target 归一、二次路由和跨 topic 去重。
- `customer_service` 类售后/经销商检查回复优先归 `after_sales`。
- `heated front seats / heated_seats` 优先归 `interior_build`，不再进入 `practicality`。
- `boot opening alarm` 从 `practicality` 迁到 `tech_software`。
- `digital rear vision mirror` 优先保留在 `tech_software`，避免与 `interior_build` 双计。
- ProductReview 长列表中 `engine noisy / harsh acceleration` 补 `ride_comfort / engine_noise`，同时去掉泛化 `acceleration` 和 `driving_feel` 重复。

未改动：

- 未修改 `Originaldata/`。
- 未修改 `config/tag_rules.json`、`config/vehicle_registry.json`。
- 未修改 Web/API/schema。
- 未生成 HTML。
- 未写 `TaggedData` 或 `data/index.db`。

### 4.2 安全与校验

DB 备份：

- 修改 `scripts/tag_posts.py` 前已备份 `data/index.db` 到 `archive/index.db.c8a_v2_c61_before_20260604_170612`。

本地校验：

- `python -m py_compile scripts/tag_posts.py` 通过。
- `python -m json.tool config/tag_rules.json` 通过。
- `python -m json.tool config/vehicle_registry.json` 通过。
- 函数级模拟 5 个审计点全部通过。
- `data/index.db` 时间戳保持 `2026-06-01 18:36:36`，确认 dry-run 未写库。

### 4.3 Dry-run 报告

| 报告 | 用途 | ProductReview | Reddit | Volvo |
|---|---|---:|---:|---:|
| `reports/c8a_v2_dryrun_20260604_171707.md` | seed=20260604 定点回归 | 34/37（91.9%），missing=0 | 7/10（70.0%），missing=0 | 13/15（86.7%），missing=0 |
| `reports/c8a_v2_dryrun_20260604_171915.md` | seed=20260605 泛化复核 | 35/48（72.9%），missing=4 | 19/22（86.4%），missing=0 | 11/12（91.7%），missing=0 |

### 4.4 定点验收结果

| 样本 | C6.1 结果 |
|---|---|
| Floor 94 seed=20260605 | `customer_service` 已在 `after_sales`，`ride_comfort` 只保留 suspension/road noise |
| Floor 25 seed=20260604 | 保留丰富长列表 target；`engine_noise` 已补；`driving_feel/steering_feel` 与 `acceleration_performance/acceleration` 重复已去除 |
| Floor 25 seed=20260604 | `digital rear vision mirror` 仅保留在 `tech_software`；`heated_seats` 保留在 `interior_build`，不再污染 `ride_comfort` |
| Floor 26 seed=20260605 | `heated front seats` 已迁到 `interior_build`，`practicality` 只保留 boot/rear passenger space |
| Floor 32 seed=20260605 | `boot opening alarm` 已迁到 `tech_software`，`practicality` 只保留 front-seat headroom |

### 4.5 残余说明

seed=20260605 的 ProductReview 仍有 4 个 `missing_target`，分别偏向宽泛 `brand_perception / reliability_safety / interior_build` 证据口径，不属于 C6.1 已批准的 5 个定点问题。C6.1 不继续扩大范围处理这些残余，以避免在 C-8B 前继续追小样本过拟合。

当前建议：用户先验收两份 C6.1 `.md` 报告；若业务上认可，再单独审批 C-8B 全量重打方案。
