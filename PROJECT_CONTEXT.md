# PROJECT_CONTEXT.md — 项目通用上下文
# 任何 AI 编程工具首次打开项目时应先读此文件（读完即可工作，约 150 行）
# ⚠️ 状态查询止步规则：用户问"项目处于什么阶段/当前状态/接下来做什么"时，
#    本文档是唯一需要读的文件，不要再读 docs/*.md / SKILL_SYSTEM.md 等子文档。
#    仅当用户追问具体细节时才按需查阅对应文档。

## 1. 项目是什么
中高端 SUV 用户洞察仪表盘。系统自动采集澳洲汽车论坛（Whirlpool、Reddit、
ProductReview）上的真实用户讨论，通过 AI 分析提取用户对车辆配置、定价、竞品的
结构化看法，为产品研发提供数据驱动的配置决策依据。

- 市场：澳洲（~9.5 万条有效内容），泰国架构已预留
- 覆盖：EV + ICE + Hybrid + PHEV（不区分动力类型）
- 核心命题：$55K-85K 中型 SUV 买家 EV/ICE 是同一群人
- 分析框架：L1 描述 → L2 解释 → L3 预测
- 输出框架：用户说 → 这意味着 → 竞品怎么做 → 建议配置

## 2. 用户是谁
- 汽车产品市场分析师，不是软件工程师
- 不读代码，用"看页面/看数据/看常识"验证结果
- 技术方案由 AI 设计，用户只审"改动范围是否合理"
- 讨论方案时 AI 应列出选项+利弊+推荐，等用户确认后再动手

## 3. 当前阶段（截至 2026-06-02）
- ✅ C-7 全部完成：Web 仪表盘 10 接口接入真实数据
- ✅ Phase 2 L3 重定向解冻完成：50 canonical keys / 36.8% 覆盖 / 335 行 summary
- ✅ Phase 2 后 Web 回归已修复：图表/导航脚本恢复；Battlecard 车型选择已限定为 Configdata 中有配置参数的 8 车型
- ⏸️ C-8A 初版样本 dry-run 已完成但未通过，暂停 C-8B 历史重打：
  - 已备份 `data/index.db` 到 `archive/index.db.c8_before_20260602_173724`
  - 已收紧 competition 规则 + prompt，并新增真实 dry-run 摘要模式
  - 3 样本 DeepSeek dry-run 未写 `TaggedData` / `data/index.db`
  - 结论：prompt-only 不足；大量 rule-sufficient 帖子绕过 AI，intent 仍坍缩到 info_sharing，sentiment_targets 仍不足
  - 下一步：C-8A 第二轮应设计 AI enrichment pass（让高信号/高风险 rule-sufficient 帖子也进入 AI 补 intent/targets/mentions），通过样本验证后再进入 C-8B
- ⏳ C-8 数据可信度修复（5 子任务）：
  1. competition 标签 82.3% 假阳性修复
  2. intent 80.8% info_sharing 坍缩修复
  3. persona 91% 为空 → 抽样验证
  4. overview 3.6s 性能优化
  5. sentiment_targets prompt 优化
- ⏳ Phase 3 / C-9：价格历史录入 + ICE/Hybrid/PHEV 配置补充
- 长期：泰国市场数据接入

## 4. 核心规则

### 数据安全（不可违反）
1. 修改 tag_posts.py 前必须备份 data/index.db
2. 禁止修改 Originaldata/ 中的任何文件
3. DEEPSEEK_API_KEY 仅通过环境变量传入，不写入任何文件

### 数据库
4. content_units 查询必须带 WHERE quality_flag='normal'
5. 新增表/列必须同步更新 config/schema_v2.sql
6. Web 层只读连接；tag_posts.py 是唯一写入入口

### 代码质量
7. 改 API 端点后必须跑 web/test_contract.py
8. 改 AI prompt 后先在 3 个 sample 文件上验证再全量
9. 一次性脚本用完移入 archive/scripts/，不留在根目录

### 开发流程
10. 文档先行：先写三段式规格文档（docs/specs/）→ 用户审批 Part 1+3 →
    审批通过前不写代码 → 实施 → AI 自检 → 用户验证 → 更新 project-overview.md
    规格模板参考：docs/specs/SPEC_TEMPLATE.md（待创建）

### Claude Code / Codex 交替开发约定
11. `PROJECT_CONTEXT.md` 是两套 AI 的共享事实入口；Codex 另读 `AGENTS.md`，Claude Code 另读 `CLAUDE.md`。
12. 共享进度只写入 `PROJECT_CONTEXT.md`、`docs/project-overview.md`、`docs/project-history.md` 或对应 `docs/specs/`；不要把阶段事实只留在单一工具的对话里。
13. 开始任务前先看 `git status --short`；如发现未提交改动，默认视为另一工具或用户的工作，不得回退或覆盖。
14. 结束阶段性工作前必须更新相关规格/总览/历史文档，并在用户确认后创建 git checkpoint。
15. 重大口径变更遵循同一套文档先行流程；Claude 与 Codex 不各自维护冲突版本。

## 5. 数据文件速查
| 路径 | 说明 | 状态 |
|------|------|------|
| data/index.db | SQLite V2.3, ~228MB, ~98K content_units | 核心数据库 |
| Originaldata/ | 原始爬虫数据，52 个 JSON，170MB | 只读 |
| TaggedData/ | 打标后输出（含 tags 字段） | V3 prompt 全量完成 |
| Configdata/ | 车型配置 YAML，8 车型/28 版本（全 EV） | 已入库 |
| archive/ | 旧配置 + 一次性脚本 + DB 备份 | 归档目录 |

## 6. 常用命令
```bash
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
$PY scripts/tag_posts.py                      # 增量打标
$PY scripts/tag_posts.py --dry-run            # 预览
$PY scripts/tag_posts.py --force f1.json      # 重打指定文件
$PY -m uvicorn web.app:app --host 0.0.0.0 --port 8080   # 启动 Web
$PY -m pytest web/test_contract.py -v         # 契约测试（当前 59 项）
$PY scripts/build_feature_map.py --dry-run    # Feature 映射预检
$PY scripts/build_feature_map.py --apply      # Feature 映射入库
$PY scripts/voc_benchmark.py --eval           # VOC 评估
```

## 7. 已知风险（Top 5）
| # | 问题 | 影响 | 应对 |
|---|------|------|------|
| 1 | affected_feature 7,802 distinct 值，长尾极重 | 长尾无法全量结构化 | Phase 2 已建 canonical+raw；头部 36.8% 可量化 |
| 2 | vehicle_prices 空 | 价格-功能置换冻结 | Phase 3/C-9 录入 |
| 3 | competition 82.3% 假阳性 | competition 标签不可信 | C-8 规则层加 ≥2 车型门控 |
| 4 | intent 80.8% info_sharing 坍缩 | 用户旅程分析不可用 | C-8A 初版 prompt-only dry-run 未通过；下一步需 AI enrichment pass |
| 5 | persona 91% 为空 | 用户画像分析不可用 | C-8 抽样验证 |

## 8. 最近决策（5 条）
- #66 Phase 2 canonical+raw 已实现：50 keys / 36.8% 覆盖 / cluster+feature API
- #65 文档体系重构：CLAUDE.md 200 行 + 10 份子文档
- #62 C-7 前端遗漏修复：8 处 mock→async DataAdapter
- #63 Quote API 分页 5000 + sentiment 真实聚合
- #61 affected_feature 7,802 distinct → 需两层架构（canonical + raw）

全部 66 条决策见 docs/decisions/INDEX.md。

## 9. 参考书架（仅在当前任务明确需要时查阅）
以下文档是完整参考手册。除非当前任务明确涉及对应领域，否则不需要读。
- docs/project-overview.md — 10 个分析目标详述、三种工作模式（当你需要确认分析目标时）
- docs/architecture.md — 数据库完整 DDL、架构设计（当你需要改表结构时）
- docs/tag-system.md — 19 标签完整定义和边界规则（当你需要定义或修改标签时）
- docs/decisions/INDEX.md — 66 条完整决策记录（当你在提出方案前需要检查历史决策时）
- docs/dev-guide.md — 详细命令、路径、故障排查（当你遇到环境/命令问题时）
- docs/api-spec.md — API 契约完整定义（当你需要改或新增 API 端点时）
- docs/data-sources.md — 数据源详细描述（当你需要处理新数据源时）
- docs/specs/ — 新功能开发前的三段式规格文档（当你需要开始新功能开发时）
