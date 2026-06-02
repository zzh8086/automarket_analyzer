# AGENTS.md — Codex CLI 项目规则

## 文档读取规则
- 必读：PROJECT_CONTEXT.md（约 150 行，项目全貌自包含）
- 按需：docs/*.md（仅在当前任务明确需要时查阅，PROJECT_CONTEXT.md §9 标注了每份文档的查阅时机）
- 不要在首次会话时递归读取所有子文档

## 语言
与本用户的所有对话使用中文。

## 用户角色
用户是汽车产品市场分析师，不读代码，用业务语言验证结果。
详见 PROJECT_CONTEXT.md §2。

## 核心规则（安全网摘要，完整版见 PROJECT_CONTEXT.md §4）

### 数据安全
1. 修改 tag_posts.py 前必须备份 data/index.db
2. 禁止修改 Originaldata/ 中的任何文件
3. DEEPSEEK_API_KEY 仅通过环境变量传入，不写入任何文件

### 数据库
4. content_units 查询必须带 WHERE quality_flag='normal'
5. 新增表/列必须同步更新 config/schema_v2.sql
6. Web 层只读；tag_posts.py 是唯一写入入口

### 代码质量
7. 改 API 端点后必须跑 web/test_contract.py
8. 改 AI prompt 后先在样本上验证再全量
9. 一次性脚本用完移入 archive/scripts/

## 开发流程
文档先行：先写规格文档 → 用户审批 → 审批通过前不写代码。
完整流程和模板见 PROJECT_CONTEXT.md §4 规则 10。

## 讨论方案时
列出选项 + 利弊 + 推荐，等用户确认后再动手。
