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
    is_fixed: bool = False,
) -> List[Transaction]:
    """Transforma uma compra em uma transação por parcela, uma em cada mês.

    Despesa parcelada é sempre fixa: a parcela já é certa e não segue o ritmo diário.
    """
    fixed = is_fixed or (count > 1 and type is TransactionType.EXPENSE)
    amounts = calc.split_installments(total_cents, count)
    dates = calc.installment_dates(purchase_date, count)
    return [
        Transaction(amount, type, category, day, fixed)
        for amount, day in zip(amounts, dates)
    ]
