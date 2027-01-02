import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from adapters.spreadsheet_files import read_tables, write_csv
from application.spreadsheet import clean_tables
from domain.services.math import TransactionType

INCOME, EXPENSE = TransactionType.INCOME, TransactionType.EXPENSE
SAMPLE = Path(__file__).parents[2] / "frontend" / "public" / "exemplo.xlsx"


def test_sample_spreadsheet_from_excel_to_clean_rows():
    [table] = read_tables(SAMPLE.read_bytes())
    assert table[:3] == [
        ["Extrato da conta - janeiro"],
        [],
        [" DATA ", "Histórico", "Categoria", "Valor (R$)"],
    ]
    assert table[4][0] == date(2027, 1, 4)  # data de verdade do Excel
    assert table[4][3] == Decimal("-23.9")

    result = clean_tables([table])
    assert len(result.rows) == 14
    assert [r.line for r in result.rejected] == [15, 16]
    assert [r.line for r in result.rows if r.warning] == [12]
    assert all(r.category != "Sem categoria" for r in result.rows)
    assert sum(r.amount_cents for r in result.rows if r.type is INCOME) == 800_000


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
@pytest.mark.parametrize("delimiter", [";", "\t"])
def test_csv_encodings_and_delimiters(encoding, delimiter):
    lines = [["Data", "Descrição", "Valor"], ["05/01/2027", "Pão, café", "-10,50"]]
    content = "\r\n".join(delimiter.join(line) for line in lines).encode(encoding)
    assert read_tables(content) == [lines]


def test_csv_with_commas():
    content = b'date,title,amount\n2027-01-05,"Mercado, feira",-10.50\n'
    [row] = clean_tables(read_tables(content)).rows
    assert (row.description, row.category, row.amount_cents) == ("Mercado, feira", "Mercado", 1_050)


def broken_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("documento.txt", "não é uma planilha")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"\xd0\xcf\x11\xe0 antigo", "salve como .xlsx"),
        (b"PK quebrado", "não consegui ler"),
        (broken_zip(), "não consegui ler"),
        (b"\x89PNG\0\0\0", "use .xlsx ou .csv"),
    ],
)
def test_other_files_are_explained(content, message):
    with pytest.raises(ValueError, match=message):
        read_tables(content)


def test_csv_opens_in_excel_and_can_be_read_back():
    rows = [
        (date(2027, 1, 5), 'Pão; "café"', "Mercado", EXPENSE, 123_456),
        (date(2027, 1, 6), "", "Salário", INCOME, 680_000),
    ]
    content = write_csv(rows)
    assert content == (
        "\ufeffData;Descrição;Categoria;Tipo;Valor\r\n"
        '05/01/2027;"Pão; ""café""";Mercado;Despesa;-1.234,56\r\n'
        "06/01/2027;;Salário;Receita;6.800,00\r\n"
    )
    result = clean_tables(read_tables(content.encode("utf-8")))
    assert [(r.date, r.description, r.category, r.type, r.amount_cents) for r in result.rows] == rows
    assert result.fixes == {}


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SOMA(A1)"])
def test_text_never_becomes_a_formula(text):
    assert f";'{text};" in write_csv([(date(2027, 1, 5), text, "Lazer", EXPENSE, 100)])
