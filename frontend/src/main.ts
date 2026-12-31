import { fetchReport, planInstallments, type Purchase } from './api';
import { formatMonth, parseBRLToCents, toIsoDate } from './format';
import {
  categoriesView,
  comparisonView,
  entriesView,
  historyView,
  summaryView,
  type Entry,
} from './views';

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

// Estado só em memória: recarregar a página limpa tudo.
let entries: Entry[] = [];
let limits: Record<string, number> = {};
let selectedMonth = toIsoDate(new Date()).slice(0, 7); // AAAA-MM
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

async function render(): Promise<void> {
  const current = ++lastRender;
  const [year = 0, month = 0] = selectedMonth.split('-').map(Number);
  const report = await fetchReport({
    transactions: entries.map(({ amount_cents, type, category, date, is_fixed }) => ({
      amount_cents,
      type,
      category,
      date,
      is_fixed,
    })),
    limits,
    year,
    month,
  });
  if (current !== lastRender) return; // uma atualização mais nova já começou

  const visible = entries
    .filter((e) => e.date.startsWith(selectedMonth))
    .sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);

  monthInput.value = selectedMonth;
  byId('month-title').textContent = formatMonth(year, month, 'long');
  byId('summary').innerHTML = summaryView(report);
  byId('comparison').innerHTML = comparisonView(report, new Date(year, month, 0).getDate());
  byId('history').innerHTML = historyView(report.history, report.average_cents);
  byId('category-list').innerHTML = categoriesView(report.categories);
  byId('transaction-list').innerHTML = entriesView(visible);
  byId('transaction-count').textContent = `${visible.length} ${visible.length === 1 ? 'item' : 'itens'}`;
}

/** Executa uma ação, atualiza a tela e mostra o erro, se houver. */
async function run(action: () => void | Promise<void>): Promise<void> {
  hideError();
  try {
    await action();
    await render();
  } catch (error) {
    showError(error);
  }
}

const selectedType = () =>
  new FormData(form).get('type') === 'INCOME' ? 'INCOME' : 'EXPENSE';

/** Receita não tem fixa/variável, e o Python trata toda despesa parcelada como fixa. */
function updateFixedField(): void {
  const installments = Number(countInput.value) > 1;
  byId('fixed-field').classList.toggle('hidden', selectedType() === 'INCOME');
  byId('fixed-options').classList.toggle('hidden', installments);
  byId('fixed-note').classList.toggle('hidden', !installments);
}

function shiftMonth(offset: number): void {
  const [year = 0, month = 0] = selectedMonth.split('-').map(Number);
  selectedMonth = toIsoDate(new Date(year, month - 1 + offset, 1)).slice(0, 7);
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  void run(async () => {
    const type = selectedType();
    const purchaseDate = dateInput.value;
    const added = await toEntries({
      total_cents: parseBRLToCents(amountInput.value),
      count: Number(countInput.value),
      type,
      category: categoryInput.value,
      purchase_date: purchaseDate,
      is_fixed: type === 'EXPENSE' && fixedInput.checked,
    });
    entries.push(...added);
    selectedMonth = purchaseDate.slice(0, 7);
    categoryInput.value = '';
    amountInput.value = '';
    countInput.value = '1';
    updateFixedField();
  });
});

form.addEventListener('input', updateFixedField);

byId('transaction-list').addEventListener('click', (event) => {
  const button = (event.target as Element).closest<HTMLElement>('[data-remove]');
  if (!button) return;
  void run(() => {
    entries = entries.filter((e) => e.id !== Number(button.dataset.remove));
  });
});

byId('category-list').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  const category = input.dataset.limit;
  if (category === undefined) return;
  void run(() => {
    if (input.value.trim() === '') delete limits[category];
    else limits[category] = parseBRLToCents(input.value);
  });
});

monthInput.addEventListener('change', () => {
  if (monthInput.value) void run(() => void (selectedMonth = monthInput.value));
});
byId('btn-previous').addEventListener('click', () => void run(() => shiftMonth(-1)));
byId('btn-next').addEventListener('click', () => void run(() => shiftMonth(1)));
byId('feedback-close').addEventListener('click', hideError);

byId('btn-clear').addEventListener('click', () => {
  void run(() => {
    entries = [];
    limits = {};
  });
});

byId('btn-demo').addEventListener('click', () => {
  void run(async () => {
    const now = new Date();
    const day = (monthsAgo: number) =>
      toIsoDate(new Date(now.getFullYear(), now.getMonth() - monthsAgo, 1));
    const demo: Purchase[] = [3, 2, 1, 0].flatMap((ago): Purchase[] => [
      { total_cents: 650_000, count: 1, type: 'INCOME', category: 'Salário', purchase_date: day(ago), is_fixed: false },
      { total_cents: 210_000, count: 1, type: 'EXPENSE', category: 'Moradia', purchase_date: day(ago), is_fixed: true },
      { total_cents: 98_550 - ago * 9_000, count: 1, type: 'EXPENSE', category: 'Mercado', purchase_date: day(ago), is_fixed: false },
    ]);
    demo.push(
      { total_cents: 120_000, count: 12, type: 'EXPENSE', category: 'Eletrônicos', purchase_date: day(2), is_fixed: true },
      { total_cents: 10_000, count: 3, type: 'EXPENSE', category: 'Lazer', purchase_date: day(0), is_fixed: true },
    );
    entries = (await Promise.all(demo.map(toEntries))).flat();
    limits = { Moradia: 250_000, Mercado: 90_000, Lazer: 20_000 };
    selectedMonth = day(0).slice(0, 7);
  });
});

dateInput.value = toIsoDate(new Date());
void run(() => {});
