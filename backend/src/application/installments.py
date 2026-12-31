from datetime import date
from typing import List

from domain.services import math as calc
from domain.services.math import Transaction, TransactionType


def plan_installments(
    total_cents: int,
    count: int,
    type: TransactionType,
    category: str,
    purchase_date: date,
) -> List[Transaction]:
    """Transforma uma compra em uma transação por parcela, uma em cada mês."""
    amounts = calc.split_installments(total_cents, count)
    dates = calc.installment_dates(purchase_date, count)
    return [
        Transaction(amount, type, category, day) for amount, day in zip(amounts, dates)
    ]
