# Python 编码规范

> 本文档从 Reference Skill `python-conventions` 降级而来（2026-06-02）。
> 原 Skill 内容 68 行，大部分与 PROJECT_CONTEXT.md §6 / CLAUDE.md 重复，改为按需查阅的 Document。
> 仅在写 Python 代码时按需读取。

## 环境

- Python 3.12.10 @ `C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe`
- 依赖：`openai`, `pyyaml` (tag_posts.py)；`uvicorn`, `fastapi` (web/)
- DEEPSEEK_API_KEY 仅通过环境变量传入，不写入任何文件

## 代码结构

| 规则 | 内容 |
|------|------|
| C1 | 配置文件是纯数据（JSON/YAML），不含逻辑。脚本读配置，不修改配置。 |
| C2 | 每个脚本单一职责。不要再往 tag_posts.py 塞更多功能。 |
| C3 | 一次性实验脚本用完移入 `archive/scripts/` 或直接删除。 |
| C5 | 新功能必须同步考虑 EN/中文 双语覆盖。 |
| C6 | 性能敏感操作（全量重打标）必须先在小样本上验证。 |

## Import 和路径约定

```python
# DB 路径 — 使用项目根目录相对路径
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'index.db')

# Python 可执行文件
PY = "C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
```

## 错误处理

- A5: AI 调用失败必须写入 `ai_errors.log`，不能静默跳过
- 仅在系统边界处校验（用户输入、外部 API）
- 不要为内部不可能发生的场景加错误处理

## 注释与 Docstring

- 默认：不写注释。命名清晰即是解释。
- 仅在"为什么这么做"不显然时才加注释（隐藏约束、workaround、意外行为）
- 不写多段 docstring。最多一行。
- 注释中不引用任务编号、PR 编号或"被 X 使用"。

## 打标流水线命令

```bash
PY tag_posts.py                  # 增量打标（未打标的新文件）
PY tag_posts.py --dry-run        # 预览
PY tag_posts.py --force xxx.json # 重打指定文件
PY tag_posts.py --force-all      # 全量重打（13-15h，自动备份 index.db）
PY tag_posts.py --update-index   # 仅重建 index.db
PY tag_posts.py --skip-ai        # 仅规则层，跳过 AI
```

- 规则 D4: `--force-all` 自动备份到 `archive/index.db.YYYYMMDD`
- 规则 D5: Prompt hash + 模型版本记录在 source_metadata
- 规则 A4: 新 prompt 先在 3 个 sample 文件上验证，再 `--force-all`
