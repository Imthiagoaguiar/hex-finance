import { fetchReport, planInstallments, type Purchase, type RecurringExpense } from './api';
import { formatMonth, parseBRLToCents, toIsoDate } from './format';
import {
  categoriesView,
  comparisonView,
  historyView,
  rowsView,
  summaryView,
  type Row,
} from './views';

type Entry = Omit<Row, 'recurring'>;
type Recurring = RecurringExpense & { id: number };

interface State {
  entries: Entry[];
  recurring: Recurring[];
  limits: Record<string, number>;
  month: string; // AAAA-MM
}

function byId<T extends HTMLElement = HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Elemento #${id} não encontrado`);
  return element as T;
}

const form = byId<HTMLFormElement>('transaction-form');
const categoryInput = byId<HTMLInputElement>('input-category');
const amountInput = byId<HTMLInputElement>('input-amount');
const countInput = byId<HTMLInputElement>('input-installments');
const dateInput = byId<HTMLInputElement>('input-date');
const fixedInput = byId<HTMLInputElement>('input-fixed');
const monthInput = byId<HTMLInputElement>('input-month');

const currentMonth = () => toIsoDate(new Date()).slice(0, 7);
const emptyState = (month: string): State => ({ entries: [], recurring: [], limits: {}, month });

// Estado só em memória: recarregar a página limpa tudo.
let state = emptyState(currentMonth());
let nextId = 1;
let lastRender = 0;

function showError(error: unknown): void {
  byId('feedback-message').textContent = error instanceof Error ? error.message : String(error);
  byId('feedback-box').classList.remove('hidden');
}

const hideError = () => byId('feedback-box').classList.add('hidden');

async function toEntries(purchase: Purchase): Promise<Entry[]> {
  const transactions = await planInstallments(purchase);
  return transactions.map((t, i) => ({
    ...t,
    id: nextId++,
    installment: transactions.length > 1 ? `${i + 1}/${transactions.length}` : null,
  }));
}

/** Lançamentos do mês mais as despesas fixas, nas datas que o Python calculou. */
function rowsOfMonth({ entries, recurring, month }: State, recurringDates: (string | null)[]): Row[] {
  const rows: Row[] = entries
    .filter((e) => e.date.startsWith(month))
    .map((e) => ({ ...e, recurring: null }));
  recurring.forEach(({ id, amount_cents, category, ends_before }, i) => {
    const date = recurringDates[i];
    if (!date) return;
    rows.push({
      id,
      amount_cents,
      category,
      date,
      type: 'EXPENSE',
      is_fixed: true,
      installment: null,
      recurring: ends_before === null ? 'active' : 'ended',
    });
  });
  return rows.sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);
}

async function render(next: State): Promise<void> {
  const current = ++lastRender;
  const [year = 0, month = 0] = next.month.split('-').map(Number);
  const report = await fetchReport({
    transactions: next.entries.map(({ amount_cents, type, category, date, is_fixed }) => ({
      amount_cents,
      type,
      category,
      date,
      is_fixed,
    })),
    recurring: next.recurring.map(({ id: _, ...expense }) => expense),
    limits: next.limits,
    year,
    month,
  });
  if (current !== lastRender) return; // uma atualização mais nova já começou

  const rows = rowsOfMonth(next, report.recurring_dates);
  monthInput.value = next.month;
  byId('month-title').textContent = formatMonth(year, month, 'long');
  byId('summary').innerHTML = summaryView(report);
  byId('comparison').innerHTML = comparisonView(report, new Date(year, month, 0).getDate());
  byId('history').innerHTML = historyView(report.history, report.average_cents);
  byId('category-list').innerHTML = categoriesView(report.categories);
  byId('transaction-list').innerHTML = rowsView(rows);
  byId('transaction-count').textContent = `${rows.length} ${rows.length === 1 ? 'item' : 'itens'}`;
}

/** Aplica a mudança e atualiza a tela. Se o Python recusar, volta ao estado anterior. */
async function update(change: () => Partial<State> | Promise<Partial<State>>): Promise<boolean> {
  hideError();
  const previous = state;
  try {
    const changed = await change();
    state = { ...state, ...changed };
    await render(state);
    return true;
  } catch (error) {
    state = previous;
    showError(error);
    return false;
  }
}

const selectedType = () =>
  new FormData(form).get('type') === 'INCOME' ? 'INCOME' : 'EXPENSE';

/** Receita não tem fixa/variável, e parcela já é fixa por natureza. */
function updateFixedField(): void {
  const installments = Number(countInput.value) > 1;
  byId('fixed-field').classList.toggle('hidden', selectedType() === 'INCOME');
  byId('fixed-options').classList.toggle('hidden', installments);
  byId('fixed-note').textContent = installments
    ? 'Compra parcelada conta como fixa, mas só nos meses das parcelas.'
    : fixedInput.checked
      ? 'Repete todo mês a partir da data abaixo, até você encerrar.'
      : '';
}

function shiftMonth(offset: number): Partial<State> {
  const [year = 0, month = 0] = state.month.split('-').map(Number);
  return { month: toIsoDate(new Date(year, month - 1 + offset, 1)).slice(0, 7) };
}

async function readForm(): Promise<Partial<State>> {
  const type = selectedType();
  const cents = parseBRLToCents(amountInput.value);
  const count = Number(countInput.value);
  const category = categoryInput.value;
  const date = dateInput.value;
  const month = date.slice(0, 7);

  if (type === 'EXPENSE' && fixedInput.checked && count === 1) {
    const expense = { id: nextId++, amount_cents: cents, category, start_date: date, ends_before: null };
    return { recurring: [...state.recurring, expense], month };
  }
  const added = await toEntries({ total_cents: cents, count, type, category, purchase_date: date });
  return { entries: [...state.entries, ...added], month };
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!(await update(readForm))) return;
  categoryInput.value = '';
  amountInput.value = '';
  countInput.value = '1';
  updateFixedField();
});

form.addEventListener('input', updateFixedField);

byId('transaction-list').addEventListener('click', (event) => {
  const button = (event.target as Element).closest<HTMLElement>('[data-remove], [data-stop]');
  if (!button) return;
  const { remove, stop } = button.dataset;
  void update(() => {
    if (remove) return { entries: state.entries.filter((e) => e.id !== Number(remove)) };
    const endsBefore = `${state.month}-01`;
    return {
      recurring: state.recurring
        .map((r) => (r.id === Number(stop) ? { ...r, ends_before: endsBefore } : r))
        .filter((r) => r.ends_before === null || r.start_date < r.ends_before),
    };
  });
});

byId('category-list').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  const category = input.dataset.limit;
  if (category === undefined) return;
  void update(() => {
    const { [category]: _, ...limits } = state.limits;
    if (input.value.trim() !== '') limits[category] = parseBRLToCents(input.value);
    return { limits };
  });
});

monthInput.addEventListener('change', () => {
  if (monthInput.value) void update(() => ({ month: monthInput.value }));
});
byId('btn-previous').addEventListener('click', () => void update(() => shiftMonth(-1)));
byId('btn-next').addEventListener('click', () => void update(() => shiftMonth(1)));
byId('feedback-close').addEventListener('click', hideError);
byId('btn-clear').addEventListener('click', () => void update(() => emptyState(state.month)));

byId('btn-demo').addEventListener('click', () => {
  void update(async () => {
    const now = new Date();
    const day = (monthsAgo: number) =>
      toIsoDate(new Date(now.getFullYear(), now.getMonth() - monthsAgo, 1));
    const purchases: Purchase[] = [3, 2, 1, 0].flatMap((ago): Purchase[] => [
      { total_cents: 650_000, count: 1, type: 'INCOME', category: 'Salário', purchase_date: day(ago) },
      { total_cents: 98_550 - ago * 9_000, count: 1, type: 'EXPENSE', category: 'Mercado', purchase_date: day(ago) },
    ]);
    purchases.push(
      { total_cents: 120_000, count: 12, type: 'EXPENSE', category: 'Eletrônicos', purchase_date: day(2) },
      { total_cents: 10_000, count: 3, type: 'EXPENSE', category: 'Lazer', purchase_date: day(0) },
    );
    return {
      entries: (await Promise.all(purchases.map(toEntries))).flat(),
      recurring: [
        { id: nextId++, amount_cents: 210_000, category: 'Moradia', start_date: day(3), ends_before: null },
      ],
      limits: { Moradia: 250_000, Mercado: 90_000, Lazer: 20_000 },
      month: currentMonth(),
    };
  });
});

dateInput.value = toIsoDate(new Date());
updateFixedField();
void update(() => ({}));
