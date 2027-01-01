from datetime import date

import pytest

from adapters.sqlite_ledger import SqliteLedgerRepository
from application.ledger import Ledger
from application.ports import NotFound
from domain.services.math import BudgetStatus, RecurringExpense, TransactionType

EXPENSE, INCOME = TransactionType.EXPENSE, TransactionType.INCOME


@pytest.fixture
def open_ledger(tmp_path):
    """Cada chamada abre o mesmo arquivo do zero, como ao reiniciar a API."""
    path = tmp_path / "data" / "ledger.db"
    return lambda: Ledger(SqliteLedgerRepository(path), today=lambda: date(2026, 4, 10))


def summary(ledger, year, month):
    return [
        (r.transaction.date.day, r.transaction.category, r.installment, r.recurring)
        for r in ledger.month(year, month).rows
    ]


def test_everything_survives_a_restart(open_ledger):
    ledger = open_ledger()
    ledger.register_purchase(500_000, 1, INCOME, "Salário", date(2026, 4, 1))
    ledger.register_purchase(10_000, 3, EXPENSE, "Lazer", date(2026, 3, 31))
    ledger.register_recurring(RecurringExpense(210_000, "Aluguel", date(2026, 1, 31)))
    ledger.set_limit("Lazer", 3_000)
    before = ledger.month(2026, 4)

    after = open_ledger().month(2026, 4)

    assert after == before
    assert summary(open_ledger(), 2026, 4) == [
        (30, "Aluguel", None, "active"),
        (30, "Lazer", "2/3", None),
        (1, "Salário", None, None),
    ]
    assert after.report.balance_cents == 500_000 - 210_000 - 3_333
    assert after.report.categories[1].status is BudgetStatus.ESTOURADO


def test_invalid_purchase_saves_nothing(open_ledger):
    ledger = open_ledger()
    with pytest.raises(ValueError):
        ledger.register_purchase(2, 3, EXPENSE, "Lazer", date(2026, 4, 1))
    assert summary(ledger, 2026, 4) == []


def test_remove_transaction(open_ledger):
    ledger = open_ledger()
    ledger.register_purchase(10_000, 2, EXPENSE, "Lazer", date(2026, 4, 1))
    ledger.remove_transaction(ledger.month(2026, 4).rows[0].id)
    assert summary(open_ledger(), 2026, 4) == []
    assert summary(open_ledger(), 2026, 5) == [(1, "Lazer", "2/2", None)]
    with pytest.raises(NotFound):
        ledger.remove_transaction(999)


def test_end_recurring_keeps_previous_months(open_ledger):
    ledger = open_ledger()
    ledger.register_recurring(RecurringExpense(210_000, "Aluguel", date(2026, 1, 31)))
    id = ledger.month(2026, 4).rows[0].id
    ledger.end_recurring(id, 2026, 4)
    assert summary(open_ledger(), 2026, 3) == [(31, "Aluguel", None, "ended")]
    assert summary(open_ledger(), 2026, 4) == []

    ledger.end_recurring(id, 2026, 1)
    assert summary(open_ledger(), 2026, 1) == []
    with pytest.raises(NotFound):
        ledger.end_recurring(id, 2026, 1)


def test_limit_is_replaced_and_removed_in_any_spelling(open_ledger):
    ledger = open_ledger()
    ledger.set_limit("Mercado", 1_000)
    ledger.set_limit("mercado", 2_000)
    (category,) = open_ledger().month(2026, 4).report.categories
    assert (category.category, category.limit_cents) == ("mercado", 2_000)
    ledger.set_limit("MERCADO", None)
    assert open_ledger().month(2026, 4).report.categories == []
    with pytest.raises(ValueError):
        ledger.set_limit("Mercado", -1)


def test_clear_removes_everything(open_ledger):
    ledger = open_ledger()
    ledger.register_purchase(100, 1, EXPENSE, "Lazer", date(2026, 4, 1))
    ledger.register_recurring(RecurringExpense(100, "Aluguel", date(2026, 1, 1)))
    ledger.set_limit("Lazer", 100)
    ledger.clear()
    view = open_ledger().month(2026, 4)
    assert (view.rows, view.report.categories) == ([], [])


def test_category_is_stored_as_plain_text(open_ledger):
    name = "x'); DROP TABLE transactions; -- ção 🏠"
    open_ledger().register_purchase(100, 1, EXPENSE, name, date(2026, 4, 1))
    assert summary(open_ledger(), 2026, 4) == [(1, name, None, None)]
