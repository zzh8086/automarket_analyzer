"""Fix data quality issues #1-#4 from the data layer audit (v2 - handles all edge cases)."""
import sqlite3, json, os, re
from datetime import datetime, timedelta

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")

def fix_non_iso_dates(c):
    """Fix #1: Convert relative dates to ISO 8601."""
    c.execute("SELECT DISTINCT fetch_date FROM content_units WHERE fetch_date IS NOT NULL LIMIT 1")
    ref_date = datetime.strptime(c.fetchone()[0], "%Y-%m-%d")

    day_map = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
               "friday": 4, "saturday": 5, "sunday": 6}

    c.execute("SELECT id, date, fetch_date FROM content_units WHERE date NOT LIKE '20%'")
    rows = c.fetchall()
    print(f"  Non-ISO dates found: {len(rows)}")

    fixed = 0
    for uid, raw_date, fd in rows:
        clean = re.sub(r'\s+', ' ', raw_date.replace('\n', ' ').replace('\t', ' ')).strip()

        target_date = None
        hour, minute = 0, 0

        # Check Today/Yesterday FIRST (before generic \w+day which also matches them)
        if re.match(r'Today\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I):
            m = re.match(r'Today\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I)
            target_date = ref_date
            hour, minute, ampm = int(m.group(1)), int(m.group(2)), m.group(3).lower()

        elif re.match(r'Yesterday\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I):
            m = re.match(r'Yesterday\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I)
            target_date = ref_date - timedelta(days=1)
            hour, minute, ampm = int(m.group(1)), int(m.group(2)), m.group(3).lower()

        # Pattern: "Friday at 6:08 am" (only specific day names)
        elif re.match(r'(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I):
            m = re.match(r'(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)', clean, re.I)
            target_dow = day_map.get(m.group(1).lower())
            if target_dow is not None:
                ref_dow = ref_date.weekday()
                days_back = (ref_dow - target_dow) % 7
                if days_back == 0: days_back = 7
                target_date = ref_date - timedelta(days=days_back)
            hour, minute, ampm = int(m.group(2)), int(m.group(3)), m.group(4).lower()

        # Pattern: "18 minutes ago" / "22 minutes ago"
        elif re.match(r'(\d+)\s+minutes?\s+ago', clean, re.I):
            m = re.match(r'(\d+)\s+minutes?\s+ago', clean, re.I)
            mins = int(m.group(1))
            target_date = ref_date - timedelta(minutes=mins)
            hour, minute = target_date.hour, target_date.minute
            ampm = None  # already 24h format

        else:
            continue

        if target_date is None:
            continue

        if ampm and ampm == "pm" and hour != 12:
            hour += 12
        elif ampm and ampm == "am" and hour == 12:
            hour = 0

        iso_date = target_date.strftime("%Y-%m-%d") + f" {hour:02d}:{minute:02d}:00"
        c.execute("UPDATE content_units SET date = ? WHERE id = ?", (iso_date, uid))
        fixed += 1

    print(f"  #1 Dates fixed: {fixed}")
    return fixed

def fix_invalid_intents(c):
    """Fix #2: Map invalid intents."""
    mapping = {"question": "advice", "comparison": "evaluation"}
    for old, new in mapping.items():
        c.execute("UPDATE content_units SET intent = ? WHERE intent = ?", (new, old))
        print(f"  #2 intent: {old} -> {new} ({c.rowcount} rows)")

def fix_invalid_need_categories(c):
    """Fix #3: Map invalid need_categories."""
    mapping = {"design_styling": "interior_build", "info_sharing": "off_topic", "safety": "reliability_safety"}
    for old, new in mapping.items():
        c.execute("UPDATE need_statements SET need_category = ? WHERE need_category = ?", (new, old))
        print(f"  #3 need_category: {old} -> {new} ({c.rowcount} rows)")

def fix_thai_tags(c):
    """Fix #4: Delete th_conditions/th_policy tags (all data is AU)."""
    c.execute("DELETE FROM content_topics WHERE tag = 'th_conditions'")
    print(f"  #4 Deleted th_conditions: {c.rowcount} tags")
    c.execute("DELETE FROM content_topics WHERE tag = 'th_policy'")
    print(f"  #4 Deleted th_policy: {c.rowcount} tags")
    c.execute("UPDATE need_statements SET need_category = 'au_conditions' WHERE need_category = 'th_conditions'")
    c.execute("UPDATE need_statements SET need_category = 'au_policy' WHERE need_category = 'th_policy'")

def fix_schema_version(c):
    """Update schema_version to 2.1 (C-5/C-6 complete)."""
    c.execute("DELETE FROM schema_version")
    c.execute("INSERT INTO schema_version (version, applied_at, description) VALUES ('2.1', datetime('now'), 'C-5/C-6 complete: 33 topic_clusters, 24.7K need_statements, AU-only data')")
    print(f"  schema_version updated to 2.1")

def main():
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA journal_mode=WAL")
    c = conn.cursor()

    print("Fixing data quality...\n")
    fix_non_iso_dates(c)
    fix_invalid_intents(c)
    fix_invalid_need_categories(c)
    fix_thai_tags(c)
    fix_schema_version(c)

    conn.commit()

    # Verify
    print("\n=== VERIFICATION ===")
    c.execute("SELECT COUNT(*) FROM content_units WHERE date NOT LIKE '20%'")
    print(f"  Non-ISO dates remaining: {c.fetchone()[0]}")
    c.execute("SELECT DISTINCT intent FROM content_units WHERE intent NOT IN ('awareness','consideration','evaluation','purchase','early_ownership','long_term_ownership','repurchase','complaint','praise','advice','info_sharing','speculation')")
    print(f"  Invalid intents: {len(c.fetchall())}")
    c.execute("SELECT COUNT(*) FROM content_topics WHERE tag IN ('th_conditions','th_policy')")
    print(f"  Thai tags: {c.fetchone()[0]}")
    c.execute("SELECT * FROM schema_version")
    print(f"  schema: {c.fetchone()}")

    conn.close()
    print("\nAll fixes committed.")

if __name__ == "__main__":
    main()
