# 中高端SUV用户洞察系统 (V3)

## CLAUDE.md / 子文档分工原则

| CLAUDE.md（本文件，Tier 0 自动加载） | 子文档（Tier 1 按需读取） |
|---|---|
| 行为规则、开发约定、协作偏好 | 设计方案、架构详述、数据源描述 |
| 当前阶段概要 + 文档索引 | 完整标签定义、API 契约、历史决策 |
| 配置/脚本/命令速查 | 技术方案、DDL 详情、原型设计理由 |

## 用户角色声明（AI 必读）

- 用户是**汽车产品市场分析师**，不是软件工程师
- 用户不读代码，用"看页面/看数据/看常识"验证结果
- 技术方案由 AI 设计，用户只审"改动范围是否合理"
- 与用户交流用**中文**（硬性全局规则），技术文档可中英混合
- 用户明确说"需要讨论方案"时，列出选项+利弊+推荐，等用户确认后再动手

## 文档先行流程（硬规则，2026-06-01 确立）

1. 用户表达业务意图
2. AI 探查代码/数据现状（仅复杂任务才做 Skill ROI 判断）
3. AI 写三段式规格文档（`docs/specs/`）：Part 1 业务层 + Part 2 技术层 + Part 3 验收标准
4. 用户审批 Part 1（业务意图+边界+优先级）和 Part 3（验收标准）
5. **审批通过前，AI 不写任何代码**
6. 实施完成后，AI 先自检（Part 3 AI 部分），再让用户验证（Part 3 用户部分）
7. 全部验收通过后，更新 docs/project-overview.md + docs/decisions/INDEX.md

规格文档模板：`docs/specs/SPEC_TEMPLATE.md`（待创建，当前参见 `C:\Users\ca_zh\.claude\plans\api-typed-cray.md` §五）

## AI 行为约束（硬规则）

### 数据安全
- 修改 tag_posts.py 前必须备份 data/index.db
- 禁止修改 `Originaldata/` 中的任何文件
- 配置文件只读，脚本不修改配置
- `DEEPSEEK_API_KEY` 仅通过环境变量传入，不写入任何文件

### 数据库
- 涉及 content_units 的查询必须 `WHERE quality_flag='normal'`
- 新增表/列必须同步更新 config/schema_v2.sql
- Web 层只读连接；tag_posts.py 是唯一写入入口
- FTS5 搜索必须 `JOIN content_units ON rowid WHERE quality_flag='normal'`

### 代码质量
- 改 API 端点后必须跑 `web/test_contract.py`（55 项全绿）
- 改 AI prompt 后先在 3 个 sample 文件上验证，再全量
- 一次性脚本用完移入 `archive/scripts/`，不留在根目录
- 每个重大决策写入 `docs/decisions/`，更新 INDEX.md

### Agent 协作
- 子 Agent 完成后必须 Review：独立审查其工作，验证执行结果
- 后台任务启动必须验证：确认任务真正开始执行且无启动错误
- 大型任务分阶段串行推进：分析目标→UI/UX→软件架构→代码实现
- 上下文超限（>0.6M tokens）时主动提醒用户

### Skill 使用
- "先判断、再提议、你确认"：AI 内部判断 ROI → 觉得值得才提议 → 用户决定装不装
- 简单/中等任务直接做，不提 Skill
- 仅复杂任务且 ROI 明显为正时才向用户提议
- 任何新 Skill 安装必须经过用户确认
- Reference Skill 门槛极高，原则上不新增
- 不安装"全家桶"类 Skill 集合
- Skill 体系详见 `SKILL_SYSTEM.md`

## 项目概述

为豪华品牌中高端中型SUV产品线做市场分析，**覆盖所有动力类型**（EV + ICE + Hybrid + PHEV），核心市场**澳洲**（已有数据）+ **泰国**（待数据接入）。从论坛帖子和经销商反馈中提取用户洞察，输出产品配置建议。

核心命题：澳洲 $55K-85K 中型 SUV 买家——无论 EV 还是 ICE——是同一群人。ICE 数据是 EV 洞察的必要补充。

分析框架（三层深度 L1→L2→L3）、输出框架（四段论）、10 个分析目标详见 `docs/project-overview.md`。

## 文档索引

| 文档 | 主读者 | 何时读 |
|------|--------|--------|
| `README.md` | 用户 | 新会话开始时 |
| `docs/project-overview.md` | 用户 | 确认项目方向时 |
| `docs/tag-system.md` | 共用 | 定义/修改标签时 |
| `docs/architecture.md` | AI | 改架构/DB/API 时 |
| `docs/data-sources.md` | AI | 处理新数据时 |
| `docs/api-spec.md` | AI | 改/新增 API 时 |
| `docs/dev-guide.md` | AI | 执行任何操作时 |
| `docs/decisions/INDEX.md` | AI | 每次会话（防止重提被否决方案） |
| `docs/specs/` | 共用 | 新功能开发前 |
| `SKILL_SYSTEM.md` | AI | Skill 管理时 |

## 数据文件

| 路径 | 说明 | 状态 |
|---|---|---|
| `Originaldata/` | 原始爬虫数据（52个JSON，只读） | 170 MB，澳洲 3 平台 |
| `TaggedData/` | 打标后输出（含tags字段） | V3 prompt 已全量打标 |
| `data/index.db` | SQLite V2.2 数据库 | ~98K content_units, ~228 MB |
| `Configdata/` | 车型配置 YAML（8车型/28版本，全 EV） | 已入库 vehicle_specs |
| `archive/` | 归档：旧配置 + 一次性脚本 + DB 备份 | 含已归档脚本 |

## 数据库 V2.2 核心表

| 表 | 行数 | 说明 |
|---|---|---|
| `content_units` | 98,036 | 核心内容表（含 quality_flag: normal 95,057） |
| `content_topics` | 245,931 | 话题标签（含 topic_metadata JSON: sentiment_targets） |
| `content_mentions` | 49,034 | 车型提及（含 mention_metadata JSON） |
| `need_statements` | 24,667 | VOC 需求提取 |
| `topic_clusters` | 33 | 业务主题聚类（slug 稳定键，sentiment_json 4维） |
| `vehicle_specs` / `vehicle_variants` | 8 / 28 | 车型/版本配置 |
| `vehicle_prices` / `feature_discussion_summary` | 0 / 0 | 待 C-9 填充 |

完整 DDL 见 `config/schema_v2.sql`。设计理由见 `docs/architecture.md`。

## 标签体系 V3（19 标签，powertrain-agnostic）

| 分类 | 标签 | 市场 | 说明 |
|---|---|---|---|
| 价格价值 | price_value, fbt_lease | au/th, au | TCO/残值/保险；FBT豁免/novated lease |
| 产品体验 | range_charging**[EV]** | au/th | 续航/电池/充电。ICE油耗→fuel_efficiency |
| 产品体验 | driving_dynamics, ride_comfort | au/th | 操控/转向/油门 vs 悬挂/NVH/座椅 |
| 产品体验 | fuel_efficiency, interior_build | au/th | ICE油耗+EV能耗；内饰材质/做工 |
| 产品体验 | tech_software, practicality | au/th | 车机/OTA/ADAS；后备箱/拖拽/座椅 |
| 可靠安全 | reliability_safety | au/th | ANCAP/耐久性/电池衰减 |
| 售后服务 | after_sales | au/th | 维修/保养/配件/保修/经销商 |
| 品牌市场 | brand_perception, competition | au/th | 品牌信任/中国品牌接受度；车型对比 |
| 购买决策 | buying_process, purchase_motivation | au/th | 下单/交车/试驾/贷款/保险 |
| 市场特有 | au_conditions, au_policy | au | 澳洲路况/高温；ADR/LCT/补贴 |
| 市场特有 | th_conditions, th_policy | th | 泰国（数据待接入） |
| 其他 | delivery_tracking, off_topic | au, au/th | 船期追踪（Whirlpool特有）；水帖 |

完整定义、边界规则、情感模式见 `docs/tag-system.md`。

## 配置文件

| 文件 | 版本 | 说明 |
|---|---|---|
| `config/tag_schema.json` | V3 | 19 标签定义（powertrain-agnostic） |
| `config/tag_rules.json` | V3.1 | 21 关键词规则 + 95正+105负 sentiment_patterns |
| `config/vehicle_registry.json` | V2 | 54 车型 × 双市场 |
| `config/vehicle_specs_schema.yaml` | V2 | 56 标准配置名 + feature_aliases |
| `config/source_metadata_schemas.json` | V2 | 4 种 source_type JSON 约定 |
| `config/schema_v2.sql` | V2.2 | 完整 DDL |
| `config/market_lens_config.json` | V1 | 条件/服务→cluster 映射（按 slug） |

## 脚本速查

```bash
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"

# 打标
$PY scripts/tag_posts.py                  # 增量处理
$PY scripts/tag_posts.py --dry-run        # 预览
$PY scripts/tag_posts.py --force f1.json  # 重打指定文件
$PY scripts/tag_posts.py --force-all      # 全量重打（~13-15h，自动备份DB）

# 配置导入 & 校验
$PY scripts/load_configdata.py            # Configdata YAML → DB
$PY scripts/validate_tags.py              # 标签枚举校验

# VOC 评估
$PY scripts/voc_benchmark.py --eval       # 主题覆盖评估

# Web
$PY -m uvicorn web.app:app --host 0.0.0.0 --port 8080
$PY -m pytest web/test_contract.py -v     # 55 项契约测试
```

详细命令、路径、故障排查见 `docs/dev-guide.md`。

## 当前阶段

- ✅ **文档体系重构**（2026-06-01）：8 步完成。CLAUDE.md 1000+→200 行，10 份子文档，根目录 9 文件，config/scripts/data/logs/archive 分类
- ✅ C-1 ~ C-7 全部完成（数据打标、聚类、Web 平台、前端对接）
- ✅ C-7 前端遗漏修复（2026-06-01：8 处 mock→API + API 增强）
- ⏳ **Phase 2 L3 重定向解冻**：规格文档已写（`docs/specs/phase2-l3-unfreeze.md`），决策 P2-1 方案 D 推荐，**待用户审批 Part 1 + Part 3**
- ⏳ **C-8**：tag_posts.py 拆分 + intent 优化 + persona 验证（Phase 2 完成后）

详细阶段计划见 `docs/project-overview.md`。

## 已知局限与风险（Top 5）

| # | 问题 | 影响 | 应对 |
|---|------|------|------|
| 1 | affected_feature 7,802 distinct 值，长尾极重 | L3 量化不可用 | Phase 2 两层架构（canonical + raw） |
| 2 | vehicle_prices / feature_discussion_summary 空 | L3 #B/#E/#H 冻结 | C-9 填充 + canonical mapping |
| 3 | competition 82.3% 假阳性（规则层裸词误触） | competition 标签不可信 | C-8 规则层加 ≥2 车型门控 |
| 4 | intent 80.8% info_sharing 坍缩 | 用户旅程分析不可用 | C-8 prompt 优化；前端标注"Beta" |
| 5 | persona 91% 为空 | 用户画像交叉分析不可用 | C-8 抽样验证；cluster 已覆盖使用场景 |

完整风险表见 `docs/project-overview.md`。

## 关键技术决策（最近 10 条）

| # | 决策 | 日期 |
|---|------|------|
| 65 | 文档体系重构：CLAUDE.md 200行 + 10份子文档 + 根目录清洁 | 2026-06-01 |
| 58 | Plotly 容器 `overflow: hidden` 绝不可移除 | 2026-05-31 |
| 59 | 月份 x 轴用月份名称 + `type:'category'` | 2026-05-31 |
| 60 | Phase 2 三阶段执行框架（C-7→L3解冻→数据可信度） | 2026-06-01 |
| 61 | affected_feature 7,802 distinct → 需两层架构 | 2026-06-01 |
| 62 | C-7 前端遗漏修复：8 处 mock→async DataAdapter | 2026-06-01 |
| 63 | Quote API 分页 5000 + sentiment 真实聚合 | 2026-06-01 |
| 64 | `.draglayer{pointer-events:none}` 在 Plotly 2.35 阻断 click | 2026-06-01 |
| 53 | L3 四段论第 4 段重定向为"体验/成本/服务痛点" | 2026-05-30 |
| 55 | C-7 app.py V2.0 重写（删 V1 browse/*） | 2026-05-30 |
| 57 | C-7 完成：10 端点 + 55 契约测试全绿 | 2026-05-30 |

全部 64 条决策见 `docs/decisions/INDEX.md`。
