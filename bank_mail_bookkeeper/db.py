from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import List, Tuple

from .models import ParsedTransaction


SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_id TEXT NOT NULL,
    bank_label TEXT NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE,
    message_id TEXT NOT NULL,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    received_at TEXT NOT NULL,
    transaction_at TEXT NOT NULL,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    merchant TEXT NOT NULL,
    amount TEXT NOT NULL,
    currency TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as connection:
        connection.execute(SCHEMA)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_transactions_transaction_at ON transactions(transaction_at)"
        )


def insert_transactions(db_path: Path, transactions: List[ParsedTransaction]) -> Tuple[int, int]:
    inserted = 0
    skipped = 0

    with sqlite3.connect(db_path) as connection:
        for transaction in transactions:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO transactions (
                    bank_id, bank_label, dedupe_key, message_id, sender, subject,
                    received_at, transaction_at, date, time, merchant, amount, currency, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transaction.bank_id,
                    transaction.bank_label,
                    transaction.dedupe_key,
                    transaction.message_id,
                    transaction.sender,
                    transaction.subject,
                    transaction.received_at.isoformat(),
                    transaction.transaction_at.isoformat(),
                    transaction.transaction_at.strftime("%Y-%m-%d"),
                    transaction.transaction_at.strftime("%H:%M:%S"),
                    transaction.merchant,
                    "{0:.2f}".format(transaction.amount),
                    transaction.currency,
                    transaction.note,
                ),
            )
            if cursor.rowcount == 1:
                inserted += 1
            else:
                skipped += 1
    return inserted, skipped


def list_transactions(db_path: Path) -> List[sqlite3.Row]:
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        return list(
            connection.execute(
                """
                SELECT
                    bank_id, bank_label, message_id, sender, subject,
                    received_at, transaction_at, date, time,
                    merchant, amount, currency, note
                FROM transactions
                ORDER BY transaction_at ASC, id ASC
                """
            )
        )
