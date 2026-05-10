from __future__ import annotations

import re
import sqlite3
from pathlib import Path


_BANNED = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|REPLACE|CREATE|TRUNCATE)\b",
    re.I | re.S,
)


def validate_select_sql(sql: str) -> tuple[bool, str]:
    raw = (sql or "").strip()
    if not raw:
        return False, "empty_sql"
    if ";" in raw.rstrip(";"):
        return False, "multiple_statements"
    one = raw.rstrip().rstrip(";")
    if not one.upper().startswith("SELECT"):
        return False, "not_select"
    if _BANNED.search(one):
        return False, "forbidden_keyword"
    return True, "ok"


def ensure_limit(sql: str, limit: int = 50) -> str:
    one = sql.strip().rstrip(";")
    if re.search(r"\blimit\b", one, re.I):
        return one
    return f"{one} LIMIT {limit}"


def execute_readonly_sql(db_path: Path, sql: str) -> tuple[list[str], list[tuple], str | None]:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.cursor()
        cur.execute(sql)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description] if cur.description else []
        return cols, rows, None
    except sqlite3.Error as e:
        return [], [], str(e)
    finally:
        conn.close()


def rows_preview(cols: list[str], rows: list[tuple], max_rows: int = 10) -> str:
    if not cols:
        return "(no columns)"
    show = rows[:max_rows]
    lines = [" | ".join(cols)]
    for r in show:
        lines.append(" | ".join(str(x) if x is not None else "" for x in r))
    if len(rows) > max_rows:
        lines.append(f"... ({len(rows) - max_rows} more rows)")
    return "\n".join(lines)
