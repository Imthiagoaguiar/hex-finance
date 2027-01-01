import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from application.ports import NotFound, StoredRecurringExpense, StoredTransaction
from domain.services.math import (
    RecurringExpense,
    Transaction,
    TransactionType,
    category_key,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    amount_cents INTEGER NOT NULL,
    type TEXT NOT NULL,
    category TEXT NOT NULL,
    date TEXT NOT NULL,
    is_fixed INTEGER NOT NULL,
    installment TEXT
);
CREATE TABLE IF NOT EXISTS recurring_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    amount_cents INTEGER NOT NULL,
    category TEXT NOT NULL,
    start_date TEXT NOT NULL,
    ends_before TEXT
);
CREATE TABLE IF NOT EXISTS limits (
    category_key TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    limit_cents INTEGER NOT NULL
);
"""


class SqliteLedgerRepository:
    """Implementa LedgerRepository em um arquivo SQLite.

    Abre uma conexão por operação, porque cada requisição HTTP roda em uma thread.
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with closing(self._connect()) as connection, connection:
            connection.executescript(SCHEMA)

    def transactions(self) -> List[StoredTransaction]:
        rows = self._read(
            "SELECT id, amount_cents, type, category, date, is_fixed, installment"
            " FROM transactions ORDER BY id"
        )
        return [
            StoredTransaction(
                id,
                Transaction(
                    cents,
                    TransactionType(type),
                    category,
                    date.fromisoformat(day),
                    bool(is_fixed),
                ),
                installment,
            )
            for id, cents, type, category, day, is_fixed, installment in rows
        ]

    def recurring_expenses(self) -> List[StoredRecurringExpense]:
        rows = self._read(
            "SELECT id, amount_cents, category, start_date, ends_before"
            " FROM recurring_expenses ORDER BY id"
        )
        return [
            StoredRecurringExpense(
                id,
                RecurringExpense(
                    cents,
                    category,
                    date.fromisoformat(start),
                    date.fromisoformat(end) if end else None,
                ),
            )
            for id, cents, category, start, end in rows
        ]

    def limits(self) -> Dict[str, int]:
        return dict(self._read("SELECT category, limit_cents FROM limits ORDER BY category"))

    def add_transactions(
        self, transactions: Sequence[Transaction], installments: Sequence[Optional[str]]
    ) -> None:
        with closing(self._connect()) as connection, connection:
            connection.executemany(
                "INSERT INTO transactions"
                " (amount_cents, type, category, date, is_fixed, installment)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (t.amount_cents, t.type.value, t.category, t.date.isoformat(), t.is_fixed, label)
                    for t, label in zip(transactions, installments)
                ],
            )

    def remove_transaction(self, id: int) -> None:
        self._write_one("DELETE FROM transactions WHERE id = ?", id)

    def add_recurring(self, expense: RecurringExpense) -> None:
        self._write(
            "INSERT INTO recurring_expenses (amount_cents, category, start_date, ends_before)"
            " VALUES (?, ?, ?, ?)",
            *_recurring_values(expense),
        )

    def replace_recurring(self, id: int, expense: RecurringExpense) -> None:
        self._write_one(
            "UPDATE recurring_expenses"
            " SET amount_cents = ?, category = ?, start_date = ?, ends_before = ?"
            " WHERE id = ?",
            *_recurring_values(expense),
            id,
        )

    def remove_recurring(self, id: int) -> None:
        self._write_one("DELETE FROM recurring_expenses WHERE id = ?", id)

    def set_limit(self, category: str, limit_cents: int) -> None:
        self._write(
            "INSERT OR REPLACE INTO limits (category_key, category, limit_cents)"
            " VALUES (?, ?, ?)",
            category_key(category),
            category,
            limit_cents,
        )

    def remove_limit(self, category: str) -> None:
        self._write("DELETE FROM limits WHERE category_key = ?", category_key(category))

    def clear(self) -> None:
        with closing(self._connect()) as connection, connection:
            for table in ("transactions", "recurring_expenses", "limits"):
                connection.execute(f"DELETE FROM {table}")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def _read(self, sql: str) -> List[Any]:
        with closing(self._connect()) as connection:
            return connection.execute(sql).fetchall()

    def _write(self, sql: str, *values: Any) -> int:
        with closing(self._connect()) as connection, connection:
            return connection.execute(sql, values).rowcount

    def _write_one(self, sql: str, *values: Any) -> None:
        if self._write(sql, *values) == 0:
            raise NotFound(f"registro {values[-1]} não encontrado")


def _recurring_values(expense: RecurringExpense) -> Sequence[Any]:
    end = expense.ends_before
    return (
        expense.amount_cents,
        expense.category,
        expense.start_date.isoformat(),
        end.isoformat() if end else None,
    )
