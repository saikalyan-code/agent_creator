from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import get_settings


def _ensure_demo_analytics_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            DROP TABLE IF EXISTS orders;
            DROP TABLE IF EXISTS customers;
            CREATE TABLE customers (
              id INTEGER PRIMARY KEY,
              name TEXT NOT NULL,
              country TEXT NOT NULL
            );
            CREATE TABLE orders (
              id INTEGER PRIMARY KEY,
              customer_id INTEGER NOT NULL,
              created_at TEXT NOT NULL,
              amount REAL NOT NULL,
              status TEXT NOT NULL,
              FOREIGN KEY(customer_id) REFERENCES customers(id)
            );
            DELETE FROM orders;
            DELETE FROM customers;
            INSERT INTO customers(id,name,country) VALUES
              (1,'Acme Ltd','IN'),
              (2,'Globex','US'),
              (3,'Initech','DE'),
              (4,'Umbrella Co','JP');
            INSERT INTO orders(id,customer_id,created_at,amount,status) VALUES
              (101,1,'2026-04-01',120.5,'paid'),
              (102,1,'2026-04-12',45.0,'open'),
              (103,2,'2026-03-20',990.0,'paid'),
              (104,3,'2026-05-02',75.25,'paid'),
              (105,4,'2026-05-03',210.0,'refunded');
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_demo_sqlite() -> None:
    """Ensure demo_analytics.db exists for the optional demo_sql tool only."""
    settings = get_settings()
    _ensure_demo_analytics_db(settings.demo_sqlite_path)
