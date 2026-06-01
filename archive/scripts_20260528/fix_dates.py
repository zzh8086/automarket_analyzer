"""Standardize date format in index.db to ISO 8601 (YYYY-MM-DD)."""
import sqlite3
import re
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "index.db"

# Known format patterns and their parsing strategies
FORMATS = {
    "whirlpool": re.compile(
        r"(\d{4})-([A-Z][a-z]{2})-(\d{1,2}),?\s*\d{1,2}:\d{2}\s*(am|pm)",
        re.IGNORECASE,
    ),
    "iso_with_ms": re.compile(r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}\.\d{3}Z"),
    "iso_without_ms": re.compile(r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}Z"),
    "iso_date_only": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
}

MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}


def normalize_date(raw: str) -> tuple[str, str]:
    """Try to parse a date string and return (normalized_YYYY-MM-DD, format_name).
    Returns (raw, 'unknown') if unparseable."""
    if not raw or not isinstance(raw, str):
        return raw, "empty"

    raw = raw.strip()

    # Try ISO date only
    m = FORMATS["iso_date_only"].match(raw)
    if m:
        return raw, "iso_date"

    # Try ISO with ms
    m = FORMATS["iso_with_ms"].match(raw)
    if m:
        return m.group(1), "iso_with_ms"

    # Try ISO without ms
    m = FORMATS["iso_without_ms"].match(raw)
    if m:
        return m.group(1), "iso_without_ms"

    # Try Whirlpool format: "2022-Jul-22, 3:17 pm"
    m = FORMATS["whirlpool"].match(raw)
    if m:
        year = m.group(1)
        month = MONTH_MAP.get(m.group(2).lower(), "01")
        day = m.group(3).zfill(2)
        return f"{year}-{month}-{day}", "whirlpool"

    # Try dateutil.parser as fallback
    try:
        from dateutil import parser
        dt = parser.parse(raw)
        return dt.strftime("%Y-%m-%d"), "dateutil_fallback"
    except Exception:
        pass

    return raw, "unknown"


def main():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Read all content_units
    cursor.execute("SELECT id, date FROM content_units WHERE date IS NOT NULL")
    rows = cursor.fetchall()
    print(f"Total rows: {len(rows)}")

    stats = {}
    updates = []

    for row in rows:
        post_id = row["id"]
        raw_date = row["date"]
        normalized, fmt = normalize_date(raw_date)
        stats[fmt] = stats.get(fmt, 0) + 1

        if normalized and normalized != raw_date:
            updates.append((normalized, post_id))

    print("\nFormat distribution:")
    for fmt, cnt in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {fmt}: {cnt}")

    print(f"\nPosts needing update: {len(updates)}")

    if updates:
        # Update in batches
        batch_size = 500
        for i in range(0, len(updates), batch_size):
            batch = updates[i : i + batch_size]
            cursor.executemany(
                "UPDATE content_units SET date = ? WHERE id = ?", batch
            )
            conn.commit()
            print(
                f"  Updated {min(i + batch_size, len(updates))}/{len(updates)}"
            )

        print("\nDone. Verifying...")
        cursor.execute("""
            SELECT date, COUNT(*) as cnt FROM content_units
            GROUP BY length(date)
            ORDER BY cnt DESC
            LIMIT 5
        """)
        for r in cursor.fetchall():
            print(f"  Example date: {r['date']} (count: {r['cnt']})")
    else:
        print("\nAll dates already normalized.")

    conn.close()


if __name__ == "__main__":
    main()
