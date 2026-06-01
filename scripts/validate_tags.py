"""Validate tag/sentiment/weight/source values in content_topics table."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "index.db"

# Valid values defined in tag_schema.json
VALID_TAGS = {
    "price_value",
    "fbt_lease",
    "range_charging",
    "ride_comfort",
    "interior_build",
    "tech_software",
    "practicality",
    "after_sales",
    "brand_perception",
    "competition",
    "buying_process",
    "purchase_motivation",
    "au_conditions",
    "au_policy",
    "delivery_tracking",
    "off_topic",
    # V3 新增
    "driving_dynamics",
    "fuel_efficiency",
    "reliability_safety",
    "th_conditions",
    "th_policy",
}

VALID_SENTIMENTS = {"positive", "negative", "neutral", "mixed"}
VALID_WEIGHTS = {"primary", "secondary"}
VALID_SOURCES = {"subratings", "rule", "ai", "hybrid"}


def main():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    violations = 0

    # Check invalid tags
    cursor.execute("SELECT DISTINCT tag FROM content_topics")
    all_tags = {r["tag"] for r in cursor.fetchall()}
    invalid_tags = all_tags - VALID_TAGS
    if invalid_tags:
        print(f"[VIOLATION] Invalid tags: {invalid_tags}")
        for t in invalid_tags:
            cursor.execute("SELECT COUNT(*) as cnt FROM content_topics WHERE tag = ?", (t,))
            print(f"  {t}: {cursor.fetchone()['cnt']} rows")
        violations += 1
    else:
        print("[OK] All tags valid")

    # Check invalid sentiments
    cursor.execute("SELECT DISTINCT sentiment FROM content_topics")
    all_s = {r["sentiment"] for r in cursor.fetchall()}
    invalid_s = all_s - VALID_SENTIMENTS
    if invalid_s:
        print(f"[VIOLATION] Invalid sentiments: {invalid_s}")
        for s in invalid_s:
            cursor.execute(
                "SELECT COUNT(*) as cnt FROM content_topics WHERE sentiment = ?", (s,)
            )
            print(f"  {s}: {cursor.fetchone()['cnt']} rows")
        violations += 1
    else:
        print("[OK] All sentiments valid")

    # Check invalid weights
    cursor.execute("SELECT DISTINCT weight FROM content_topics")
    all_w = {r["weight"] for r in cursor.fetchall() if r["weight"]}
    invalid_w = all_w - VALID_WEIGHTS
    if invalid_w:
        print(f"[VIOLATION] Invalid weights: {invalid_w}")
        for w in invalid_w:
            cursor.execute(
                "SELECT COUNT(*) as cnt FROM content_topics WHERE weight = ?", (w,)
            )
            print(f"  {w}: {cursor.fetchone()['cnt']} rows")
        violations += 1
    else:
        print("[OK] All weights valid")

    # Check invalid sources
    cursor.execute("SELECT DISTINCT tag_source FROM content_topics")
    all_src = {r["tag_source"] for r in cursor.fetchall() if r["tag_source"]}
    invalid_src = all_src - VALID_SOURCES
    if invalid_src:
        print(f"[VIOLATION] Invalid tag_source values: {invalid_src}")
        for src in invalid_src:
            cursor.execute(
                "SELECT COUNT(*) as cnt FROM content_topics WHERE tag_source = ?", (src,)
            )
            print(f"  {src}: {cursor.fetchone()['cnt']} rows")
        violations += 1
    else:
        print("[OK] All tag_sources valid")

    # Summary
    print(f"\n{'='*40}")
    if violations == 0:
        print("All validations PASSED. No violations found.")
    else:
        print(f"Found {violations} category(ies) with violations.")
    print(f"{'='*40}")

    conn.close()
    return 0 if violations == 0 else 1


if __name__ == "__main__":
    exit(main())
