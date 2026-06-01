"""Read-only SQLite connection and SQL safety validator."""
import sqlite3
import re
import time
import threading
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "index.db"

# Cached read-only connection
_conn = None
_conn_lock = threading.Lock()


def get_db_cached():
    """Get or create a cached read-only SQLite connection."""
    global _conn
    if _conn is None:
        with _conn_lock:
            if _conn is None:
                uri = f"file:{DB_PATH}?mode=ro"
                _conn = sqlite3.connect(uri, uri=True)
                _conn.row_factory = sqlite3.Row
                _conn.execute("PRAGMA journal_mode=WAL")
                _conn.execute("PRAGMA query_only=ON")
    return _conn

# SQL safety: only SELECT/WITH/EXPLAIN allowed
FORBIDDEN_KEYWORDS = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE",
    "PRAGMA", "ATTACH", "DETACH", "REINDEX", "VACUUM", "REPLACE",
    "GRANT", "REVOKE", "TRUNCATE",
]

FORBIDDEN_PATTERNS = [
    r"--",       # SQL comments (can hide injections)
    r"/\*",      # block comments
    r"xp_",      # extended stored procedures
    r"exec\s*\(", # execute
]


def validate_sql(sql: str) -> tuple[bool, str]:
    """Check if SQL is safe read-only. Returns (is_safe, reason)."""
    upper = sql.upper().strip()

    # Must start with SELECT, WITH, or EXPLAIN
    first_word = upper.split()[0] if upper.split() else ""
    if first_word not in ("SELECT", "WITH", "EXPLAIN"):
        return False, f"只允许 SELECT/WITH/EXPLAIN 查询，收到: {first_word}"

    # Check forbidden keywords as whole words
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            return False, f"禁止使用关键字: {kw}"

    # Check forbidden patterns
    for pat in FORBIDDEN_PATTERNS:
        if re.search(pat, sql):
            return False, f"禁止使用模式: {pat}"

    return True, "ok"


def get_db(readonly: bool = True):
    """Get a read-only SQLite connection with WAL mode."""
    if readonly:
        uri = f"file:{DB_PATH}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    else:
        conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA query_only=ON")
    return conn


def query_db(sql: str, params: tuple = (), timeout_ms: int = 5000, max_rows: int = 5000) -> dict:
    """Execute a read-only SQL query safely. Returns {columns, rows, row_count, time_ms, error}."""
    is_safe, reason = validate_sql(sql)
    if not is_safe:
        return {"columns": [], "rows": [], "row_count": 0, "time_ms": 0, "error": reason}

    # Auto-append LIMIT if not present and query looks large
    upper = sql.upper().strip()
    if "LIMIT" not in upper:
        sql = sql.rstrip(";") + f" LIMIT {max_rows}"

    try:
        conn = get_db()
        conn.execute(f"PRAGMA query_timeout={timeout_ms}")
        start = time.time()
        cursor = conn.execute(sql, params)
        columns = [d[0] for d in cursor.description] if cursor.description else []
        rows = [dict(row) for row in cursor.fetchall()]
        elapsed = round((time.time() - start) * 1000, 1)
        conn.close()
        return {"columns": columns, "rows": rows, "row_count": len(rows), "time_ms": elapsed, "error": None}
    except sqlite3.OperationalError as e:
        return {"columns": [], "rows": [], "row_count": 0, "time_ms": 0, "error": f"查询超时或数据库错误: {str(e)}"}
    except Exception as e:
        return {"columns": [], "rows": [], "row_count": 0, "time_ms": 0, "error": f"查询错误: {str(e)}"}
