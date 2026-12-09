"""SQLite storage (standard library only)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    applicant   TEXT NOT NULL DEFAULT '',
    department  TEXT NOT NULL DEFAULT '',
    period      TEXT NOT NULL DEFAULT '',          -- "2026-12"
    status      TEXT NOT NULL DEFAULT 'draft',
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id      INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    date           TEXT NOT NULL,                  -- "2026-12-01"
    vendor         TEXT NOT NULL DEFAULT '',       -- 支払先
    description    TEXT NOT NULL DEFAULT '',       -- 内容・目的
    account_title  TEXT NOT NULL DEFAULT '',       -- 勘定科目
    amount         TEXT NOT NULL,                  -- original amount (decimal string)
    currency       TEXT NOT NULL DEFAULT 'JPY',
    rate           TEXT NOT NULL DEFAULT '1',      -- JPY per 1 unit of currency
    amount_jpy     INTEGER NOT NULL,               -- 税込金額（円）
    tax_10         INTEGER,                        -- 消費税額 10%
    tax_8          INTEGER,                        -- 消費税額 8%（軽減税率）
    invoice_number TEXT NOT NULL DEFAULT '',       -- 登録番号 T+13
    payment_method TEXT NOT NULL DEFAULT 'cash',
    receipt_file   TEXT NOT NULL DEFAULT '',
    note           TEXT NOT NULL DEFAULT '',
    ai_extracted   INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS ix_expenses_report ON expenses(report_id);
CREATE INDEX IF NOT EXISTS ix_expenses_date ON expenses(date);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init(path: Path) -> None:
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None
