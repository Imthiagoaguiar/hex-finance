import {
  addPurchase,
  addRecurring,
  clearLedger,
  endRecurring,
  fetchMonth,
  removeTransaction,
  setLimit,
} from './api';
import { formatMonth, parseBRLToCents, toIsoDate } from './format';
import { categoriesView, comparisonView, historyView, rowsView, summaryView } from './views';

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

let selectedMonth = currentMonth(); // AAAA-MM
let lastRender = 0;

const splitMonth = (month: string): [number, number] => [
  Number(month.slice(0, 4)),
  Number(month.slice(5)),
];

function showError(error: unknown): void {
  byId('feedback-message').textContent = error instanceof Error ? error.message : String(error);
  byId('feedback-box').classList.remove('hidden');
}

const hideError = () => byId('feedback-box').classList.add('hidden');

async function render(): Promise<void> {
  const current = ++lastRender;
  const shown = selectedMonth;
  const { report, rows } = await fetchMonth(shown);
  if (current !== lastRender) return; // uma atualização mais nova já começou

  const [year, month] = splitMonth(shown);
  monthInput.value = shown;
  byId('month-title').textContent = formatMonth(year, month, 'long');
  byId('summary').innerHTML = summaryView(report);
  byId('comparison').innerHTML = comparisonView(report, new Date(year, month, 0).getDate());
  byId('history').innerHTML = historyView(report.history, report.average_cents);
  byId('category-list').innerHTML = categoriesView(report.categories);
  byId('transaction-list').innerHTML = rowsView(rows);
  byId('transaction-count').textContent = `${rows.length} ${rows.length === 1 ? 'item' : 'itens'}`;
}

/** Executa a ação, recarrega o mês e mostra o erro, se houver. */
async function run(action: () => unknown): Promise<boolean> {
  hideError();
  try {
    await action();
    await render();
    return true;
  } catch (error) {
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

async function saveForm(): Promise<void> {
  const type = selectedType();
  const cents = parseBRLToCents(amountInput.value);
  const count = Number(countInput.value);
  const category = categoryInput.value;
  const date = dateInput.value;

  if (type === 'EXPENSE' && fixedInput.checked && count === 1) {
    await addRecurring({ amount_cents: cents, category, start_date: date });
  } else {
    await addPurchase({ total_cents: cents, count, type, category, purchase_date: date });
  }
  // Já foi salvo: limpar aqui evita lançar duas vezes se só a atualização da tela falhar.
  categoryInput.value = '';
  amountInput.value = '';
  countInput.value = '1';
  updateFixedField();
  selectedMonth = date.slice(0, 7);
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = byId<HTMLButtonElement>('btn-submit');
  button.disabled = true; // um clique duplo não pode salvar duas vezes
  await run(saveForm);
  button.disabled = false;
});

form.addEventListener('input', updateFixedField);

byId('transaction-list').addEventListener('click', (event) => {
  const button = (event.target as Element).closest<HTMLElement>('[data-remove], [data-stop]');
  if (!button) return;
  const { remove, stop } = button.dataset;
  void run(() =>
    remove ? removeTransaction(Number(remove)) : endRecurring(Number(stop), ...splitMonth(selectedMonth)),
  );
});

byId('category-list').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  const category = input.dataset.limit;
  if (category === undefined) return;
  void run(() =>
    setLimit(category, input.value.trim() === '' ? null : parseBRLToCents(input.value)),
  );
});

function goTo(month: string): void {
  selectedMonth = month;
  void run(() => {});
}

function shiftMonth(offset: number): void {
  const [year, month] = splitMonth(selectedMonth);
  goTo(toIsoDate(new Date(year, month - 1 + offset, 1)).slice(0, 7));
}

monthInput.addEventListener('change', () => {
  if (monthInput.value) goTo(monthInput.value);
});
byId('btn-previous').addEventListener('click', () => shiftMonth(-1));
byId('btn-next').addEventListener('click', () => shiftMonth(1));
byId('feedback-close').addEventListener('click', hideError);

byId('btn-clear').addEventListener('click', () => {
  if (confirm('Apagar todos os lançamentos, despesas fixas e limites salvos? Não dá para desfazer.')) {
    void run(clearLedger);
  }
});

byId('btn-demo').addEventListener('click', () => {
  if (confirm('Isso apaga tudo o que está salvo e coloca dados de exemplo. Continuar?')) {
    void run(loadDemo);
  }
});

async function loadDemo(): Promise<void> {
  const now = new Date();
  const day = (monthsAgo: number) =>
    toIsoDate(new Date(now.getFullYear(), now.getMonth() - monthsAgo, 1));

  await clearLedger();
  for (const ago of [3, 2, 1, 0]) {
    const common = { count: 1, purchase_date: day(ago) };
    await addPurchase({ ...common, total_cents: 650_000, type: 'INCOME', category: 'Salário' });
    await addPurchase({ ...common, total_cents: 98_550 - ago * 9_000, type: 'EXPENSE', category: 'Mercado' });
  }
  await addPurchase({ total_cents: 120_000, count: 12, type: 'EXPENSE', category: 'Eletrônicos', purchase_date: day(2) });
  await addPurchase({ total_cents: 10_000, count: 3, type: 'EXPENSE', category: 'Lazer', purchase_date: day(0) });
  await addRecurring({ amount_cents: 210_000, category: 'Moradia', start_date: day(3) });
  await setLimit('Moradia', 250_000);
  await setLimit('Mercado', 90_000);
  await setLimit('Lazer', 20_000);
  selectedMonth = currentMonth();
}

dateInput.value = toIsoDate(new Date());
updateFixedField();
void run(() => {});
