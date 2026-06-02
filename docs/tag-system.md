# 标签体系 V3 — 单一真相源

**版本**: V3.1  
**最后更新**: 2026-06-01  
**来源**: 提取自 CLAUDE.md 关键技术决策表 + PROJECT.md §3  
**读者**: 用户（业务分析师）+ AI（打标脚本 / Web API / 前端开发）  
**关联文件**: `tag_schema.json` (V3 定义) / `tag_rules.json` (V3.1 规则+情感+权重) / `vehicle_registry.json` (V2 车型注册)

---

## 一、设计原则 (Design Principles)

1. **Powertrain-agnostic（动力类型无关）**: 同一群中高端 SUV 买家讨论同一套需求，标签不区分 EV / ICE / Hybrid / PHEV。ICE 车主和 EV 车主是同一群人，ICE 数据是 EV 洞察的必要补充。
2. **统一标签池 × 双市场**: 同一标签在 `au` / `th` 市场的 AI prompt 中带不同 `market_context` 描述，不建重复标签。
3. **配置级颗粒度 via sentiment_targets / canonical_feature**: AI 额外提取 `sentiment_targets`（指向具体配置名，如 "head-up display"），通过 `feature_aliases` 标准化映射为 `hud` 等 canonical key；Phase 2 另将高频 `need_statements.affected_feature` 映射为 `canonical_feature`，用于体验/成本/服务类 feature pain 排名。ICE 特有配置（发动机/变速箱）通过此机制挂在通用标签下，不建独立标签。
4. **向后兼容**: 新增市场只需在标签定义中加 `markets` 条目和 `market_context`，不改标签名和数据库 schema。

---

## 二、完整标签表 (19 Tags)

### 2.1 价格价值

| 属性 | `price_value` |
|---|---|
| **分类** | 价格价值 |
| **市场** | au / th |
| **业务含义** | 购车价格、性价比、总持有成本 (TCO)、二手残值、保险费用 |
| **属于此标签** | 讨论 driveaway price、markup、discount、resale value、depreciation、insurance premium、running costs、是否"值这个价"。含 sub-dimensions: insurance cost、TCO calculation、resale anxiety |
| **不属于此标签** | FBT / novated lease（见 `fbt_lease`）；纯油耗成本对比（见 `fuel_efficiency`） |

| 属性 | `fbt_lease` |
|---|---|
| **分类** | 价格价值 |
| **市场** | au（澳洲特有） |
| **业务含义** | FBT 豁免政策、novated lease 薪资牺牲租赁、税务优惠 |
| **属于此标签** | FBT exemption on EVs、salary packaging、pre-tax benefits、lease vs buy 计算、lease company 评价 |
| **不属于此标签** | 一般性价格讨论（见 `price_value`）；贷款/融资（见 `buying_process`） |

### 2.2 产品体验

| 属性 | `range_charging` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | **[EV 专有]** 续航里程 (WLTP/NEDC/CLTC)、电池类型 (LFP/NMC)、充电速度 (400V/800V)、充电网络 (超充/家充/公共桩)、充电成本、电池衰减 |
| **属于此标签** | WLTP range、real-world range、charging speed kW、supercharger/Chargefox/Evie network、home charging installation、battery degradation、thermal management |
| **不属于此标签** | ICE 油耗 L/100km（见 `fuel_efficiency`）；HEV/PHEV 混动油耗（见 `fuel_efficiency`） |

| 属性 | `driving_dynamics` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | **[V3 新增]** 转向手感、过弯姿态、油门/刹车踏板反馈、驾驶乐趣。EV: 单踏板调校、regen 强度。ICE: 变速箱平顺性、涡轮迟滞、发动机声浪 |
| **属于此标签** | steering feel、cornering body roll、throttle response、one-pedal driving、regen braking、gearbox smoothness、turbo lag、engine note、driving fun |
| **不属于此标签** | 悬挂滤震 / NVH / 座椅舒适（见 `ride_comfort`）；能耗数据（见 `fuel_efficiency`） |

| 属性 | `ride_comfort` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | 悬挂滤震能力、NVH 隔音（风噪/胎噪/电机声）、座椅舒适度 |
| **属于此标签** | suspension compliance、coarse-chip road ride、cabin quietness、wind/tyre noise、seat support/comfort、lumbar、acoustic glass |
| **不属于此标签** | 操控/转向手感（见 `driving_dynamics`）；外观设计（见 `interior_build`） |

| 属性 | `fuel_efficiency` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | **[V3 新增]** 每公里能源成本。ICE: 油耗 L/100km、油品选择。EV: 能耗 Wh/km、家充 vs 超充成本。HEV/PHEV: 混动油耗 |
| **属于此标签** | L/100km、Wh/km、fuel type (91/95/98/E85)、off-peak charging cost、hybrid fuel economy、energy cost comparison |
| **不属于此标签** | 续航里程/充电速度（见 `range_charging`）；购车总成本（见 `price_value`） |

| 属性 | `interior_build` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | 内饰材质质感、装配工艺 (fit & finish)、外观设计、座舱设计 |
| **属于此标签** | material quality、soft-touch surfaces、piano black criticism、panel gaps、paint quality、exterior styling、cabin design aesthetics |
| **不属于此标签** | 座椅舒适度（见 `ride_comfort`）；车机屏幕/UI（见 `tech_software`） |

| 属性 | `tech_software` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | 车机系统、OTA 更新、ADAS 辅助驾驶、V2L 外放电、HUD 抬头显示、CarPlay/Android Auto、App 体验、环影 |
| **属于此标签** | infotainment responsiveness、OTA frequency/quality、FSD/autopilot、lane keep/ACC/AEB、V2L camping use、HUD clarity、surround camera、software bugs |
| **不属于此标签** | ANCAP 安全评级（见 `reliability_safety`）；发动机/变速箱技术（见 `driving_dynamics` via sentiment_targets） |

| 属性 | `practicality` |
|---|---|
| **分类** | 产品体验 |
| **市场** | au / th |
| **业务含义** | 后备箱/前备箱容积、拖拽能力 (towing)、天窗/玻璃顶、儿童座椅接口、第三排、储物格 |
| **属于此标签** | boot/frunk space、towing capacity (braked/unbraked)、glass roof、ISOFIX、7-seat、storage compartments、roof rack、bike rack |
| **不属于此标签** | 车内乘坐空间感受（见 `ride_comfort` 座椅部分）；外观尺寸（见 `interior_build`） |

### 2.3 可靠与安全

| 属性 | `reliability_safety` |
|---|---|
| **分类** | 可靠与安全 |
| **市场** | au / th |
| **业务含义** | **[V3 新增]** 长期可靠性口碑、ANCAP 碰撞安全评级、主动安全信任度。EV: 电池衰减焦虑。ICE: 发动机/变速箱耐用性。Hybrid: 混动系统复杂度顾虑 |
| **属于此标签** | ANCAP star rating、active safety features reliability、battery degradation resale impact、engine longevity、recall history、electronic gremlins、build durability over years |
| **不属于此标签** | ADAS 功能体验本身（见 `tech_software`）；保修条款（见 `after_sales`） |

### 2.4 售后服务

| 属性 | `after_sales` |
|---|---|
| **分类** | 售后服务 |
| **市场** | au / th |
| **业务含义** | 维修体验、保养周期与成本、配件供应等待时间、保修条款、经销商网络覆盖、客服响应 |
| **属于此标签** | service centre wait times、maintenance cost/schedule、parts availability、warranty coverage、dealer network density (metro vs regional)、mobile service、customer service quality |
| **不属于此标签** | 试驾体验（见 `buying_process`）；交车等待时间（见 `buying_process`） |

### 2.5 品牌市场

| 属性 | `brand_perception` |
|---|---|
| **分类** | 品牌市场 |
| **市场** | au / th |
| **业务含义** | 品牌信任度与历史、中国品牌接受度、Elon Musk 个人对品牌的影响、品牌形象与定位 |
| **属于此标签** | Chinese brand acceptance、badge snobbery、Elon factor、German vs Japanese legacy trust、brand image evolution、brand loyalty |
| **不属于此标签** | 具体车型参数对比（见 `competition`）；购买推荐（见 `purchase_motivation`） |

| 属性 | `competition` |
|---|---|
| **分类** | 品牌市场 |
| **市场** | au / th |
| **业务含义** | 跨车型对比讨论、cross-shopping 行为、替代选择讨论 |
| **属于此标签** | "Model Y vs Zeekr 7X"、cross-shopping shortlist、win/loss reasons、feature comparison between models |
| **不属于此标签** | 单一车型评价（见对应标签）；品牌层面的偏好（见 `brand_perception`） |
| **⚠️ 数据质量问题** | 当前 82.3% 的 competition 标签来自规则层裸词误触（帖子提及 <2 车型），C-8 将加"≥2 车型提及"门控过滤 |

### 2.6 购买决策

| 属性 | `buying_process` |
|---|---|
| **分类** | 购买决策 |
| **市场** | au / th |
| **业务含义** | 下单体验、定金与合同、交车等待时间、试驾感受、融资方式、旧车置换、经销商体验 |
| **属于此标签** | online ordering (Tesla) vs dealer (traditional)、delivery wait/EDD、test drive impressions、financing options、trade-in process、dealer experience。含 sub-dimensions: test drive、insurance purchase、trade-in |
| **不属于此标签** | 为什么买/不买的原因（见 `purchase_motivation`）；价格/性价比（见 `price_value`） |

| 属性 | `purchase_motivation` |
|---|---|
| **分类** | 购买决策 |
| **市场** | au / th |
| **业务含义** | 购买动机、为什么不买、决策关键因素、推荐度 (NPS)、后悔/不后悔 |
| **属于此标签** | "best decision ever"、"saving $300/month on fuel"、"only regret is not buying sooner"、recommendation to others、key decision factors |
| **不属于此标签** | 购车流程细节（见 `buying_process`）；价格计算（见 `price_value`） |

### 2.7 市场特有

| 属性 | `au_conditions` |
|---|---|
| **分类** | 市场特有 |
| **市场** | au（澳洲独有） |
| **业务含义** | 澳洲粗粒路面 (chip-seal)、夏季高温 40°C+、区域/乡村长途驾驶、公路旅行 (road trip)、尘土/非铺装路面 |
| **属于此标签** | coarse-chip road ride、summer cabin heat、outback travel、road trip range/charging、unsealed road handling |
| **不属于此标签** | 澳洲法规/补贴（见 `au_policy`） |

| 属性 | `au_policy` |
|---|---|
| **分类** | 市场特有 |
| **市场** | au（澳洲独有） |
| **业务含义** | ADR 澳洲设计规则、LCT 豪车税、各州 EV 补贴与激励政策、NVES、进口关税 |
| **属于此标签** | ADR compliance、LCT threshold impact、state rebate (NSW/VIC/QLD)、NVES credits、import tariff on Chinese EVs |
| **不属于此标签** | FBT exemption（见 `fbt_lease`，虽然也是政策，但讨论量足够大需独立标签） |

| 属性 | `th_conditions` |
|---|---|
| **分类** | 市场特有 |
| **市场** | th（泰国独有，数据待接入） |
| **业务含义** | 泰国高温高湿、雨季洪水/涉水、城市拥堵、乡村道路、山区驾驶 |
| **属于此标签** | 高温对续航/电池影响、涉水深度、曼谷堵车能耗、乡村非铺装路、清迈山区驾驶 |

| 属性 | `th_policy` |
|---|---|
| **分类** | 市场特有 |
| **市场** | th（泰国独有，数据待接入） |
| **业务含义** | EV3.0/EV3.5 激励政策、中国 FTA 零关税、BOI 投资优惠、消费税、注册费 |
| **属于此标签** | EV3.5 subsidy、FTA import duty、BOI incentives、excise tax、charging infrastructure policy |

### 2.8 其他

| 属性 | `delivery_tracking` |
|---|---|
| **分类** | 其他 |
| **市场** | au（Whirlpool 特有） |
| **业务含义** | 船期追踪 (ship tracking)、VIN 分配进度、EDD 更新讨论 |
| **属于此标签** | "Morning Clara docking Friday"、"VIN assigned today"、"EDD pushed to March"、"which ship is my car on" |
| **不属于此标签** | 交车等待抱怨（见 `buying_process`）；购车流程（见 `buying_process`） |

| 属性 | `off_topic` |
|---|---|
| **分类** | 其他 |
| **市场** | au / th |
| **业务含义** | 水帖/无意义内容：纯附和、纯表情、纯链接、无实质短帖 |
| **属于此标签** | "I agree"、"lol"、"+1"、"nice"、纯链接帖 |
| **不属于此标签** | 任何有实质观点的讨论 |

---

## 三、情感模式 (Sentiment Patterns)

### 3.1 机制

规则层在 AI 调用之前先基于关键词赋 sentiment（`positive` / `negative` / `neutral` / `mixed`）。AI 层可覆盖规则层的 sentiment 赋值。最终 `content_topics.sentiment` 字段记录最终情感值，`tag_source` 字段记录来源。

### 3.2 V3.1 关键词规模

- **正面关键词**: 95 个（新增服务类如 "friendly staff" / "great service"、价格类如 "good value" / "fair price"、等待类如 "quick delivery" / "in stock"、保险金融类如 "low premium" / "good finance deal"）
- **负面关键词**: 105 个（新增服务类如 "rude" / "unhelpful" / "ghosted"、价格类如 "price hike" / "hidden costs"、等待类如 "backorder" / "no eta" / "pushed back"、保险金融类如 "expensive insurance" / "high interest rate"）

### 3.3 演变与效果

| 版本 | 正面 | 负面 | 合计 |
|---|---|---|---|
| V1 | 22 | 30 | 52 |
| V3 | 60 | 73 | 133 |
| V3.1 (Phase 0) | 95 | 105 | **200** |

**效果**: rule 层 neutral 率从 61.4% 降至 58.5%（6,646 条 sentiment 变化）。剩余 neutral 主要为客观信息分享（info_sharing intent）。

### 3.4 同帖正负混合处理

同一帖子可能同时命中 positive 和 negative 关键词（如 "great car but expensive insurance"）。规则层此时赋 `mixed`。AI 层可基于上下文重判为 `positive` / `negative` / `mixed` / `neutral`。

---

## 四、信号分权重 (Signal Scoring)

### 4.1 V2 公式 ([0,1] 值域)

```
raw_score = min(upvotes / 50, 1.0) × 0.3       # upvotes 分量
          + min(content_length / 1000, 1.0) × 0.2  # 内容长度分量
          + (is_OP ? 0.1 : 0)                        # 楼主加分

boosted = raw_score
        + (has_purchase_motivation ? 0.15 : 0)       # Boost: 含购买动机
        + (multiple_vehicles_mentioned ? 0.10 : 0)   # Boost: 多车型提及
        + (long_content ? 0.10 : 0)                  # Boost: 长内容
        + (has_sentiment_target ? 0.10 : 0)          # Boost: 含情感指向

penalized = boosted
          + (very_short ? -0.20 : 0)                 # Penalty: 过短
          + (off_topic ? -0.15 : 0)                  # Penalty: 水帖
          + (only_url ? -0.30 : 0)                   # Penalty: 纯链接

signal_score = penalized × (source_weight / 0.85)
```

### 4.2 source_type 权重

| source_type | 权重 | 当前 DB 状态 |
|---|---|---|
| `dealer_feedback` | 0.85 | **0 条（架构预留）** |
| `forum_post` | 0.65 | **98,036 条（100%）** |
| `chat_message` | 0.35 | **0 条（架构预留）** |
| `youtube_comment` | 0.25 | **0 条（架构预留）** |

> ⚠️ 当前所有内容均为 `forum_post`，实际 signal_score = raw + boosts + penalties，乘以 0.65/0.85 ≈ 0.765 系数。实测 avg=0.134, max=0.66。

### 4.3 Severity 权重（用于 pain_score 聚合）

| 值 | 含义 | 权重 |
|---|---|---|
| `safety` | 安全隐患（刹车、灯光、ADAS 安全） | 1.0 |
| `usability` | 使用障碍（缺关键配置、功能不好用） | 0.7 |
| `cosmetic` | 观感/审美（设计偏好、材质喜好） | 0.4 |

---

## 五、tag_source 枚举

每个 `content_topics` 行的 `tag_source` 字段记录标签来源，前端展示时应据此标注可信度：

| 值 | 含义 | 前端可信度标注 |
|---|---|---|
| `subratings` | 来自 ProductReview 用户自评分（8 维度） | **高可信度** — 用户主动打分。当前 subRatings 表 0 行（ProductReview 仅 864 行，待数据接入） |
| `rule` | 规则层关键词匹配 | **中可信度** — 纯关键词匹配，有裸词误触风险。competition 标签 82.3% 为 rule 层假阳性 |
| `ai` | AI (DeepSeek V4) 判断 | **中高可信度** — AI 语义理解优于关键词，但存在 intent 坍缩等系统偏差 |
| `hybrid` | 规则层和 AI 层共同确认 | **高可信度** — 两源一致，可信度最高 |

**competition 标签特别注意**: 当前 82.3% 为 rule 层裸词误触（帖子提及 <2 车型即被匹配）。C-7 已发现但未过滤此缺口（overview 端点未按 `tag_source IN ('ai','hybrid')` 过滤），C-8 将修复。

---

## 六、ICE 特有配置处理

### 6.1 原则

ICE 特有配置（发动机类型、变速箱、涡轮、排气等）**不建独立标签**，而是通过 `sentiment_targets` 挂在通用标签下：

| ICE 讨论示例 | 标签 | sentiment_target |
|---|---|---|
| "BMW B58 engine is buttery smooth" | `driving_dynamics` | `{feature: "engine", sentiment: "positive", detail: "B58 smoothness"}` |
| "ZF 8-speed gearbox is jerky at low speeds" | `driving_dynamics` | `{feature: "transmission", sentiment: "negative", detail: "ZF 8-speed low-speed jerk"}` |
| "Turbo lag is noticeable before 2000rpm" | `driving_dynamics` | `{feature: "turbo_lag", sentiment: "negative"}` |
| "Getting 11.4L/100km on 98 RON" | `fuel_efficiency` | `{feature: "fuel_consumption", sentiment: "neutral", detail: "11.4L/100km 98RON"}` |
| "Toyota engine will outlast the chassis" | `reliability_safety` | `{feature: "engine_longevity", sentiment: "positive"}` |

### 6.2 理由

- ICE 车主和 EV 车主是同一群中高端 SUV 买家，他们讨论的驾驶感受、舒适性、实用性需求是同一套
- ICE 仅占语料 13%（约 13,000/98,036 条），建独立标签会导致数据稀疏
- `sentiment_targets` 方案既保留了 ICE 特有讨论的细节颗粒度，又不造成标签膨胀

---

## 七、标签边界规则 (Tag Boundary Rules)

### 7.1 `range_charging` — EV 专有

- `range_charging` 仅覆盖 EV 续航/电池/充电话题
- ICE 油耗讨论归 `fuel_efficiency`
- **反面案例**: V3 之前 BMW X3 (ICE) 帖子被错标 `range_charging` 18/55 条。V3 修正后降至 0/55

### 7.2 `driving_dynamics` vs `ride_comfort`

| 维度 | `driving_dynamics` | `ride_comfort` |
|---|---|---|
| 转向 | ✅ steering feel | ❌ |
| 过弯 | ✅ cornering / body roll | ❌ |
| 油门/刹车 | ✅ throttle / brake feel | ❌ |
| 单踏板 | ✅ one-pedal / regen | ❌ |
| 变速箱 | ✅ gearbox / turbo lag | ❌ |
| 发动机声浪 | ✅ engine note | ❌ |
| 悬挂滤震 | ❌ | ✅ suspension compliance |
| NVH/隔音 | ❌ | ✅ wind/tyre/motor noise |
| 座椅舒适 | ❌ | ✅ seat comfort/support |
| 驾驶乐趣 | ✅ driving fun | ❌ |

### 7.3 `fuel_efficiency` — ICE + EV 能耗

- ICE: L/100km、油品选择 (91/95/98)、加油成本
- EV: Wh/km、家充 vs 超充成本、off-peak 电价
- HEV/PHEV: 混动油耗
- **不包含**: 续航里程（见 `range_charging`）、购车总成本（见 `price_value`）

### 7.4 `ride_comfort` 边界

- 仅包含悬挂/NVH/座椅，**不含操控**
- 操控移至 `driving_dynamics`（驾驶乐趣和乘坐舒适是两个独立购车维度）

### 7.5 `buying_process` 子维度引导

AI prompt 中增加 insurance、test drive、TCO、resale 等子维度引导，使这些高价值讨论被专门识别：

| 子维度 | 标签归属 |
|---|---|
| 试驾体验 | `buying_process` |
| 保险购买 | `buying_process`（也可出现在 `price_value` 的成本讨论中） |
| 贷款/融资 | `buying_process` |
| 旧车置换 | `buying_process` |
| 交车等待 | `buying_process` |
