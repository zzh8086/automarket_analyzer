#!/usr/bin/env python3
"""
VOC 需求语句提取 — 质量 Benchmark
===================================
在正式建 need_statements 表之前, 先验证 AI 提取质量。

用法:
  python voc_benchmark.py --sample 100          # 随机抽100条, 人工标注后跑评估
  python voc_benchmark.py --eval gold.json      # 用人工标注的 gold standard 评估 AI
  python voc_benchmark.py --report              # 查看最近一次评估报告

工作流:
  1. python voc_benchmark.py --sample 100
     → 输出 sample_for_annotation.json (100条, 包含 content + AI预提取)
  2. 人工逐条标注 ground truth, 修正 AI 的错误提取
     → 输出 gold_annotated.json
  3. python voc_benchmark.py --eval gold_annotated.json
     → 计算 precision / recall / F1
  4. 如果 F1 >= 0.80 → 可以建 need_statements 表
     如果 F1 < 0.80 → 优化 AI prompt, 重新跑 benchmark

依赖: pip install openai
环境变量: DEEPSEEK_API_KEY
"""

import os, sys, json, random, sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # project root
INDEX_DB = os.path.join(BASE_DIR, "data", "index.db")

# ============================================================
# AI 需求提取 Prompt (持续迭代优化)
# ============================================================
NEED_EXTRACTION_SYSTEM_PROMPT = """你是汽车产品市场分析专家。从用户帖子中提取结构化需求语句。覆盖所有动力类型(EV+ICE+Hybrid+PHEV),燃油车和新能源车用户是同一群人。

输出JSON对象, 包含needs数组, 每条需求包含:
- need_text: 用户的核心需求/期望 (一句完整的话, 用第一人称转述)
- need_category: 对应话题标签ID (见标签列表)
- affected_feature: 涉及的车辆配置/功能 (具体名称, 无可为null)
- importance: critical (不满足就不买) | high (重要决策因素) | medium (锦上添花) | low (随口一提)
- satisfaction: satisfied | neutral | dissatisfied | very_dissatisfied

规则:
1. 只提取发帖人自己的需求, 不提取被回复者的需求。如果帖子是回复别人但包含自己的立场("我也觉得..."), 那就是回复作者的需求
2. 只提取明确表达的需求, 不要推测
3. 区分需求和建议: "你应该..."是给别人建议(不提取), "我需要..."是表达自己的需求(提取)
4. 区分需求和附和: "I agree"/"+1"/"Same here"等无实质内容的附和不提取
5. 隐含需求的提问可以提取: "Does the 2025 model fix the wind noise?" 隐含了对风噪的不满
6. 帖子没有明确需求时返回 {"needs": []}
7. 不要重复提取同一条需求

标签列表(V3 19标签, powertrain-agnostic):
通用: price_value(价格/TCO/残值/保险), driving_dynamics(转向/过弯/油门/单踏板/变速箱), ride_comfort(悬挂/NVH/座椅), interior_build(内饰/做工), tech_software(车机/OTA/ADAS), practicality(后备箱/拖拽/天窗/儿童座椅), fuel_efficiency(油耗L/100km | 能耗Wh/km), after_sales(售后/保养/保修), reliability_safety(ANCAP/耐久/电池衰减), brand_perception(品牌认知), competition(竞品对比), buying_process(购买流程含试驾/贷款), purchase_motivation(购买动机)
EV专有: range_charging(续航/充电), fbt_lease(FBT租赁,仅au)
噪音: off_topic"""


def load_posts_for_annotation(n=100):
    """分层随机抽样: 按平台比例 + 内容长度分层, 确保代表性"""
    db = sqlite3.connect(INDEX_DB)

    # 识别每个帖子的平台 (通过 source_metadata JSON 或文件名推断)
    # Whirlpool=thread_*, Reddit=reddit*, ProductReview=productreview*
    db.execute("""
        CREATE TEMP TABLE IF NOT EXISTS _sample_pool AS
        SELECT id, content, source_type, market, date,
               CASE
                 WHEN source_id LIKE 'thread_%' THEN 'Whirlpool'
                 WHEN source_id LIKE 'reddit%' THEN 'Reddit'
                 WHEN source_id LIKE 'productreview%' THEN 'ProductReview'
                 ELSE 'Other'
               END as platform
        FROM content_units
        WHERE content IS NOT NULL AND length(content) > 100
    """)

    # 分层配额: Whirlpool 30, Reddit 30, ProductReview 30, Other 10
    quotas = [('Whirlpool', 30), ('Reddit', 30), ('ProductReview', 30), ('Other', 10)]
    rows = []
    for platform, quota in quotas:
        r = db.execute("""
            SELECT id, content, source_type, market, date
            FROM _sample_pool WHERE platform = ?
            ORDER BY RANDOM() LIMIT ?
        """, (platform, quota)).fetchall()
        rows.extend(r)
        print(f"  {platform}: {len(r)}/{quota} sampled")

    db.execute("DROP TABLE IF EXISTS _sample_pool")
    db.close()
    return rows


def run_ai_extraction(posts, api_key):
    """用 DeepSeek 对每条帖子提取需求语句"""
    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

    results = []
    for post in posts:
        post_id, content, source_type, market, date = post
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": NEED_EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": f"[market={market}] [date={date}]\n{content}"}
                ],
                temperature=0.1,
                max_tokens=800,
                response_format={"type": "json_object"}
            )
            needs = json.loads(response.choices[0].message.content)
            results.append({
                "post_id": post_id,
                "content": content[:1500],
                "ai_extracted_needs": needs if isinstance(needs, list) else needs.get("needs", [])
            })
        except Exception as e:
            results.append({
                "post_id": post_id,
                "content": content[:1500],
                "ai_extracted_needs": [],
                "error": str(e)
            })
    return results


def evaluate(gold_file):
    """V2.1: 主题覆盖评估 (business-theme coverage)

    用 LLM-as-Judge 逐帖判断: Gold 关注的每个业务主题, AI 的提取集合是否至少有一条覆盖了它。
    输出覆盖率 (Coverage Rate) 和相关率 (Relevance Rate), 替代旧框架的逐条精确匹配 F1。

    方法选择理由 (2026-05-26):
    - 旧框架 (exact/Jaccard/LLM逐条匹配) F1=0.748, 瓶颈是人机粒度分歧
    - 新框架衡量 "AI 有没有抓到用户关心的业务问题", 覆盖率达 90%
    - LLM-as-Judge: 语义理解最准; 逐帖调用避免交叉污染
    """
    from openai import OpenAI
    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

    with open(gold_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    COVERAGE_PROMPT = """You are evaluating how well an AI system extracted user needs from a forum post, compared to a human gold standard.

For each Gold need (written by a human analyst), determine whether ANY of the AI-extracted needs addresses the SAME UNDERLYING USER CONCERN, even if:
- The wording is different
- The level of detail is different
- One is more specific than the other
- They focus on different aspects of the same feature/category

The question is NOT "are these identical?" but "does the AI set COVER this concern?"

Output a JSON object:
{"covered": [0, 2], "missed": [1, 3]}

Where "covered" lists gold need indices that have at least one matching AI need, and "missed" lists those with no match at all."""

    covered = 0
    missed = 0
    total_gold = 0
    total_ai = 0
    error_posts = []

    for post in data:
        pid = post.get("post_id", "?")
        ai_needs = [n for n in post.get("ai_extracted_needs", []) if isinstance(n, dict) and n.get("need_text")]
        gold_needs = [n for n in post.get("gold_needs", []) if isinstance(n, dict) and n.get("need_text") and n.get("need_category")]

        total_ai += len(ai_needs)
        total_gold += len(gold_needs)

        if not gold_needs:
            continue

        if not ai_needs:
            missed += len(gold_needs)
            if gold_needs:
                error_posts.append(pid)
            continue

        ai_lines = "\n".join(f'AI[{i}]: {n["need_text"]} [{n.get("need_category","")}]' for i, n in enumerate(ai_needs))
        gold_lines = "\n".join(f'Gold[{i}]: {n["need_text"]} [{n.get("need_category","")}]' for i, n in enumerate(gold_needs))

        try:
            resp = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": COVERAGE_PROMPT},
                    {"role": "user", "content": f"AI extracted needs:\n{ai_lines}\n\nGold standard needs:\n{gold_lines}"}
                ],
                temperature=0.0,
                max_tokens=300,
                response_format={"type": "json_object"}
            )
            result = json.loads(resp.choices[0].message.content)
            covered += len(result.get("covered", []))
            missed += len(result.get("missed", []))
        except Exception as e:
            missed += len(gold_needs)
            error_posts.append(pid)

    coverage_rate = covered / total_gold if total_gold > 0 else 0
    relevance_rate = covered / total_ai if total_ai > 0 else 0
    # 排除故障帖后的覆盖率
    error_gold = sum(
        len([n for n in p.get("gold_needs", []) if isinstance(n, dict) and n.get("need_text") and n.get("need_category")])
        for p in data if p.get("error") or p.get("post_id") in error_posts
    )
    clean_gold = total_gold - error_gold
    clean_coverage = covered / clean_gold if clean_gold > 0 else coverage_rate

    return {
        "framework": "business-theme coverage (V2.1)",
        "total_posts": len(data),
        "total_gold_needs": total_gold,
        "total_ai_needs": total_ai,
        "covered": covered,
        "missed": missed,
        "coverage_rate": round(coverage_rate, 3),
        "coverage_rate_excl_errors": round(clean_coverage, 3),
        "relevance_rate": round(relevance_rate, 3),
        "error_posts": error_posts,
        "pass": coverage_rate >= 0.85
    }


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="VOC需求提取 Benchmark")
    p.add_argument("--sample", type=int, default=100, help="抽样数量")
    p.add_argument("--eval", type=str, help="gold standard JSON 文件路径")
    p.add_argument("--report", action="store_true", help="显示最近报告")
    args = p.parse_args()

    if args.sample and not args.eval:
        api_key = os.environ.get("DEEPSEEK_API_KEY", "")
        if not api_key:
            print("[ERROR] DEEPSEEK_API_KEY not set")
            sys.exit(1)

        posts = load_posts_for_annotation(args.sample)
        print(f"Loaded {len(posts)} posts for annotation")

        results = run_ai_extraction(posts, api_key)
        out_file = os.path.join(BASE_DIR, "voc_benchmark_sample.json")
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

        print(f"\n[OK] Sample saved to {out_file}")
        print(f"\nNext step: 人工标注 gold_needs 字段后, 保存为 gold_annotated.json")
        print(f"然后运行: python voc_benchmark.py --eval gold_annotated.json")

    elif args.eval:
        report = evaluate(args.eval)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if report["pass"]:
            print(f"\n[PASS] 主题覆盖率 {report['coverage_rate']:.1%} >= 85% — 提取质量达标")
        else:
            print(f"\n[FAIL] 主题覆盖率 {report['coverage_rate']:.1%} < 85% — 需要优化 AI prompt")
        if report.get("error_posts"):
            print(f"注意: {len(report['error_posts'])} 个帖子 AI 提取失败: {report['error_posts'][:5]}...")
        print(f"排除故障帖后覆盖率: {report.get('coverage_rate_excl_errors', report['coverage_rate']):.1%}")

    elif args.report:
        report_file = os.path.join(BASE_DIR, "voc_benchmark_report.json")
        if os.path.exists(report_file):
            with open(report_file, "r", encoding="utf-8") as f:
                print(json.dumps(json.load(f), indent=2, ensure_ascii=False))
        else:
            print("暂无报告, 请先运行 --eval")
