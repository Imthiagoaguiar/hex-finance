// Contrato com backend/src/adapters/http_api.py. Nenhuma conta é feita aqui.

export type TransactionType = 'INCOME' | 'EXPENSE';
export type BudgetStatus = 'OK' | 'ALERTA' | 'ESTOURADO';

export interface Transaction {
  amount_cents: number;
  type: TransactionType;
  category: string;
  date: string; // AAAA-MM-DD
  is_fixed: boolean;
}

export interface Purchase {
  total_cents: number;
  count: number;
  type: TransactionType;
  category: string;
  purchase_date: string;
}

/** Despesa fixa: repete todo mês a partir de start_date, até ends_before (se houver). */
export interface RecurringExpense {
  amount_cents: number;
  category: string;
  start_date: string;
  ends_before: string | null;
}

export interface CategoryReport {
  category: string;
  spent_cents: number;
  weight_percent: number;
  limit_cents: number | null;
  usage_percent: number | null;
  remaining_cents: number | null;
  status: BudgetStatus | null;
}

export interface MonthTotal {
  year: number;
  month: number;
  expenses_cents: number;
}

export interface Comparison {
  current_cents: number;
  previous_cents: number;
  change_percent: number | null;
  until_day: number | null;
}

export interface Projection {
  variable_until_today_cents: number;
  committed_cents: number;
  day: number;
  projected_cents: number;
}

export interface MonthlyReport {
  income_cents: number;
  expenses_cents: number;
  fixed_expenses_cents: number;
  variable_expenses_cents: number;
  balance_cents: number;
  savings_rate_percent: number | null;
  comparison: Comparison | null; // null: o mês ainda não começou
  average_cents: number | null; // só meses fechados
  projection: Projection | null; // só no mês atual
  history: MonthTotal[];
  categories: CategoryReport[];
  recurring_dates: (string | null)[]; // mesma ordem de ReportRequest.recurring
}

export interface ReportRequest {
  transactions: Transaction[];
  recurring: RecurringExpense[];
  limits: Record<string, number>;
  year: number;
  month: number;
}

const OFFLINE = 'Não consegui falar com o Python. Rode "npm run api" em outro terminal.';

async function post<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  let data: unknown;
  try {
    response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    data = await response.json();
  } catch {
    throw new Error(OFFLINE);
  }
  if (!response.ok) {
    throw new Error((data as { error?: string }).error ?? `Erro ${response.status}`);
  }
  return data as T;
}

export const planInstallments = (purchase: Purchase) =>
  post<Transaction[]>('/api/installments', purchase);

export const fetchReport = (request: ReportRequest) =>
  post<MonthlyReport>('/api/report', request);
