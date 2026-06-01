#!/usr/bin/env python3
"""
Migration v2.1 -> v2.2  (C-6.5 gate)

Additive, reversible schema migration:
  1. Backup index.db -> archive/  (D4)
  2. CREATE INDEX idx_cu_quality ON content_units(quality_flag)
       -> removes the ~3.8s slow path on quality-filtered aggregations
  3. ALTER TABLE topic_clusters ADD COLUMN slug TEXT
       -> stable key that survives re-clustering / re-numbering.
          Populated by slugifying topic_label, then frozen.
  4. schema_version: 2.1 -> 2.2

Idempotent: safe to re-run. Run from project root (D:\\ZZH\\Analyzer).
"""
import os
import re
import shutil
import sqlite3
import sys
import time

DB = "index.db"
ARCHIVE = "archive"

# Filler words stripped when building a slug from topic_label.
_STOP = {"and", "the", "for", "a", "of", "to", "with", "in", "on", "at", "an"}


def slugify(label: str) -> str:
    words = [w for w in re.sub(r"[^a-z0-9 ]", "", label.lower()).split() if w not in _STOP]
    return "_".join(words[:4])


def backup(con: sqlite3.Connection) -> str:
    os.makedirs(ARCHIVE, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(ARCHIVE, f"index.db.v2.1_backup_{stamp}")
    # sqlite3 backup API -> consistent copy even with open connection
    with sqlite3.connect(dst) as bck:
        con.backup(bck)
    size_mb = os.path.getsize(dst) / 1024 / 1024
    print(f"[1/4] Backup -> {dst}  ({size_mb:.1f} MB)")
    return dst


def add_index(cur: sqlite3.Cursor) -> None:
    cur.execute("CREATE INDEX IF NOT EXISTS idx_cu_quality ON content_units(quality_flag)")
    print("[2/4] Index idx_cu_quality ensured.")


def add_slug(con: sqlite3.Connection, cur: sqlite3.Cursor) -> None:
    cols = [r[1] for r in cur.execute("PRAGMA table_info(topic_clusters)")]
    if "slug" not in cols:
        cur.execute("ALTER TABLE topic_clusters ADD COLUMN slug TEXT")
        print("[3/4] Added column topic_clusters.slug")
    else:
        print("[3/4] Column topic_clusters.slug already exists")
    rows = cur.execute("SELECT id, topic_label FROM topic_clusters ORDER BY id").fetchall()
    used = set()
    for cid, label in rows:
        s = slugify(label)
        if s in used:
            s = f"{s}_{cid}"
        used.add(s)
        cur.execute("UPDATE topic_clusters SET slug=? WHERE id=?", (s, cid))
    con.commit()
    print(f"      Populated {len(rows)} slugs.")


def bump_version(cur: sqlite3.Cursor) -> None:
    cur.execute("UPDATE schema_version SET version='2.2'")
    print("[4/4] schema_version -> 2.2")


def verify(cur: sqlite3.Cursor) -> None:
    print("\n--- verify ---")
    idxs = [r[1] for r in cur.execute("PRAGMA index_list(content_units)")]
    print("idx_cu_quality present:", "idx_cu_quality" in idxs)
    n_slug = cur.execute("SELECT COUNT(*) FROM topic_clusters WHERE slug IS NOT NULL AND slug<>''").fetchone()[0]
    n_tot = cur.execute("SELECT COUNT(*) FROM topic_clusters").fetchone()[0]
    print(f"slug populated: {n_slug}/{n_tot}")
    print("schema_version:", cur.execute("SELECT version FROM schema_version").fetchone()[0])
    t = time.perf_counter()
    cur.execute(
        "SELECT ct.tag, ct.sentiment, COUNT(*) FROM content_topics ct "
        "JOIN content_units cu ON cu.id=ct.content_unit_id "
        "WHERE cu.quality_flag='normal' GROUP BY ct.tag, ct.sentiment"
    ).fetchall()
    print(f"quality-filtered agg: {1000*(time.perf_counter()-t):.0f} ms (was ~3761 ms)")


def main() -> None:
    if not os.path.exists(DB):
        sys.exit(f"ERROR: {DB} not found. Run from project root.")
    con = sqlite3.connect(DB)
    cur = con.cursor()
    backup(con)
    add_index(cur)
    add_slug(con, cur)
    bump_version(cur)
    con.commit()
    verify(cur)
    con.close()
    print("\nMigration v2.2 complete.")


if __name__ == "__main__":
    main()
