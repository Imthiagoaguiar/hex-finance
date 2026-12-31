from datetime import date

from application.installments import plan_installments
from application.monthly_report import MonthTotal, build_monthly_report
from domain.services.math import BudgetStatus, Transaction, TransactionType

EXPENSE, INCOME = TransactionType.EXPENSE, TransactionType.INCOME
TODAY = date(2026, 4, 10)


def report(transactions, limits=None, year=2026, month=4):
    return build_monthly_report(transactions, limits or {}, year, month, TODAY)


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
    assert result.change_percent == 50.0
    assert result.average_cents == 25_000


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
    assert result.change_percent is None
    assert result.categories == []


def test_projection_ignores_future_expenses_and_other_months():
    transactions = [
        Transaction(10_000, EXPENSE, "Mercado", date(2026, 4, 10)),
        Transaction(99_999, EXPENSE, "Mercado", date(2026, 4, 11)),
    ]
    assert report(transactions).projection.projected_cents == 30_000
    assert report(transactions, month=3).projection is None


def test_categories_include_limits_without_spending():
    result = report(
        [Transaction(9_000, EXPENSE, "Lazer", date(2026, 4, 1))],
        limits={"Lazer": 10_000, "Mercado": 5_000},
    )
    lazer, mercado = result.categories
    assert (lazer.usage_percent, lazer.remaining_cents) == (90.0, 1_000)
    assert lazer.status is BudgetStatus.ALERTA
    assert (mercado.spent_cents, mercado.status) == (0, BudgetStatus.OK)
