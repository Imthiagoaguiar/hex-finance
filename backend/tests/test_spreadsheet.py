from datetime import date
from decimal import Decimal

import pytest

from application.spreadsheet import clean_tables, parse_amount, parse_date
from domain.services.math import Transaction, TransactionType

INCOME, EXPENSE = TransactionType.INCOME, TransactionType.EXPENSE
HEADER = ["Data", "Descrição", "Categoria", "Valor"]


def clean(*rows, header=HEADER, existing=()):
    return clean_tables([[header, *rows]], existing)


@pytest.mark.parametrize(
    "text",
    ["05/01/2027", "5/1/27", "05-01-2027", "05.01.2027", "2027-01-05", "5 jan 2027",
     "05/jan/27", "5 de janeiro de 2027", "05/01/2027 14:30", "2027-01-05T14:30:00", " 05/01/2027 "],
)  # fmt: skip
def test_every_date_format_becomes_the_same_day(text):
    assert parse_date(text) == date(2027, 1, 5)


@pytest.mark.parametrize("text", ["", "31/02/2027", "29/02/2027", "13/13/2027", "ontem", "05/01/1200", "5"])
def test_invalid_dates_are_refused(text):
    with pytest.raises(ValueError):
        parse_date(text)


@pytest.mark.parametrize(
    ("value", "cents"),
    [
        ("R$ 1.234,56", 123_456), ("1234,56", 123_456), ("1234.56", 123_456),
        ("1,234.56", 123_456), ("1.234", 123_400), ("12", 1_200), ("0,5", 50),
        ("-45,90", -4_590), ("(45,90)", -4_590), ("45,90-", -4_590), ("-R$ 45,90", -4_590),
        ("R$ -45,90", -4_590), ("−45,90", -4_590), ("+45,90", 4_590),
        ("1.234.567,89", 123_456_789),
        (Decimal("45.899999999999999"), 4_590), (Decimal("-23.9"), -2_390),
    ],
)  # fmt: skip
def test_every_amount_format_becomes_cents(value, cents):
    assert parse_amount(value) == cents


@pytest.mark.parametrize("text", ["", "abc", "1,2,3", "12,345", "1.23.4", "R$", "10%"])
def test_invalid_amounts_are_refused(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_header_is_found_below_a_title_and_in_any_order():
    result = clean_tables(
        [
            [["Aba sem lançamentos"]],
            [["Extrato"], [], ["Valor (R$)", " DATA "], ["-10,00", "05/01/2027"]],
        ]
    )
    [row] = result.rows
    assert (row.line, row.date, row.amount_cents, row.type) == (4, date(2027, 1, 5), 1_000, EXPENSE)
    assert row.category == "Sem categoria"


def test_missing_columns_are_explained():
    with pytest.raises(ValueError, match="Data e Valor"):
        clean_tables([[["Nome", "Idade"], ["Ana", "30"]]])


def test_texts_and_categories_are_standardized():
    result = clean(
        ["05/01/2027", "POSTO  DA ESQUINA", " TRANSPORTE", "-50,00"],
        ["05/01/2027", "Farmácia", "saude", "-20,00"],
        ["05/01/2027", "Uber *Trip", "", "-15,00"],
        ["05/01/2027", "Ração", "PET SHOP", "-90,00"],
        ["05/01/2027", "Coleira", "pet shop", "-30,00"],
    )
    assert [(r.description, r.category) for r in result.rows] == [
        ("Posto da Esquina", "Transporte"),
        ("Farmácia", "Saúde"),
        ("Uber *Trip", "Transporte"),
        ("Ração", "Pet shop"),
        ("Coleira", "Pet shop"),
    ]


def test_category_follows_the_spelling_already_in_use():
    saved = [Transaction(100, EXPENSE, "MERCADO", date(2026, 1, 1))]
    assert clean(["05/01/2027", "", "mercado", "-1,00"], existing=saved).rows[0].category == "MERCADO"


def test_type_comes_from_the_column_then_the_sign_then_the_category():
    with_column = clean(
        ["05/01/2027", "Entrada", "10,00"],
        ["05/01/2027", "Débito", "10,00"],
        header=["Data", "Tipo", "Valor"],
    )
    assert [r.type for r in with_column.rows] == [INCOME, EXPENSE]

    with_sign = clean(["05/01/2027", "", "", "10,00"], ["05/01/2027", "", "", "-10,00"])
    assert [r.type for r in with_sign.rows] == [INCOME, EXPENSE]

    only_positive = clean(
        ["05/01/2027", "", "salario", "10,00"], ["05/01/2027", "", "lazer", "10,00"]
    )
    assert [r.type for r in only_positive.rows] == [INCOME, EXPENSE]


def test_repeated_rows_are_flagged_but_kept():
    saved = [Transaction(5_000, EXPENSE, "Lazer", date(2027, 1, 6))]
    result = clean(
        ["05/01/2027", "Cinema", "lazer", "-50,00"],
        ["5/1/27", "CINEMA", "Lazer", "-50"],
        ["05/01/2027", "Teatro", "lazer", "-50,00"],
        ["06/01/2027", "Boliche", "lazer", "-50,00"],
        ["06/01/2027", "Show", "lazer", "-50,00"],
        existing=saved,
    )
    assert [r.warning for r in result.rows] == [
        None,
        "Repetida na planilha",
        None,
        "Já está no painel",
        None,  # só havia um lançamento igual salvo
    ]


def test_bad_rows_are_rejected_with_a_reason_and_totals_are_ignored():
    result = clean(
        ["31/02/2027", "Cinema", "lazer", "-50,00"],
        ["05/01/2027", "Livro", "lazer", "abc"],
        ["05/01/2027", "Nada", "lazer", "0"],
        [],
        ["Total", "", "", "-100,00"],
        ["", "TOTAL", "", "-100,00"],
    )
    assert result.rows == []
    assert [(r.line, r.reason) for r in result.rejected] == [
        (2, "essa data não existe"),
        (3, "valor não reconhecido"),
        (4, "valor igual a zero"),
    ]
    assert result.rejected[0].original["description"] == "Cinema"


def test_only_real_changes_are_reported():
    header = ["Data", "Descrição", "Categoria", "Tipo", "Valor"]
    result = clean(
        ["05/01/2027", "Cinema", "Lazer", "Despesa", "-50,00"],
        ["5/1/2027", "Cinema", "lazer", "Despesa", "R$ 30,00"],
        header=header,
    )
    assert [r.changed for r in result.rows] == [[], ["date", "category", "amount"]]
    assert result.fixes == {"date": 1, "category": 1, "amount": 1}
