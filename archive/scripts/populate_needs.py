"""Populate need_statements table from extracted_needs in source_metadata JSON."""
import sqlite3, json, os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")

def main():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    c = conn.cursor()

    # Clear existing
    c.execute("DELETE FROM need_statements")

    # Fetch all content_units with extracted_needs
    c.execute("""
        SELECT id, source_metadata
        FROM content_units
        WHERE json_extract(source_metadata, '$.extracted_needs') IS NOT NULL
          AND json_array_length(json_extract(source_metadata, '$.extracted_needs')) > 0
    """)

    inserted = 0
    skipped = 0

    for unit_id, meta_json in c.fetchall():
        try:
            meta = json.loads(meta_json) if meta_json else {}
        except json.JSONDecodeError:
            skipped += 1
            continue

        prompt_hash = meta.get("prompt_hash") or None
        needs = meta.get("extracted_needs", [])
        if not needs:
            skipped += 1
            continue

        for n in needs:
            if not isinstance(n, dict):
                continue
            need_text = (n.get("need_text") or "").strip()
            if not need_text:
                continue

            need_category = n.get("need_category", "off_topic")
            affected_feature = n.get("affected_feature") or None
            importance = n.get("importance", "medium")
            satisfaction = n.get("satisfaction", "neutral")

            # Validate enums
            if importance not in ("critical", "high", "medium", "low"):
                importance = "medium"
            if satisfaction not in ("satisfied", "neutral", "dissatisfied", "very_dissatisfied"):
                satisfaction = "neutral"

            try:
                c.execute(
                    """INSERT INTO need_statements
                       (content_unit_id, need_text, need_category, affected_feature,
                        importance, satisfaction, extraction_method, prompt_hash, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'ai', ?, datetime('now'))""",
                    (unit_id, need_text, need_category, affected_feature,
                     importance, satisfaction, prompt_hash)
                )
                inserted += 1
            except Exception as e:
                skipped += 1

    conn.commit()

    # Stats
    c.execute("SELECT COUNT(*) FROM need_statements")
    total = c.fetchone()[0]
    c.execute("SELECT need_category, COUNT(*) FROM need_statements GROUP BY need_category ORDER BY COUNT(*) DESC")
    print(f"Inserted: {inserted}, Skipped: {skipped}")
    print(f"Total need_statements: {total}")
    print("\nBy category:")
    for row in c.fetchall():
        print(f"  {row[0]:30s} {row[1]:5d}")

    conn.close()
    return 0

if __name__ == "__main__":
    exit(main())
