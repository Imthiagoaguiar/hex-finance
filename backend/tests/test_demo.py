from datetime import date

import pytest

from adapters.demo import demo_ledger
from adapters.sqlite_ledger import SqliteLedgerRepository
from domain.services.math import BudgetStatus, add_months


@pytest.mark.parametrize("today", [date(2027, 1, 1), date(2028, 2, 29), date(2026, 8, 31)])
def test_demo_shows_every_feature_on_any_day(tmp_path, today):
    repository = SqliteLedgerRepository(tmp_path / "demo.db")
    demo_ledger(repository, today)
    ledger = demo_ledger(repository, today)  # iniciar de novo não duplica
    view = ledger.month(today.year, today.month)

    report = view.report
    assert len(report.history) == 6
    assert report.balance_cents > 0
    assert report.comparison.change_percent is not None
    assert report.projection.projected_cents > report.expenses_cents
    assert {c.status for c in report.categories} == {*BudgetStatus, None}
    assert {row.recurring for row in view.rows} == {"active", None}
    assert [row.installment for row in view.rows if row.installment] == ["4/10"]
    assert len(view.rows) == 17
    following = add_months(today.replace(day=1), 1)
    assert ledger.month(following.year, following.month).report.balance_cents > 0
