#!/usr/bin/env python3
"""One-shot fix: remove leaked intent tags from post_topics and normalize intent values."""
import sqlite3, os, sys

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
if not os.path.exists(DB):
    print(f"ERROR: {DB} not found")
    sys.exit(1)

conn = sqlite3.connect(DB)
conn.execute("PRAGMA journal_mode=WAL")

# --- Check before ---
print("=== Before fixes ===")
for tag in ["speculation", "advice", "design", "info_sharing", "comparison"]:
    count = conn.execute("SELECT COUNT(*) FROM post_topics WHERE tag=?", (tag,)).fetchone()[0]
    if count > 0:
        print(f'  post_topics.tag="{tag}": {count} rows')

print("\nIntent values in posts:")
rows = conn.execute("SELECT intent, COUNT(*) AS cnt FROM posts GROUP BY intent ORDER BY cnt DESC").fetchall()
for intent, cnt in rows:
    print(f"  {intent}: {cnt}")

# --- Fix 1: Remove intent values leaked into post_topics.tag ---
total_deleted = 0
for tag in ["speculation", "advice", "design", "info_sharing", "comparison"]:
    cur = conn.execute("DELETE FROM post_topics WHERE tag=?", (tag,))
    total_deleted += cur.rowcount
print(f"\nRemoved {total_deleted} leaked intent rows from post_topics")

# --- Fix 2: Normalize non-standard intent values ---
mappings = [
    ("recommendation", "praise"),
    ("comment", "info_sharing"),
    ("opinion", "info_sharing"),
    ("agreement", "info_sharing"),
    ("joke", "off_topic"),
    ("apology", "off_topic"),
    ("warning", "advice"),
    ("request", "advice"),
    ("defense", "advice"),
]
for old, new in mappings:
    cur = conn.execute("UPDATE posts SET intent=? WHERE intent=?", (new, old))
    if cur.rowcount > 0:
        print(f'  UPDATE posts SET intent="{new}" WHERE intent="{old}": {cur.rowcount} rows')

conn.commit()

# --- Verify after ---
print("\n=== After fixes ===")
for tag in ["speculation", "advice", "design", "info_sharing", "comparison"]:
    count = conn.execute("SELECT COUNT(*) FROM post_topics WHERE tag=?", (tag,)).fetchone()[0]
    status = "CLEAN" if count == 0 else f"WARNING: {count} rows still present"
    print(f'  post_topics.tag="{tag}": {status}')

print("\nIntent values in posts:")
rows = conn.execute("SELECT intent, COUNT(*) AS cnt FROM posts GROUP BY intent ORDER BY cnt DESC").fetchall()
for intent, cnt in rows:
    print(f"  {intent}: {cnt}")

conn.close()
print("\nDone.")
