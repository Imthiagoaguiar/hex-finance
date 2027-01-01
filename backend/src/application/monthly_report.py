from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Sequence

from domain.services import math as calc
from domain.services.math import BudgetStatus, RecurringExpense, Transaction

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
class Comparison:
    current_cents: int
    previous_cents: int
    change_percent: Optional[float]
    until_day: Optional[int]  # None quando compara os dois meses inteiros


@dataclass(frozen=True)
class Projection:
    variable_until_today_cents: int
    committed_cents: int  # fixas do mês + variáveis lançadas para depois de hoje
    day: int
    projected_cents: int


@dataclass(frozen=True)
class MonthlyReport:
    income_cents: int
    expenses_cents: int
    fixed_expenses_cents: int
    variable_expenses_cents: int
    balance_cents: int
    savings_rate_percent: Optional[float]
    comparison: Optional[Comparison]
    average_cents: Optional[int]
    projection: Optional[Projection]
    history: List[MonthTotal]
    categories: List[CategoryReport]
    recurring_dates: List[Optional[date]]  # uma por despesa fixa; None se não ocorre no mês


def build_monthly_report(
    transactions: Sequence[Transaction],
    limits_cents: Dict[str, int],
    year: int,
    month: int,
    today: date,
    recurring: Sequence[RecurringExpense] = (),
) -> MonthlyReport:
    transactions = [
        *transactions,
        *(t for r in recurring for t in calc.recurring_transactions(r, year, month)),
    ]
    in_month = calc.filter_by_month(transactions, year, month)
    income = calc.total_income(in_month)
    expenses = calc.total_expenses(in_month)
    history = _history(transactions, date(year, month, 1))

    return MonthlyReport(
        income_cents=income,
        expenses_cents=expenses,
        fixed_expenses_cents=calc.fixed_expenses(in_month),
        variable_expenses_cents=calc.variable_expenses(in_month),
        balance_cents=calc.net_balance(income, expenses),
        savings_rate_percent=calc.savings_rate(income, expenses),
        comparison=_comparison(transactions, date(year, month, 1), today),
        average_cents=_average(history, today),
        projection=_projection(in_month, year, month, today),
        history=history,
        categories=_categories(in_month, expenses, limits_cents),
        recurring_dates=[_date_in_month(r, year, month) for r in recurring],
    )


def _date_in_month(
    expense: RecurringExpense, year: int, month: int
) -> Optional[date]:
    occurrence = calc.occurrence_in_month(expense, year, month)
    return occurrence.date if occurrence else None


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


def _comparison(
    transactions: Sequence[Transaction], selected: date, today: date
) -> Optional[Comparison]:
    """Compara com o mês anterior; None se o mês selecionado ainda não começou.

    No mês atual, compara só os dias já passados com o mesmo período do anterior.
    """
    if selected > today:
        return None
    previous = calc.add_months(selected, -1)
    until_day = None
    if (selected.year, selected.month) == (today.year, today.month):
        cutoff = calc.comparison_cutoff(today)
        until_day = today.day
        current_cents = _expenses_in(_until(transactions, today), selected)
        previous_cents = _expenses_in(_until(transactions, cutoff), previous)
    else:
        current_cents = _expenses_in(transactions, selected)
        previous_cents = _expenses_in(transactions, previous)
    change = calc.month_over_month_change(current_cents, previous_cents)
    return Comparison(current_cents, previous_cents, change, until_day)


def _until(transactions: Sequence[Transaction], day: date) -> List[Transaction]:
    return [t for t in transactions if t.date <= day]


def _average(history: Sequence[MonthTotal], today: date) -> Optional[int]:
    """Média dos meses já fechados; o atual e os futuros puxariam o valor para baixo."""
    closed = [
        m.expenses_cents for m in history if (m.year, m.month) < (today.year, today.month)
    ]
    return calc.average_spending(closed, HISTORY_MONTHS)


def _projection(
    in_month: Sequence[Transaction], year: int, month: int, today: date
) -> Optional[Projection]:
    """Só existe para o mês atual."""
    if (year, month) != (today.year, today.month):
        return None
    variable = calc.variable_expenses(_until(in_month, today))
    committed = calc.total_expenses(in_month) - variable
    projected = calc.month_end_projection(variable, committed, today)
    return Projection(variable, committed, today.day, projected)


def _categories(
    in_month: Sequence[Transaction], expenses: int, limits_cents: Dict[str, int]
) -> List[CategoryReport]:
    """Categorias com gasto ou com limite definido, da maior para a menor.

    Se houver limite, vale o nome escrito nele.
    """
    limit_names = {calc.category_key(name): name for name in limits_cents}
    if len(limit_names) < len(limits_cents):
        raise ValueError("há mais de um limite para a mesma categoria")
    spent_by_category = dict.fromkeys(limits_cents, 0)
    for name, spent in calc.expenses_by_category(in_month).items():
        spent_by_category[limit_names.get(calc.category_key(name), name)] = spent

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
