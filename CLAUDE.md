# Claude Code 专属规则

## 项目共享上下文
请先阅读 PROJECT_CONTEXT.md 获取完整的项目上下文、当前阶段、核心规则和技术决策。

## 中文对话
与本用户的所有对话使用中文（全局硬规则，详见 ~/.claude/CLAUDE.md）。

## 文档先行流程
1. 用户表达业务意图 → AI 探查代码/数据现状（仅复杂任务做 Skill ROI 判断）
2. AI 写三段式规格文档（docs/specs/）：Part 1 业务层 + Part 2 技术层 + Part 3 验收标准
3. 用户审批 Part 1（业务意图+边界+优先级）和 Part 3（验收标准）
4. **审批通过前不写任何代码**
5. 实施完成后 AI 自检（Part 3 AI 部分）→ 用户验证（Part 3 用户部分）
6. 全部验收通过后更新 docs/project-overview.md + docs/decisions/INDEX.md

规格模板参考：docs/specs/SPEC_TEMPLATE.md（待创建）

## Agent 协作
- 子 Agent 完成后必须 Review：独立审查其工作，验证执行结果
- 后台任务启动必须验证：确认任务真正开始执行且无启动错误
- 大型任务分阶段串行推进：分析目标 → UI/UX → 软件架构 → 代码实现
- 上下文超限（>0.6M tokens）时主动提醒用户

## Skill 使用
- "先判断、再提议、你确认"：AI 内部判断 ROI → 觉得值得才提议 → 用户决定装不装
- 简单/中等任务直接做，不提 Skill；仅复杂任务且 ROI 明显为正时才提议
- 任何新 Skill 安装必须经过用户确认
- Reference Skill 门槛极高，原则上不新增
- 不安装"全家桶"类 Skill 集合
- 当前唯一 Reference Skill：`sqlite-query-patterns`（89 行，查询模式独有）
- Python 编码规范已降级为按需 Document → `docs/python-conventions.md`
- Skill 体系详见 SKILL_SYSTEM.md
