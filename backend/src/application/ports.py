from dataclasses import dataclass
from typing import Dict, List, Optional, Protocol, Sequence

from domain.services.math import RecurringExpense, Transaction


@dataclass(frozen=True)
class StoredTransaction:
    id: int
    transaction: Transaction
    installment: Optional[str]  # "1/3"; None se não for parcelada


@dataclass(frozen=True)
class StoredRecurringExpense:
    id: int
    expense: RecurringExpense


class NotFound(Exception):
    """O registro pedido não existe."""


class LedgerRepository(Protocol):
    """O que a aplicação precisa de um armazenamento, seja ele qual for."""

    def transactions(self) -> List[StoredTransaction]: ...

    def recurring_expenses(self) -> List[StoredRecurringExpense]: ...

    def limits(self) -> Dict[str, int]: ...

    def add_transactions(
        self, transactions: Sequence[Transaction], installments: Sequence[Optional[str]]
    ) -> None:
        """Grava todas ou nenhuma."""

    def remove_transaction(self, id: int) -> None: ...

    def add_recurring(self, expense: RecurringExpense) -> None: ...

    def replace_recurring(self, id: int, expense: RecurringExpense) -> None: ...

    def remove_recurring(self, id: int) -> None: ...

    def set_limit(self, category: str, limit_cents: int) -> None: ...

    def remove_limit(self, category: str) -> None: ...

    def clear(self) -> None: ...
