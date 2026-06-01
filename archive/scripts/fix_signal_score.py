#!/usr/bin/env python3
"""
fix_signal_score.py — signal_score 重新设计（方案 B）

问题：
  - 当前 calc_signal_score 设计值域 [0,1]，实际输出 [0,100]
  - 79.4% 数据在 1-5 区间，区分度差
  - tag_rules.json 中定义的 boosts/penalties 完全未实现

新设计（值域 [0.0, 1.0]）：
  基础分 = upvotes 归一化 [0, 0.3] (50 赞封顶)
         + 内容长度归一化 [0, 0.2] (1000 字封顶)
         + 楼主 +0.1
  source_type 权重乘数（除以 0.85 归一化）
  boosts: has_purchase_motivation +0.15, multiple_vehicles +0.1,
          long_content +0.1, has_sentiment_target +0.1
  penalties: very_short -0.2, off_topic -0.15, only_url -0.3
  clamp 到 [0.0, 1.0]

用法：
  python fix_signal_score.py              # 执行修复
  python fix_signal_score.py --dry-run    # 仅预览，不写 DB
"""

import sqlite3
import json
import os
import re
import sys
from pathlib import Path
from collections import Counter

# === 配置 ===
DB_PATH = r"D:\ZZH\Analyzer\index.db"
ORIGINALDATA_DIR = r"D:\ZZH\Analyzer\Originaldata"

# source_type 权重（来自 tag_rules.json signal_scoring.default_weights）
SOURCE_WEIGHTS = {
    "dealer_feedback": 0.85,
    "forum_post": 0.65,
    "chat_message": 0.35,
    "youtube_comment": 0.25,
}
MAX_WEIGHT = 0.85  # 归一化除数

# boosts / penalties（来自 tag_rules.json signal_scoring）
BOOST_PURCHASE_MOTIVATION = 0.15
BOOST_MULTIPLE_VEHICLES = 0.10
BOOST_LONG_CONTENT = 0.10
BOOST_SENTIMENT_TARGET = 0.10

PENALTY_VERY_SHORT = -0.20
PENALTY_OFF_TOPIC = -0.15
PENALTY_ONLY_URL = -0.30

# 归一化参数
UPVOTE_CAP = 50       # 50 赞封顶 → 0.3
UPVOTE_MAX_SCORE = 0.3
LENGTH_CAP = 1000     # 1000 字封顶 → 0.2
LENGTH_MAX_SCORE = 0.2
OP_BONUS = 0.1
LONG_CONTENT_THRESHOLD = 500   # > 500 字触发 long_content boost
VERY_SHORT_THRESHOLD = 30      # < 30 字触发 very_short penalty

# URL-only 正则
URL_ONLY_RE = re.compile(r'^\s*https?://\S+\s*$', re.IGNORECASE)


def build_score_lookup():
    """
    从 Originaldata JSON 文件构建 source_id → score 的映射。
    source_id 格式：{filename}__{shortLink}__{floor}
    """
    lookup = {}
    original_dir = Path(ORIGINALDATA_DIR)
    if not original_dir.exists():
        print(f"[WARN] Originaldata 目录不存在: {ORIGINALDATA_DIR}")
        return lookup

    json_files = list(original_dir.glob("*.json"))
    print(f"[INFO] 扫描 {len(json_files)} 个 Originaldata JSON 文件...")

    for jf in json_files:
        filename = jf.name
        try:
            with open(jf, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            print(f"[WARN] 跳过无法解析的文件: {filename} ({e})")
            continue

        for post in data.get("posts", []):
            short_link = post.get("shortLink", "")
            floor = post.get("floor")
            score = post.get("score") or 0  # None → 0
            source_id = f"{filename}__{short_link}__{floor}"
            lookup[source_id] = score

    print(f"[INFO] 构建了 {len(lookup)} 条 source_id → score 映射")
    return lookup


def calc_signal_score_v2(content, source_type, is_op, upvotes,
                         has_purchase_motivation, multiple_vehicles,
                         has_sentiment_target, has_off_topic):
    """
    新的 signal_score 计算函数，值域 [0.0, 1.0]。
    """
    # --- 基础分 ---
    # upvotes 归一化到 [0, 0.3]，50 赞封顶
    upvote_score = min(upvotes / UPVOTE_CAP, 1.0) * UPVOTE_MAX_SCORE

    # 内容长度归一化到 [0, 0.2]，1000 字封顶
    content_len = len(content) if content else 0
    length_score = min(content_len / LENGTH_CAP, 1.0) * LENGTH_MAX_SCORE

    # 楼主加分
    op_score = OP_BONUS if is_op else 0.0

    base = upvote_score + length_score + op_score

    # --- source_type 权重乘数 ---
    weight = SOURCE_WEIGHTS.get(source_type, 0.60)
    normalized_weight = weight / MAX_WEIGHT  # 归一化到 [0, 1]

    score = base * normalized_weight

    # --- Boosts ---
    if has_purchase_motivation:
        score += BOOST_PURCHASE_MOTIVATION
    if multiple_vehicles:
        score += BOOST_MULTIPLE_VEHICLES
    if content_len > LONG_CONTENT_THRESHOLD:
        score += BOOST_LONG_CONTENT
    if has_sentiment_target:
        score += BOOST_SENTIMENT_TARGET

    # --- Penalties ---
    if content_len < VERY_SHORT_THRESHOLD:
        score += PENALTY_VERY_SHORT  # 负值
    if has_off_topic:
        score += PENALTY_OFF_TOPIC
    if content and URL_ONLY_RE.match(content.strip()):
        score += PENALTY_ONLY_URL

    # --- Clamp ---
    return round(max(0.0, min(score, 1.0)), 4)


def print_distribution(label, scores):
    """打印分布统计"""
    if not scores:
        print(f"  {label}: 无数据")
        return

    n = len(scores)
    avg = sum(scores) / n
    sorted_scores = sorted(scores)
    median = sorted_scores[n // 2]

    # 分桶
    buckets = [
        ("0.0", lambda s: s == 0.0),
        ("(0.0, 0.1]", lambda s: 0.0 < s <= 0.1),
        ("(0.1, 0.2]", lambda s: 0.1 < s <= 0.2),
        ("(0.2, 0.3]", lambda s: 0.2 < s <= 0.3),
        ("(0.3, 0.4]", lambda s: 0.3 < s <= 0.4),
        ("(0.4, 0.5]", lambda s: 0.4 < s <= 0.5),
        ("(0.5, 0.6]", lambda s: 0.5 < s <= 0.6),
        ("(0.6, 0.7]", lambda s: 0.6 < s <= 0.7),
        ("(0.7, 0.8]", lambda s: 0.7 < s <= 0.8),
        ("(0.8, 0.9]", lambda s: 0.8 < s <= 0.9),
        ("(0.9, 1.0]", lambda s: 0.9 < s <= 1.0),
    ]

    print(f"\n  === {label} ===")
    print(f"  总数: {n}  |  均值: {avg:.4f}  |  中位数: {median:.4f}")
    print(f"  最小: {sorted_scores[0]:.4f}  |  最大: {sorted_scores[-1]:.4f}")
    print(f"  分布:")
    for bucket_label, bucket_fn in buckets:
        count = sum(1 for s in sorted_scores if bucket_fn(s))
        pct = count / n * 100
        bar = "█" * int(pct / 2)
        print(f"    {bucket_label:>12s}: {count:>6d} ({pct:5.1f}%) {bar}")


def main():
    dry_run = "--dry-run" in sys.argv

    if not os.path.exists(DB_PATH):
        print(f"[ERROR] 数据库不存在: {DB_PATH}")
        sys.exit(1)

    # Step 1: 构建 upvotes 查找表
    score_lookup = build_score_lookup()

    # Step 2: 从 DB 读取所有需要的数据
    print("\n[INFO] 连接数据库...")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 2a: content_units 基础数据
    print("[INFO] 读取 content_units...")
    rows = conn.execute("""
        SELECT id, source_id, content, source_type, source_metadata, signal_score
        FROM content_units
    """).fetchall()
    print(f"[INFO] 共 {len(rows)} 条 content_units")

    # 2b: 构建 content_unit_id → intent 映射（intent 是 content_units 表的列）
    print("[INFO] 读取 intent 数据...")
    intent_map = {}
    for row in conn.execute("SELECT id, intent FROM content_units"):
        intent_map[row["id"]] = row["intent"] or ""

    # 2c: 构建 content_unit_id → 不同 model_key 数量
    print("[INFO] 读取 content_mentions（multiple_vehicles 判断）...")
    vehicle_count_map = {}
    for row in conn.execute("""
        SELECT content_unit_id, COUNT(DISTINCT model_key) as cnt
        FROM content_mentions
        GROUP BY content_unit_id
    """):
        vehicle_count_map[row["content_unit_id"]] = row["cnt"]

    # 2d: 构建 content_unit_id → 是否有非空 sentiment_targets
    print("[INFO] 读取 content_topics（sentiment_targets 判断）...")
    sentiment_target_set = set()
    for row in conn.execute("""
        SELECT content_unit_id, topic_metadata
        FROM content_topics
        WHERE topic_metadata IS NOT NULL
    """):
        try:
            meta = json.loads(row["topic_metadata"])
            targets = meta.get("sentiment_targets", [])
            if targets and len(targets) > 0:
                # 检查是否有非空 target
                for t in targets:
                    if t and (t.get("feature") or t.get("sentiment")):
                        sentiment_target_set.add(row["content_unit_id"])
                        break
        except (json.JSONDecodeError, TypeError):
            pass

    # 2e: 构建 content_unit_id → 是否有 off_topic 标签
    print("[INFO] 读取 off_topic 标签...")
    off_topic_set = set()
    for row in conn.execute("""
        SELECT content_unit_id FROM content_topics WHERE tag = 'off_topic'
    """):
        off_topic_set.add(row["content_unit_id"])

    # Step 3: 计算新的 signal_score
    print("\n[INFO] 计算新 signal_score...")
    old_scores = []
    new_scores = []
    updates = []  # (new_score, id) 用于批量 UPDATE

    matched_scores = 0
    unmatched_scores = 0

    for row in rows:
        cuid = row["id"]
        source_id = row["source_id"]
        content = row["content"] or ""
        source_type = row["source_type"] or "forum_post"
        old_score = row["signal_score"]

        # 解析 source_metadata
        is_op = False
        try:
            meta = json.loads(row["source_metadata"]) if row["source_metadata"] else {}
            is_op = bool(meta.get("is_op", False))
        except (json.JSONDecodeError, TypeError):
            meta = {}

        # 获取 upvotes
        upvotes = score_lookup.get(source_id, 0)
        if upvotes > 0:
            matched_scores += 1
        elif source_id in score_lookup:
            matched_scores += 1  # 有映射但 score=0
        else:
            unmatched_scores += 1

        # 判断 boosts
        intent = intent_map.get(cuid, "")
        has_purchase_motivation = (
            intent != "" and
            intent != "info_sharing"
        )
        multiple_vehicles = vehicle_count_map.get(cuid, 0) >= 2
        has_sentiment_target = cuid in sentiment_target_set

        # 判断 penalties
        has_off_topic = cuid in off_topic_set

        # 计算新分数
        new_score = calc_signal_score_v2(
            content=content,
            source_type=source_type,
            is_op=is_op,
            upvotes=upvotes,
            has_purchase_motivation=has_purchase_motivation,
            multiple_vehicles=multiple_vehicles,
            has_sentiment_target=has_sentiment_target,
            has_off_topic=has_off_topic,
        )

        old_scores.append(old_score if old_score is not None else 0.0)
        new_scores.append(new_score)
        updates.append((new_score, cuid))

    # Step 4: 打印修复前后分布
    print_distribution("修复前 (旧 signal_score)", old_scores)
    print_distribution("修复后 (新 signal_score)", new_scores)

    print(f"\n[INFO] Upvotes 匹配统计:")
    print(f"  匹配到 source_id: {matched_scores}")
    print(f"  未匹配 (默认 score=0): {unmatched_scores}")

    # Boosts/Penalties 触发统计
    boost_pm = sum(1 for r in rows if intent_map.get(r["id"], "") not in ("", "info_sharing"))
    boost_mv = sum(1 for r in rows if vehicle_count_map.get(r["id"], 0) >= 2)
    boost_lc = sum(1 for r in rows if len(r["content"] or "") > LONG_CONTENT_THRESHOLD)
    boost_st = len(sentiment_target_set)
    pen_vs = sum(1 for r in rows if len(r["content"] or "") < VERY_SHORT_THRESHOLD)
    pen_ot = len(off_topic_set)
    pen_url = sum(1 for r in rows if (r["content"] or "").strip() and URL_ONLY_RE.match((r["content"] or "").strip()))

    print(f"\n[INFO] Boosts 触发统计:")
    print(f"  has_purchase_motivation (+{BOOST_PURCHASE_MOTIVATION}): {boost_pm} 条")
    print(f"  multiple_vehicles (+{BOOST_MULTIPLE_VEHICLES}): {boost_mv} 条")
    print(f"  long_content >{LONG_CONTENT_THRESHOLD}字 (+{BOOST_LONG_CONTENT}): {boost_lc} 条")
    print(f"  has_sentiment_target (+{BOOST_SENTIMENT_TARGET}): {boost_st} 条")
    print(f"\n[INFO] Penalties 触发统计:")
    print(f"  very_short <{VERY_SHORT_THRESHOLD}字 ({PENALTY_VERY_SHORT}): {pen_vs} 条")
    print(f"  off_topic ({PENALTY_OFF_TOPIC}): {pen_ot} 条")
    print(f"  only_url ({PENALTY_ONLY_URL}): {pen_url} 条")

    # Step 5: 写回 DB
    if dry_run:
        print("\n[DRY-RUN] 不写入数据库。预览完毕。")
    else:
        print(f"\n[INFO] 批量更新 {len(updates)} 条 signal_score...")
        conn.executemany(
            "UPDATE content_units SET signal_score = ? WHERE id = ?",
            updates
        )
        conn.commit()
        print(f"[OK] 已更新 {len(updates)} 条记录的 signal_score")

    conn.close()
    print("[DONE]")


if __name__ == "__main__":
    main()
