# SPEC-003: Battlecard 车型选择范围修复

| 字段 | 值 |
|---|---|
| 状态 | Implemented，待用户页面验收 |
| 创建 | 2026-06-02 |
| 触发问题 | Battlecard 页面可选车型包含所有帖子中提及过的车型 |
| 目标 | Battlecard 只展示 Configdata 中有具体配置参数的车型 |
| 范围 | Web 前端车型筛选，必要时补充 API 查询参数与契约测试 |

## 实施结果摘要（2026-06-02）

| 项目 | 结果 |
|---|---|
| 修改文件 | `web/static/prototype-v7.html` |
| 实施方案 | 方案 A：Battlecard 前端过滤 Configdata 车型 |
| API 完整车型口径 | 保留，`/api/v2/vehicles?market=au` 仍返回 515 个追踪车型 |
| Battlecard 可选车型 | 过滤为 8 个有 Configdata 配置和 variants 的车型 |
| 脚本语法检查 | 通过，`script 1: ok` |
| Web 契约测试 | 通过，59 passed |

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第一部分：业务层（给你看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 1. 问题是什么？

Battlecard 是“配置对战台”，它需要比较具体版本的配置、价格、缺失项和机会窗口。

但当前页面的车型选择项来自 `/api/v2/vehicles` 返回的完整车型列表。这个接口现在把“帖子中提到过的车型”作为主来源，因此会返回大量没有 Configdata 配置参数的车型。

当前实际数据：

| 口径 | 数量 |
|---|---:|
| `/api/v2/vehicles?market=au` 返回车型 | 515 |
| 其中有 Configdata 配置和版本参数的车型 | 8 |

这导致用户在 Battlecard 里能选到很多无法做配置对比的车型。业务上不合理。

## 2. 做完后是什么样？

Battlecard 页面中，“车型”勾选项只显示 Configdata 已录入配置的车型：

- Tesla Model Y
- Zeekr 7X
- BYD Sealion 7
- BMW iX1
- Kia EV6
- Hyundai IONIQ 5 (2026)
- Hyundai IONIQ 5 (2025)
- XPeng G6

这些车型下有具体 variant、价格、标配配置、缺失配置，因此可以进入配置表、价格-配置散点图、机会窗口判断。

其他页面不受影响：

- Quote Bank 仍可按帖子提及车型/品牌查引用
- 首页的热门品牌/车型提及仍来自真实讨论
- “追踪车型”抽屉如果需要，仍可展示帖子中提到过的车型及是否有配置数据

## 3. 不做什么？

- 不新增或修改 Configdata YAML
- 不改数据库表结构
- 不改 `tag_posts.py`
- 不改 AI prompt
- 不碰 `Originaldata/`
- 不把 ICE/Hybrid/PHEV 车型临时伪造进 Battlecard；没有配置参数就不进入可选项

## 4. 验收标准

用户验收：

- 打开 Battlecard 页面
- 车型勾选项只看到有配置数据的 8 个车型
- 不再看到 Toyota RAV4、Mercedes GLC、BMW X3、Tesla Model 3 等仅帖子提及但无 Configdata 参数的车型
- 选择车型和价位段后，配置对比表、散点图、机会窗口仍正常显示

技术验收：

- 前端脚本语法检查通过
- 如果改 API 或契约测试，运行 `web/test_contract.py` 并通过
- 不影响 `/api/v2/quotes`、`/api/v2/overview`、`/api/v2/brand-cluster-matrix`

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第二部分：技术层（给 AI 看）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 5. 根因判断

后端 `/api/v2/vehicles` 当前逻辑：

1. 从 `content_mentions` 读取所有帖子提及车型。
2. 从 `vehicle_specs` / `vehicle_variants` 读取 Configdata 配置车型。
3. 以帖子提及车型为主列表，并用 Configdata 补充 `variants`。
4. 没有配置数据的车型也返回，只是 `variants=[]`、`has_specs=false`。

前端 Battlecard 当前逻辑：

1. 调用 `DataAdapter.getVehicles(STATE.market)`。
2. 直接把返回的 `vl` 全部渲染为可勾选车型。
3. 没有过滤 `has_specs=false` 或 `variants.length===0`。

因此 Battlecard 被“帖子提及车型”污染。

## 6. 修复方案选项

### 方案 A：前端只在 Battlecard 过滤 Configdata 车型

在 `renderBattlecard()` 中，把 API 返回车型过滤为：

```js
vl = vl.filter(v => v.has_specs !== false && v.variants && v.variants.length > 0);
```

优点：

- 改动最小
- 只影响 Battlecard
- 不改变 `/api/v2/vehicles` 当前契约
- 不影响其他页面继续使用“帖子提及车型”口径

缺点：

- API 名称仍然容易误解，前端需要知道 Battlecard 自己过滤

### 方案 B：新增 API 查询参数 `scope=configured`

让 `/api/v2/vehicles?market=au&scope=configured` 只返回有 Configdata 参数的车型；默认不变。Battlecard 调用 configured scope。

优点：

- 口径最清晰
- 前后端职责更明确
- 后续其他配置类页面可以复用

缺点：

- 需要改后端、API 文档、契约测试
- 改动范围比当前问题大

### 方案 C：直接把 `/api/v2/vehicles` 默认改成只返回 Configdata 车型

优点：

- Battlecard 自然正确
- 和架构文档中“8 车型 + 28 版本用于 Battlecard”的描述一致

缺点：

- 会影响依赖该接口展示“所有追踪车型”的地方
- 需要重写现有契约测试
- 可能损失“帖子中提到但暂未录配置”的可见性

## 7. 推荐方案

推荐 **方案 A：前端只在 Battlecard 过滤 Configdata 车型**。

理由：

- 你的需求明确是 Battlecard 页面，不是全站车型口径调整。
- 当前 `/api/v2/vehicles` 同时承担“帖子提及车型”和“配置车型”的混合输出，直接改 API 默认口径风险偏大。
- Battlecard 本质是配置比较工具，只允许 `has_specs=true` 且有 variants 的车型进入，逻辑清楚。
- 改动小，便于快速验证。

后续如果要系统性整理车型口径，再做方案 B，把 API 分为：

- `scope=mentioned`：帖子提及车型
- `scope=configured`：Configdata 配置车型
- `scope=all`：两者合集

---

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
第三部分：审批点（请你确认）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 8. 请审批

是否同意按 **方案 A：前端只在 Battlecard 过滤 Configdata 车型** 执行？

审批通过后，预计只修改：

- `web/static/prototype-v7.html`

验证：

- 前端脚本语法检查
- Battlecard 页面人工验收

如果你希望 API 口径也一起整理，则选择方案 B。
