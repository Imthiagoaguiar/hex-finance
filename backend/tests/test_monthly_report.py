from datetime import date

import pytest

from application.installments import plan_installments
from application.monthly_report import MonthTotal, build_monthly_report
from domain.services.math import (
    BudgetStatus,
    RecurringExpense,
    Transaction,
    TransactionType,
)

EXPENSE, INCOME = TransactionType.EXPENSE, TransactionType.INCOME
TODAY = date(2026, 4, 10)


def report(transactions, limits=None, year=2026, month=4, recurring=()):
    return build_monthly_report(
        transactions, limits or {}, year, month, TODAY, recurring
    )


def test_installments_weigh_only_their_own_month():
    purchase = plan_installments(120_000, 12, EXPENSE, "Casa", date(2026, 1, 31))
    assert [t.date for t in purchase[:4]] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]
    assert report(purchase).expenses_cents == 10_000


def test_report_combines_the_domain_calculations():
    result = report(
        [
            Transaction(100_000, INCOME, "Salário", date(2026, 4, 1)),
            Transaction(30_000, EXPENSE, "Mercado", date(2026, 4, 5)),
            Transaction(20_000, EXPENSE, "Mercado", date(2026, 3, 5)),
        ]
    )
    assert result.balance_cents == 70_000
    assert result.savings_rate_percent == 70.0
    assert result.comparison.change_percent == 50.0
    assert result.average_cents == 20_000


def test_history_starts_at_the_first_transaction():
    result = report([Transaction(100, EXPENSE, "Lazer", date(2026, 2, 1))])
    assert result.history == [
        MonthTotal(2026, 2, 100),
        MonthTotal(2026, 3, 0),
        MonthTotal(2026, 4, 0),
    ]


def test_empty_report():
    result = report([])
    assert result.history == [MonthTotal(2026, 4, 0)]
    assert result.savings_rate_percent is None
    assert result.comparison.change_percent is None
    assert result.average_cents is None
    assert result.categories == []


def expense(cents, day, category="Mercado", fixed=False):
    return Transaction(cents, EXPENSE, category, day, fixed)


def test_projection_extrapolates_only_variable_expenses_until_today():
    transactions = [
        expense(210_000, date(2026, 4, 1), "Aluguel", fixed=True),
        expense(8_000, date(2026, 4, 25), "Internet", fixed=True),
        expense(10_000, date(2026, 4, 10)),
        expense(5_000, date(2026, 4, 11)),
    ]
    projection = report(transactions).projection
    assert projection.committed_cents == 223_000
    assert projection.projected_cents == 223_000 + 30_000
    assert report(transactions, month=3).projection is None


def test_installments_are_fixed_expenses():
    purchase = plan_installments(30_000, 3, EXPENSE, "Lazer", date(2026, 4, 10))
    assert all(t.is_fixed for t in purchase)
    assert report(purchase).projection.projected_cents == 10_000
    single = plan_installments(30_000, 1, EXPENSE, "Lazer", date(2026, 4, 10))
    assert not single[0].is_fixed
    assert not plan_installments(30_000, 3, INCOME, "Freela", date(2026, 4, 10))[0].is_fixed


def test_recurring_expense_counts_in_every_month_without_being_launched_again():
    rent = RecurringExpense(200_000, "Aluguel", date(2026, 2, 25))
    result = report([expense(10_000, date(2026, 4, 10))], recurring=[rent])
    assert result.fixed_expenses_cents == 200_000
    assert result.variable_expenses_cents == 10_000
    assert [m.expenses_cents for m in result.history] == [200_000, 200_000, 210_000]
    assert result.average_cents == 200_000
    # Vence no dia 25, mas já entra na projeção do dia 10.
    assert result.projection.projected_cents == 200_000 + 30_000
    assert result.recurring_dates == [date(2026, 4, 25)]
    assert report([], month=1, recurring=[rent]).recurring_dates == [None]
    assert report([], year=2027, month=1, recurring=[rent]).expenses_cents == 200_000


def test_rent_increase_by_ending_one_expense_and_starting_another():
    old = RecurringExpense(200_000, "Aluguel", date(2026, 1, 5), date(2026, 4, 1))
    new = RecurringExpense(220_000, "Aluguel", date(2026, 4, 5))
    result = report([], recurring=[old, new])
    assert [m.expenses_cents for m in result.history] == [200_000] * 3 + [220_000]
    assert result.comparison.change_percent == 10.0
    assert result.recurring_dates == [None, date(2026, 4, 5)]


def test_current_month_is_compared_with_the_same_period():
    daily = [expense(10_000, date(2026, 3, d)) for d in range(1, 32)]
    daily += [expense(10_000, date(2026, 4, d)) for d in range(1, 21)]
    comparison = report(daily).comparison
    assert (comparison.current_cents, comparison.previous_cents) == (100_000, 100_000)
    assert (comparison.change_percent, comparison.until_day) == (0.0, 10)


def test_past_months_are_compared_in_full_and_future_months_are_not():
    transactions = [
        expense(10_000, date(2026, 2, 28)),
        expense(15_000, date(2026, 3, 31)),
        expense(100, date(2026, 5, 1)),
    ]
    comparison = report(transactions, month=3).comparison
    assert (comparison.change_percent, comparison.until_day) == (50.0, None)
    assert report(transactions, month=5).comparison is None


def test_average_uses_only_closed_months():
    transactions = [
        expense(20_000, date(2026, 2, 1)),
        expense(40_000, date(2026, 3, 1)),
        expense(100, date(2026, 4, 1)),
    ]
    assert report(transactions).average_cents == 30_000
    assert report(transactions, month=6).average_cents == 30_000
    assert report(transactions[2:]).average_cents is None


def test_limit_applies_to_any_spelling_of_the_category():
    transactions = [
        expense(50_000, date(2026, 4, 1), "mercado"),
        expense(50_000, date(2026, 4, 2), "Mercado"),
    ]
    (category,) = report(transactions, limits={"Mercado": 60_000}).categories
    assert (category.category, category.spent_cents) == ("Mercado", 100_000)
    assert category.status is BudgetStatus.ESTOURADO
    with pytest.raises(ValueError):
        report(transactions, limits={"Mercado": 1, "mercado": 2})


def test_categories_include_limits_without_spending():
    result = report(
        [Transaction(9_000, EXPENSE, "Lazer", date(2026, 4, 1))],
        limits={"Lazer": 10_000, "Mercado": 5_000},
    )
    lazer, mercado = result.categories
    assert (lazer.usage_percent, lazer.remaining_cents) == (90.0, 1_000)
    assert lazer.status is BudgetStatus.ALERTA
    assert (mercado.spent_cents, mercado.status) == (0, BudgetStatus.OK)
