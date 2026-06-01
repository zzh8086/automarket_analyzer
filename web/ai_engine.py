"""Natural Language → SQL translation via DeepSeek API."""
import json
import os
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR.parent / "data" / "index.db"

# Load system prompt from file (editable without touching Python code)
PROMPT_PATH = BASE_DIR / "ai_prompt.md"
SYSTEM_PROMPT = ""
try:
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        SYSTEM_PROMPT = f.read()
except FileNotFoundError:
    SYSTEM_PROMPT = "You are a data analysis assistant. Generate SQLite SQL queries."

# DeepSeek API config
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")


def build_chat_messages(question: str, history: list = None) -> list:
    """Build message list for DeepSeek chat API."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if history:
        for h in history[-6:]:  # Last 3 exchanges
            if h.get("role") in ("user", "assistant"):
                messages.append({"role": h["role"], "content": h["content"]})

    messages.append({"role": "user", "content": question})
    return messages


def call_deepseek(messages: list) -> dict:
    """Call DeepSeek API and parse response. Returns {sql, chart_type, ...} or {error}."""
    if not DEEPSEEK_API_KEY:
        return {"error": "DeepSeek API key 未配置。请设置环境变量 DEEPSEEK_API_KEY"}

    try:
        from openai import OpenAI
        client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

        response = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=messages,
            temperature=0.1,
            max_tokens=1200,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content.strip()
        # Extract JSON from markdown code block if present
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*", "", content)
            content = re.sub(r"\s*```$", "", content)

        result = json.loads(content)

        # Validate required fields
        if "sql" not in result:
            return {"error": "AI 返回缺少 SQL 字段", "raw": content}

        # Basic SQL validation
        sql = result["sql"].strip()
        if not sql.upper().startswith(("SELECT", "WITH")):
            return {"error": "AI 生成的 SQL 不是只读查询", "raw": content}

        if "LIMIT" not in sql.upper():
            sql = sql.rstrip(";") + " LIMIT 50"

        return {
            "sql": sql,
            "chart_type": result.get("chart_type", "table"),
            "chart_title": result.get("chart_title", ""),
            "x_axis": result.get("x_axis", ""),
            "y_axis": result.get("y_axis", ""),
            "explanation": result.get("explanation", ""),
            "error": None
        }

    except json.JSONDecodeError as e:
        return {"error": f"AI 返回格式解析失败: {str(e)}", "raw": content if 'content' in dir() else ""}
    except Exception as e:
        return {"error": f"DeepSeek API 调用失败: {str(e)}"}


def translate_and_execute(question: str, history: list = None) -> dict:
    """Full pipeline: NL → SQL → execute → format result."""
    from database import query_db

    # Step 1: NL → SQL via DeepSeek
    messages = build_chat_messages(question, history)
    ai_result = call_deepseek(messages)

    if ai_result.get("error"):
        return {"answer": f"AI 引擎错误: {ai_result['error']}", "chart_json": None, "table_html": None, "sql_debug": ai_result.get("raw", ""), "error": ai_result["error"]}

    sql = ai_result["sql"]
    chart_type = ai_result["chart_type"]
    chart_title = ai_result["chart_title"]
    explanation = ai_result["explanation"]

    # Step 2: Execute SQL
    db_result = query_db(sql)

    if db_result.get("error"):
        return {"answer": f"查询执行失败: {db_result['error']}\n\n生成的 SQL:\n```sql\n{sql}\n```", "chart_json": None, "table_html": None, "sql_debug": sql, "error": db_result["error"]}

    # Step 3: Format result
    columns = db_result["columns"]
    rows = db_result["rows"]
    row_count = db_result["row_count"]

    if row_count == 0:
        return {"answer": f"查询未找到匹配结果。\n\n{explanation}", "chart_json": None, "table_html": None, "sql_debug": sql, "error": None}

    # Build table HTML
    table_html = build_table_html(columns, rows)

    # Build chart JSON for Plotly
    chart_json = build_chart_json(columns, rows, chart_type, chart_title, ai_result)

    # Build natural language answer
    answer = f"**{chart_title}**\n\n{explanation}\n\n找到 {row_count} 条结果。"

    return {"answer": answer, "chart_json": chart_json, "table_html": table_html, "sql_debug": sql, "error": None}


def build_table_html(columns: list, rows: list) -> str:
    """Build a simple HTML table from query results."""
    if not columns or not rows:
        return ""
    html = '<table class="config-table"><thead><tr>'
    for col in columns:
        html += f"<th>{col}</th>"
    html += "</tr></thead><tbody>"
    for row in rows[:50]:  # Limit display to 50 rows
        html += "<tr>"
        for col in columns:
            val = row.get(col, "")
            if isinstance(val, float):
                val = f"{val:,.1f}"
            elif isinstance(val, int) and val > 999:
                val = f"{val:,}"
            html += f"<td>{val}</td>"
        html += "</tr>"
    html += "</tbody></table>"
    return html


def build_chart_json(columns: list, rows: list, chart_type: str, title: str, ai_result: dict) -> dict:
    """Build Plotly-compatible chart JSON from query results."""
    if not columns or not rows:
        return None

    col0, col1 = columns[0], columns[1] if len(columns) > 1 else columns[0]
    has_third = len(columns) > 2

    try:
        if chart_type == "big_number":
            val = rows[0].get(col1 if len(columns) > 1 else col0, 0)
            return {"type": "indicator", "value": val, "title": title}

        elif chart_type == "pie":
            labels = [str(r.get(col0, "")) for r in rows[:10]]
            values = [r.get(col1, 0) for r in rows[:10]]
            return {"type": "pie", "labels": labels, "values": values, "title": title}

        elif chart_type == "bar":
            x = [str(r.get(col0, "")) for r in rows[:30]]
            y = [r.get(col1, 0) for r in rows[:30]]
            return {"type": "bar", "x": x, "y": y, "title": title}

        elif chart_type == "horizontal_bar":
            y = [str(r.get(col0, "")) for r in rows[:30]]
            x = [r.get(col1, 0) for r in rows[:30]]
            return {"type": "bar", "orientation": "h", "x": x, "y": y, "title": title}

        elif chart_type == "line":
            x = [str(r.get(col0, "")) for r in rows[:50]]
            y = [r.get(col1, 0) for r in rows[:50]]
            return {"type": "scatter", "mode": "lines+markers", "x": x, "y": y, "title": title}

        elif chart_type == "scatter":
            x = [r.get(col0, 0) for r in rows]
            y = [r.get(col1, 0) for r in rows]
            text = [str(r.get(columns[2], "")) for r in rows] if has_third else None
            return {"type": "scatter", "mode": "markers", "x": x, "y": y, "text": text, "title": title}

        elif chart_type == "heatmap":
            # For heatmaps, rows should have 3 columns: row_label, col_label, value
            row_labels = list(set(str(r.get(col0, "")) for r in rows))
            col_labels = list(set(str(r.get(col1, "")) for r in rows))
            z = [[0]*len(col_labels) for _ in range(len(row_labels))]
            for r in rows:
                ri = row_labels.index(str(r.get(col0, "")))
                ci = col_labels.index(str(r.get(col1, "")))
                z[ri][ci] = r.get(columns[2], 0) if has_third else 1
            return {"type": "heatmap", "x": col_labels, "y": row_labels, "z": z, "title": title}

        else:
            return {"type": "table", "columns": columns, "rows": rows[:20], "title": title}

    except Exception as e:
        return {"type": "table", "columns": columns, "rows": rows[:20], "title": title, "error": str(e)}
