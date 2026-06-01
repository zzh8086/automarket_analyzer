"""
Phase 0 Data Fix Script
Tasks: #1 indexes, #2 drop legacy, #4 platform, #5 quality_flag,
       #6 dedup+unique, #7 FTS5 rebuild, #8 delivery_tracking,
       #9 sentiment_json mixed, #11 cluster#55, #12 off_topic needs

Run: python fix_phase0_data.py
"""
import sqlite3
import json
import sys
from datetime import datetime

DB_PATH = "D:/ZZH/Analyzer/index.db"

def run():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    c = conn.cursor()

    print(f"=== Phase 0 Data Fix — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n")

    # ============================================================
    # #1: Create missing indexes
    # ============================================================
    print("--- #1: Creating missing indexes ---")
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_cu_market ON content_units(market)",
        "CREATE INDEX IF NOT EXISTS idx_cu_source_type ON content_units(source_type)",
        "CREATE INDEX IF NOT EXISTS idx_cu_date ON content_units(date)",
        "CREATE INDEX IF NOT EXISTS idx_cu_market_date ON content_units(market, date)",
        "CREATE INDEX IF NOT EXISTS idx_cu_market_source ON content_units(market, source_type)",
        "CREATE INDEX IF NOT EXISTS idx_cu_signal ON content_units(signal_score)",
        "CREATE INDEX IF NOT EXISTS idx_ct_tag ON content_topics(tag)",
        "CREATE INDEX IF NOT EXISTS idx_ct_sentiment ON content_topics(tag, sentiment)",
        "CREATE INDEX IF NOT EXISTS idx_ct_cuid ON content_topics(content_unit_id)",
        "CREATE INDEX IF NOT EXISTS idx_cm_model ON content_mentions(model_key)",
        "CREATE INDEX IF NOT EXISTS idx_cm_cuid ON content_mentions(content_unit_id)",
        # Additional indexes for V2.1 tables
        "CREATE INDEX IF NOT EXISTS idx_ns_content ON need_statements(content_unit_id)",
        "CREATE INDEX IF NOT EXISTS idx_ns_category ON need_statements(need_category)",
        "CREATE INDEX IF NOT EXISTS idx_ns_cluster ON need_statements(topic_cluster_id)",
        "CREATE INDEX IF NOT EXISTS idx_tc_category ON topic_clusters(primary_category)",
        "CREATE INDEX IF NOT EXISTS idx_tc_market ON topic_clusters(market)",
    ]
    for idx_sql in indexes:
        name = idx_sql.split("EXISTS ")[1].split(" ")[0]
        c.execute(idx_sql)
        print(f"  OK: {name}")
    conn.commit()
    print(f"  Created {len(indexes)} indexes\n")

    # ============================================================
    # #2: Drop legacy table agg_brand_topic_sentiment
    # ============================================================
    print("--- #2: Dropping legacy table ---")
    c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='agg_brand_topic_sentiment' AND type='table'")
    if c.fetchone()[0] > 0:
        c.execute("SELECT COUNT(*) FROM agg_brand_topic_sentiment")
        cnt = c.fetchone()[0]
        c.execute("DROP TABLE agg_brand_topic_sentiment")
        conn.commit()
        print(f"  Dropped agg_brand_topic_sentiment ({cnt} rows)\n")
    else:
        print("  Table not found, skip\n")

    # ============================================================
    # #11: Fix cluster #55 need_count (834 → 792)
    # ============================================================
    print("--- #11: Fixing cluster #55 need_count ---")
    c.execute("SELECT need_count FROM topic_clusters WHERE id = 55")
    row = c.fetchone()
    if row:
        old_count = row[0]
        c.execute("SELECT COUNT(*) FROM need_statements WHERE topic_cluster_id = 55")
        actual = c.fetchone()[0]
        if old_count != actual:
            c.execute("UPDATE topic_clusters SET need_count = ? WHERE id = 55", (actual,))
            conn.commit()
            print(f"  Fixed: {old_count} → {actual}\n")
        else:
            print(f"  Already correct ({actual}), skip\n")
    else:
        print("  Cluster #55 not found, skip\n")

    # ============================================================
    # #12: Delete off_topic need_statements
    # ============================================================
    print("--- #12: Deleting off_topic need_statements ---")
    c.execute("SELECT COUNT(*) FROM need_statements WHERE need_category = 'off_topic'")
    off_topic_count = c.fetchone()[0]
    if off_topic_count > 0:
        c.execute("DELETE FROM need_statements WHERE need_category = 'off_topic'")
        conn.commit()
        print(f"  Deleted {off_topic_count} off_topic needs\n")
    else:
        print("  None found, skip\n")

    # ============================================================
    # #4: Fix platform (Unknown → Whirlpool)
    # ============================================================
    print("--- #4: Fixing platform labels ---")
    # Find Unknown platform records that are actually Whirlpool (source_id contains whrl.pl)
    c.execute("""
        SELECT COUNT(*) FROM content_units
        WHERE json_extract(source_metadata, '$.source_platform') IS NULL
           OR json_extract(source_metadata, '$.source_platform') = 'Unknown'
    """)
    unknown_count = c.fetchone()[0]
    print(f"  Unknown platform records: {unknown_count}")

    # Fix: update source_metadata to set source_platform = 'Whirlpool' for whrl.pl source_ids
    c.execute("""
        SELECT id, source_metadata FROM content_units
        WHERE (json_extract(source_metadata, '$.source_platform') IS NULL
               OR json_extract(source_metadata, '$.source_platform') = 'Unknown')
          AND source_id LIKE '%whrl.pl%'
    """)
    rows = c.fetchall()
    whrl_fixed = 0
    for row_id, meta_str in rows:
        meta = json.loads(meta_str) if meta_str else {}
        meta['source_platform'] = 'Whirlpool'
        c.execute("UPDATE content_units SET source_metadata = ? WHERE id = ?",
                  (json.dumps(meta, ensure_ascii=False), row_id))
        whrl_fixed += 1
        if whrl_fixed % 5000 == 0:
            print(f"  ... processed {whrl_fixed}/{len(rows)}")
    conn.commit()
    print(f"  Fixed {whrl_fixed} Unknown → Whirlpool")

    # Check remaining Unknown
    c.execute("""
        SELECT COUNT(*) FROM content_units
        WHERE json_extract(source_metadata, '$.source_platform') IS NULL
           OR json_extract(source_metadata, '$.source_platform') = 'Unknown'
    """)
    remaining_unknown = c.fetchone()[0]
    print(f"  Remaining Unknown: {remaining_unknown}\n")

    # ============================================================
    # #8: Fix delivery_tracking leakage to non-Whirlpool platforms
    # ============================================================
    print("--- #8: Fixing delivery_tracking platform leakage ---")
    c.execute("""
        SELECT COUNT(*) FROM content_topics ct
        JOIN content_units cu ON ct.content_unit_id = cu.id
        WHERE ct.tag = 'delivery_tracking'
          AND (json_extract(cu.source_metadata, '$.source_platform') != 'Whirlpool'
               OR json_extract(cu.source_metadata, '$.source_platform') IS NULL)
    """)
    leak_count = c.fetchone()[0]
    print(f"  Non-Whirlpool delivery_tracking tags: {leak_count}")

    if leak_count > 0:
        # Delete these mistagged content_topics
        c.execute("""
            DELETE FROM content_topics
            WHERE tag = 'delivery_tracking'
              AND content_unit_id IN (
                  SELECT cu.id FROM content_units cu
                  WHERE json_extract(cu.source_metadata, '$.source_platform') != 'Whirlpool'
                     OR json_extract(cu.source_metadata, '$.source_platform') IS NULL
              )
        """)
        conn.commit()
        print(f"  Deleted {leak_count} leaked delivery_tracking tags\n")
    else:
        print("  No leakage, skip\n")

    # ============================================================
    # #5: Add quality_flag column + mark low quality
    # ============================================================
    print("--- #5: Adding quality_flag column ---")
    c.execute("SELECT COUNT(*) FROM pragma_table_info('content_units') WHERE name='quality_flag'")
    if c.fetchone()[0] == 0:
        c.execute("ALTER TABLE content_units ADD COLUMN quality_flag TEXT DEFAULT 'normal'")
        conn.commit()
        print("  Column added")
    else:
        print("  Column already exists")

    # Mark [deleted]/[removed]
    c.execute("""
        UPDATE content_units SET quality_flag = 'deleted'
        WHERE quality_flag = 'normal'
          AND (content = '[deleted]' OR content = '[removed]')
    """)
    deleted_count = c.rowcount
    print(f"  Marked {deleted_count} as 'deleted'")

    # Mark too_short (<= 20 chars)
    c.execute("""
        UPDATE content_units SET quality_flag = 'too_short'
        WHERE quality_flag = 'normal'
          AND (LENGTH(content) <= 20 OR content IS NULL OR content = '')
    """)
    short_count = c.rowcount
    print(f"  Marked {short_count} as 'too_short'")
    conn.commit()

    c.execute("SELECT quality_flag, COUNT(*) FROM content_units GROUP BY quality_flag")
    print("  Distribution:")
    for r in c.fetchall():
        print(f"    {r[0]}: {r[1]:,}")
    print()

    # ============================================================
    # #6: Dedup + UNIQUE constraints
    # ============================================================
    print("--- #6: Deduplication ---")

    # Dedup content_topics (content_unit_id, tag)
    c.execute("""
        SELECT content_unit_id, tag, COUNT(*) as cnt
        FROM content_topics
        GROUP BY content_unit_id, tag
        HAVING cnt > 1
    """)
    dupes_ct = c.fetchall()
    if dupes_ct:
        for cu_id, tag, cnt in dupes_ct:
            # Keep the one with the most metadata, delete the rest
            c.execute("""
                SELECT id, LENGTH(COALESCE(topic_metadata, '')) as meta_len
                FROM content_topics
                WHERE content_unit_id = ? AND tag = ?
                ORDER BY meta_len DESC
            """, (cu_id, tag))
            rows = c.fetchall()
            keep_id = rows[0][0]
            delete_ids = [r[0] for r in rows[1:]]
            if delete_ids:
                c.execute(f"DELETE FROM content_topics WHERE id IN ({','.join(str(i) for i in delete_ids)})")
        conn.commit()
        print(f"  Deduped {len(dupes_ct)} content_topics groups")
    else:
        print("  No content_topics duplicates")

    # Dedup content_mentions (content_unit_id, model_key)
    c.execute("""
        SELECT content_unit_id, model_key, COUNT(*) as cnt
        FROM content_mentions
        GROUP BY content_unit_id, model_key
        HAVING cnt > 1
    """)
    dupes_cm = c.fetchall()
    if dupes_cm:
        for cu_id, model_key, cnt in dupes_cm:
            c.execute("""
                SELECT id FROM content_mentions
                WHERE content_unit_id = ? AND model_key = ?
                ORDER BY id
            """, (cu_id, model_key))
            rows = c.fetchall()
            keep_id = rows[0][0]
            delete_ids = [r[0] for r in rows[1:]]
            if delete_ids:
                c.execute(f"DELETE FROM content_mentions WHERE id IN ({','.join(str(i) for i in delete_ids)})")
        conn.commit()
        print(f"  Deduped {len(dupes_cm)} content_mentions groups")
    else:
        print("  No content_mentions duplicates")

    # Add UNIQUE constraints (requires table rebuild for SQLite)
    # Skip UNIQUE constraints — SQLite requires CREATE TABLE to add UNIQUE,
    # which is too risky for a live DB. The dedup above handles existing issues.
    # Future: add constraints when rebuilding schema.
    print("  UNIQUE constraints skipped (requires table rebuild, defer to C-8)\n")

    # ============================================================
    # #9: Fix sentiment_json — add mixed dimension
    # ============================================================
    print("--- #9: Fixing sentiment_json (add mixed) ---")
    c.execute("SELECT id, sentiment_json FROM topic_clusters")
    clusters = c.fetchall()
    updated = 0
    for tc_id, sent_json_str in clusters:
        if not sent_json_str:
            continue
        sent = json.loads(sent_json_str)
        if 'mixed' not in sent:
            # Calculate mixed from content_topics for this cluster's needs
            c.execute("""
                SELECT COUNT(DISTINCT cu.id)
                FROM content_units cu
                JOIN content_topics ct ON cu.id = ct.content_unit_id
                JOIN need_statements ns ON ns.content_unit_id = cu.id AND ns.need_category = ct.tag
                WHERE ns.topic_cluster_id = ? AND ct.sentiment = 'mixed'
            """, (tc_id,))
            mixed_count = c.fetchone()[0]
            sent['mixed'] = mixed_count
            c.execute("UPDATE topic_clusters SET sentiment_json = ? WHERE id = ?",
                      (json.dumps(sent, ensure_ascii=False), tc_id))
            updated += 1
    conn.commit()
    print(f"  Updated {updated} clusters with mixed dimension\n")

    # ============================================================
    # #7: Rebuild FTS5 with porter tokenizer + triggers
    # ============================================================
    print("--- #7: Rebuilding FTS5 ---")

    # Drop old FTS table and triggers
    c.execute("DROP TABLE IF EXISTS content_fts")
    c.execute("DROP TRIGGER IF EXISTS content_fts_insert")
    c.execute("DROP TRIGGER IF EXISTS content_fts_delete")
    c.execute("DROP TRIGGER IF EXISTS content_fts_update")
    conn.commit()
    print("  Dropped old FTS5 table and triggers")

    # Create new FTS5 with porter tokenizer
    c.execute("""
        CREATE VIRTUAL TABLE content_fts USING fts5(
            content, content_tokenized, source_metadata,
            content='content_units', content_rowid='id',
            tokenize='porter unicode61'
        )
    """)
    conn.commit()
    print("  Created FTS5 with porter unicode61 tokenizer")

    # Populate FTS — only normal quality content
    c.execute("""
        INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
        SELECT id, content, content_tokenized, source_metadata
        FROM content_units
        WHERE quality_flag = 'normal'
    """)
    fts_count = c.rowcount
    conn.commit()
    print(f"  Populated FTS5 with {fts_count:,} rows (excluding low quality)")

    # Create sync triggers
    c.execute("""
        CREATE TRIGGER content_fts_insert AFTER INSERT ON content_units
        WHEN NEW.quality_flag = 'normal'
        BEGIN
            INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
            VALUES (NEW.id, NEW.content, NEW.content_tokenized, NEW.source_metadata);
        END
    """)
    c.execute("""
        CREATE TRIGGER content_fts_delete AFTER DELETE ON content_units
        BEGIN
            DELETE FROM content_fts WHERE rowid = OLD.id;
        END
    """)
    c.execute("""
        CREATE TRIGGER content_fts_update AFTER UPDATE ON content_units
        BEGIN
            DELETE FROM content_fts WHERE rowid = OLD.id;
            INSERT INTO content_fts(rowid, content, content_tokenized, source_metadata)
            VALUES (NEW.id, NEW.content, NEW.content_tokenized, NEW.source_metadata);
        END
    """)
    conn.commit()
    print("  Created 3 sync triggers\n")

    # ============================================================
    # Final verification
    # ============================================================
    print("=== Verification ===")

    checks = [
        ("content_units", "SELECT COUNT(*) FROM content_units"),
        ("content_topics", "SELECT COUNT(*) FROM content_topics"),
        ("content_mentions", "SELECT COUNT(*) FROM content_mentions"),
        ("need_statements", "SELECT COUNT(*) FROM need_statements"),
        ("topic_clusters", "SELECT COUNT(*) FROM topic_clusters"),
        ("content_fts", "SELECT COUNT(*) FROM content_fts"),
        ("indexes", "SELECT COUNT(*) FROM sqlite_master WHERE type='index'"),
        ("triggers", "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'"),
        ("tables", "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"),
        ("quality_flag dist", "SELECT quality_flag, COUNT(*) FROM content_units GROUP BY quality_flag"),
        ("platform dist", "SELECT json_extract(source_metadata, '$.source_platform'), COUNT(*) FROM content_units GROUP BY 1 ORDER BY 2 DESC"),
        ("delivery_tracking count", "SELECT COUNT(*) FROM content_topics WHERE tag='delivery_tracking'"),
    ]
    for label, sql in checks:
        try:
            result = c.execute(sql).fetchall()
            if len(result) <= 5:
                print(f"  {label}: {result}")
            else:
                print(f"  {label}: {len(result)} rows")
        except Exception as e:
            print(f"  {label}: ERROR — {e}")

    conn.close()
    print(f"\n=== Phase 0 Data Fix Complete — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===")

if __name__ == "__main__":
    run()
