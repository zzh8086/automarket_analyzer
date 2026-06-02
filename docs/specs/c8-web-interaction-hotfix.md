# SPEC-002: C-8 Web 交互恢复热修复

| 字段 | 值 |
|---|---|
| 状态 | Implemented，待用户页面验收 |
| 创建 | 2026-06-02 |
| 触发问题 | Phase 2 L3 重定向完成后，Web 图表不显示、导航/图标点击无反应 |
| 报错 | `prototype-v7.html:2377 Uncaught SyntaxError: Invalid or unexpected token`，随后 `navigate is not defined` |
| 范围 | 仅前端静态页面语法修复与基础交互验证 |

## 实施结果摘要（2026-06-02）

| 项目 | 结果 |
|---|---|
| 修改文件 | `web/static/prototype-v7.html` |
| 修复点 | cluster 抽屉中 feature 点击项的 JS 字符串转义错误 |
| 脚本语法检查 | 通过，`script 1: ok` |
| Web 契约测试 | 通过，59 passed |
| 本地页面 | `http://127.0.0.1:8080/` 可访问 |

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第一部分：业务层（给你看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 1. 问题是什么？

当前 Web 页面不是数据分析结果坏了，而是前端脚本在加载时被一个语法错误中断。

直接后果：

- 首页图表不显示
- 顶部导航点击无反应
- Battlecard / Market Insights / Quote Bank 无法切换
- 所有依赖 JavaScript 的图标、卡片、抽屉点击都失效

浏览器先报第 2377 行语法错误；因为整段脚本没有成功执行，所以后续定义的 `navigate()` 函数不存在，才继续出现 `navigate is not defined`。

## 2. 做完后是什么样？

修复完成后，用户用浏览器打开页面，应看到：

- Overview 首页图表正常出现
- 顶部四个入口 Overview / Battlecard / Market Insights / Quote Bank 可切换
- 首页 KPI 卡片、痛点列表、cluster 抽屉可点击
- Phase 2 新增的“关键配置痛点”列表可展示
- F12 Console 不再出现 `Invalid or unexpected token` 和 `navigate is not defined`

## 3. 不做什么？

- 不改数据库
- 不改 `tag_posts.py`
- 不改 AI prompt
- 不改 API 数据口径
- 不碰 `Originaldata/`
- 不修 C-8 其他数据可信度问题，如 competition、intent、persona、overview 性能、sentiment_targets

## 4. 修复优先级

- **MUST**: 修复 `prototype-v7.html` 第 2377 行附近的字符串转义错误，让整段脚本能正常解析。
- **MUST**: 验证页面内联脚本没有语法错误。
- **MUST**: 运行 Web 契约测试，因为本文件依赖 API 返回的 Phase 2 `features` 字段展示。
- **SHOULD**: 人工浏览器验证导航和抽屉点击恢复。

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第二部分：技术层（给 AI 看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 5. 根因判断

新增的 cluster 抽屉 feature 列表中，HTML 字符串拼接包含如下模式：

```js
html += '<li onclick="closeDrawer();openDrawer(\\'feature\\',\\''+f.canonical_key+'\\')" ...>'
```

该代码位于单引号 JS 字符串内部，但使用了 `\\'`。浏览器会把 `\\` 解析为反斜杠字符，随后的 `'` 结束字符串，导致 `Invalid or unexpected token`。

因为错误发生在全局脚本解析阶段，后续函数声明都不会注册，包括 `navigate()`、`openDrawer()`、渲染函数和图表初始化逻辑。

## 6. 修复方案选项

### 方案 A：最小转义修复

把 `\\'` 改为 `\'`，保持原字符串拼接结构。

优点：

- 改动最小
- 风险最低
- 能最快恢复页面

缺点：

- 仍保留复杂的内联 onclick 字符串拼接，后续类似错误还可能发生

### 方案 B：改用模板字符串

把该 `<li>` 拼接改成模板字符串：

```js
html += `<li onclick="closeDrawer();openDrawer('feature','${f.canonical_key}')" ...>`;
```

优点：

- 可读性更好
- 更符合文件中已有写法

缺点：

- 如果 `canonical_key` 未来出现特殊字符，仍需要转义防护

### 方案 C：去掉内联 onclick，改为事件绑定

生成 `data-feature-key`，渲染后统一绑定点击事件。

优点：

- 结构最稳
- 从根上减少引号转义问题

缺点：

- 改动较大
- 对当前热修复来说超出必要范围

## 7. 推荐方案

推荐 **方案 B：改用模板字符串**。

理由：

- 当前文件大量使用模板字符串生成 HTML，风格一致。
- 改动仍然只在一个小代码块内。
- 比继续堆叠反斜杠更容易肉眼检查。

## 8. 验收方式

技术验收：

- 使用 Node 对 `prototype-v7.html` 内联脚本做语法检查，结果应为 `script 1: ok`
- 运行 `python -m pytest web/test_contract.py -v`

用户验收：

- 打开 Web 页面
- F12 Console 没有上述两个报错
- 点击顶部导航能切换页面
- 首页图表能显示
- 点击首页痛点或 KPI 卡片能打开右侧抽屉

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第三部分：审批点（请你确认）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 9. 请审批

是否同意按 **方案 B：改用模板字符串** 做这个热修复？

审批通过后，只修改：

- `web/static/prototype-v7.html`

验证：

- 前端脚本语法检查
- `web/test_contract.py`
