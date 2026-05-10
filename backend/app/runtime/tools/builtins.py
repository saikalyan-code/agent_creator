from __future__ import annotations

import ast
import hashlib
from typing import Any

import httpx
from langchain_core.tools import StructuredTool

from app.config import get_settings
from app.runtime.sql_guard import ensure_limit, execute_readonly_sql, rows_preview, validate_select_sql


def _demo_sql(sql: str) -> str:
    """Run a single read-only SELECT against the local demo analytics database."""
    raw = (sql or "").strip()
    ok, reason = validate_select_sql(raw)
    if not ok:
        return f"SQL rejected ({reason}). Only SELECT is allowed."
    q = ensure_limit(raw, 50)
    ok2, reason2 = validate_select_sql(q)
    if not ok2:
        return f"SQL rejected ({reason2})."
    path = get_settings().demo_sqlite_path
    cols, rows, err = execute_readonly_sql(path, q)
    if err:
        return f"SQLite error: {err}"
    return rows_preview(cols, rows)


def _word_count(text: str) -> int:
    """Return the number of whitespace-separated words in the given text."""
    if not (text or "").strip():
        return 0
    return len(text.split())


def _web_search(query: str, max_results: int = 5) -> str:
    """Search the public web via DuckDuckGo instant answers (summary + related snippets)."""
    q = (query or "").strip()
    if not q:
        return "Empty query."
    k = max(1, min(int(max_results), 10))
    url = "https://api.duckduckgo.com/"
    params = {"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"}
    headers = {"User-Agent": "agent-orchestration/1.0 (+https://duckduckgo.com)"}
    try:
        resp = httpx.get(url, params=params, headers=headers, timeout=20.0, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return f"web_search failed: {e}"

    lines: list[str] = []
    abstract = (data.get("AbstractText") or "").strip()
    if abstract:
        src = (data.get("AbstractURL") or "").strip()
        lines.append(f"Summary: {abstract}")
        if src:
            lines.append(f"Source: {src}")

    def walk_related(obj: Any, depth: int = 0) -> None:
        if depth > 4 or len(lines) >= k + 4:
            return
        if isinstance(obj, dict):
            t = (obj.get("Text") or "").strip()
            u = (obj.get("FirstURL") or "").strip()
            if t:
                lines.append(f"- {t}" + (f" ({u})" if u else ""))
            for v in obj.get("Topics") or []:
                walk_related(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                walk_related(item, depth + 1)

    topics = data.get("RelatedTopics") or []
    if topics:
        lines.append("Related:")
        walk_related(topics)

    infobox = data.get("Infobox") or {}
    if isinstance(infobox, dict):
        content = infobox.get("content")
        if isinstance(content, list) and content:
            lines.append("Facts:")
            for block in content[:k]:
                if isinstance(block, dict):
                    lab = (block.get("label") or "").strip()
                    val = (block.get("value") or "").strip()
                    if lab or val:
                        lines.append(f"  • {lab}: {val}")

    if len(lines) == 0:
        return (
            "No instant answer from DuckDuckGo for this query. "
            "Try rephrasing or use a more specific question."
        )
    return "\n".join(lines)


_MAX_EXPR_DEPTH = 24


def _calc_depth(node: ast.AST, depth: int = 0) -> int:
    if depth > _MAX_EXPR_DEPTH:
        raise ValueError("expression nesting too deep")
    if isinstance(node, ast.Expression):
        return _calc_depth(node.body, depth)
    if isinstance(node, ast.BinOp):
        return max(_calc_depth(node.left, depth + 1), _calc_depth(node.right, depth + 1))
    if isinstance(node, ast.UnaryOp):
        return _calc_depth(node.operand, depth + 1)
    return depth


def _safe_calc_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_calc_eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise ValueError("only numeric literals allowed")
    if isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.USub):
            return -_safe_calc_eval(node.operand)
        if isinstance(node.op, ast.UAdd):
            return _safe_calc_eval(node.operand)
        raise ValueError("unsupported unary operator")
    if isinstance(node, ast.BinOp):
        left = _safe_calc_eval(node.left)
        right = _safe_calc_eval(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            return float(left**right)
        raise ValueError("unsupported binary operator")
    raise ValueError("unsupported syntax")


def _calculator(expression: str) -> str:
    """Evaluate a numeric arithmetic expression (+ − × ÷ % ** parentheses only)."""
    raw = (expression or "").strip()
    if not raw:
        return "Error: empty expression."
    try:
        tree = ast.parse(raw, mode="eval")
    except SyntaxError as e:
        return f"Error: invalid syntax ({e.msg})."

    try:
        _calc_depth(tree)
        value = _safe_calc_eval(tree)
    except ZeroDivisionError:
        return "Error: division by zero."
    except Exception as e:
        return f"Error: {e}"

    if abs(value - round(value)) < 1e-12 and abs(value) < 1e15:
        return str(int(round(value)))
    return f"{value:.12g}".rstrip("0").rstrip(".")


def _sha256_hex(text: str) -> str:
    """Return the lowercase SHA-256 hex digest of UTF-8 text."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


demo_sql_tool = StructuredTool.from_function(
    _demo_sql,
    name="demo_sql",
    description="Execute read-only SQLite SELECT on the demo sales tables (customers, orders). Provide one SELECT statement.",
)

word_count_tool = StructuredTool.from_function(
    _word_count,
    name="word_count",
    description="Count words in a text string.",
)

web_search_tool = StructuredTool.from_function(
    _web_search,
    name="web_search",
    description="Search the web (DuckDuckGo). Pass query text; optional max_results 1–10 for snippet cap.",
)

calculator_tool = StructuredTool.from_function(
    _calculator,
    name="calculator",
    description=(
        "Evaluate arithmetic on numbers using + - * / % ** and parentheses. "
        "Example: (2 + 3) * 4 ** 2"
    ),
)

sha256_hash_tool = StructuredTool.from_function(
    _sha256_hex,
    name="sha256_hash",
    description="Compute SHA-256 (hex) of a string for fingerprints or deduplication.",
)
