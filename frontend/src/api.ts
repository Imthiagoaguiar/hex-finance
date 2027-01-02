// Contrato com backend/src/adapters/http_api.py. As contas e os dados ficam no Python.

export type TransactionType = 'INCOME' | 'EXPENSE';
export type BudgetStatus = 'OK' | 'ALERTA' | 'ESTOURADO';

export interface Row {
  id: number;
  amount_cents: number;
  type: TransactionType;
  category: string;
  date: string; // AAAA-MM-DD
  is_fixed: boolean;
  installment: string | null; // "1/3"
  recurring: 'active' | 'ended' | null; // null: lançamento avulso ou parcela
}

export interface Purchase {
  total_cents: number;
  count: number;
  type: TransactionType;
  category: string;
  purchase_date: string;
}

export interface RecurringExpense {
  amount_cents: number;
  category: string;
  start_date: string;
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
}

export interface MonthView {
  report: MonthlyReport;
  rows: Row[];
}

export interface Installment {
  amount_cents: number;
  date: string;
}

export type CleanField = 'date' | 'description' | 'category' | 'type' | 'amount';

export interface CleanRow {
  line: number; // linha na planilha
  date: string;
  description: string;
  category: string;
  type: TransactionType;
  amount_cents: number;
  original: Partial<Record<CleanField, string>>;
  changed: CleanField[];
  warning: string | null;
}

export interface CleanResult {
  rows: CleanRow[];
  rejected: { line: number; reason: string; original: CleanRow['original'] }[];
  fixes: Partial<Record<CleanField, number>>;
}

export interface CsvFile {
  content: string;
  count: number;
}

const OFFLINE = 'Não consegui falar com o Python. Reinicie o "npm run dev".';

async function request<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  let data: unknown;
  try {
    response = await fetch(path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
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

/** `month` no formato AAAA-MM. */
export const fetchMonth = (month: string) => request<MonthView>('GET', `/api/months/${month}`);
/** O dia de hoje vem do Python, para a tela e as contas usarem a mesma data. */
export const fetchStatus = () => request<{ today: string }>('GET', '/api/status');
export const previewPurchase = (purchase: Purchase) =>
  request<Installment[]>('POST', '/api/purchases/preview', purchase);
export const addPurchase = (purchase: Purchase) => request('POST', '/api/purchases', purchase);
export const removeTransaction = (id: number) => request('DELETE', `/api/transactions/${id}`);
export const addRecurring = (expense: RecurringExpense) => request('POST', '/api/recurring', expense);
export const endRecurring = (id: number, year: number, month: number) =>
  request('POST', `/api/recurring/${id}/end`, { year, month });
export const setLimit = (category: string, limit_cents: number | null) =>
  request('PUT', '/api/limits', { category, limit_cents });
export const cleanSpreadsheet = (content_base64: string) =>
  request<CleanResult>('POST', '/api/data/clean', { content_base64 });
export const importRows = (rows: CleanRow[]) => request('POST', '/api/data/import', { rows });
export const rowsToCsv = (rows: CleanRow[]) => request<CsvFile>('POST', '/api/data/csv', { rows });
/** Exporta só o mês ou tudo até ele. `month` no formato AAAA-MM. */
export const exportCsv = (scope: 'month' | 'until', month: string) =>
  request<CsvFile>('GET', `/api/data/export/${scope}/${month}`);
/** Só funciona no modo demonstração. */
export const resetDemo = () => request('POST', '/api/demo/reset');
export const clearLedger = () => request('DELETE', '/api/ledger');
