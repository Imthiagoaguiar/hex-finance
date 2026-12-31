from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Sequence

from domain.services import math as calc
from domain.services.math import BudgetStatus, Transaction

HISTORY_MONTHS = 6


@dataclass(frozen=True)
class CategoryReport:
    category: str
    spent_cents: int
    weight_percent: float
    limit_cents: Optional[int]
    usage_percent: Optional[float]
    remaining_cents: Optional[int]
    status: Optional[BudgetStatus]


@dataclass(frozen=True)
class MonthTotal:
    year: int
    month: int
    expenses_cents: int


@dataclass(frozen=True)
class Projection:
    spent_until_today_cents: int
    day: int
    projected_cents: int


@dataclass(frozen=True)
class MonthlyReport:
    income_cents: int
    expenses_cents: int
    balance_cents: int
    savings_rate_percent: Optional[float]
    previous_expenses_cents: int
    change_percent: Optional[float]
    average_cents: Optional[int]
    projection: Optional[Projection]
    history: List[MonthTotal]
    categories: List[CategoryReport]


def build_monthly_report(
    transactions: Sequence[Transaction],
    limits_cents: Dict[str, int],
    year: int,
    month: int,
    today: date,
) -> MonthlyReport:
    in_month = calc.filter_by_month(transactions, year, month)
    income = calc.total_income(in_month)
    expenses = calc.total_expenses(in_month)

    previous = calc.add_months(date(year, month, 1), -1)
    previous_expenses = _expenses_in(transactions, previous)
    history = _history(transactions, date(year, month, 1))

    return MonthlyReport(
        income_cents=income,
        expenses_cents=expenses,
        balance_cents=calc.net_balance(income, expenses),
        savings_rate_percent=calc.savings_rate(income, expenses),
        previous_expenses_cents=previous_expenses,
        change_percent=calc.month_over_month_change(expenses, previous_expenses),
        average_cents=calc.average_spending(
            [m.expenses_cents for m in history], HISTORY_MONTHS
        ),
        projection=_projection(in_month, year, month, today),
        history=history,
        categories=_categories(in_month, expenses, limits_cents),
    )


def _expenses_in(transactions: Sequence[Transaction], month: date) -> int:
    return calc.total_expenses(
        calc.filter_by_month(transactions, month.year, month.month)
    )


def _history(transactions: Sequence[Transaction], selected: date) -> List[MonthTotal]:
    """Últimos meses até o selecionado, sem contar os anteriores ao primeiro lançamento."""
    first = min((t.date.replace(day=1) for t in transactions), default=selected)
    months = [calc.add_months(selected, -i) for i in reversed(range(HISTORY_MONTHS))]
    return [
        MonthTotal(m.year, m.month, _expenses_in(transactions, m))
        for m in months
        if m >= first or m == selected
    ]


def _projection(
    in_month: Sequence[Transaction], year: int, month: int, today: date
) -> Optional[Projection]:
    """Só existe para o mês atual e ignora o que está lançado para depois de hoje."""
    if (year, month) != (today.year, today.month):
        return None
    spent = calc.total_expenses(t for t in in_month if t.date <= today)
    return Projection(spent, today.day, calc.month_end_projection(spent, today))


def _categories(
    in_month: Sequence[Transaction], expenses: int, limits_cents: Dict[str, int]
) -> List[CategoryReport]:
    """Categorias com gasto ou com limite definido, da maior para a menor."""
    spent_by_category = {
        **dict.fromkeys(limits_cents, 0),
        **calc.expenses_by_category(in_month),
    }
    reports = []
    for category, spent in spent_by_category.items():
        limit = limits_cents.get(category)
        has_limit = limit is not None
        reports.append(
            CategoryReport(
                category=category,
                spent_cents=spent,
                weight_percent=calc.category_weight(spent, expenses),
                limit_cents=limit,
                usage_percent=calc.budget_usage(spent, limit) if has_limit else None,
                remaining_cents=calc.budget_remaining(spent, limit) if has_limit else None,
                status=calc.budget_status(spent, limit) if has_limit else None,
            )
        )
    return sorted(reports, key=lambda r: (-r.spent_cents, r.category))
