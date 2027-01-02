from dataclasses import dataclass, replace
from datetime import date
from typing import Callable, List, Optional, Sequence

from application.installments import plan_installments
from application.monthly_report import MonthlyReport, build_monthly_report
from application.ports import LedgerRepository, NotFound
from domain.services import math as calc
from domain.services.math import RecurringExpense, Transaction, TransactionType


@dataclass(frozen=True)
class Row:
    id: int
    transaction: Transaction
    installment: Optional[str]
    recurring: Optional[str]  # "active", "ended" ou None (lançamento avulso ou parcela)


@dataclass(frozen=True)
class MonthView:
    report: MonthlyReport
    rows: List[Row]


class Ledger:
    """Casos de uso: registrar, remover e consultar lançamentos."""

    def __init__(
        self, repository: LedgerRepository, today: Callable[[], date] = date.today
    ) -> None:
        self._repository = repository
        self.today = today

    def register_purchase(
        self,
        total_cents: int,
        count: int,
        type: TransactionType,
        category: str,
        purchase_date: date,
    ) -> None:
        transactions = plan_installments(total_cents, count, type, category, purchase_date)
        labels = [f"{i}/{count}" if count > 1 else None for i in range(1, count + 1)]
        self._repository.add_transactions(transactions, labels)

    def register_imported(self, transactions: Sequence[Transaction]) -> None:
        """Grava os lançamentos de uma planilha já tratada, todos ou nenhum."""
        self._repository.add_transactions(transactions, [None] * len(transactions))

    def remove_transaction(self, id: int) -> None:
        self._repository.remove_transaction(id)

    def register_recurring(self, expense: RecurringExpense) -> None:
        self._repository.add_recurring(expense)

    def end_recurring(self, id: int, year: int, month: int) -> None:
        """Deixa de repetir a partir do mês pedido; os meses anteriores continuam."""
        ends_before = date(year, month, 1)
        for stored in self._repository.recurring_expenses():
            if stored.id == id:
                break
        else:
            raise NotFound(f"despesa fixa {id} não encontrada")
        if stored.expense.start_date >= ends_before:
            self._repository.remove_recurring(id)
        else:
            self._repository.replace_recurring(
                id, replace(stored.expense, ends_before=ends_before)
            )

    def set_limit(self, category: str, limit_cents: Optional[int]) -> None:
        """Define o limite mensal da categoria; None remove."""
        if limit_cents is None:
            self._repository.remove_limit(category)
        elif limit_cents < 0:
            raise ValueError("o limite não pode ser negativo")
        else:
            self._repository.set_limit(category, limit_cents)

    def clear(self) -> None:
        self._repository.clear()

    def rows_until(self, year: int, month: int) -> List[Row]:
        """Tudo o que foi lançado até o mês pedido, do mais antigo ao mais recente."""
        rows = [
            Row(s.id, s.transaction, s.installment, None)
            for s in self._repository.transactions()
            if (s.transaction.date.year, s.transaction.date.month) <= (year, month)
        ]
        for r in self._repository.recurring_expenses():
            status = "active" if r.expense.ends_before is None else "ended"
            for occurrence in calc.recurring_transactions(r.expense, year, month):
                rows.append(Row(r.id, occurrence, None, status))
        return sorted(rows, key=lambda row: row.transaction.date)

    def month(self, year: int, month: int) -> MonthView:
        stored = self._repository.transactions()
        recurring = self._repository.recurring_expenses()

        report = build_monthly_report(
            [s.transaction for s in stored],
            self._repository.limits(),
            year,
            month,
            self.today(),
            [r.expense for r in recurring],
        )
        rows = [
            Row(s.id, s.transaction, s.installment, None)
            for s in stored
            if (s.transaction.date.year, s.transaction.date.month) == (year, month)
        ]
        for r in recurring:
            occurrence = calc.occurrence_in_month(r.expense, year, month)
            if occurrence is not None:
                status = "active" if r.expense.ends_before is None else "ended"
                rows.append(Row(r.id, occurrence, None, status))
        # Mais recentes primeiro; no mesmo dia, as fixas antes.
        rows.sort(
            key=lambda row: (row.transaction.date, row.recurring is not None, row.id),
            reverse=True,
        )
        return MonthView(report, rows)
