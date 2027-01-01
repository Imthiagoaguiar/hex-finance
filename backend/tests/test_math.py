from datetime import date

import pytest

from domain.services import math as calc
from domain.services.math import (
    BudgetStatus,
    RecurringExpense,
    Transaction,
    TransactionType,
)


def income(cents, day=date(2026, 1, 5)):
    return Transaction(cents, TransactionType.INCOME, "Salário", day)


def expense(cents, category="Mercado", day=date(2026, 1, 10)):
    return Transaction(cents, TransactionType.EXPENSE, category, day)


# --- Transaction ---


@pytest.mark.parametrize("cents", [0, -1])
def test_transaction_rejects_non_positive_amount(cents):
    with pytest.raises(ValueError):
        expense(cents)


@pytest.mark.parametrize("cents", [10.5, 10.0, True, "10"])
def test_transaction_rejects_non_integer_amount(cents):
    with pytest.raises(TypeError):
        expense(cents)


@pytest.mark.parametrize("type", ["EXPENSE", "expense", None])
def test_transaction_rejects_type_outside_the_enum(type):
    with pytest.raises(TypeError):
        Transaction(100, type, "Mercado", date(2026, 1, 1))


def test_only_expenses_can_be_fixed():
    with pytest.raises(ValueError):
        Transaction(100, TransactionType.INCOME, "Salário", date(2026, 1, 1), True)


# --- 1. Resumo mensal ---


def test_fixed_and_variable_expenses():
    rent = Transaction(900, TransactionType.EXPENSE, "Aluguel", date(2026, 1, 1), True)
    transactions = [income(5000), rent, expense(100)]
    assert calc.fixed_expenses(transactions) == 900
    assert calc.variable_expenses(transactions) == 100


def test_filter_by_month_checks_year_and_month():
    january = expense(100, day=date(2026, 1, 31))
    others = [expense(100, day=date(2026, 2, 1)), expense(100, day=date(2025, 1, 31))]
    assert calc.filter_by_month([january, *others], 2026, 1) == [january]


def test_totals_separate_income_from_expenses():
    transactions = [income(500_000), income(10_050), expense(120_000), expense(5_025)]
    assert calc.total_income(transactions) == 510_050
    assert calc.total_expenses(transactions) == 125_025


def test_totals_without_transactions():
    assert calc.total_income([]) == 0
    assert calc.total_expenses([]) == 0


def test_net_balance_can_be_negative():
    assert calc.net_balance(1000, 400) == 600
    assert calc.net_balance(1000, 1500) == -500


@pytest.mark.parametrize(
    "earned, spent, expected",
    [(1000, 750, 25.0), (1000, 1500, -50.0), (0, 0, None), (0, 500, None)],
)
def test_savings_rate(earned, spent, expected):
    assert calc.savings_rate(earned, spent) == expected


# --- 2. Categorias e limites ---


def test_expenses_by_category_ignores_income():
    transactions = [income(9999), expense(100), expense(50), expense(30, "Lazer")]
    assert calc.expenses_by_category(transactions) == {"Mercado": 150, "Lazer": 30}


def test_expenses_by_category_ignores_case_and_outer_spaces():
    transactions = [expense(100, "Mercado"), expense(50, "mercado"), expense(5, " MERCADO ")]
    assert calc.expenses_by_category(transactions) == {"Mercado": 155}


def test_category_weight():
    assert calc.category_weight(250, 1000) == 25.0
    assert calc.category_weight(0, 0) == 0.0


def test_budget_usage_and_remaining():
    assert calc.budget_usage(1500, 1000) == 150.0
    assert calc.budget_remaining(400, 1000) == 600
    assert calc.budget_remaining(1500, 1000) == -500


@pytest.mark.parametrize(
    "spent, expected",
    [
        (0, BudgetStatus.OK),
        (7_999, BudgetStatus.OK),
        (8_000, BudgetStatus.ALERTA),
        (10_000, BudgetStatus.ALERTA),
        (10_001, BudgetStatus.ESTOURADO),
    ],
)
def test_budget_status_boundaries(spent, expected):
    assert calc.budget_status(spent, 10_000) is expected


def test_zero_limit():
    assert calc.budget_usage(100, 0) is None
    assert calc.budget_status(0, 0) is BudgetStatus.OK
    assert calc.budget_status(1, 0) is BudgetStatus.ESTOURADO


@pytest.mark.parametrize(
    "function", [calc.budget_usage, calc.budget_remaining, calc.budget_status]
)
def test_negative_limit_is_rejected(function):
    with pytest.raises(ValueError):
        function(100, -1)


# --- 3. Parcelamentos e datas ---


@pytest.mark.parametrize(
    "total, count, expected",
    [
        (10_000, 3, [3_334, 3_333, 3_333]),
        (900, 3, [300, 300, 300]),
        (11, 4, [5, 2, 2, 2]),
        (3, 3, [1, 1, 1]),
        (500, 1, [500]),
    ],
)
def test_split_installments_keeps_every_cent(total, count, expected):
    result = calc.split_installments(total, count)
    assert result == expected
    assert sum(result) == total


@pytest.mark.parametrize("total, count", [(1000, 0), (1000, -1), (2, 3), (0, 1)])
def test_split_installments_rejects_invalid_input(total, count):
    with pytest.raises(ValueError):
        calc.split_installments(total, count)


@pytest.mark.parametrize("total, count", [(100.5, 3), (100.0, 3), (1000, 2.0), (1000, True)])
def test_split_installments_rejects_non_integers(total, count):
    with pytest.raises(TypeError):
        calc.split_installments(total, count)


def test_installment_dates_from_day_31_return_to_31():
    assert calc.installment_dates(date(2026, 1, 31), 4) == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]


def test_installment_dates_in_leap_year():
    assert calc.installment_dates(date(2028, 1, 31), 2)[1] == date(2028, 2, 29)


def test_installment_dates_cross_the_year():
    assert calc.installment_dates(date(2026, 11, 15), 3) == [
        date(2026, 11, 15),
        date(2026, 12, 15),
        date(2027, 1, 15),
    ]


def test_installment_dates_reject_invalid_count():
    with pytest.raises(ValueError):
        calc.installment_dates(date(2026, 1, 1), 0)


RENT = RecurringExpense(210_000, "Aluguel", date(2026, 1, 31))


def test_recurring_expense_repeats_every_month():
    occurrences = calc.recurring_transactions(RENT, 2026, 4)
    assert [t.date for t in occurrences] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]
    assert all(t.is_fixed and t.amount_cents == 210_000 for t in occurrences)


def test_recurring_expense_does_not_exist_before_it_starts():
    assert calc.occurrence_in_month(RENT, 2025, 12) is None
    assert calc.recurring_transactions(RENT, 2025, 12) == []


def test_ended_recurring_expense_keeps_the_past():
    ended = RecurringExpense(210_000, "Aluguel", date(2026, 1, 31), date(2026, 3, 1))
    assert calc.occurrence_in_month(ended, 2026, 2).date == date(2026, 2, 28)
    assert calc.occurrence_in_month(ended, 2026, 3) is None
    assert len(calc.recurring_transactions(ended, 2027, 1)) == 2


@pytest.mark.parametrize("cents, error", [(0, ValueError), (-1, ValueError), (10.5, TypeError)])
def test_recurring_expense_rejects_invalid_amount(cents, error):
    with pytest.raises(error):
        RecurringExpense(cents, "Aluguel", date(2026, 1, 1))


# --- 4. Comparativos e projeções ---


@pytest.mark.parametrize(
    "current, previous, expected",
    [(1500, 1000, 50.0), (500, 1000, -50.0), (0, 1000, -100.0), (500, 0, None)],
)
def test_month_over_month_change(current, previous, expected):
    assert calc.month_over_month_change(current, previous) == expected


@pytest.mark.parametrize(
    "totals, months, expected",
    [
        ([9_000, 100, 200, 300], 3, 200),
        ([100, 200], 6, 150),
        ([1, 2], 2, 2),
        ([], 3, None),
    ],
)
def test_average_spending(totals, months, expected):
    assert calc.average_spending(totals, months) == expected


def test_average_spending_rejects_invalid_months():
    with pytest.raises(ValueError):
        calc.average_spending([100], 0)


@pytest.mark.parametrize(
    "today, expected",
    [
        (date(2026, 4, 10), date(2026, 3, 10)),
        (date(2026, 3, 30), date(2026, 2, 28)),
        (date(2026, 4, 30), date(2026, 3, 31)),
        (date(2026, 2, 28), date(2026, 1, 31)),
        (date(2028, 2, 28), date(2028, 1, 28)),
        (date(2026, 1, 15), date(2025, 12, 15)),
    ],
)
def test_comparison_cutoff(today, expected):
    assert calc.comparison_cutoff(today) == expected


@pytest.mark.parametrize(
    "variable, committed, today, expected",
    [
        (10_000, 0, date(2026, 4, 10), 30_000),
        (10_000, 210_000, date(2026, 4, 10), 240_000),
        (0, 210_000, date(2026, 4, 1), 210_000),
        (10_000, 5_000, date(2026, 4, 30), 15_000),
        (100, 0, date(2026, 1, 3), 1_033),
    ],
)
def test_month_end_projection(variable, committed, today, expected):
    assert calc.month_end_projection(variable, committed, today) == expected
