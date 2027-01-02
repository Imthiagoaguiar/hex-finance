"""Dados de exemplo para demonstrar o sistema, sempre iguais a cada início."""

from datetime import date

from application.ledger import Ledger
from application.ports import LedgerRepository
from domain.services.math import RecurringExpense, TransactionType, add_months

INCOME, EXPENSE = TransactionType.INCOME, TransactionType.EXPENSE

MONTHS = 6
DEMO_DAY = 20  # O "hoje" da demonstração: um mês já em andamento

# (categoria, valor em centavos, dia)
FIXED = [
    ("Moradia", 185_000, 5),
    ("Saúde", 11_990, 8),
    ("Internet", 12_990, 10),
    ("Assinaturas", 5_590, 15),
    ("Educação", 32_000, 25),
]

# (categoria, dia, valor em centavos de cada mês, do mais antigo ao atual)
VARIABLE = [
    ("Mercado", 3, [21_480, 23_915, 19_870, 24_630, 26_145, 24_890]),
    ("Transporte", 6, [8_250, 7_400, 9_120, 8_800, 10_350, 9_275]),
    ("Restaurantes", 7, [6_890, 9_450, 7_230, 8_860, 12_740, 11_480]),
    ("Mercado", 9, [18_760, 20_340, 22_415, 19_980, 23_770, 21_365]),
    ("Lazer", 11, [7_500, 12_000, 6_400, 9_800, 15_900, 8_990]),
    ("Transporte", 13, [7_980, 8_640, 7_750, 9_310, 8_420, 8_130]),
    ("Restaurantes", 14, [8_120, 7_640, 10_280, 9_370, 14_160, 13_250]),
    ("Mercado", 16, [20_355, 17_890, 21_640, 22_730, 25_480, 22_940]),
    ("Restaurantes", 19, [5_460, 8_930, 6_780, 10_540, 11_890, 12_670]),
    ("Mercado", 24, [19_245, 22_180, 20_960, 21_375, 27_630, 0]),
    ("Lazer", 27, [9_900, 5_600, 11_200, 7_450, 21_800, 0]),
]

FREELANCE = [0, 120_000, 0, 90_000, 0, 145_000]

LIMITS = {
    "Mercado": 80_000,
    "Restaurantes": 35_000,
    "Transporte": 40_000,
    "Lazer": 30_000,
}


class DemoLedger(Ledger):
    """Ledger com dados de exemplo, que pode voltar ao início a qualquer momento."""

    def __init__(self, repository: LedgerRepository, today: date) -> None:
        demo_today = today.replace(day=DEMO_DAY)
        super().__init__(repository, today=lambda: demo_today)
        self.reset()

    def reset(self) -> None:
        self.clear()
        first_month = add_months(self.today().replace(day=1), 1 - MONTHS)

        for index in range(MONTHS + 1):  # o salário do mês que vem já está agendado
            payday = add_months(first_month, index).replace(day=5)
            self.register_purchase(680_000, 1, INCOME, "Salário", payday)

        for index in range(MONTHS):
            month = add_months(first_month, index)
            if FREELANCE[index]:
                day = month.replace(day=12)
                self.register_purchase(FREELANCE[index], 1, INCOME, "Freelance", day)
            for category, day, amounts in VARIABLE:
                if amounts[index]:
                    self.register_purchase(
                        amounts[index], 1, EXPENSE, category, month.replace(day=day)
                    )

        for category, cents, day in FIXED:
            self.register_recurring(
                RecurringExpense(cents, category, first_month.replace(day=day))
            )
        for category, cents in LIMITS.items():
            self.set_limit(category, cents)

        notebook = add_months(first_month, 2).replace(day=12)
        self.register_purchase(239_900, 10, EXPENSE, "Eletrônicos", notebook)
