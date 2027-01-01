"""Cálculos financeiros puros.

Valores monetários são inteiros em centavos (R$ 10,50 -> 1050).
Percentuais são floats na escala 0-100 (25% -> 25.0).
None significa "não há base para calcular".
"""

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence

ALERT_THRESHOLD_PERCENT = 80


class TransactionType(Enum):
    INCOME = "INCOME"    # Receita (entrada)
    EXPENSE = "EXPENSE"  # Despesa (saída)


@dataclass(frozen=True)
class Transaction:
    """O valor é sempre positivo e em centavos; quem indica o sentido é o `type`."""

    amount_cents: int
    type: TransactionType
    category: str  # Ex: "Salário", "Freela", "Alimentação"
    date: date
    is_fixed: bool = False  # Despesa fixa (aluguel) ou variável (mercado)

    def __post_init__(self) -> None:
        _check_integer(self.amount_cents, "amount_cents")
        if not isinstance(self.type, TransactionType):
            raise TypeError("type deve ser um TransactionType")
        if self.amount_cents <= 0:
            raise ValueError("amount_cents deve ser maior que zero")
        if self.is_fixed and self.type is not TransactionType.EXPENSE:
            raise ValueError("só despesas podem ser fixas")


def _check_integer(value: int, name: str) -> None:
    if type(value) is not int:  # isinstance aceitaria True e False
        raise TypeError(f"{name} deve ser um número inteiro")


@dataclass(frozen=True)
class RecurringExpense:
    """Despesa fixa que se repete todo mês a partir de `start_date`."""

    amount_cents: int
    category: str
    start_date: date
    ends_before: Optional[date] = None  # Não ocorre mais a partir desta data

    def __post_init__(self) -> None:
        _check_integer(self.amount_cents, "amount_cents")
        if self.amount_cents <= 0:
            raise ValueError("amount_cents deve ser maior que zero")


class BudgetStatus(Enum):
    OK = "OK"
    ALERTA = "ALERTA"
    ESTOURADO = "ESTOURADO"


# --- 1. Resumo mensal ---


def filter_by_month(
    transactions: Iterable[Transaction], year: int, month: int
) -> List[Transaction]:
    return [t for t in transactions if (t.date.year, t.date.month) == (year, month)]


def total_income(transactions: Iterable[Transaction]) -> int:
    return sum(t.amount_cents for t in transactions if t.type is TransactionType.INCOME)


def total_expenses(transactions: Iterable[Transaction]) -> int:
    return sum(t.amount_cents for t in transactions if t.type is TransactionType.EXPENSE)


def fixed_expenses(transactions: Iterable[Transaction]) -> int:
    return total_expenses(t for t in transactions if t.is_fixed)


def variable_expenses(transactions: Iterable[Transaction]) -> int:
    return total_expenses(t for t in transactions if not t.is_fixed)


def net_balance(income_cents: int, expenses_cents: int) -> int:
    return income_cents - expenses_cents


def savings_rate(income_cents: int, expenses_cents: int) -> Optional[float]:
    """Negativa quando se gasta mais do que se ganha; None sem receitas."""
    if income_cents == 0:
        return None
    return net_balance(income_cents, expenses_cents) * 100 / income_cents


# --- 2. Categorias e limites ---


def category_key(category: str) -> str:
    """Chave de comparação: "Mercado", "mercado" e " MERCADO " são a mesma categoria."""
    return category.strip().casefold()


def expenses_by_category(transactions: Iterable[Transaction]) -> Dict[str, int]:
    """Soma por categoria, com o nome escrito como no primeiro lançamento."""
    names: Dict[str, str] = {}
    totals: Dict[str, int] = defaultdict(int)
    for t in transactions:
        if t.type is TransactionType.EXPENSE:
            name = names.setdefault(category_key(t.category), t.category.strip())
            totals[name] += t.amount_cents
    return dict(totals)


def category_weight(category_cents: int, total_expenses_cents: int) -> float:
    if total_expenses_cents == 0:
        return 0.0
    return category_cents * 100 / total_expenses_cents


def budget_usage(spent_cents: int, limit_cents: int) -> Optional[float]:
    """Percentual consumido do limite; None se o limite for zero."""
    _check_limit(limit_cents)
    if limit_cents == 0:
        return None
    return spent_cents * 100 / limit_cents


def budget_remaining(spent_cents: int, limit_cents: int) -> int:
    """Quanto resta do limite; negativo é o valor excedido."""
    _check_limit(limit_cents)
    return limit_cents - spent_cents


def budget_status(spent_cents: int, limit_cents: int) -> BudgetStatus:
    """OK abaixo de 80%, ALERTA de 80% a 100%, ESTOURADO acima de 100%.

    Com limite zero, qualquer gasto estoura.
    """
    _check_limit(limit_cents)
    if spent_cents > limit_cents:
        return BudgetStatus.ESTOURADO
    if limit_cents > 0 and spent_cents * 100 >= limit_cents * ALERT_THRESHOLD_PERCENT:
        return BudgetStatus.ALERTA
    return BudgetStatus.OK


def _check_limit(limit_cents: int) -> None:
    if limit_cents < 0:
        raise ValueError("o limite não pode ser negativo")


# --- 3. Parcelamentos e datas ---


def split_installments(total_cents: int, count: int) -> List[int]:
    """Divide o total sem perder centavos; o resto vai na primeira parcela."""
    _check_integer(total_cents, "total_cents")
    _check_installment_count(count)
    if total_cents < count:
        raise ValueError("o valor total deve ter ao menos 1 centavo por parcela")
    base, remainder = divmod(total_cents, count)
    return [base + remainder] + [base] * (count - 1)


def installment_dates(purchase_date: date, count: int) -> List[date]:
    """Datas mensais, com a primeira parcela na própria data da compra."""
    _check_installment_count(count)
    return [add_months(purchase_date, i) for i in range(count)]


def add_months(start: date, months: int) -> date:
    """Avança meses; se o dia não existir no destino, usa o último dia do mês."""
    years, month_index = divmod(start.month - 1 + months, 12)
    year, month = start.year + years, month_index + 1
    return date(year, month, min(start.day, monthrange(year, month)[1]))


def _check_installment_count(count: int) -> None:
    _check_integer(count, "count")
    if count <= 0:
        raise ValueError("o número de parcelas deve ser maior que zero")


def occurrence_in_month(
    expense: RecurringExpense, year: int, month: int
) -> Optional[Transaction]:
    """A despesa fixa no mês pedido; None antes do início ou depois de encerrada."""
    start = expense.start_date
    months = (year - start.year) * 12 + month - start.month
    if months < 0:
        return None
    day = add_months(start, months)
    if expense.ends_before is not None and day >= expense.ends_before:
        return None
    return Transaction(
        expense.amount_cents, TransactionType.EXPENSE, expense.category, day, is_fixed=True
    )


def recurring_transactions(
    expense: RecurringExpense, year: int, month: int
) -> List[Transaction]:
    """Todas as ocorrências, do início até o mês pedido (inclusive)."""
    start = expense.start_date
    months = (year - start.year) * 12 + month - start.month
    dates = [add_months(start, i) for i in range(months + 1)]
    occurrences = [occurrence_in_month(expense, d.year, d.month) for d in dates]
    return [t for t in occurrences if t is not None]


# --- 4. Comparativos e projeções ---


def month_over_month_change(current_cents: int, previous_cents: int) -> Optional[float]:
    """Variação percentual; None se o mês anterior foi zero ("Sem base anterior")."""
    if previous_cents == 0:
        return None
    return (current_cents - previous_cents) * 100 / previous_cents


def average_spending(monthly_totals_cents: Sequence[int], months: int) -> Optional[int]:
    """Média dos últimos `months` totais, do mais antigo para o mais recente.

    Se houver menos meses que o pedido, usa os disponíveis; None se não houver nenhum.
    """
    if months <= 0:
        raise ValueError("o número de meses deve ser maior que zero")
    recent = monthly_totals_cents[-months:]
    if not recent:
        return None
    return _divide_half_up(sum(recent), len(recent))


def comparison_cutoff(today: date) -> date:
    """Até que dia do mês anterior comparar, para os dois períodos serem equivalentes.

    No último dia do mês, compara com o mês anterior inteiro.
    """
    previous = add_months(today, -1)
    if today.day == monthrange(today.year, today.month)[1]:
        return previous.replace(day=monthrange(previous.year, previous.month)[1])
    return previous


def month_end_projection(
    variable_spent_cents: int, committed_cents: int, today: date
) -> int:
    """Gasto estimado no fim do mês.

    Só o gasto variável até hoje segue o ritmo diário. O que já é certo (despesas
    fixas e lançamentos futuros) entra uma única vez.
    """
    days_in_month = monthrange(today.year, today.month)[1]
    return committed_cents + _divide_half_up(
        variable_spent_cents * days_in_month, today.day
    )


def _divide_half_up(numerator: int, denominator: int) -> int:
    """Divide arredondando meio centavo para cima, sem passar por float."""
    return (2 * numerator + denominator) // (2 * denominator)
