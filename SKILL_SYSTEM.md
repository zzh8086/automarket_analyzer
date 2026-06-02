# Skill 体系文档

> 最后更新：2026-06-02 | 版本：1.2 | last_audited: 2026-06-02 | 基于 2026-05-24 ~ 06-02 对话

## 一、设计哲学

### 1.1 核心原则

- **诊断优先于建设**：在不确定项目方案是否正确时，Skill 的首要职能是验证和诊断，而非加速实现
- **渐进式披露**：Reference Skill 的描述常驻上下文（轻量），完整内容仅在触发时加载
- **一个 Skill 只做一件事**：通过组合实现复杂工作流，避免"全家桶"式安装
- **CLAUDE.md 是最终知识沉淀**：Skill 负责发现，CLAUDE.md 负责记住

### 1.2 四层架构

```
Tier 0: CLAUDE.md Rules  →  自动生效的常驻规则（0 token 额外开销）
Tier 1: Reference Skills →  自动按需加载的领域知识/规范
Tier 2: Task Skills      →  手动触发的工作流（disable-model-invocation: true）
Tier 3: Agents           →  隔离上下文的繁重/冗长任务（context: fork）
Tier 4: Commands         →  快捷操作（低延迟、无状态）
```

### 1.3 技能分类

| Class | 类型 | 职能 | 示例 |
|-------|------|------|------|
| **A** | 诊断型 | 验证项目方案质量、发现盲区 | tag-coverage-analyzer |
| **B** | 建设型 | 辅助开发和实现 | python-conventions, test-generator |

---

## 二、完整清单

### 2.1 诊断型 Skill（Class A × 9）

#### Layer 1 — 标签体系诊断

| Skill | 要回答的问题 | 触发方式 |
|-------|-------------|---------|
| `tag-coverage-analyzer` | 19 个标签是否漏掉了重要讨论维度？ | "标签有没有盲区" |
| `sentiment-pattern-auditor` | 60正+73负的情感词是否够用？哪里有系统偏差？ | "情感判断有没有偏差" |
| `label-quality-evaluator` | AI/规则/subRatings 三源标签哪个最可靠？ | "AI 和规则打标哪个更准" |
| `tag-cooccurrence-analyzer` | 标签间关联是否合理？是否有该拆分的、该合并的？ | "哪些标签该合并" |

#### Layer 2 — 分析策略诊断

| Skill | 要回答的问题 | 触发方式 |
|-------|-------------|---------|
| `methodology-validator` | 三层深度框架的每个结论是否有数据支撑？四段论中"竞品怎么做"是否有对标数据？ | "分析结论是否有数据支撑" |

#### Layer 3 — 数据层诊断

| Skill | 要回答的问题 | 触发方式 |
|-------|-------------|---------|
| `schema-health-checker` | V2 架构在增长到 100K 行时会不会崩？JSON 列查询是否已是瓶颈？ | "数据库有没有性能问题" |
| `data-quality-auditor` | 去重策略是否造成数据丢失？数据源权重是否合理？ | "数据质量有没有问题" |

#### Layer 4 — Web 客户端诊断

| Skill | 要回答的问题 | 触发方式 |
|-------|-------------|---------|
| `api-contract-validator` | prototype-v5 的 mock 数据和真实 API 有多大差距？ | "mock 和真实 API 差多少" |
| `chart-business-mapper` | 每个图表是否回答了一个具体的业务问题？ | "哪些图表是纯展示" |

### 2.2 建设型 Reference Skill（Class B × 1）

| Skill | 自动触发条件 | 内容 |
|-------|-------------|------|
| `sqlite-query-patterns` | 写 SQL、查询 index.db 时 | 表结构速查、JSON 列查询、FTS5 全文搜索、常用 JOIN |

> **2026-06-02 清理**：
> - `python-conventions` → 降级为 `docs/python-conventions.md`（Document）。68 行中大部分与 PROJECT_CONTEXT.md §6 / CLAUDE.md 重复，按需查阅即可。
> - `analyzing-text-with-nlp` → 删除。触发词过宽（analyze/review/examine）、内容完全通用、项目不使用其引用的 nlp-text-analyzer 插件。
> - `tag-system-reference` → 已取消（2026-06-01），改为 `docs/tag-system.md`（Document）。

### 2.3 建设型 Agent（Class B × 2）

| Agent | 触发场景 | 模型/配置 |
|-------|---------|----------|
| `test-generator` | "生成测试"、"写 pytest" | sonnet, maxTurns=12 |
| `frontend-auditor` | "审计前端"、"检查无障碍" | sonnet, maxTurns=8 |

### 2.4 分析型 Skill（已有，从 competitive-intelligence 提升）

| Skill | 用途 | 来源 |
|-------|------|------|
| `analyzing-pricing` | 定价策略、竞品价格对标、支付意愿分析 | competitive-intelligence 子 skill |
| `analyzing-customers` | 用户画像、VOC、JTBD、痛点分析 | competitive-intelligence 子 skill |
| `market-research` | 行业分析、Porter's Five Forces、市场规模 | competitive-intelligence 子 skill |
| `competitive-intelligence` | 竞品监控、win/loss 分析、功能对标 | competitive-intelligence 子 skill |

### 2.5 可视化 Skill（已有）

| Skill | 用途 | 来源 |
|-------|------|------|
| `vega` | Vega-Lite 数据图表（柱状/折线/散点/热力图/雷达/词云） | markdown-viewer |
| `infographic` | 模板化信息图（KPI 卡片、时间线、SWOT、漏斗图） | markdown-viewer |
| `infocard` | 编辑风格的信息摘要卡片 | markdown-viewer |
| `mindmap` | 思维导图（头脑风暴、主题分解） | markdown-viewer |
| `data-analytics` | 数据管道架构图（PlantUML） | markdown-viewer |
| `graphviz` | DOT 语言有向图/无向图 | markdown-viewer |

### 2.6 前端 + 品牌 Skill（已有）

| Skill | 用途 |
|-------|------|
| `frontend-design` | 生产级前端界面（React/HTML/CSS） |
| `brand-guidelines` | Anthropic 品牌色和排版 |

### 2.7 内置 CLI Skill

| Skill | 用途 |
|-------|------|
| `code-review` / `review` | 代码审查 / PR 审查 |
| `security-review` | 安全审计 |
| `verify` / `run` | 验证变更 / 启动应用 |
| `claude-api` | Anthropic SDK 集成（非本项目 DeepSeek） |

---

## 三、安装与清理历史

### 3.1 安装记录

| 日期 | 操作 | 来源 | 结果 |
|------|------|------|------|
| 2026-05-24 | `npx skills add jeremylongshore/... --skill analyzing-text-with-nlp` | jeremylongshore/claude-code-plugins-plus-skills | 1 个 skill |
| 2026-05-24 | `npx skills add markdown-viewer/skills` | markdown-viewer/skills | 15 个 skill（后清理 10 个） |

### 3.2 清理记录

| 日期 | 删除/降级 | 理由 |
|------|----------|------|
| 2026-06-02 | `analyzing-text-with-nlp` → 删除 | 触发词过宽（analyze/review/examine）、内容完全通用、项目不使用其引用的 nlp-text-analyzer 插件 |
| 2026-06-02 | `python-conventions` → 降级为 `docs/python-conventions.md` | 68 行中大部分与 PROJECT_CONTEXT.md/CLAUDE.md 重复，改为按需 Document |
| 2026-05-25 | archimate, architecture, bpmn, canvas, cloud, iot, network, security, uml | markdown-viewer 全家桶中与汽车市场分析无关的软件架构图 skill |
| 2026-05-25 | posit-skills | R 语言工具（项目用 Python） |
| 2026-05-25 | 手写版 nlp-text-analyzer, vega, infographic | 被官方版本覆盖 |

### 3.3 Git 代理配置

```bash
git config --global http.proxy http://127.0.0.1:7897
git config --global https.proxy http://127.0.0.1:7897
```
后续 `npx skills add` 依赖此配置。

---

## 四、使用指南

### 4.1 诊断循环

```
触发诊断(Skill) → 解读结果(人判断) → 决定行动(Agent/Skill/手动) → 反馈验证
```

每轮三步，每步都需要人的判断。Skill 不能替你决策，只能让你看到原本看不到的东西。

### 4.2 日常节奏

**每次打开项目（5 分钟）：**
- 描述今天要做什么（自然语言即可）
- AI 自动加载相关 Reference Skill
- 如涉及 DB 查询，sqlite-query-patterns 自动确保 SQL 符合规范

**每次完成一个改动（10 分钟）：**
- 运行 `/simplify`（内置的 4 个并行审查 Agent）
- 前端改动：运行 `frontend-auditor`
- tag_posts.py 改动：运行 `label-quality-evaluator` 抽查

**每 5000 条打标或每周（30 分钟）：**
- 跑 Layer 1 诊断全序列（覆盖→情感→共现→质量）
- 有发现记录到 PROJECT.md
- 致命问题进入 Plan Mode

**每月回顾（1 小时）：**
- 全四层诊断
- methodology-validator 审查分析报告质量
- 评估 skill 体系本身（删除用不上的、新增缺失的）

### 4.3 严重度分流

| 发现严重度 | 行动 |
|-----------|------|
| **致命**（影响分析结论正确性） | 进入 Plan Mode |
| **高**（影响效率但结论正确） | 创建 Task，排入下周 |
| **中**（锦上添花） | 记录到 PROJECT.md |
| **低**（风格偏好） | 忽略或记录到 CLAUDE.md |

### 4.4 操作速查表

| 我遇到的情况 | 我应该做什么 |
|-------------|-------------|
| 准备做 --force-all 全量重打标 | 先跑 Layer 1 全部诊断 → 确认无误后执行 |
| 加了一个新标签 | tag-coverage-analyzer 检查是否重复 → tag-cooccurrence-analyzer 检查是否该合并 |
| 改动了 web/app.py | api-contract-validator 对比 prototype → frontend-auditor 完整审计 |
| 怀疑某个分析结论不可靠 | methodology-validator 溯源证据链 |
| 觉得项目方向可能偏了 | 全四层诊断 → 优先修复最底层问题 |
| 不知道今天该干什么 | 看最近一次诊断报告的"建议下一步" |
| 上下文 0.6M 告警 | 新开会话，从诊断报告摘要继续 |

---

## 五、Skill 决策流程（AI 内部判断 → 提议 → 用户决定）


### 5.1 三步流程

```
AI 接到任务
    │
    ▼
┌─────────────────────────────────────────────┐
│ Step 1: AI 内部快速判断                       │
│                                              │
│ ├─ 简单任务（改几行、修 bug）                 │
│ │   → ⛔ 不提 Skill，直接做                   │
│ │                                              │
│ ├─ 中等任务（多文件改动、新增端点）            │
│ │   → 检查已安装 Skill 是否够用                │
│ │   → 够用就默默用，不够也不主动搜              │
│ │                                              │
│ └─ 复杂任务（全新模块、大规模重构、质量审计）   │
│     → 评估是否需要新 Skill（见 Step 2）        │
└─────────────────────────────────────────────┘
    │ (仅复杂任务)
    ▼
┌─────────────────────────────────────────────┐
│ Step 2: AI 做 ROI 预估（内部，不出声）         │
│                                              │
│ 只在以下情况进入 Step 3（提议）：              │
│ ✅ 任务有明确的高质量社区 Skill 能覆盖        │
│ ✅ 该 Skill 的 Token 成本 < 不用它多花的 Token │
│ ✅ 该 Skill 是 Task/Agent 型（非 Reference）  │
│    （Reference Skill 常驻上下文，门槛高很多）  │
│ ❌ 否则：不提 Skill，直接做                    │
└─────────────────────────────────────────────┘
    │ (仅 ROI 判断通过时)
    ▼
┌─────────────────────────────────────────────┐
│ Step 3: AI 向用户提议（2-3 句话，不含糊）     │
│                                              │
│ "这个任务涉及 [具体场景]，社区有一个           │
│  [Skill 名称] 可以 [做什么]。                  │
│  Token 成本：[Reference 常驻 ~X 行 /           │
│  Task 按需 ~Y KB]。                           │
│  不用它我们也可以做，差别是 [具体对比]。       │
│  要不要装？"                                  │
│                                              │
│ → 用户决定：装 / 不装 / 先不装以后再说        │
│ → 任何 Skill 安装必须经过用户确认             │
└─────────────────────────────────────────────┘
```

### 5.2 Skill 评估标准（AI 内部判断用）

| 维度 | 评估问题 | 不提议的红线 |
|---|---|---|
| **必要性** | 这个任务不用 Skill，AI 能否在现有文档+上下文下完成？ | 如果"可以"，就不提议 |
| **Token ROI** | 安装 Skill 消耗的 Token vs 不用它多花的 Token | Reference Skill 门槛极高（每会话都加载）；Task Skill 门槛较低 |
| **匹配度** | Skill 解决的场景和我们当前任务**精确**一致吗？ | 泛泛的万能 Skill——永远是噪音 |
| **质量** | SKILL.md 是否清晰？有无维护？ | 无 description 或无触发条件 |
| **冲突** | 触发词是否与已有 Skill 或项目常用关键词重叠？ | 可能误触发 |
| **生命周期** | 这个 Skill 是一次性使用还是长期有用？ | 一次性使用 → 不安装，AI 手写替代 |

### 5.3 何时不提议 Skill

| 场景 | 理由 |
|---|---|
| 任务简单、AI 现有上下文足够 | Skill 的 Token 成本 > 收益 |
| 已有 Document 覆盖了相关知识 | 例如标签体系已有 `docs/tag-system.md`，不需要 Reference Skill |
| 一次性脚本/操作 | 安装 Skill 比执行任务本身还重 |
| Skill 是 Reference 型且 > 150 行 | 对上下文的持续挤占不可接受 |
| Skill 要求额外 API Key / 服务 | 增加运维复杂度 |
| "全家桶"类 Skill 集合 | 违反 S5，引入大量无关噪音 |
| 用户已表达不想频繁装 Skill | 尊重用户偏好（最高优先） |

### 5.4 已评估但不安装清单

| 日期 | Skill | 评估结论 | 理由 |
|------|-------|---------|------|
| 2026-06-01 | tag-system-reference | 不安装（改为 Document） | 标签定义是静态数据，放 `docs/tag-system.md`，不需要每会话加载 |

### 5.5 Skill 与 Document 互补原则

| | Document | Skill |
|---|---|---|
| **存什么** | 静态知识（WHAT）：系统是什么、表结构、标签定义 | 操作流程（HOW）：怎么查、怎么改、怎么验证 |
| **加载时机** | AI 按需 Read | Reference: 会话自动加载；Task/Agent: 触发时加载 |
| **Token 成本** | 仅读取时消耗 | Reference: 每次会话消耗；Task/Agent: 仅调用时 |
| **示例** | `docs/tag-system.md` = 19 个标签是什么 | `tag-coverage-analyzer` = 怎么检查标签有没有盲区 |

---

## 六、输出格式规范

### 6.1 诊断报告标准格式

所有 Class A 诊断型 Skill 必须产出以下格式：

```
【诊断结果】: <一句话结论>
【置信度】: 高/中/低
【发现的问题】:
  1. <具体问题> — <严重度> — <影响范围>
  2. ...
【未发现问题的领域】: <检查通过的方面>
【建议下一步】: <如果需要深入,推荐哪个诊断>
【需要人工判断】: <AI 无法判断的事项>
```

### 6.2 严重度定义

| 级别 | 定义 | 示例 |
|------|------|------|
| 致命 | 影响分析结论正确性 | 标签系统漏掉了一个占 15% 讨论量的话题 |
| 高 | 影响效率或精度 | 情感规则对 ride_comfort 的假中性率 30% |
| 中 | 优化建议 | 两个标签 Jaccard 相似度 0.55，值得讨论 |
| 低 | 风格偏好 | 字段命名不够一致 |

---

## 七、治理规则

### 7.1 Skill 生命周期

| 阶段 | 规则 |
|------|------|
| **引入** | 明确分类（Reference/Task/Agent/Command）；单 skill 安装，不用全家桶 |
| **验证** | 安装后触发一次 → 检查输出格式 → 确认与其他 skill 无冲突 |
| **使用** | 每次调用后评估：是否产出了可行动的结果？是否误触发？ |
| **淘汰** | 连续 3 次诊断结果为"未发现问题"→ 该 skill 对当前阶段无用 → 删除 |

### 7.2 新增 Skill 检查清单

- [ ] 确定类型：Reference / Task / Agent / Command
- [ ] Reference Skill: description 明确触发条件 + 排除条件
- [ ] Task Skill: `disable-model-invocation: true`
- [ ] Agent: 设置 `context: fork`（如输出冗长）、`maxTurns`、`permissionMode`
- [ ] SKILL.md < 200 行，详细内容放 `references/`
- [ ] `allowed-tools` 最小化（不写 `Bash(cmd:*)`）
- [ ] 与现有 skill 无触发词冲突

### 7.3 CLAUDE.md 协同

- 诊断 Skill 的发现如果反复出现 → 升级为 CLAUDE.md 规则
- 每条规则注明来源（哪个诊断发现、日期）
- 规则从错误中生长，不预先设计

---

## 八、已知局限

1. **诊断不等于决策**：Skill 可以说"标签 A 和 B 重叠度 85%"，但只有人知道合并后会不会丢失重要的业务区分
2. **诊断需要数据量**：少于 1000 条数据时，统计诊断结论不可靠
3. **Skill 越多，噪音越大**：定期清理无效 skill
4. **competitive-intelligence 剩余 8 个子 skill** 仍在 `.claude/skills/competitive-intelligence/` 嵌套目录中，未被系统识别，可按需手动提升
5. **agent 目录下的 `infographic` 和 `vega`** 仅存在于 `.agents/skills/`，与 `.claude/skills/` 中的 skill 通过 symlink 关联。清理后已移除。
6. **`tag-system-reference` Skill 已取消**（2026-06-01），改为 `docs/tag-system.md` Document。理由：标签定义是 19 行静态数据，不需要每次会话自动加载。

---

## 九、未来待办

| # | 事项 | 优先级 |
|---|------|--------|
| 1 | ~~创建 `tag-system-reference`~~ → 已取消，改为 `docs/tag-system.md` Document (2026-06-01) | — |
| 2 | 审查 competitive-intelligence 剩余 8 个子 skill，按需提升 | 低 |
| 3 | 安装 Plotly 相关 skill（或决策迁移到 Vega-Lite） | 待 chart-business-mapper 诊断后决定 |
| 4 | 运行首轮全四层诊断，验证 skill 体系有效性 | 高 |
| 5 | 根据诊断结果调整 skill 清单（增/删/改） | 持续 |
