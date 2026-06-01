#!/usr/bin/env python3
"""
fix_sentiment.py — sentiment_patterns 扩充 + rule 层情感重算（方案 C 修正版）

问题：
  - 当前 tag_rules.json 有 60 正面 + 73 负面关键词
  - price_value 50% neutral 异常，服务/价格/等待类情感词覆盖不足
  - 需扩充到 ~100+100

操作：
  1. 合并新增关键词到现有列表（去重）
  2. 全量重算 content_topics 中 tag_source='rule' 的 sentiment
  3. 打印修复前后 neutral 率变化

用法：
  python fix_sentiment.py              # 执行修复（更新 DB + 输出新 tag_rules.json）
  python fix_sentiment.py --dry-run    # 仅预览，不写 DB
"""

import sqlite3
import json
import os
import sys
from collections import Counter

# === 配置 ===
DB_PATH = r"D:\ZZH\Analyzer\index.db"
TAG_RULES_PATH = r"D:\ZZH\Analyzer\tag_rules.json"
TAG_RULES_OUTPUT_PATH = r"D:\ZZH\Analyzer\tag_rules.json"  # 直接覆盖原文件

# ============================================================
# 新增关键词定义
# ============================================================

NEW_POSITIVE = [
    # --- 服务类正面 ---
    "friendly staff", "helpful", "professional", "smooth process",
    "hassle-free", "great service", "excellent dealer", "good experience",
    "responsive", "attentive", "accommodating", "prompt service",
    "easy process", "seamless delivery", "went above and beyond",
    # --- 价格类正面 ---
    "good value", "fair price", "reasonable", "competitive pricing",
    "worth every dollar", "bang for buck", "affordable", "good deal",
    "price match",
    # --- 等待类正面 ---
    "quick delivery", "in stock", "ready to go", "fast turnaround",
    "on time", "ahead of schedule", "prompt delivery",
    # --- 保险/金融正面 ---
    "cheap insurance", "low premium", "good finance deal", "low interest",
]

NEW_NEGATIVE = [
    # --- 服务类负面 ---
    "rude", "ignored", "overcharged", "upsell", "pushy",
    "delayed delivery", "terrible service", "unhelpful", "dismissive",
    "unprofessional", "no response", "strung along", "runaround",
    "poor communication",
    # --- 价格类负面 ---
    "price hike", "price gouging", "hidden costs", "unexpected fee",
    "inflated", "not worth it", "steep price",
    # --- 等待类负面 ---
    "months of waiting", "backorder", "no eta", "pushed back",
    "indefinite wait", "delivery nightmare", "cancelled order",
    # --- 保险/金融负面 ---
    "expensive insurance", "high premium", "terrible finance",
    "high interest rate",
]


def load_tag_rules():
    """加载当前 tag_rules.json"""
    if not os.path.exists(TAG_RULES_PATH):
        print(f"[ERROR] tag_rules.json 不存在: {TAG_RULES_PATH}")
        sys.exit(1)
    with open(TAG_RULES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def merge_keywords(existing, new_words):
    """合并关键词列表，去重（大小写不敏感去重，保留原始大小写形式）"""
    seen = set()
    merged = []
    for w in existing:
        key = w.lower().strip()
        if key not in seen:
            seen.add(key)
            merged.append(w)
    for w in new_words:
        key = w.lower().strip()
        if key not in seen:
            seen.add(key)
            merged.append(w)
    return merged


def determine_sentiment(content_lower, positive_keywords, negative_keywords):
    """
    根据帖子内容（已 lower-case）判断情感。
    返回: 'positive' | 'negative' | 'mixed' | 'neutral'
    匹配逻辑：子串匹配（与 tag_posts.py 一致）
    """
    has_pos = any(kw in content_lower for kw in positive_keywords)
    has_neg = any(kw in content_lower for kw in negative_keywords)

    if has_pos and has_neg:
        return "mixed"
    elif has_pos:
        return "positive"
    elif has_neg:
        return "negative"
    else:
        return "neutral"


def print_sentiment_stats(label, sentiments):
    """打印情感分布统计"""
    if not sentiments:
        print(f"  {label}: 无数据")
        return

    n = len(sentiments)
    counter = Counter(sentiments)
    print(f"\n  === {label} ===")
    print(f"  总数: {n}")
    for s in ["positive", "negative", "neutral", "mixed"]:
        c = counter.get(s, 0)
        pct = c / n * 100
        bar = "█" * int(pct / 2)
        print(f"    {s:>10s}: {c:>6d} ({pct:5.1f}%) {bar}")
    neutral_rate = counter.get("neutral", 0) / n * 100
    print(f"  Neutral 率: {neutral_rate:.1f}%")


def main():
    dry_run = "--dry-run" in sys.argv

    if not os.path.exists(DB_PATH):
        print(f"[ERROR] 数据库不存在: {DB_PATH}")
        sys.exit(1)

    # ========================================
    # Step 1: 合并关键词
    # ========================================
    print("[INFO] 加载 tag_rules.json...")
    tag_rules = load_tag_rules()
    sp = tag_rules.get("sentiment_patterns", {})
    existing_pos = sp.get("positive", [])
    existing_neg = sp.get("negative", [])

    merged_pos = merge_keywords(existing_pos, NEW_POSITIVE)
    merged_neg = merge_keywords(existing_neg, NEW_NEGATIVE)

    new_pos_count = len(merged_pos) - len(existing_pos)
    new_neg_count = len(merged_neg) - len(existing_neg)

    print(f"[INFO] 正面关键词: {len(existing_pos)} → {len(merged_pos)} (新增 {new_pos_count})")
    print(f"[INFO] 负面关键词: {len(existing_neg)} → {len(merged_neg)} (新增 {new_neg_count})")

    # 转为小写用于匹配
    pos_lower = [kw.lower() for kw in merged_pos]
    neg_lower = [kw.lower() for kw in merged_neg]

    # ========================================
    # Step 2: 从 DB 读取 rule 层标签 + 帖子内容
    # ========================================
    print("\n[INFO] 连接数据库...")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 读取所有 tag_source='rule' 的 content_topics 及对应 content
    print("[INFO] 读取 rule 层标签 + 帖子内容...")
    rows = conn.execute("""
        SELECT ct.id, ct.content_unit_id, ct.tag, ct.sentiment,
               cu.content
        FROM content_topics ct
        JOIN content_units cu ON ct.content_unit_id = cu.id
        WHERE ct.tag_source = 'rule'
    """).fetchall()
    print(f"[INFO] 共 {len(rows)} 条 rule 层标签记录")

    # ========================================
    # Step 3: 重算 sentiment
    # ========================================
    print("[INFO] 重新计算 sentiment...")
    old_sentiments = []
    new_sentiments = []
    updates = []  # (new_sentiment, ct_id) 用于批量 UPDATE

    for row in rows:
        ct_id = row["id"]
        old_sent = row["sentiment"]
        content = row["content"] or ""
        content_lower = content.lower()

        new_sent = determine_sentiment(content_lower, pos_lower, neg_lower)

        old_sentiments.append(old_sent)
        new_sentiments.append(new_sent)

        if new_sent != old_sent:
            updates.append((new_sent, ct_id))

    # ========================================
    # Step 4: 打印修复前后统计
    # ========================================
    print_sentiment_stats("修复前 (旧 sentiment)", old_sentiments)
    print_sentiment_stats("修复后 (新 sentiment)", new_sentiments)

    # 变化统计
    change_count = len(updates)
    total = len(rows)
    print(f"\n[INFO] 变化统计:")
    print(f"  总记录: {total}")
    print(f"  sentiment 发生变化: {change_count} ({change_count/total*100:.1f}%)")
    print(f"  sentiment 未变化: {total - change_count} ({(total-change_count)/total*100:.1f}%)")

    # 变化方向明细
    if change_count > 0:
        transition_counter = Counter()
        for old_s, new_s in zip(old_sentiments, new_sentiments):
            if old_s != new_s:
                transition_counter[(old_s, new_s)] += 1
        print(f"\n  变化方向明细:")
        for (old_s, new_s), cnt in sorted(transition_counter.items(), key=lambda x: -x[1]):
            print(f"    {old_s:>10s} → {new_s:<10s}: {cnt:>5d}")

    # ========================================
    # Step 5: 写回 DB
    # ========================================
    if dry_run:
        print("\n[DRY-RUN] 不写入数据库。预览完毕。")
    else:
        if updates:
            print(f"\n[INFO] 批量更新 {len(updates)} 条 sentiment...")
            conn.executemany(
                "UPDATE content_topics SET sentiment = ? WHERE id = ?",
                updates
            )
            conn.commit()
            print(f"[OK] 已更新 {len(updates)} 条记录的 sentiment")
        else:
            print("\n[INFO] 无需更新（sentiment 无变化）")

        # ========================================
        # Step 6: 更新 tag_rules.json
        # ========================================
        print(f"\n[INFO] 更新 tag_rules.json...")
        sp["positive"] = merged_pos
        sp["negative"] = merged_neg
        sp["description"] = (
            f"情感关键词匹配 (V3 扩充版: {len(merged_pos)}正+{len(merged_neg)}负。"
            f"扩充方向: 服务/价格/等待/保险金融类情感词)"
        )
        tag_rules["sentiment_patterns"] = sp

        with open(TAG_RULES_OUTPUT_PATH, "w", encoding="utf-8") as f:
            json.dump(tag_rules, f, ensure_ascii=False, indent=2)
        print(f"[OK] 已写入 {TAG_RULES_OUTPUT_PATH}")
        print(f"     正面: {len(merged_pos)} 个关键词")
        print(f"     负面: {len(merged_neg)} 个关键词")

    conn.close()
    print("\n[DONE]")


if __name__ == "__main__":
    main()
