# VOC 需求标注指南

> 用于 voc_benchmark_sample.json 人工 gold 标注。标注完成后由 `voc_benchmark.py --eval` 计算 F1。
> 最后更新：2026-05-25

---

## 一、输出格式

每条标注输出一个 JSON 对象，包含 `needs` 数组：

```json
{
  "needs": [
    {
      "need_text": "一句完整的第一人称需求陈述",
      "need_category": "标签名",
      "affected_feature": "配置名或null",
      "importance": "critical|high|medium|low",
      "satisfaction": "satisfied|neutral|dissatisfied|very_dissatisfied"
    }
  ]
}
```

帖子没有明确需求时返回 `{"needs": []}`。

---

## 二、need_text — 需求语句

用**一句完整的话**，以**第一人称**转述用户的核心需求或期望。**全部字段用英文。**

| 规则 | 正确 | 错误 |
|------|------|------|
| 第一人称 | `"I need a HUD that is readable in bright sunlight"` | `"HUD visibility"` |
| 一句完整话 | `"I want ventilated seats because summers are hot"` | `"ventilated seats - hot climate"` |
| 只用英文 | `"I need fast charging"` | `"我需要快充"` (源数据是英文，转述用英文) |
| 只提取需求 | `"I need matrix headlights"` | `"You should get matrix headlights"` (给别人建议，不提取) |
| 不提取附和 | 不提取 | `"I agree"` / `"+1"` / `"Same here"` |
| 隐含需求可提取 | `"I need a quieter cabin without wind noise at highway speeds"` (原文: "Does the 2025 model fix the wind noise?") | 放过该条 |
| 无需求时 | `[]` | 强行编造 |

### 动词选择

需求用**确定性动词**，不用观点软化词：

| 用 | 不用 | 原因 |
|----|------|------|
| `I need` | `I think` | 表达需求而非观点 |
| `I want` | `I feel` | 表达期望而非感受 |
| `I expect` | `In my opinion` | 表达要求而非看法 |
| `I require` | `It would be nice if` | 表达必需而非假设 |

如果原文用软化表达但本质是需求——如 "I think I need ventilated seats"——去掉 `I think`，直接写 `"I need ventilated seats"`。

### "I don't need" vs "I don't like"

| 原文类型 | 处理 | 示例 |
|---------|------|------|
| **"I don't need X"** | **不提取**。反向声明不是需求。 | "I don't need a sunroof" → 跳过 |
| **"I don't like X"** | **转述为正向前提 + dissatisfaction**。"不喜欢的反面"就是需求。 | 见下表 |

| 原文 | need_text | satisfaction |
|------|----------|-------------|
| "I don't like the HUD, it's too dim" | `"I need a HUD that is bright enough to read in sunlight"` | `dissatisfied` |
| "I don't like the suspension, too harsh" | `"I need a more comfortable suspension"` | `dissatisfied` |
| "I don't like the software, it's laggy" | `"I need responsive infotainment software"` | `dissatisfied` |

**核心判断：这是发帖人自己在表达"我想要/我不要/我后悔没要"吗？**

---

## 三、need_category — 需求分类（19 个）

一条 need 只对应一个标签。选**最贴近用户表达核心**的那个。

### 通用产品标签

| 标签 | 范围 |
|------|------|
| `price_value` | 价格 / TCO / 残值 / 保险成本 |
| `driving_dynamics` | 转向 / 过弯 / 油门响应 / 单踏板 / 变速箱 |
| `ride_comfort` | 悬挂 / NVH / 座椅舒适性 |
| `interior_build` | 内饰材质 / 做工 / 外观设计 |
| `tech_software` | 车机 / OTA / ADAS / CarPlay / V2L / HUD / **音响系统** |

**音响归属判断：** 讨论喇叭/音响品质 → `tech_software` + `premium_audio`。讨论风噪/隔音影响听音乐 → `ride_comfort` + `acoustic_glass`。
| `practicality` | 后备箱 / 拖拽 / 天窗 / 儿童座椅 / 7座 / 储物空间 |
| `fuel_efficiency` | ICE油耗(L/100km) / EV能耗(Wh/km) |
| `reliability_safety` | ANCAP / 耐久性 / 电池衰减 / 发动机寿命 |
| `after_sales` | 维修 / 保养 / 配件 / 保修 / 经销商网络 |
| `brand_perception` | 品牌信任 / 中国品牌接受度 / Elon因素 |
| `competition` | 车型对比 / cross-shopping |
| `buying_process` | 下单 / 交车 / 试驾 / 贷款 / 保险 / 置换 |
| `purchase_motivation` | 整体购买动机 / 满意度 / 推荐意愿 |

### EV 专有

| 标签 | 范围 |
|------|------|
| `range_charging` | 续航里程 / 电池 / 充电速度 |
| `fbt_lease` | FBT豁免 / novated lease（仅澳洲） |

### 市场特有

| 标签 | 范围 |
|------|------|
| `au_conditions` | 澳洲路况 / 高温 / 长途旅行 |
| `au_policy` | ADR / LCT / 州补贴 / NVES / 进口关税 |
| `th_conditions` | 泰国路况 |
| `th_policy` | 泰国政策 |

### 选择优先级

```
具体配置需求 > 购买决策类 > 品牌/市场类

range_charging > purchase_motivation（充电速度具体 → 用 range_charging）
tech_software > purchase_motivation（HUD 具体 → 用 tech_software）
```

`importance` 字段已经承担了"购车驱动力"的表达——不需要为此额外加 `purchase_motivation` 标签。

`purchase_motivation` 仅用于**不指向具体配置的整体购买驱动**：

| 用户说法 | 选 | 原因 |
|---------|---|------|
| "充电速度决定我买不买" | `range_charging` | 核心是充电 |
| "我在 EV 和 ICE 之间纠结" | `purchase_motivation` | 整体决策 |
| "HUD 是我选这车的决定性因素" | `tech_software` | 核心是 HUD |
| "我就想买个靠谱的牌子" | `brand_perception` | 品牌驱动 |

---

## 四、affected_feature — 涉及配置（14 个标准名 + 自由填写）

### 标准配置名（优先使用）

```
acoustic_glass          — 隔音玻璃
adaptive_suspension     — 自适应悬挂
glass_roof              — 玻璃车顶/天窗
heat_pump               — 热泵
hud                     — 抬头显示
matrix_headlights       — 矩阵大灯
power_sunshade          — 电动遮阳帘
powered_tailgate        — 电动尾门
premium_audio           — 高级音响
surround_view_camera    — 全景影像
tow_bar                 — 拖车钩
ventilated_seats        — 通风座椅
wireless_android_auto   — 无线 Android Auto
wireless_apple_carplay  — 无线 Apple CarPlay
```

### 不在列表中？

按原文表述自填（英文，小写 + 下划线）：

```
原文 "rear seat heating is a must"  →  affected_feature: "rear_seat_heating"
原文 "air suspension would be nice" →  affected_feature: "air_suspension"
```

### 什么时候填 null？

用户需求不指向具体配置。**填 `null`，不要留空字符串 `""`，不要缺字段。** `null` 有明确语义——"此字段不适用"，缺字段会被解析器认为是数据错误。

```
原文 "太贵了" → need_category: "price_value", affected_feature: null
```

### 字段必填/可选

| 字段 | 可以 null？ |
|------|-----------|
| `need_text` | 否，必填 |
| `need_category` | 否，19 选 1 |
| `affected_feature` | **可以**，需求不指向具体配置时填 `null` |
| `importance` | 否，4 选 1 |
| `satisfaction` | 否，4 选 1 |

---

## 五、importance — 重要程度（4 选 1）

| 值 | 含义 | 判断标准 |
|----|------|---------|
| `critical` | 不满足就不买 | "No HUD, no deal" / "dealbreaker" / "must have" |
| `high` | 重要决策因素 | "strongly prefer" / "really want" / "very important" |
| `medium` | 锦上添花 | "nice to have" / "would be good" |
| `low` | 随口一提 | "I guess" / "whatever" / 无关紧要的提及 |

### 判断示例

| 用户说法 | importance |
|---------|-----------|
| "No HUD, no deal" | `critical` |
| "HUD is a must-have for me" | `critical` |
| "I'd strongly prefer a HUD" | `high` |
| "HUD would be nice to have" | `medium` |
| "I guess HUD is ok but whatever" | `low` |

---

## 六、satisfaction — 满意程度（4 选 1）

| 值 | 含义 | 判断标准 |
|----|------|---------|
| `satisfied` | 满意 | 现有配置达到/超出期望 |
| `neutral` | 中性 | 客观陈述，无情感色彩 |
| `dissatisfied` | 不满意 | 现有配置未达期望 |
| `very_dissatisfied` | 极度不满 | 强烈抱怨 / 劝退 |

### 判断示例

| 用户说法 | satisfaction |
|---------|-------------|
| "The HUD is crystal clear, love it" | `satisfied` |
| "It has a HUD" | `neutral` |
| "HUD is hard to read in sunlight" | `dissatisfied` |
| "HUD is completely useless, can't see anything, regret getting it" | `very_dissatisfied` |

---

## 七、多需求处理

一句话表达多个独立需求 → **拆成多条 need**：

```
原文: "充电要快，座椅还要通风"

→ [
    {"need_text": "I need fast charging", "need_category": "range_charging", "importance": "high", ...},
    {"need_text": "I need ventilated seats", "need_category": "interior_build", "importance": "high", ...}
  ]
```

---

## 八、边界情况速查

| 情况 | 处理 |
|------|------|
| 帖子是回复别人，但包含发帖人自己的立场 | 提取（"我也觉得..."中表达的立场是该用户的需求） |
| "你应该..." | 不提取（给别人建议） |
| "I agree" / "+1" / "Same here" | 不提取（无实质内容） |
| 提问隐含需求 | 提取（"Does the 2025 fix wind noise?" → 隐含对风噪的不满） |
| 讽刺/反话 | 谨慎。明显的讽刺照实标注 satisfaction=dissatisfied |
| 比较两个车 | need_category=`competition`，但如果比较中有具体的配置偏好，也单独提取那条需求 |
| 贴子全是别人的观点引用 | 不提取（不是发帖人自己的需求） |
| 发帖人同时是车主在抱怨 | 提取 + satisfaction=`dissatisfied` 或 `very_dissatisfied` |
| "I think I need X" | 去掉 `I think`，提取为 `"I need X"` |
| "I don't need X" | 不提取（反向声明不是需求） |
| "I don't like X" | 提取为正向需求 + satisfaction=`dissatisfied` |
| 中英文混杂 | 全部字段用英文。源数据是英文论坛，中文转述引入偏差 |
| 字段不适用时 | 填 `null`，不留空字符串 `""`，不缺字段 |
