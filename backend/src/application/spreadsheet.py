"""Tratamento de planilhas: recebe células soltas e devolve lançamentos padronizados."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union

from domain.services.math import Transaction, TransactionType, category_key

Cell = Union[None, str, Decimal, date]
Table = Sequence[Sequence[Cell]]

INCOME, EXPENSE = TransactionType.INCOME, TransactionType.EXPENSE
NO_CATEGORY = "Sem categoria"
HEADER_SEARCH_ROWS = 20

# Começo do título da coluna, sem acentos, espaços e pontuação.
HEADERS = {
    "date": ("data", "date", "dia"),
    "description": (
        "descri", "historico", "lancamento", "estabelecimento", "titulo", "title", "detalhe",
    ),
    "category": ("categoria", "category"),
    "type": ("tipo", "type", "natureza"),
    "amount": ("valor", "value", "amount", "quantia"),
}

CATEGORIES = (
    "Mercado", "Moradia", "Transporte", "Restaurantes", "Lazer", "Saúde", "Educação",
    "Viagem", "Internet", "Assinaturas", "Eletrônicos", "Salário", "Freelance",
)  # fmt: skip

# Palavra na descrição que indica a categoria quando ela está em branco.
KEYWORDS = {
    "supermercado": "Mercado", "mercado": "Mercado", "hortifruti": "Mercado",
    "aluguel": "Moradia", "condominio": "Moradia",
    "uber": "Transporte", "posto": "Transporte", "estacionamento": "Transporte",
    "ifood": "Restaurantes", "restaurante": "Restaurantes", "padaria": "Restaurantes",
    "cinema": "Lazer", "farmacia": "Saúde", "drogaria": "Saúde",
    "livraria": "Educação", "curso": "Educação",
    "netflix": "Assinaturas", "spotify": "Assinaturas",
    "salario": "Salário", "freela": "Freelance",
}  # fmt: skip

INCOME_WORDS = {"receita", "entrada", "credito", "c", "income", "recebimento"}
EXPENSE_WORDS = {"despesa", "saida", "debito", "d", "expense", "gasto", "pagamento"}
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
SMALL_WORDS = {"de", "da", "do", "das", "dos", "e"}


@dataclass(frozen=True)
class CleanRow:
    line: int
    date: date
    description: str
    category: str
    type: TransactionType
    amount_cents: int
    original: Dict[str, str]
    changed: List[str]  # campos que o tratamento alterou
    warning: Optional[str]  # motivo para conferir antes de usar


@dataclass(frozen=True)
class RejectedRow:
    line: int
    reason: str
    original: Dict[str, str]


@dataclass(frozen=True)
class CleanResult:
    rows: List[CleanRow]
    rejected: List[RejectedRow]
    fixes: Dict[str, int]  # quantas células foram alteradas em cada campo


def clean_tables(tables: Iterable[Table], existing: Sequence[Transaction] = ()) -> CleanResult:
    """Trata a primeira aba que tiver as colunas Data e Valor.

    `existing` são os lançamentos já salvos, para avisar o que entraria repetido.
    """
    for table in tables:
        found = _find_header(table)
        if found is not None:
            return _clean(table, *found, existing)
    raise ValueError("não encontrei as colunas Data e Valor na planilha")


def _find_header(table: Table) -> Optional[Tuple[int, Dict[str, int]]]:
    for index, row in enumerate(table[:HEADER_SEARCH_ROWS]):
        columns: Dict[str, int] = {}
        for position, cell in enumerate(row):
            title = re.sub(r"[^a-z]", "", _fold(_text(cell)))
            for field, prefixes in HEADERS.items():
                if field not in columns and title.startswith(prefixes):
                    columns[field] = position
                    break
        if "date" in columns and "amount" in columns:
            return index, columns
    return None


def _clean(
    table: Table, header: int, columns: Dict[str, int], existing: Sequence[Transaction]
) -> CleanResult:
    lines = []
    for number, cells in enumerate(table[header + 1 :], start=header + 2):
        values = {
            field: cells[position] if position < len(cells) else None
            for field, position in columns.items()
        }
        if any(_text(value) for value in values.values()) and not _is_total(values):
            lines.append((number, values))

    amounts = {number: _amount_or_none(values["amount"]) for number, values in lines}
    has_negative = any(amount is not None and amount < 0 for amount in amounts.values())
    categories = _category_names(existing)

    rows, rejected = [], []
    for number, values in lines:
        original = {field: _text(value) for field, value in values.items()}
        try:
            rows.append(_clean_row(number, values, original, has_negative, categories))
        except ValueError as error:
            rejected.append(RejectedRow(number, str(error), original))

    rows.sort(key=lambda row: (row.date, row.line))
    rows = _with_warnings(rows, existing)
    fixes = Counter(field for row in rows for field in row.changed)
    return CleanResult(rows, rejected, dict(fixes))


def _clean_row(
    line: int,
    values: Dict[str, Cell],
    original: Dict[str, str],
    has_negative: bool,
    categories: Dict[str, str],
) -> CleanRow:
    day = parse_date(values["date"])
    cents = parse_amount(values["amount"])
    if cents == 0:
        raise ValueError("valor igual a zero")
    description = _clean_description(original.get("description", ""))
    category = _clean_category(original.get("category", ""), description, categories)
    type = _find_type(original.get("type", ""), cents, category, has_negative)

    changed = []
    if isinstance(values["date"], str) and original["date"] != day.strftime("%d/%m/%Y"):
        changed.append("date")
    if description != original.get("description", ""):
        changed.append("description")
    if category != original.get("category", ""):
        changed.append("category")
    if original.get("type", "") != TYPE_NAMES[type]:
        changed.append("type")
    if isinstance(values["amount"], str) and original["amount"] != format_cents(cents):
        changed.append("amount")
    return CleanRow(
        line, day, description, category, type, abs(cents), original, changed, None
    )


def _with_warnings(rows: List[CleanRow], existing: Sequence[Transaction]) -> List[CleanRow]:
    """Só avisa: duas passagens iguais no mesmo dia podem ser gastos de verdade."""
    saved = Counter(
        (t.date, t.amount_cents, t.type, category_key(t.category)) for t in existing
    )
    seen: Set[Tuple] = set()
    checked = []
    for row in rows:
        transaction = (row.date, row.amount_cents, row.type, category_key(row.category))
        identity = (*transaction, _fold(row.description))
        warning = None
        if identity in seen:
            warning = "Repetida na planilha"
        elif saved[transaction] > 0:
            saved[transaction] -= 1
            warning = "Já está no painel"
        seen.add(identity)
        checked.append(CleanRow(**{**row.__dict__, "warning": warning}))
    return checked


# --- Datas e valores ---


def parse_date(value: Cell) -> date:
    """Aceita data do Excel, 05/01/2027, 5-1-27, 05.01.2027, 2027-01-05 e 5 jan 2027.

    Em datas com barras, o dia vem antes do mês, como no Brasil.
    """
    if isinstance(value, date):
        return _plausible(value)
    text = _fold(_text(value))
    if not text:
        raise ValueError("sem data")
    text = re.sub(r"[t ]+\d{1,2}:\d{2}.*$", "", text)  # descarta o horário

    iso = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    local = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})", text)
    named = re.fullmatch(r"(\d{1,2})[-/. ]+(?:de )?([a-z]{3})[a-z]*[-/. ]+(?:de )?(\d{4}|\d{2})", text)
    if iso:
        year, month, day = map(int, iso.groups())
    elif local:
        day, month, year = map(int, local.groups())
    elif named and named[2] in MONTHS:
        day, month, year = int(named[1]), MONTHS.index(named[2]) + 1, int(named[3])
    else:
        raise ValueError("data não reconhecida")
    try:
        parsed = date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        raise ValueError("essa data não existe") from None
    return _plausible(parsed)


def _plausible(value: date) -> date:
    if not 1990 <= value.year <= 2100:
        raise ValueError("ano fora do esperado")
    return value


def parse_amount(value: Cell) -> int:
    """Converte número ou texto em centavos, com sinal.

    Aceita R$ 1.234,56, 1234.56, 1,234.56, -45,90, (45,90) e 45,90-.
    """
    if isinstance(value, Decimal):
        return _to_cents(value)
    text = re.sub(r"(?i)r\$|\s", "", _text(value)).replace("−", "-")
    if not text:
        raise ValueError("sem valor")
    negative = text.startswith("-") or text.endswith("-") or re.fullmatch(r"\(.+\)", text)
    digits = text.strip("-+()")

    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?|\d+,\d{1,2}", digits):  # 1.234,56
        digits = digits.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+\.\d{1,2}", digits):  # 1,234.56
        digits = digits.replace(",", "")
    elif not re.fullmatch(r"\d+(\.\d{1,2})?", digits):  # 1234.56
        raise ValueError("valor não reconhecido")
    cents = _to_cents(Decimal(digits))
    return -cents if negative else cents


def _amount_or_none(value: Cell) -> Optional[int]:
    try:
        return parse_amount(value)
    except ValueError:
        return None


def _to_cents(value: Decimal) -> int:
    """O Excel guarda 45,90 como 45.899999999999999; arredondar recupera o valor."""
    return int((value * 100).quantize(Decimal(1), ROUND_HALF_UP))


def format_cents(cents: int) -> str:
    """-123456 vira "-1.234,56"."""
    reais = f"{abs(cents) // 100:,}".replace(",", ".")
    return f"{'-' if cents < 0 else ''}{reais},{abs(cents) % 100:02d}"


# --- Textos ---

TYPE_NAMES = {INCOME: "Receita", EXPENSE: "Despesa"}


def _category_names(existing: Sequence[Transaction]) -> Dict[str, str]:
    """Grafia oficial de cada categoria; a que já está em uso tem preferência."""
    names = {_fold(name): name for name in CATEGORIES}
    names.update({_fold(t.category): t.category for t in existing})
    return names


def _clean_category(text: str, description: str, names: Dict[str, str]) -> str:
    key = _fold(text)
    if key:
        name = " ".join(text.split())
        return names.setdefault(key, name[0].upper() + name[1:].lower())
    for word in re.findall(r"[a-z]+", _fold(description)):
        if word in KEYWORDS:
            return names[_fold(KEYWORDS[word])]
    return NO_CATEGORY


def _find_type(
    text: str, cents: int, category: str, has_negative: bool
) -> TransactionType:
    """Usa a coluna de tipo; sem ela, o sinal; sem nenhum dos dois, a categoria."""
    word = _fold(text)
    if word in INCOME_WORDS:
        return INCOME
    if word in EXPENSE_WORDS or cents < 0:
        return EXPENSE
    if has_negative or category in ("Salário", "Freelance"):
        return INCOME
    return EXPENSE


def _clean_description(text: str) -> str:
    words = text.split()
    if text.isupper():
        words = [
            w.lower() if i and w.lower() in SMALL_WORDS else w.capitalize()
            for i, w in enumerate(words)
        ]
    return " ".join(words)


def _is_total(values: Dict[str, Cell]) -> bool:
    """Linha de soma no fim da planilha, e não um lançamento."""
    if isinstance(values["date"], date):
        return False
    labels = (_fold(_text(v)) for f, v in values.items() if f != "amount")
    return any(re.match(r"(sub)?total\b|saldo\b", label) for label in labels) and not re.match(
        r"\d", _text(values["date"])
    )


def _text(value: Cell) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, Decimal):
        return format_cents(_to_cents(value))
    return value.strip()


def _fold(text: str) -> str:
    """Minúsculas, sem acentos e sem espaços repetidos, para comparar textos."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.split())
