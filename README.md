# 中高端SUV用户洞察系统

为豪华品牌中高端中型SUV产品线提供**数据驱动的产品配置决策依据**。

## 快速开始

```bash
cd D:\ZZH\Analyzer
PY="C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
$PY -m uvicorn web.app:app --host 0.0.0.0 --port 8080
```

浏览器打开 `http://localhost:8080` → 选择 Market Insights 仪表盘。

## 这是什么？

从澳洲论坛（Whirlpool/Reddit/ProductReview）的 ~95,000 条真实用户讨论中，提取关于 SUV 配置、定价、竞品的结构化洞察。覆盖所有动力类型（EV/ICE/Hybrid/PHEV），后续扩展泰国市场。Phase 2 已增加 canonical + raw 两层配置痛点层，可按体验/成本/服务类 feature 排序。

## 能做什么？

- **监控模式** — 每周扫一眼首页总览，快速定位市场变化
- **调查模式** — 深度下钻具体问题（如"要不要上 HUD？"），收集证据
- **输出模式** — Quote Bank 收藏 + 四段论报告导出（用户说→这意味着→竞品怎么做→建议配置）

## 文档导航

| 我想... | 看这个 |
|---------|--------|
| 了解项目方向和目标 | `docs/project-overview.md` |
| 修改标签定义 | `docs/tag-system.md` |
| 了解技术架构 | `docs/architecture.md`（给AI看的） |
| 查看 API 文档 | `docs/api-spec.md`（给AI看的） |
| 查看历史决策 | `docs/decisions/INDEX.md` |
| 查看 Phase 2 配置痛点方案 | `docs/specs/phase2-l3-unfreeze.md` |

## 项目结构

```
Analyzer/
├── README.md               # 本文件
├── CLAUDE.md               # AI 规则与约束
├── docs/                   # 项目文档
│   ├── decisions/          # 决策存档
│   └── specs/              # 功能规格
├── config/                 # 配置文件
├── scripts/                # 活跃脚本
├── web/                    # Web 应用
├── data/                   # 数据库
├── Originaldata/           # 原始数据（只读）
└── archive/                # 历史归档
```
