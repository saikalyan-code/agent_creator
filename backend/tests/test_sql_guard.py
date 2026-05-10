from pathlib import Path

from app.runtime.sql_guard import ensure_limit, execute_readonly_sql, validate_select_sql


def test_validate_select_blocks_non_select():
    ok, reason = validate_select_sql("DELETE FROM orders")
    assert ok is False


def test_validate_select_allows_simple_select():
    ok, reason = validate_select_sql("SELECT 1")
    assert ok is True


def test_ensure_limit_appends():
    s = ensure_limit("SELECT 1", 10)
    assert "LIMIT 10" in s


def test_execute_readonly(tmp_path: Path):
    db = tmp_path / "t.db"
    import sqlite3

    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE x(a INT); INSERT INTO x VALUES (1);")
    conn.commit()
    conn.close()

    cols, rows, err = execute_readonly_sql(db, "SELECT a FROM x LIMIT 5")
    assert err is None
    assert cols == ["a"]
    assert rows == [(1,)]
