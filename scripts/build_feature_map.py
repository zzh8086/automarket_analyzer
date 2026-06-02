#!/usr/bin/env python3
"""Build Phase 2 canonical affected_feature mapping and feature pain summary.

Usage:
  python scripts/build_feature_map.py --dry-run
  python scripts/build_feature_map.py --apply
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "data" / "index.db"
MAP_PATH = BASE_DIR / "config" / "feature_canonical_map.json"
ARCHIVE_DIR = BASE_DIR / "archive"

IMPORTANCE_WEIGHTS = {
    "critical": 1.0,
    "high": 0.7,
    "medium": 0.4,
    "low": 0.0,
}

SENTIMENT_PRIORITY = {
    "negative": 4,
    "positive": 3,
    "mixed": 2,
    "neutral": 1,
}


def normalize(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def load_mapping() -> tuple[list[dict], dict[str, dict]]:
    data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    features = data.get("features", [])
    alias_to_feature: dict[str, dict] = {}
    keys = set()
    for feature in features:
        key = feature["key"]
        if key in keys:
            raise ValueError(f"Duplicate canonical key: {key}")
        keys.add(key)

        aliases = [key, feature.get("display_name", ""), *feature.get("aliases", [])]
        for alias in aliases:
            alias_norm = normalize(alias)
            if not alias_norm:
                continue
            existing = alias_to_feature.get(alias_norm)
            if existing and existing["key"] != key:
                raise ValueError(
                    f"Alias '{alias_norm}' maps to both {existing['key']} and {key}"
                )
            alias_to_feature[alias_norm] = feature
    return features, alias_to_feature


def ensure_schema(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(need_statements)")}
    if "canonical_feature" not in columns:
        conn.execute("ALTER TABLE need_statements ADD COLUMN canonical_feature TEXT")

    fa_columns = {row[1] for row in conn.execute("PRAGMA table_info(feature_aliases)")}
    if "category" not in fa_columns:
        conn.execute("ALTER TABLE feature_aliases ADD COLUMN category TEXT DEFAULT 'hardware'")

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ns_canonical_feature "
        "ON need_statements(canonical_feature)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_fa_category "
        "ON feature_aliases(category)"
    )

    conn.execute("DROP TABLE IF EXISTS feature_discussion_summary")
    conn.execute(
        """
        CREATE TABLE feature_discussion_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feature_key TEXT NOT NULL,
            display_name TEXT,
            category TEXT,
            topic_cluster_id INTEGER REFERENCES topic_clusters(id) ON DELETE SET NULL,
            cluster_slug TEXT,
            market TEXT NOT NULL,
            total_mentions INTEGER DEFAULT 0,
            positive_count INTEGER DEFAULT 0,
            negative_count INTEGER DEFAULT 0,
            neutral_count INTEGER DEFAULT 0,
            mixed_count INTEGER DEFAULT 0,
            negative_ratio REAL DEFAULT 0.0,
            avg_importance REAL DEFAULT 0.0,
            pain_score REAL DEFAULT 0.0,
            top_brands_missing TEXT,
            top_brands_having TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(feature_key, topic_cluster_id, market)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_fds_feature ON "
        "feature_discussion_summary(feature_key)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_fds_cluster ON "
        "feature_discussion_summary(topic_cluster_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_fds_market_pain ON "
        "feature_discussion_summary(market, pain_score DESC)"
    )


def dominant_sentiment(rows: list[sqlite3.Row]) -> dict[int, str]:
    counts: dict[int, dict[str, int]] = {}
    for row in rows:
        nid = row["need_id"]
        sentiment = row["sentiment"] or "neutral"
        counts.setdefault(nid, {})[sentiment] = row["cnt"]

    result = {}
    for nid, by_sentiment in counts.items():
        result[nid] = max(
            by_sentiment,
            key=lambda s: (SENTIMENT_PRIORITY.get(s, 0), by_sentiment[s]),
        )
    return result


def rebuild(conn: sqlite3.Connection, features: list[dict], alias_to_feature: dict[str, dict]) -> dict:
    conn.row_factory = sqlite3.Row

    feature_by_key = {feature["key"]: feature for feature in features}
    conn.execute("UPDATE need_statements SET canonical_feature = NULL")

    source_rows = conn.execute(
        """
        SELECT id, affected_feature
        FROM need_statements
        WHERE affected_feature IS NOT NULL AND trim(affected_feature) != ''
        """
    ).fetchall()

    mapped_ids: list[tuple[str, int]] = []
    for row in source_rows:
        feature = alias_to_feature.get(normalize(row["affected_feature"]))
        if feature:
            mapped_ids.append((feature["key"], row["id"]))

    conn.executemany(
        "UPDATE need_statements SET canonical_feature = ? WHERE id = ?",
        mapped_ids,
    )

    conn.executemany(
        """
        INSERT OR IGNORE INTO feature_aliases
            (feature_key, alias, lang, is_primary, category)
        VALUES (?, ?, 'en', ?, ?)
        """,
        [
            (
                feature["key"],
                alias,
                1 if normalize(alias) == normalize(feature.get("display_name")) else 0,
                feature.get("category", ""),
            )
            for feature in features
            for alias in [feature.get("display_name", ""), *feature.get("aliases", [])]
            if normalize(alias)
        ],
    )

    need_rows = conn.execute(
        """
        SELECT
            ns.id,
            ns.canonical_feature,
            ns.topic_cluster_id,
            tc.slug AS cluster_slug,
            cu.market,
            ns.importance,
            COALESCE(cm.model_key, '') AS model_key
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
            AND cu.quality_flag = 'normal'
        LEFT JOIN topic_clusters tc ON tc.id = ns.topic_cluster_id
        LEFT JOIN content_mentions cm ON cm.content_unit_id = ns.content_unit_id
        WHERE ns.canonical_feature IS NOT NULL
        """
    ).fetchall()

    sentiment_rows = conn.execute(
        """
        SELECT ns.id AS need_id, ct.sentiment, COUNT(*) AS cnt
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
            AND cu.quality_flag = 'normal'
        JOIN content_topics ct ON ct.content_unit_id = ns.content_unit_id
        WHERE ns.canonical_feature IS NOT NULL
        GROUP BY ns.id, ct.sentiment
        """
    ).fetchall()
    sentiment_map = dominant_sentiment(sentiment_rows)

    groups: dict[tuple[str, int | None, str], dict] = {}
    for row in need_rows:
        key = (row["canonical_feature"], row["topic_cluster_id"], row["market"])
        group = groups.setdefault(
            key,
            {
                "feature_key": row["canonical_feature"],
                "topic_cluster_id": row["topic_cluster_id"],
                "cluster_slug": row["cluster_slug"],
                "market": row["market"],
                "need_ids": set(),
                "sentiments": {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0},
                "importance_total": 0.0,
                "brands": {},
            },
        )

        need_id = row["id"]
        if need_id not in group["need_ids"]:
            group["need_ids"].add(need_id)
            sentiment = sentiment_map.get(need_id, "neutral")
            if sentiment not in group["sentiments"]:
                sentiment = "neutral"
            group["sentiments"][sentiment] += 1
            group["importance_total"] += IMPORTANCE_WEIGHTS.get(row["importance"], 0.0)

        brand = row["model_key"]
        if brand:
            group["brands"][brand] = group["brands"].get(brand, 0) + 1

    for group in groups.values():
        total = len(group["need_ids"])
        negative = group["sentiments"]["negative"]
        negative_ratio = negative / total if total else 0.0
        avg_importance = group["importance_total"] / total if total else 0.0
        pain_score = min(100.0, total * negative_ratio * avg_importance / 5.0)
        feature = feature_by_key[group["feature_key"]]
        top_brands = [
            {"brand": brand, "count": count}
            for brand, count in sorted(group["brands"].items(), key=lambda item: item[1], reverse=True)[:5]
        ]
        conn.execute(
            """
            INSERT INTO feature_discussion_summary (
                feature_key, display_name, category, topic_cluster_id, cluster_slug,
                market, total_mentions, positive_count, negative_count, neutral_count,
                mixed_count, negative_ratio, avg_importance, pain_score,
                top_brands_missing, top_brands_having
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                group["feature_key"],
                feature.get("display_name", group["feature_key"]),
                feature.get("category", ""),
                group["topic_cluster_id"],
                group["cluster_slug"],
                group["market"],
                total,
                group["sentiments"]["positive"],
                group["sentiments"]["negative"],
                group["sentiments"]["neutral"],
                group["sentiments"]["mixed"],
                round(negative_ratio, 4),
                round(avg_importance, 4),
                round(pain_score, 2),
                json.dumps([], ensure_ascii=False),
                json.dumps(top_brands, ensure_ascii=False),
            ),
        )

    conn.execute(
        """
        INSERT OR REPLACE INTO schema_version (version, description)
        VALUES ('2.3', 'V2.3: Phase 2 canonical_feature mapping + feature_discussion_summary by cluster')
        """
    )

    total_with_feature = conn.execute(
        """
        SELECT COUNT(*)
        FROM need_statements
        WHERE affected_feature IS NOT NULL AND trim(affected_feature) != ''
        """
    ).fetchone()[0]
    canonical_needs = conn.execute(
        "SELECT COUNT(*) FROM need_statements WHERE canonical_feature IS NOT NULL"
    ).fetchone()[0]
    normal_canonical = conn.execute(
        """
        SELECT COUNT(*)
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
            AND cu.quality_flag = 'normal'
        WHERE ns.canonical_feature IS NOT NULL
        """
    ).fetchone()[0]
    summary_rows = conn.execute(
        "SELECT COUNT(*) FROM feature_discussion_summary"
    ).fetchone()[0]
    canonical_keys = conn.execute(
        """
        SELECT COUNT(DISTINCT canonical_feature)
        FROM need_statements
        WHERE canonical_feature IS NOT NULL
        """
    ).fetchone()[0]

    return {
        "total_with_feature": total_with_feature,
        "canonical_needs": canonical_needs,
        "normal_canonical_needs": normal_canonical,
        "coverage": canonical_needs / total_with_feature if total_with_feature else 0.0,
        "summary_rows": summary_rows,
        "canonical_keys": canonical_keys,
    }


def backup_db() -> Path:
    ARCHIVE_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = ARCHIVE_DIR / f"index.db.before_phase2_feature_map_{stamp}"
    shutil.copy2(DB_PATH, backup_path)
    return backup_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Run in a rollback transaction")
    parser.add_argument("--apply", action="store_true", help="Write changes to data/index.db")
    args = parser.parse_args()

    if args.dry_run == args.apply:
        parser.error("Choose exactly one of --dry-run or --apply")

    features, alias_to_feature = load_mapping()
    print(f"Loaded {len(features)} canonical keys, {len(alias_to_feature)} aliases")

    backup_path = None
    if args.apply:
        backup_path = backup_db()
        print(f"Backed up DB: {backup_path}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN")
        ensure_schema(conn)
        stats = rebuild(conn, features, alias_to_feature)
        print(json.dumps(stats, indent=2))

        if stats["coverage"] < 0.30:
            raise RuntimeError(f"Coverage below target: {stats['coverage']:.1%}")
        if not 30 <= stats["canonical_keys"] <= 50:
            raise RuntimeError(f"Canonical key count out of expected range: {stats['canonical_keys']}")
        if stats["summary_rows"] <= 0:
            raise RuntimeError("feature_discussion_summary is empty")

        if args.dry_run:
            conn.rollback()
            print("Dry run completed; transaction rolled back.")
        else:
            conn.commit()
            print("Applied feature mapping.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
